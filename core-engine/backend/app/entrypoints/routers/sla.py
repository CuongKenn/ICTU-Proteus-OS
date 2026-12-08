# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Entrypoint — SLA Watchdog & Compliance Summary Router (#938)."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.external.local_manifest_parser import LocalManifestParser
from app.adapters.external.mattermost_adapter import MattermostAdapter
from app.adapters.repositories.notification_repo import SQLAlchemyNotificationRepository
from app.adapters.repositories.plugin_repo import SQLAlchemyPluginRepository
from app.core.domain.entities import TenantContext
from app.core.domain.permissions import has_admin_role
from app.core.use_cases.sla_watchdog import SLAWatchdogUseCase
from app.entrypoints.dependencies import (
    get_current_tenant_context,
    get_mattermost_adapter,
)
from app.infrastructure.database import get_db_readonly, get_db_transactional
from app.infrastructure.rate_limiter import limiter

router = APIRouter(prefix="/sla", tags=["SLA Watchdog"])


@router.get(
    "/compliance",
    summary="Lấy thống kê & tỷ lệ tuân thủ SLA theo plugin của tenant hiện tại",
)
@limiter.limit("60/minute")
async def get_sla_compliance(
    request: Request,
    ctx: TenantContext = Depends(get_current_tenant_context),
    db: AsyncSession = Depends(get_db_readonly),
) -> dict[str, Any]:
    _ = request
    watchdog = SLAWatchdogUseCase(
        session=db,
        plugin_repo=SQLAlchemyPluginRepository(session=db),
        manifest_parser=LocalManifestParser(),
    )
    return await watchdog.get_compliance_summary(ctx.tenant_id)


@router.post(
    "/scan",
    summary="Quét SLA Watchdog ngay lập tức cho tenant hiện tại (Admin)",
)
@limiter.limit("10/minute")
async def trigger_sla_scan(
    request: Request,
    ctx: TenantContext = Depends(get_current_tenant_context),
    mattermost_adapter: MattermostAdapter = Depends(get_mattermost_adapter),
    db: AsyncSession = Depends(get_db_transactional),
) -> dict[str, Any]:
    if not has_admin_role(ctx.roles):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ quản trị viên mới có quyền kích hoạt quét SLA thủ công.",
        )
    redis_client = getattr(
        getattr(getattr(request, "app", None), "state", None), "redis_client", None
    )
    watchdog = SLAWatchdogUseCase(
        session=db,
        plugin_repo=SQLAlchemyPluginRepository(session=db),
        manifest_parser=LocalManifestParser(),
        notification_repo=SQLAlchemyNotificationRepository(session=db),
        mattermost_adapter=mattermost_adapter,
        redis_client=redis_client,
    )
    scan_result = await watchdog.scan_tenant(ctx.tenant_id)
    await db.commit()
    compliance = await watchdog.get_compliance_summary(ctx.tenant_id)
    if compliance.get("last_scanned_at") is None:
        compliance["last_scanned_at"] = scan_result.get("scanned_at")
    return {
        "scan": scan_result,
        "compliance": compliance,
    }
