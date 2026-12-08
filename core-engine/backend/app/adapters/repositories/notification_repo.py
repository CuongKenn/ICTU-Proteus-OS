# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""SQLAlchemy Repository cho Notification Center & Hộp thư Duyệt lệnh HITL."""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.domain.permissions import has_admin_role, has_wildcard_permission
from app.infrastructure.models import NotificationModel


def _serialize_notification(model: NotificationModel) -> dict[str, Any]:
    return {
        "id": str(model.id),
        "tenant_id": str(model.tenant_id),
        "user_id": str(model.user_id) if model.user_id else None,
        "target_role": model.target_role,
        "category": model.category,
        "severity": model.severity,
        "title": model.title,
        "message": model.message,
        "action_type": model.action_type,
        "action_payload": model.action_payload or {},
        "action_status": model.action_status,
        "dedup_key": model.dedup_key,
        "is_read": bool(model.is_read),
        "read_at": model.read_at.isoformat() if model.read_at else None,
        "acted_by": str(model.acted_by) if model.acted_by else None,
        "acted_at": model.acted_at.isoformat() if model.acted_at else None,
        "created_at": model.created_at.isoformat() if model.created_at else None,
        "updated_at": model.updated_at.isoformat() if model.updated_at else None,
    }


def _visibility_filter(
    user_ids: uuid.UUID | list[uuid.UUID],
    roles: list[str] | None,
):
    """Điều kiện hiển thị thông báo: riêng user (hỗ trợ cả keycloak_id & internal id), hoặc broadcast theo role/admin."""
    clean_roles = [str(r) for r in (roles or []) if r]
    if isinstance(user_ids, list):
        uid_list = list(dict.fromkeys(u for u in user_ids if u is not None))
        uid_clause = (
            NotificationModel.user_id.in_(uid_list)
            if len(uid_list) > 1
            else (
                NotificationModel.user_id == uid_list[0]
                if uid_list
                else NotificationModel.user_id.is_(None)
            )
        )
    else:
        uid_clause = NotificationModel.user_id == user_ids

    if has_admin_role(clean_roles):
        return or_(
            uid_clause,
            NotificationModel.user_id.is_(None),
        )
    role_clauses = [NotificationModel.target_role.is_(None)]
    if clean_roles:
        role_clauses.append(NotificationModel.target_role.in_(clean_roles))
    return or_(
        uid_clause,
        (NotificationModel.user_id.is_(None) & or_(*role_clauses)),
    )


def is_notification_visible_to_user(
    item: dict[str, Any],
    user_id: uuid.UUID | str,
    roles: list[str] | None,
    *,
    extra_user_ids: list[uuid.UUID | str] | None = None,
) -> bool:
    """Kiểm tra quyền xem 1 thông báo (dùng cả cho SSE stream filter)."""
    target_uid = item.get("user_id")
    if target_uid is not None:
        allowed_uids = {str(user_id), *(str(u) for u in (extra_user_ids or []))}
        return str(target_uid) in allowed_uids
    target_role = item.get("target_role")
    if not target_role:
        return True
    clean_roles = [str(r) for r in (roles or []) if r]
    if has_admin_role(clean_roles):
        return True
    return str(target_role) in clean_roles


class SQLAlchemyNotificationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_notification(
        self,
        tenant_id: uuid.UUID,
        title: str,
        message: str,
        *,
        user_id: uuid.UUID | None = None,
        target_role: str | None = None,
        category: str = "SYSTEM",
        severity: str = "info",
        action_type: str | None = None,
        action_payload: dict[str, Any] | None = None,
        action_status: str = "NONE",
        dedup_key: str | None = None,
    ) -> dict[str, Any]:
        """Tạo mới thông báo (idempotent theo `(tenant_id, dedup_key)`)."""
        notif_id = uuid.uuid4()
        now = datetime.now(UTC)
        clean_dedup = dedup_key.strip() if dedup_key and dedup_key.strip() else None

        values = {
            "id": notif_id,
            "tenant_id": tenant_id,
            "user_id": user_id,
            "target_role": target_role,
            "category": category,
            "severity": severity,
            "title": title[:255],
            "message": message,
            "action_type": action_type,
            "action_payload": action_payload or {},
            "action_status": action_status,
            "dedup_key": clean_dedup,
            "is_read": False,
            "created_at": now,
            "updated_at": now,
        }

        if clean_dedup is not None:
            stmt = (
                pg_insert(NotificationModel)
                .values(**values)
                .on_conflict_do_nothing(
                    index_elements=["tenant_id", "dedup_key"],
                    index_where=NotificationModel.dedup_key.is_not(None),
                )
                .returning(NotificationModel)
            )
            res = await self.session.execute(stmt)
            inserted = res.scalars().first()
            if inserted is not None:
                return _serialize_notification(inserted)

            existing_stmt = select(NotificationModel).where(
                NotificationModel.tenant_id == tenant_id,
                NotificationModel.dedup_key == clean_dedup,
            )
            existing_res = await self.session.execute(existing_stmt)
            existing = existing_res.scalars().first()
            if existing is not None:
                return _serialize_notification(existing)

        model = NotificationModel(**values)
        self.session.add(model)
        await self.session.flush()
        return _serialize_notification(model)

    async def _resolve_visibility_context(
        self,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        roles: list[str] | None,
    ) -> tuple[list[uuid.UUID], list[str]]:
        """Trả về `(user_ids, effective_roles)` hỗ trợ cả `keycloak_id` lẫn `users.id`."""
        clean_roles = list(
            dict.fromkeys(
                str(r) for r in (roles or []) if isinstance(r, str) and r.strip()
            )
        )
        user_ids: list[uuid.UUID] = [user_id]
        db_user = None
        try:
            from app.adapters.repositories.user_repo import SQLAlchemyUserRepository

            u_repo = SQLAlchemyUserRepository(session=self.session)
            db_user = await u_repo.get_by_keycloak_id(user_id)
            if db_user is None:
                db_user = await u_repo.get(user_id)
            if (
                db_user is not None
                and str(getattr(db_user, "tenant_id", "")) == str(tenant_id)
                and getattr(db_user, "is_active", True)
            ):
                for candidate_uid in (
                    getattr(db_user, "id", None),
                    getattr(db_user, "keycloak_id", None),
                ):
                    if (
                        isinstance(candidate_uid, uuid.UUID)
                        and candidate_uid not in user_ids
                    ):
                        user_ids.append(candidate_uid)
                raw_db_roles = getattr(db_user, "roles", None)
                if isinstance(raw_db_roles, (list, tuple, set)):
                    for r in raw_db_roles:
                        if isinstance(r, str) and r.strip() and r not in clean_roles:
                            clean_roles.append(r)
        except Exception:
            db_user = None

        if not has_admin_role(clean_roles):
            try:
                from app.adapters.repositories.role_repo import RoleRepository

                r_repo = RoleRepository(session=self.session)
                for lid in user_ids:
                    perms = await r_repo.get_user_permissions(lid, tenant_id=tenant_id)
                    if not perms:
                        continue
                    perm_strs = [str(p) for p in perms]
                    if has_wildcard_permission(perm_strs):
                        if "tenant_admin" not in clean_roles:
                            clean_roles.append("tenant_admin")
                        break
                    for p in perm_strs:
                        if not p.endswith(
                            (":approve", ".approve", ":write", ".write", ":*", ".*")
                        ):
                            continue
                        pfx = (
                            p.split(":", 1)[0]
                            .split(".", 1)[0]
                            .replace("-", "_")
                            .strip()
                        )
                        if not pfx or not re.fullmatch(r"[a-z0-9_]+", pfx):
                            continue
                        for role_alias in (f"{pfx}_manager", f"{pfx}_admin"):
                            if role_alias not in clean_roles:
                                clean_roles.append(role_alias)
            except Exception:
                pass

        return user_ids, clean_roles

    async def resolve_effective_roles(
        self,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        roles: list[str] | None,
    ) -> list[str]:
        """Hợp nhất JWT roles với DB roles và quyền wildcard (`*`) của user."""
        _uids, effective_roles = await self._resolve_visibility_context(
            tenant_id, user_id, roles
        )
        return effective_roles

    async def list_for_user(
        self,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        roles: list[str] | None,
        *,
        limit: int = 50,
        unread_only: bool = False,
        category: str | None = None,
        pending_only: bool = False,
        action_status: str | None = None,
    ) -> list[dict[str, Any]]:
        safe_limit = max(1, min(int(limit), 100))
        user_ids, effective_roles = await self._resolve_visibility_context(
            tenant_id, user_id, roles
        )
        stmt = select(NotificationModel).where(
            NotificationModel.tenant_id == tenant_id,
            _visibility_filter(user_ids, effective_roles),
        )
        if unread_only:
            stmt = stmt.where(NotificationModel.is_read.is_(False))
        if category:
            stmt = stmt.where(NotificationModel.category == category)
        if pending_only:
            stmt = stmt.where(NotificationModel.action_status == "PENDING")
        elif action_status:
            stmt = stmt.where(NotificationModel.action_status == action_status)

        stmt = stmt.order_by(NotificationModel.created_at.desc()).limit(safe_limit)
        res = await self.session.execute(stmt)
        return [_serialize_notification(m) for m in res.scalars().all()]

    async def count_unread(
        self,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        roles: list[str] | None,
    ) -> int:
        user_ids, effective_roles = await self._resolve_visibility_context(
            tenant_id, user_id, roles
        )
        stmt = select(func.count(NotificationModel.id)).where(
            NotificationModel.tenant_id == tenant_id,
            NotificationModel.is_read.is_(False),
            _visibility_filter(user_ids, effective_roles),
        )
        res = await self.session.execute(stmt)
        return int(res.scalar() or 0)

    async def count_pending_actions(
        self,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        roles: list[str] | None,
    ) -> int:
        user_ids, effective_roles = await self._resolve_visibility_context(
            tenant_id, user_id, roles
        )
        stmt = select(func.count(NotificationModel.id)).where(
            NotificationModel.tenant_id == tenant_id,
            NotificationModel.action_status == "PENDING",
            _visibility_filter(user_ids, effective_roles),
        )
        res = await self.session.execute(stmt)
        return int(res.scalar() or 0)

    async def get_by_id(
        self,
        tenant_id: uuid.UUID,
        notification_id: uuid.UUID,
    ) -> dict[str, Any] | None:
        stmt = select(NotificationModel).where(
            NotificationModel.tenant_id == tenant_id,
            NotificationModel.id == notification_id,
        )
        res = await self.session.execute(stmt)
        model = res.scalars().first()
        return _serialize_notification(model) if model else None

    async def mark_read(
        self,
        tenant_id: uuid.UUID,
        notification_id: uuid.UUID,
        user_id: uuid.UUID,
        roles: list[str] | None,
    ) -> bool:
        now = datetime.now(UTC)
        user_ids, effective_roles = await self._resolve_visibility_context(
            tenant_id, user_id, roles
        )
        stmt = (
            update(NotificationModel)
            .where(
                NotificationModel.tenant_id == tenant_id,
                NotificationModel.id == notification_id,
                _visibility_filter(user_ids, effective_roles),
            )
            .values(is_read=True, read_at=now, updated_at=now)
        )
        res = await self.session.execute(stmt)
        return (res.rowcount or 0) > 0

    async def mark_all_read(
        self,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        roles: list[str] | None,
    ) -> int:
        now = datetime.now(UTC)
        user_ids, effective_roles = await self._resolve_visibility_context(
            tenant_id, user_id, roles
        )
        stmt = (
            update(NotificationModel)
            .where(
                NotificationModel.tenant_id == tenant_id,
                NotificationModel.is_read.is_(False),
                _visibility_filter(user_ids, effective_roles),
            )
            .values(is_read=True, read_at=now, updated_at=now)
        )
        res = await self.session.execute(stmt)
        return int(res.rowcount or 0)

    async def update_action_status(
        self,
        tenant_id: uuid.UUID,
        notification_id: uuid.UUID,
        action_status: str,
        acted_by: uuid.UUID,
    ) -> dict[str, Any] | None:
        now = datetime.now(UTC)
        stmt = (
            update(NotificationModel)
            .where(
                NotificationModel.tenant_id == tenant_id,
                NotificationModel.id == notification_id,
            )
            .values(
                action_status=action_status,
                acted_by=acted_by,
                acted_at=now,
                is_read=True,
                read_at=now,
                updated_at=now,
            )
            .returning(NotificationModel)
        )
        res = await self.session.execute(stmt)
        model = res.scalars().first()
        return _serialize_notification(model) if model else None

    async def sync_ai_command_status(
        self,
        tenant_id: uuid.UUID,
        command_id: str,
        action_status: str,
        acted_by: uuid.UUID | None = None,
        payload_patch: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        now = datetime.now(UTC)
        dedup_key = f"ai_cmd:{command_id}"
        clean_patch = (
            {k: v for k, v in payload_patch.items() if v is not None}
            if isinstance(payload_patch, dict)
            else None
        )
        if clean_patch:
            select_stmt = select(NotificationModel).where(
                NotificationModel.tenant_id == tenant_id,
                NotificationModel.dedup_key == dedup_key,
            )
            sel_res = await self.session.execute(select_stmt)
            models = list(sel_res.scalars().all())
            for model in models:
                merged_payload = dict(model.action_payload or {})
                merged_payload.update(clean_patch)
                model.action_payload = merged_payload
                model.action_status = action_status
                if acted_by is not None:
                    model.acted_by = acted_by
                    model.acted_at = now
                if action_status != "PENDING":
                    model.is_read = True
                    model.read_at = now
                model.updated_at = now
            if models:
                await self.session.flush()
            return [_serialize_notification(m) for m in models]

        values: dict[str, Any] = {
            "action_status": action_status,
            "updated_at": now,
        }
        if acted_by is not None:
            values["acted_by"] = acted_by
            values["acted_at"] = now
        if action_status != "PENDING":
            values["is_read"] = True
            values["read_at"] = now
        stmt = (
            update(NotificationModel)
            .where(
                NotificationModel.tenant_id == tenant_id,
                NotificationModel.dedup_key == dedup_key,
            )
            .values(**values)
            .returning(NotificationModel)
        )
        res = await self.session.execute(stmt)
        return [_serialize_notification(m) for m in res.scalars().all()]

    async def commit(self) -> None:
        await self.session.commit()
