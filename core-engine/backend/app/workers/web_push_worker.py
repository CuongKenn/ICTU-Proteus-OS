# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Web Push Dispatcher Worker — Tự động đẩy thông báo HITL & SLA ra PWA khi Redis Pub/Sub phát sự kiện."""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from collections import defaultdict
from collections.abc import Callable
from typing import Any

from app.adapters.external.web_push_adapter import WebPushAdapter
from app.adapters.repositories.notification_repo import (
    SQLAlchemyNotificationRepository,
    is_actionable_pending_for_user,
    is_notification_visible_to_user,
)
from app.adapters.repositories.push_subscription_repo import (
    SQLAlchemyPushSubscriptionRepository,
)
from app.infrastructure.config import settings
from app.infrastructure.database import set_session_tenant

logger = logging.getLogger(__name__)

_HIGH_PRIORITY_CATEGORIES: frozenset[str] = frozenset(
    {"AI_APPROVAL", "PLUGIN_APPROVAL", "SLA_BREACH"}
)


def _sanitize_relative_url(raw_href: Any, fallback: str) -> str:
    if isinstance(raw_href, str):
        candidate = raw_href.strip()
        if candidate.startswith("/") and not candidate.startswith("//"):
            return candidate
    return fallback


def build_push_payload(notification: dict[str, Any]) -> dict[str, Any]:
    """Chuyển bản ghi notification thành payload chuẩn cho Service Worker."""
    category = str(notification.get("category") or "SYSTEM").upper()
    severity = str(notification.get("severity") or "info").lower()
    action_payload = notification.get("action_payload")
    raw_href = action_payload.get("href") if isinstance(action_payload, dict) else None

    if category in {"AI_APPROVAL", "PLUGIN_APPROVAL", "SLA_WARNING", "SLA_BREACH"}:
        default_url = "/approvals"
    elif category == "CHAT_MENTION":
        default_url = "/chat"
    else:
        default_url = "/launchpad"

    target_url = _sanitize_relative_url(raw_href, default_url)
    require_interaction = (
        category in _HIGH_PRIORITY_CATEGORIES or severity == "critical"
    )
    notif_id = str(notification.get("id") or "")
    tag = str(notification.get("dedup_key") or "").strip() or (
        f"proteus-notif-{notif_id}" if notif_id else f"proteus-{category.lower()}"
    )

    return {
        "title": str(notification.get("title") or "Proteus OS"),
        "body": str(notification.get("message") or ""),
        "url": target_url,
        "tag": tag[:128],
        "category": category,
        "severity": severity,
        "notification_id": notif_id or None,
        "requireInteraction": require_interaction,
    }


def should_push_notification(notification: dict[str, Any]) -> bool:
    """Không gửi push cho thông báo đã đọc hoặc đã hoàn tất/hết hạn."""
    if bool(notification.get("is_read")):
        return False
    action_status = str(notification.get("action_status") or "").upper()
    if action_status in {"APPROVED", "REJECTED", "EXPIRED"}:
        return False
    return True


def _extract_tenant_id_from_channel(channel: Any) -> uuid.UUID | None:
    if isinstance(channel, bytes):
        channel_str = channel.decode("utf-8", errors="ignore")
    else:
        channel_str = str(channel or "")
    prefix = "proteus:notifications:"
    if not channel_str.startswith(prefix):
        return None
    raw_tid = channel_str[len(prefix) :].strip()
    try:
        return uuid.UUID(raw_tid)
    except ValueError:
        return None


class WebPushDispatcherWorker:
    """Lắng nghe Redis Pub/Sub `proteus:notifications:*` và gửi Web Push theo từng tenant."""

    def __init__(
        self,
        *,
        session_factory: Callable[[], Any],
        http_client: Any = None,
        adapter: WebPushAdapter | None = None,
    ) -> None:
        self.session_factory = session_factory
        self.http_client = http_client
        self._adapter = adapter

    def _get_adapter(self) -> WebPushAdapter | None:
        if self._adapter is not None:
            return self._adapter
        if not settings.web_push_configured:
            return None
        return WebPushAdapter(
            vapid_public_key=settings.VAPID_PUBLIC_KEY,
            vapid_private_key=settings.VAPID_PRIVATE_KEY,
            vapid_subject=settings.VAPID_SUBJECT,
            client=self.http_client,
            timeout_seconds=settings.WEB_PUSH_TIMEOUT_SECONDS,
        )

    async def dispatch_notification(
        self,
        tenant_id: uuid.UUID,
        notification: dict[str, Any],
    ) -> dict[str, int]:
        adapter = self._get_adapter()
        if adapter is None or not should_push_notification(notification):
            return {"sent": 0, "failed": 0, "gone": 0, "skipped": 1}

        async with self.session_factory() as session:
            await set_session_tenant(session, tenant_id)
            push_repo = SQLAlchemyPushSubscriptionRepository(session=session)
            subscriptions = await push_repo.list_active_for_tenant(tenant_id)
            if not subscriptions:
                return {"sent": 0, "failed": 0, "gone": 0, "skipped": 0}

            notif_repo = SQLAlchemyNotificationRepository(session=session)
            subs_by_user: dict[uuid.UUID, list[Any]] = defaultdict(list)
            for sub in subscriptions:
                subs_by_user[sub.user_id].append(sub)

            is_pending = (
                str(notification.get("action_status") or "").upper() == "PENDING"
            )
            eligible_subs: list[Any] = []
            for uid, user_subs in subs_by_user.items():
                user_ids, effective_roles = (
                    await notif_repo._resolve_visibility_context(tenant_id, uid, [])
                )
                if not is_notification_visible_to_user(
                    notification,
                    uid,
                    effective_roles,
                    extra_user_ids=user_ids,
                ):
                    continue
                if is_pending:
                    user_email = await notif_repo._resolve_user_email(tenant_id, uid)
                    if not is_actionable_pending_for_user(
                        notification, user_ids, user_email
                    ):
                        continue
                eligible_subs.extend(user_subs)

            if not eligible_subs:
                return {"sent": 0, "failed": 0, "gone": 0, "skipped": 0}

            payload = build_push_payload(notification)
            urgency = (
                "high"
                if payload.get("requireInteraction")
                or payload.get("category") == "SLA_WARNING"
                else "normal"
            )
            results = await asyncio.gather(
                *[
                    adapter.send_push(
                        endpoint=sub.endpoint,
                        p256dh=sub.p256dh,
                        auth=sub.auth,
                        payload=payload,
                        ttl=86400,
                        urgency=urgency,
                    )
                    for sub in eligible_subs
                ]
            )

            sent = 0
            failed = 0
            gone = 0
            for sub, result in zip(eligible_subs, results, strict=True):
                if result.ok:
                    sent += 1
                    await push_repo.mark_delivered(sub.id)
                else:
                    failed += 1
                    if result.gone:
                        gone += 1
                    await push_repo.mark_failed(sub.id, gone=result.gone)

            await session.commit()
            return {"sent": sent, "failed": failed, "gone": gone, "skipped": 0}

    async def run_forever(self, redis_client: Any) -> None:
        if redis_client is None or not hasattr(redis_client, "pubsub"):
            logger.info("WebPushDispatcherWorker skipped: Redis pubsub unavailable.")
            return

        pubsub = redis_client.pubsub()
        await pubsub.psubscribe("proteus:notifications:*")
        logger.info(
            "Đã khởi động WebPushDispatcherWorker lắng nghe proteus:notifications:*."
        )
        try:
            while True:
                msg = await pubsub.get_message(
                    ignore_subscribe_messages=True, timeout=1.0
                )
                if not msg:
                    await asyncio.sleep(0.1)
                    continue
                tenant_id = _extract_tenant_id_from_channel(msg.get("channel"))
                raw_data = msg.get("data")
                if tenant_id is None or not raw_data:
                    continue
                if isinstance(raw_data, bytes):
                    raw_data = raw_data.decode("utf-8", errors="ignore")
                try:
                    parsed = (
                        json.loads(raw_data) if isinstance(raw_data, str) else raw_data
                    )
                except Exception:
                    continue
                if not isinstance(parsed, dict):
                    continue
                try:
                    await self.dispatch_notification(tenant_id, parsed)
                except Exception as exc:
                    logger.warning(
                        "WebPush dispatch error (tenant=%s): %s",
                        tenant_id,
                        exc,
                    )
        except asyncio.CancelledError:
            pass
        finally:
            try:
                await pubsub.punsubscribe("proteus:notifications:*")
                await pubsub.aclose()
            except Exception:
                pass
