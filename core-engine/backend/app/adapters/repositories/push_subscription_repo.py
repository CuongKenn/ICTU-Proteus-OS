# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""SQLAlchemy Repository cho đăng ký Web Push PWA (FORCE RLS theo tenant)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.models import PushSubscriptionModel


def _serialize_subscription(model: PushSubscriptionModel) -> dict[str, Any]:
    """Serialize subscription without ever exposing raw `p256dh` or `auth` secrets."""
    parsed = urlparse(model.endpoint or "")
    host = parsed.hostname or "unknown"
    tail = (model.endpoint or "")[-12:]
    preview = f"https://{host}/…{tail}" if tail else f"https://{host}"
    return {
        "id": str(model.id),
        "tenant_id": str(model.tenant_id),
        "user_id": str(model.user_id),
        "endpoint_host": host,
        "endpoint_preview": preview,
        "device_label": model.device_label,
        "user_agent": model.user_agent,
        "is_active": bool(model.is_active),
        "failure_count": int(model.failure_count or 0),
        "last_pushed_at": (
            model.last_pushed_at.isoformat() if model.last_pushed_at else None
        ),
        "created_at": model.created_at.isoformat() if model.created_at else None,
        "updated_at": model.updated_at.isoformat() if model.updated_at else None,
    }


class SQLAlchemyPushSubscriptionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def upsert_subscription(
        self,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        endpoint: str,
        p256dh: str,
        auth: str,
        *,
        user_agent: str | None = None,
        device_label: str | None = None,
    ) -> dict[str, Any]:
        now = datetime.now(UTC)
        clean_ua = (
            user_agent.strip()[:512]
            if isinstance(user_agent, str) and user_agent.strip()
            else None
        )
        clean_label = (
            device_label.strip()[:120]
            if isinstance(device_label, str) and device_label.strip()
            else None
        )
        stmt = (
            pg_insert(PushSubscriptionModel)
            .values(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                user_id=user_id,
                endpoint=endpoint.strip(),
                p256dh=p256dh.strip(),
                auth=auth.strip(),
                user_agent=clean_ua,
                device_label=clean_label,
                is_active=True,
                failure_count=0,
                created_at=now,
                updated_at=now,
            )
            .on_conflict_do_update(
                constraint="uq_push_subscriptions_tenant_user_endpoint",
                set_={
                    "p256dh": p256dh.strip(),
                    "auth": auth.strip(),
                    "user_agent": clean_ua,
                    "device_label": clean_label,
                    "is_active": True,
                    "failure_count": 0,
                    "updated_at": now,
                },
            )
            .returning(PushSubscriptionModel)
        )
        res = await self.session.execute(stmt)
        model = res.scalars().first()
        if model is None:
            raise RuntimeError("Không thể lưu đăng ký Web Push.")
        return _serialize_subscription(model)

    async def delete_subscription(
        self,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        endpoint: str,
    ) -> bool:
        stmt = delete(PushSubscriptionModel).where(
            PushSubscriptionModel.tenant_id == tenant_id,
            PushSubscriptionModel.user_id == user_id,
            PushSubscriptionModel.endpoint == endpoint.strip(),
        )
        res = await self.session.execute(stmt)
        return (res.rowcount or 0) > 0

    async def delete_subscription_by_id(
        self,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        subscription_id: uuid.UUID,
    ) -> bool:
        stmt = delete(PushSubscriptionModel).where(
            PushSubscriptionModel.tenant_id == tenant_id,
            PushSubscriptionModel.user_id == user_id,
            PushSubscriptionModel.id == subscription_id,
        )
        res = await self.session.execute(stmt)
        return (res.rowcount or 0) > 0

    async def list_for_user(
        self,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> list[dict[str, Any]]:
        stmt = (
            select(PushSubscriptionModel)
            .where(
                PushSubscriptionModel.tenant_id == tenant_id,
                PushSubscriptionModel.user_id == user_id,
                PushSubscriptionModel.is_active.is_(True),
            )
            .order_by(PushSubscriptionModel.created_at.desc())
        )
        res = await self.session.execute(stmt)
        return [_serialize_subscription(m) for m in res.scalars().all()]

    async def list_active_models_for_user(
        self,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> list[PushSubscriptionModel]:
        stmt = (
            select(PushSubscriptionModel)
            .where(
                PushSubscriptionModel.tenant_id == tenant_id,
                PushSubscriptionModel.user_id == user_id,
                PushSubscriptionModel.is_active.is_(True),
            )
            .order_by(PushSubscriptionModel.created_at.desc())
        )
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def list_active_for_tenant(
        self,
        tenant_id: uuid.UUID,
    ) -> list[PushSubscriptionModel]:
        stmt = select(PushSubscriptionModel).where(
            PushSubscriptionModel.tenant_id == tenant_id,
            PushSubscriptionModel.is_active.is_(True),
        )
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def mark_delivered(self, subscription_id: uuid.UUID) -> None:
        now = datetime.now(UTC)
        stmt = (
            update(PushSubscriptionModel)
            .where(PushSubscriptionModel.id == subscription_id)
            .values(
                last_pushed_at=now,
                failure_count=0,
                updated_at=now,
            )
        )
        await self.session.execute(stmt)

    async def mark_failed(
        self,
        subscription_id: uuid.UUID,
        *,
        gone: bool = False,
        max_failures: int = 5,
    ) -> None:
        now = datetime.now(UTC)
        if gone:
            stmt = (
                update(PushSubscriptionModel)
                .where(PushSubscriptionModel.id == subscription_id)
                .values(
                    is_active=False,
                    failure_count=PushSubscriptionModel.failure_count + 1,
                    updated_at=now,
                )
            )
            await self.session.execute(stmt)
            return

        sel = select(PushSubscriptionModel.failure_count).where(
            PushSubscriptionModel.id == subscription_id
        )
        res = await self.session.execute(sel)
        current_failures = int(res.scalar() or 0) + 1
        stmt = (
            update(PushSubscriptionModel)
            .where(PushSubscriptionModel.id == subscription_id)
            .values(
                failure_count=current_failures,
                is_active=current_failures < max_failures,
                updated_at=now,
            )
        )
        await self.session.execute(stmt)

    async def commit(self) -> None:
        await self.session.commit()
