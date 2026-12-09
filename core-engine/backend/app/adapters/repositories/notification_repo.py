# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""SQLAlchemy Repository cho Notification Center & Hộp thư Duyệt lệnh HITL."""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.domain.permissions import has_admin_role, has_wildcard_permission
from app.infrastructure.models import NotificationModel

APPROVAL_CATEGORIES: frozenset[str] = frozenset({"AI_APPROVAL", "PLUGIN_APPROVAL"})
BELL_EXCLUDED_CATEGORIES: frozenset[str] = frozenset(
    {"AI_APPROVAL", "PLUGIN_APPROVAL", "AI_RESULT", "SLA_WARNING", "SLA_BREACH"}
)


def _is_payload_expired(
    payload: dict[str, Any] | None,
    now: datetime | None = None,
) -> bool:
    if not isinstance(payload, dict):
        return False
    raw_deadline = payload.get("approval_deadline")
    if not isinstance(raw_deadline, str) or not raw_deadline.strip():
        return False
    try:
        dt = datetime.fromisoformat(raw_deadline.strip().replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        ref = now or datetime.now(UTC)
        return dt <= ref
    except ValueError:
        return False


def _is_self_issued_approval(
    category: str | None,
    action_type: str | None,
    payload: dict[str, Any] | None,
    user_ids: list[uuid.UUID] | tuple[uuid.UUID, ...],
    user_email: str | None = None,
) -> bool:
    if category != "AI_APPROVAL" and action_type != "ai_command_approval":
        return False
    if not isinstance(payload, dict):
        return False
    uid_strs = {str(u).lower() for u in user_ids if u is not None}
    issuer_id = payload.get("issued_by_user_id")
    if isinstance(issuer_id, str) and issuer_id.strip().lower() in uid_strs:
        return True
    issuer_email = payload.get("issued_by_email")
    if (
        user_email
        and isinstance(issuer_email, str)
        and issuer_email.strip().lower() == user_email.strip().lower()
    ):
        return True
    return False


def is_actionable_pending_for_user(
    item: dict[str, Any],
    user_ids: list[uuid.UUID] | tuple[uuid.UUID, ...],
    user_email: str | None = None,
    now: datetime | None = None,
) -> bool:
    """Chỉ True khi yêu cầu đang PENDING, chưa quá hạn và không phải tự gửi (4-mắt)."""
    if str(item.get("action_status") or "").upper() != "PENDING":
        return False
    payload = item.get("action_payload")
    if _is_payload_expired(payload if isinstance(payload, dict) else None, now):
        return False
    return not _is_self_issued_approval(
        item.get("category"),
        item.get("action_type"),
        payload if isinstance(payload, dict) else None,
        user_ids,
        user_email,
    )


def _serialize_notification(
    model: NotificationModel,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    payload = model.action_payload or {}
    expired = model.action_status == "PENDING" and _is_payload_expired(payload, now)
    effective_status = "EXPIRED" if expired else model.action_status
    effective_read = True if expired else bool(model.is_read)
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
        "action_payload": payload,
        "action_status": effective_status,
        "dedup_key": model.dedup_key,
        "is_read": effective_read,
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

    async def create_notification_if_new(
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
    ) -> tuple[dict[str, Any], bool]:
        """Tạo mới thông báo (idempotent theo `(tenant_id, dedup_key)`), trả về `(item, created)`."""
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
                return _serialize_notification(inserted), True

            existing_stmt = select(NotificationModel).where(
                NotificationModel.tenant_id == tenant_id,
                NotificationModel.dedup_key == clean_dedup,
            )
            existing_res = await self.session.execute(existing_stmt)
            existing = existing_res.scalars().first()
            if existing is not None:
                return _serialize_notification(existing), False

        model = NotificationModel(**values)
        self.session.add(model)
        await self.session.flush()
        return _serialize_notification(model), True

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
        item, _created = await self.create_notification_if_new(
            tenant_id=tenant_id,
            title=title,
            message=message,
            user_id=user_id,
            target_role=target_role,
            category=category,
            severity=severity,
            action_type=action_type,
            action_payload=action_payload,
            action_status=action_status,
            dedup_key=dedup_key,
        )
        return item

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

        if has_admin_role(clean_roles):
            if "tenant_admin" not in clean_roles:
                clean_roles.append("tenant_admin")
        else:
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

    async def _resolve_user_email(
        self,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        fallback_email: str | None = None,
    ) -> str | None:
        if isinstance(fallback_email, str) and fallback_email.strip():
            return fallback_email.strip()
        try:
            from app.adapters.repositories.user_repo import SQLAlchemyUserRepository

            u_repo = SQLAlchemyUserRepository(session=self.session)
            db_user = await u_repo.get_by_keycloak_id(user_id)
            if db_user is None:
                db_user = await u_repo.get(user_id)
            if (
                db_user is not None
                and str(getattr(db_user, "tenant_id", "")) == str(tenant_id)
                and getattr(db_user, "email", None)
            ):
                return str(db_user.email).strip()
        except Exception:
            pass
        return None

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
        now = datetime.now(UTC)
        items = [_serialize_notification(m, now=now) for m in res.scalars().all()]
        if pending_only:
            items = [i for i in items if i.get("action_status") == "PENDING"]
        return items

    async def count_unread(
        self,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        roles: list[str] | None,
        *,
        user_email: str | None = None,
    ) -> int:
        user_ids, effective_roles = await self._resolve_visibility_context(
            tenant_id, user_id, roles
        )
        effective_email = await self._resolve_user_email(tenant_id, user_id, user_email)
        stmt = select(NotificationModel).where(
            NotificationModel.tenant_id == tenant_id,
            NotificationModel.is_read.is_(False),
            _visibility_filter(user_ids, effective_roles),
        )
        res = await self.session.execute(stmt)
        now = datetime.now(UTC)
        total = 0
        for model in res.scalars().all():
            serialized = _serialize_notification(model, now=now)
            if serialized.get("is_read"):
                continue
            if serialized.get(
                "action_status"
            ) == "PENDING" and _is_self_issued_approval(
                serialized.get("category"),
                serialized.get("action_type"),
                serialized.get("action_payload"),
                user_ids,
                effective_email,
            ):
                continue
            total += 1
        return total

    async def count_pending_actions(
        self,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        roles: list[str] | None,
        *,
        user_email: str | None = None,
    ) -> int:
        user_ids, effective_roles = await self._resolve_visibility_context(
            tenant_id, user_id, roles
        )
        effective_email = await self._resolve_user_email(tenant_id, user_id, user_email)
        stmt = select(NotificationModel).where(
            NotificationModel.tenant_id == tenant_id,
            NotificationModel.action_status == "PENDING",
            _visibility_filter(user_ids, effective_roles),
        )
        res = await self.session.execute(stmt)
        now = datetime.now(UTC)
        return sum(
            1
            for model in res.scalars().all()
            if is_actionable_pending_for_user(
                _serialize_notification(model, now=now),
                user_ids,
                effective_email,
                now=now,
            )
        )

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
        *,
        exclude_categories: (
            list[str] | tuple[str, ...] | set[str] | frozenset[str] | None
        ) = None,
    ) -> int:
        now = datetime.now(UTC)
        user_ids, effective_roles = await self._resolve_visibility_context(
            tenant_id, user_id, roles
        )
        filters = [
            NotificationModel.tenant_id == tenant_id,
            NotificationModel.is_read.is_(False),
            _visibility_filter(user_ids, effective_roles),
        ]
        if exclude_categories:
            filters.append(NotificationModel.category.notin_(list(exclude_categories)))
        stmt = (
            update(NotificationModel)
            .where(*filters)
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
