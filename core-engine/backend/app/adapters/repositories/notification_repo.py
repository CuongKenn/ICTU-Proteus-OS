# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""SQLAlchemy Repository cho Notification Center & Hộp thư Duyệt lệnh HITL."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.domain.permissions import has_admin_role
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
    user_id: uuid.UUID,
    roles: list[str] | None,
):
    """Điều kiện hiển thị thông báo: riêng user, hoặc broadcast theo role/admin."""
    clean_roles = [str(r) for r in (roles or []) if r]
    if has_admin_role(clean_roles):
        return or_(
            NotificationModel.user_id == user_id,
            NotificationModel.user_id.is_(None),
        )
    role_clauses = [NotificationModel.target_role.is_(None)]
    if clean_roles:
        role_clauses.append(NotificationModel.target_role.in_(clean_roles))
    return or_(
        NotificationModel.user_id == user_id,
        (NotificationModel.user_id.is_(None) & or_(*role_clauses)),
    )


def is_notification_visible_to_user(
    item: dict[str, Any],
    user_id: uuid.UUID | str,
    roles: list[str] | None,
) -> bool:
    """Kiểm tra quyền xem 1 thông báo (dùng cả cho SSE stream filter)."""
    target_uid = item.get("user_id")
    if target_uid is not None:
        return str(target_uid) == str(user_id)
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
    ) -> list[dict[str, Any]]:
        safe_limit = max(1, min(int(limit), 100))
        stmt = select(NotificationModel).where(
            NotificationModel.tenant_id == tenant_id,
            _visibility_filter(user_id, roles),
        )
        if unread_only:
            stmt = stmt.where(NotificationModel.is_read.is_(False))
        if category:
            stmt = stmt.where(NotificationModel.category == category)
        if pending_only:
            stmt = stmt.where(NotificationModel.action_status == "PENDING")

        stmt = stmt.order_by(NotificationModel.created_at.desc()).limit(safe_limit)
        res = await self.session.execute(stmt)
        return [_serialize_notification(m) for m in res.scalars().all()]

    async def count_unread(
        self,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        roles: list[str] | None,
    ) -> int:
        stmt = select(func.count(NotificationModel.id)).where(
            NotificationModel.tenant_id == tenant_id,
            NotificationModel.is_read.is_(False),
            _visibility_filter(user_id, roles),
        )
        res = await self.session.execute(stmt)
        return int(res.scalar() or 0)

    async def count_pending_actions(
        self,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        roles: list[str] | None,
    ) -> int:
        stmt = select(func.count(NotificationModel.id)).where(
            NotificationModel.tenant_id == tenant_id,
            NotificationModel.action_status == "PENDING",
            _visibility_filter(user_id, roles),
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
        stmt = (
            update(NotificationModel)
            .where(
                NotificationModel.tenant_id == tenant_id,
                NotificationModel.id == notification_id,
                _visibility_filter(user_id, roles),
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
        stmt = (
            update(NotificationModel)
            .where(
                NotificationModel.tenant_id == tenant_id,
                NotificationModel.is_read.is_(False),
                _visibility_filter(user_id, roles),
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
    ) -> list[dict[str, Any]]:
        now = datetime.now(UTC)
        dedup_key = f"ai_cmd:{command_id}"
        stmt = (
            update(NotificationModel)
            .where(
                NotificationModel.tenant_id == tenant_id,
                NotificationModel.dedup_key == dedup_key,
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
        return [_serialize_notification(m) for m in res.scalars().all()]

    async def commit(self) -> None:
        await self.session.commit()
