# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Entrypoint — PWA Web Push Subscription & Dispatch Router (VAPID)."""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.adapters.external.web_push_adapter import (
    WebPushAdapter,
    validate_push_endpoint,
    validate_subscription_keys,
)
from app.adapters.repositories.push_subscription_repo import (
    SQLAlchemyPushSubscriptionRepository,
)
from app.core.domain.entities import TenantContext
from app.entrypoints.dependencies import (
    get_current_tenant_context,
    get_push_subscription_repo,
    get_push_subscription_repo_write,
)
from app.infrastructure.config import settings
from app.infrastructure.rate_limiter import limiter

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/notifications/push", tags=["Notifications"])


class PushKeysSchema(BaseModel):
    p256dh: str = Field(..., min_length=16, max_length=255)
    auth: str = Field(..., min_length=8, max_length=255)


class PushSubscribeRequest(BaseModel):
    endpoint: str = Field(..., min_length=12, max_length=2048)
    keys: PushKeysSchema
    device_label: str | None = Field(default=None, max_length=120)
    user_agent: str | None = Field(default=None, max_length=512)


class PushUnsubscribeRequest(BaseModel):
    endpoint: str | None = Field(default=None, max_length=2048)
    subscription_id: uuid.UUID | None = None


@router.get(
    "/config",
    summary="Lấy cấu hình VAPID public key cho PWA Web Push",
)
async def get_push_config(
    ctx: TenantContext = Depends(get_current_tenant_context),
) -> dict[str, Any]:
    _ = ctx
    return {
        "enabled": bool(settings.WEB_PUSH_ENABLED),
        "configured": bool(settings.web_push_configured),
        "vapid_public_key": (
            settings.VAPID_PUBLIC_KEY.strip() if settings.web_push_configured else None
        ),
    }


@router.get(
    "/subscriptions",
    summary="Liệt kê thiết bị đã đăng ký nhận Web Push của người dùng hiện tại",
)
@limiter.limit("60/minute")
async def list_push_subscriptions(
    request: Request,
    ctx: TenantContext = Depends(get_current_tenant_context),
    repo: SQLAlchemyPushSubscriptionRepository = Depends(get_push_subscription_repo),
) -> dict[str, Any]:
    _ = request
    items = await repo.list_for_user(ctx.tenant_id, ctx.user_id)
    return {
        "items": items,
        "total": len(items),
        "configured": bool(settings.web_push_configured),
    }


@router.post(
    "/subscribe",
    status_code=status.HTTP_201_CREATED,
    summary="Đăng ký hoặc cập nhật thiết bị nhận Web Push PWA",
)
@limiter.limit("30/minute")
async def subscribe_push(
    request: Request,
    body: PushSubscribeRequest,
    ctx: TenantContext = Depends(get_current_tenant_context),
    repo: SQLAlchemyPushSubscriptionRepository = Depends(
        get_push_subscription_repo_write
    ),
) -> dict[str, Any]:
    try:
        safe_endpoint = validate_push_endpoint(body.endpoint)
        validate_subscription_keys(body.keys.p256dh, body.keys.auth)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    ua = body.user_agent or request.headers.get("user-agent")
    item = await repo.upsert_subscription(
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        endpoint=safe_endpoint,
        p256dh=body.keys.p256dh,
        auth=body.keys.auth,
        user_agent=ua,
        device_label=body.device_label,
    )
    await repo.commit()
    return {"subscription": item}


@router.post(
    "/unsubscribe",
    summary="Hủy đăng ký nhận Web Push trên thiết bị",
)
@limiter.limit("30/minute")
async def unsubscribe_push(
    request: Request,
    body: PushUnsubscribeRequest,
    ctx: TenantContext = Depends(get_current_tenant_context),
    repo: SQLAlchemyPushSubscriptionRepository = Depends(
        get_push_subscription_repo_write
    ),
) -> dict[str, Any]:
    _ = request
    if not body.endpoint and not body.subscription_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Cần cung cấp `endpoint` hoặc `subscription_id` để hủy đăng ký.",
        )

    removed = False
    if body.subscription_id is not None:
        removed = await repo.delete_subscription_by_id(
            ctx.tenant_id, ctx.user_id, body.subscription_id
        )
    elif body.endpoint:
        removed = await repo.delete_subscription(
            ctx.tenant_id, ctx.user_id, body.endpoint
        )
    await repo.commit()
    return {"removed": removed}


@router.post(
    "/test",
    summary="Gửi thông báo đẩy thử nghiệm tới các thiết bị của người dùng hiện tại",
)
@limiter.limit("5/minute")
async def send_test_push(
    request: Request,
    ctx: TenantContext = Depends(get_current_tenant_context),
    repo: SQLAlchemyPushSubscriptionRepository = Depends(
        get_push_subscription_repo_write
    ),
) -> dict[str, Any]:
    if not settings.web_push_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Chưa cấu hình VAPID_PUBLIC_KEY / VAPID_PRIVATE_KEY trên máy chủ. "
                "Chạy `python scripts/generate_vapid_keys.py` và cập nhật deploy/.env."
            ),
        )

    subscriptions = await repo.list_active_models_for_user(ctx.tenant_id, ctx.user_id)
    if not subscriptions:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Bạn chưa bật thông báo đẩy trên thiết bị nào.",
        )

    http_client = getattr(getattr(request.app, "state", None), "http_client", None)
    adapter = WebPushAdapter(
        vapid_public_key=settings.VAPID_PUBLIC_KEY,
        vapid_private_key=settings.VAPID_PRIVATE_KEY,
        vapid_subject=settings.VAPID_SUBJECT,
        client=http_client,
        timeout_seconds=settings.WEB_PUSH_TIMEOUT_SECONDS,
    )
    payload = {
        "title": "Proteus OS — Kiểm tra Thông báo đẩy",
        "body": (
            "Thiết bị của bạn đã sẵn sàng nhận thông báo duyệt AI (HITL) "
            "và cảnh báo SLA thời gian thực."
        ),
        "url": "/approvals",
        "tag": "proteus-push-test",
        "category": "SYSTEM",
        "severity": "info",
        "requireInteraction": False,
    }

    results = await asyncio.gather(
        *[
            adapter.send_push(
                endpoint=sub.endpoint,
                p256dh=sub.p256dh,
                auth=sub.auth,
                payload=payload,
                ttl=300,
                urgency="normal",
            )
            for sub in subscriptions
        ]
    )

    sent = 0
    failed = 0
    gone = 0
    for sub, result in zip(subscriptions, results, strict=True):
        if result.ok:
            sent += 1
            await repo.mark_delivered(sub.id)
        else:
            failed += 1
            if result.gone:
                gone += 1
            await repo.mark_failed(sub.id, gone=result.gone)

    await repo.commit()
    return {"sent": sent, "failed": failed, "gone": gone}
