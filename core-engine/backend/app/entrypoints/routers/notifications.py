# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Entrypoint — Persistent Notification Center & In-App HITL Approval Router (#937)."""

import asyncio
import inspect
import json
import logging
import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError

from app.adapters.external.n8n_adapter import N8nAdapterError
from app.adapters.repositories.base import AbstractAuditLogRepository
from app.adapters.repositories.notification_repo import (
    APPROVAL_CATEGORIES,
    BELL_EXCLUDED_CATEGORIES,
    SQLAlchemyNotificationRepository,
    is_notification_visible_to_user,
)
from app.core.domain.entities import TenantContext
from app.core.domain.permissions import has_admin_role
from app.core.use_cases.ai_command import AICommandUseCase
from app.core.use_cases.plugin_records import PluginRecordsUseCase
from app.entrypoints.dependencies import (
    get_ai_command_use_case,
    get_audit_log_repo,
    get_current_tenant_context,
    get_notification_repo,
    get_notification_repo_write,
    get_plugin_records_use_case,
)
from app.infrastructure.rate_limiter import limiter

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/notifications", tags=["Notifications"])


class NotificationActionRequest(BaseModel):
    decision: Literal["approve", "reject"]
    reason: str | None = Field(default=None, max_length=2000)
    payload: dict[str, Any] = Field(default_factory=dict)


async def _publish_notification_best_effort(
    request: Request,
    tenant_id: uuid.UUID,
    item: dict[str, Any] | None,
) -> None:
    if not item:
        return
    redis_client = getattr(
        getattr(getattr(request, "app", None), "state", None), "redis_client", None
    )
    if redis_client is None:
        return
    try:
        channel = f"proteus:notifications:{tenant_id}"
        res = redis_client.publish(
            channel, json.dumps(item, ensure_ascii=False, default=str)
        )
        if inspect.isawaitable(res):
            await res
    except Exception as exc:
        logger.warning("Publish notification SSE event thất bại (best-effort): %s", exc)


@router.get(
    "",
    summary="Liệt kê thông báo & yêu cầu phê duyệt HITL của người dùng",
)
@limiter.limit("60/minute")
async def list_notifications(
    request: Request,
    limit: int = Query(default=50, ge=1, le=100),
    unread_only: bool = Query(default=False),
    pending_only: bool = Query(default=False),
    category: str | None = Query(default=None),
    action_status: str | None = Query(default=None),
    ctx: TenantContext = Depends(get_current_tenant_context),
    repo: SQLAlchemyNotificationRepository = Depends(get_notification_repo),
) -> dict[str, Any]:
    list_kwargs: dict[str, Any] = {
        "limit": limit,
        "unread_only": unread_only,
        "category": category,
        "pending_only": pending_only,
    }
    if action_status:
        list_kwargs["action_status"] = action_status
    items = await repo.list_for_user(
        ctx.tenant_id,
        ctx.user_id,
        ctx.roles,
        **list_kwargs,
    )
    count_kwargs: dict[str, Any] = {}
    if (
        getattr(ctx, "email", None)
        and "user_email" in inspect.signature(repo.count_pending_actions).parameters
    ):
        count_kwargs["user_email"] = ctx.email
    unread_count = await repo.count_unread(
        ctx.tenant_id, ctx.user_id, ctx.roles, **count_kwargs
    )
    pending_count = await repo.count_pending_actions(
        ctx.tenant_id, ctx.user_id, ctx.roles, **count_kwargs
    )
    return {
        "items": items,
        "unread_count": unread_count,
        "pending_count": pending_count,
        "total": len(items),
    }


@router.get(
    "/stream",
    summary="Luồng SSE realtime nhận thông báo & yêu cầu duyệt theo tenant",
)
async def stream_notifications(
    request: Request,
    ctx: TenantContext = Depends(get_current_tenant_context),
    repo: SQLAlchemyNotificationRepository = Depends(get_notification_repo),
):
    effective_roles = list(ctx.roles or [])
    extra_user_ids: list[uuid.UUID] = [ctx.user_id]
    resolve_vis = getattr(repo, "_resolve_visibility_context", None)
    if callable(resolve_vis):
        try:
            vis = await resolve_vis(ctx.tenant_id, ctx.user_id, effective_roles)
            if isinstance(vis, tuple) and len(vis) == 2:
                if isinstance(vis[0], list):
                    extra_user_ids = vis[0]
                if isinstance(vis[1], list):
                    effective_roles = vis[1]
        except Exception:
            pass
    elif not has_admin_role(effective_roles):
        try:
            resolved = await repo.resolve_effective_roles(
                ctx.tenant_id, ctx.user_id, effective_roles
            )
            if isinstance(resolved, list):
                effective_roles = resolved
        except Exception:
            pass

    redis_client = getattr(
        getattr(getattr(request, "app", None), "state", None), "redis_client", None
    )
    channel = f"proteus:notifications:{ctx.tenant_id}"

    async def event_generator():
        pubsub = None
        try:
            yield (
                "event: connected\n"
                f"data: {json.dumps({'tenant_id': str(ctx.tenant_id)})}\n\n"
            )
            if redis_client is not None and hasattr(redis_client, "pubsub"):
                pubsub = redis_client.pubsub()
                await pubsub.subscribe(channel)

            elapsed_idle = 0.0
            while True:
                if await request.is_disconnected():
                    break
                if pubsub is not None:
                    msg = await pubsub.get_message(
                        ignore_subscribe_messages=True, timeout=1.0
                    )
                    if msg and msg.get("data"):
                        raw = msg["data"]
                        try:
                            parsed = json.loads(raw) if isinstance(raw, str) else raw
                        except Exception:
                            parsed = None
                        if isinstance(parsed, dict) and is_notification_visible_to_user(
                            parsed,
                            ctx.user_id,
                            effective_roles,
                            extra_user_ids=extra_user_ids,
                        ):
                            yield (
                                "event: notification\n"
                                f"data: {json.dumps(parsed, ensure_ascii=False, default=str)}\n\n"
                            )
                            elapsed_idle = 0.0
                            continue
                    elapsed_idle += 1.0
                else:
                    await asyncio.sleep(1.0)
                    elapsed_idle += 1.0

                if elapsed_idle >= 15.0:
                    yield "event: heartbeat\ndata: {}\n\n"
                    elapsed_idle = 0.0
        except asyncio.CancelledError:
            pass
        finally:
            if pubsub is not None:
                try:
                    await pubsub.unsubscribe(channel)
                    await pubsub.aclose()
                except Exception:
                    pass

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.patch(
    "/{notification_id}/read",
    summary="Đánh dấu 1 thông báo đã đọc",
)
async def mark_notification_read(
    notification_id: uuid.UUID,
    ctx: TenantContext = Depends(get_current_tenant_context),
    repo: SQLAlchemyNotificationRepository = Depends(get_notification_repo_write),
) -> dict[str, Any]:
    updated = await repo.mark_read(
        ctx.tenant_id, notification_id, ctx.user_id, ctx.roles
    )
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Không tìm thấy thông báo hoặc bạn không có quyền truy cập.",
        )
    await repo.commit()
    return {"id": str(notification_id), "is_read": True}


@router.post(
    "/read-all",
    summary="Đánh dấu toàn bộ thông báo của người dùng đã đọc",
)
async def mark_all_notifications_read(
    exclude_approvals: bool = Query(default=False),
    bell_only: bool = Query(default=False),
    ctx: TenantContext = Depends(get_current_tenant_context),
    repo: SQLAlchemyNotificationRepository = Depends(get_notification_repo_write),
) -> dict[str, Any]:
    if bell_only:
        count = await repo.mark_all_read(
            ctx.tenant_id,
            ctx.user_id,
            ctx.roles,
            exclude_categories=BELL_EXCLUDED_CATEGORIES,
        )
    elif exclude_approvals:
        count = await repo.mark_all_read(
            ctx.tenant_id,
            ctx.user_id,
            ctx.roles,
            exclude_categories=APPROVAL_CATEGORIES,
        )
    else:
        count = await repo.mark_all_read(ctx.tenant_id, ctx.user_id, ctx.roles)
    await repo.commit()
    return {"marked_count": count}


@router.post(
    "/{notification_id}/action",
    summary="Phê duyệt / Từ chối trực tiếp từ hộp thư Notification Center (HITL)",
)
@limiter.limit("30/minute")
async def act_on_notification(
    notification_id: uuid.UUID,
    body: NotificationActionRequest,
    request: Request,
    ctx: TenantContext = Depends(get_current_tenant_context),
    repo: SQLAlchemyNotificationRepository = Depends(get_notification_repo_write),
    ai_command_use_case: AICommandUseCase = Depends(get_ai_command_use_case),
    plugin_records_use_case: PluginRecordsUseCase = Depends(
        get_plugin_records_use_case
    ),
    audit_log_repo: AbstractAuditLogRepository = Depends(get_audit_log_repo),
) -> dict[str, Any]:
    notif = await repo.get_by_id(ctx.tenant_id, notification_id)
    visible = notif is not None and is_notification_visible_to_user(
        notif, ctx.user_id, ctx.roles
    )
    if notif is not None and not visible:
        try:
            resolved = await repo.resolve_effective_roles(
                ctx.tenant_id, ctx.user_id, ctx.roles
            )
            if isinstance(resolved, list):
                visible = is_notification_visible_to_user(notif, ctx.user_id, resolved)
        except Exception:
            pass
    if notif is None or not visible:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Không tìm thấy thông báo cần xử lý.",
        )

    if notif.get("action_status") != "PENDING":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Yêu cầu này đã được xử lý trước đó hoặc không hỗ trợ thao tác.",
        )

    action_type = notif.get("action_type")
    action_payload = notif.get("action_payload") or {}

    if action_type == "ai_command_approval":
        cmd_id = str(action_payload.get("command_id") or "").strip()
        if not cmd_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Thông báo thiếu command_id để phê duyệt.",
            )
        try:
            outcome = await ai_command_use_case.process_approval(
                cmd_id,
                str(ctx.user_id),
                body.decision,
                approver_roles=ctx.roles,
                approver_email=ctx.email,
                reject_reason=body.reason,
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Không thể thực thi yêu cầu phê duyệt: {exc}",
            ) from exc
        except (N8nAdapterError, RuntimeError, SQLAlchemyError) as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Phê duyệt đã ghi nhận nhưng thực thi workflow thất bại: {exc}",
            ) from exc
        if outcome == "denied":
            reason = getattr(ai_command_use_case, "_last_approval_error", None)
            detail = (
                f"Bạn không có quyền phê duyệt lệnh AI này ({reason})."
                if isinstance(reason, str) and reason
                else "Bạn không có quyền phê duyệt lệnh AI này."
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=detail,
            )
        if outcome == "invalid":
            fresh_invalid = await repo.get_by_id(ctx.tenant_id, notification_id)
            if fresh_invalid and fresh_invalid.get("action_status") == "PENDING":
                from datetime import UTC, datetime

                raw_dl = action_payload.get("approval_deadline")
                expired_mark = False
                if isinstance(raw_dl, str) and raw_dl.strip():
                    try:
                        dl_dt = datetime.fromisoformat(raw_dl.replace("Z", "+00:00"))
                        if datetime.now(UTC) > dl_dt:
                            expired_mark = True
                    except ValueError:
                        pass
                if not expired_mark:
                    try:
                        cmd_row = (
                            await ai_command_use_case.ai_command_repo.get_command_by_id(
                                cmd_id
                            )
                        )
                    except Exception:
                        cmd_row = None
                    cmd_status = str((cmd_row or {}).get("status") or "").upper()
                    status_map = {
                        "COMPLETED": "APPROVED",
                        "APPROVED": "APPROVED",
                        "REJECTED": "REJECTED",
                        "TIMEOUT": "EXPIRED",
                        "FAILED": "FAILED",
                    }
                    if cmd_status in status_map:
                        synced_upd = await repo.update_action_status(
                            ctx.tenant_id,
                            notification_id,
                            status_map[cmd_status],
                            ctx.user_id,
                        )
                        await repo.commit()
                        await _publish_notification_best_effort(
                            request, ctx.tenant_id, synced_upd
                        )
                elif expired_mark:
                    exp_upd = await repo.update_action_status(
                        ctx.tenant_id, notification_id, "EXPIRED", ctx.user_id
                    )
                    await repo.commit()
                    await _publish_notification_best_effort(
                        request, ctx.tenant_id, exp_upd
                    )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Lệnh AI không còn ở trạng thái chờ duyệt hoặc đã hết hạn.",
            )

        new_action_status = (
            "PENDING"
            if outcome == "partially_approved"
            else ("APPROVED" if outcome == "approved" else "REJECTED")
        )
        updated = notif
        if new_action_status != "PENDING":
            fresh = await repo.get_by_id(ctx.tenant_id, notification_id)
            if isinstance(fresh, dict) and fresh.get("action_status") != "PENDING":
                updated = fresh
            else:
                updated = (
                    await repo.update_action_status(
                        ctx.tenant_id,
                        notification_id,
                        new_action_status,
                        ctx.user_id,
                    )
                    or notif
                )
                await repo.commit()
                await _publish_notification_best_effort(request, ctx.tenant_id, updated)
        else:
            fresh = await repo.get_by_id(ctx.tenant_id, notification_id)
            if isinstance(fresh, dict):
                updated = fresh
        return {
            "status": outcome,
            "notification": updated,
            "message": (
                "Đã ghi nhận phê duyệt lượt 1 (cần người duyệt thứ 2)."
                if outcome == "partially_approved"
                else (
                    "Đã phê duyệt và thực thi lệnh AI."
                    if outcome == "approved"
                    else "Đã từ chối lệnh AI."
                )
            ),
        }

    if action_type == "plugin_record_approval":
        plugin_code = str(action_payload.get("plugin_code") or "").strip()
        table = str(action_payload.get("table") or "").strip()
        record_id = str(action_payload.get("record_id") or "").strip()
        if not plugin_code or not table or not record_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Thông báo thiếu thông tin bản ghi plugin.",
            )
        status_field = str(action_payload.get("status_field") or "status")
        approve_status = str(action_payload.get("approve_status") or "APPROVED")
        reject_status = str(action_payload.get("reject_status") or "REJECTED")
        target_status = approve_status if body.decision == "approve" else reject_status

        update_data: dict[str, Any] = dict(body.payload or {})
        update_data[status_field] = target_status
        if body.decision == "reject" and body.reason and body.reason.strip():
            reason_field = str(
                action_payload.get("reject_reason_field") or "rejection_reason"
            )
            update_data.setdefault(reason_field, body.reason.strip())

        await plugin_records_use_case.update_record(
            ctx=ctx,
            plugin_code=plugin_code,
            table=table,
            record_id=record_id,
            data=update_data,
        )
        new_action_status = "APPROVED" if body.decision == "approve" else "REJECTED"
        updated = (
            await repo.update_action_status(
                ctx.tenant_id,
                notification_id,
                new_action_status,
                ctx.user_id,
            )
            or notif
        )
        try:
            parsed_rid = uuid.UUID(record_id)
        except ValueError:
            parsed_rid = None
        await audit_log_repo.insert_log(
            tenant_id=ctx.tenant_id,
            user_id=ctx.user_id,
            actor_type="HUMAN",
            action=f"notification.{new_action_status.lower()}",
            resource_type=f"plugin:{plugin_code}:{table}",
            resource_id=parsed_rid,
            payload={
                "notification_id": str(notification_id),
                "target_status": target_status,
                "reason": body.reason,
            },
            status="success",
        )
        await repo.commit()
        await _publish_notification_best_effort(request, ctx.tenant_id, updated)
        return {
            "status": new_action_status.lower(),
            "notification": updated,
            "message": (
                f"Đã phê duyệt bản ghi ({target_status})."
                if body.decision == "approve"
                else f"Đã từ chối bản ghi ({target_status})."
            ),
        }

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=f"Loại hành động '{action_type}' không hỗ trợ phê duyệt trực tiếp.",
    )
