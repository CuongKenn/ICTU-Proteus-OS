# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Router Data Sovereignty — Kết xuất dữ liệu & quản lý snapshot của tenant."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.adapters.repositories.data_snapshot_repo import (
    SQLAlchemyDataSnapshotRepository,
)
from app.core.domain.entities import TenantContext
from app.core.domain.exceptions import InsufficientPermissionsError
from app.core.domain.permissions import has_admin_role
from app.core.use_cases.data_export import DataExportUseCase
from app.entrypoints.dependencies import (
    get_current_tenant_context,
    get_data_export_use_case,
    get_data_snapshot_repo,
)

router = APIRouter(prefix="/export", tags=["Data Sovereignty"])


async def require_tenant_admin_for_export(
    ctx: TenantContext = Depends(get_current_tenant_context),
) -> TenantContext:
    """Chỉ tenant_admin hoặc superadmin mới có quyền kết xuất dữ liệu tổ chức."""
    if not getattr(ctx, "tenant_id", None):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Thiếu ngữ cảnh tenant để thực hiện kết xuất.",
        )
    if not has_admin_role(ctx.roles):
        raise InsufficientPermissionsError(
            "Chỉ tenant_admin hoặc superadmin mới có quyền kết xuất dữ liệu tổ chức."
        )
    return ctx


class DataExportRequest(BaseModel):
    tables: list[str] | None = Field(
        default=None,
        description="Danh sách bảng cần xuất (để trống để xuất toàn bộ bảng chuẩn của tenant).",
    )
    format: Literal["json", "csv"] = Field(
        default="json",
        description="Định dạng mở đầu ra (json hoặc csv).",
    )


class DataExportResponse(BaseModel):
    snapshot_id: str | None = None
    tenant_id: str
    path: str
    filename: str
    checksum: str
    format: str
    tables: list[str]
    row_count: int
    size_bytes: int
    created_at: str


@router.post(
    "",
    response_model=DataExportResponse,
    status_code=status.HTTP_200_OK,
    summary="Kết xuất toàn bộ dữ liệu của tenant ra định dạng mở (JSON/CSV)",
)
async def export_tenant_data(
    body: DataExportRequest,
    ctx: TenantContext = Depends(require_tenant_admin_for_export),
    use_case: DataExportUseCase = Depends(get_data_export_use_case),
) -> DataExportResponse:
    result = await use_case.execute(
        tenant_id=ctx.tenant_id,
        tables=body.tables,
        export_format=body.format,
    )
    return DataExportResponse(
        snapshot_id=result.snapshot_id,
        tenant_id=result.tenant_id,
        path=result.path,
        filename=result.filename,
        checksum=result.checksum,
        format=result.format,
        tables=result.tables,
        row_count=result.row_count,
        size_bytes=result.size_bytes,
        created_at=result.created_at,
    )


@router.get(
    "/snapshots",
    status_code=status.HTTP_200_OK,
    summary="Liệt kê lịch sử snapshot đã kết xuất của tenant",
)
async def list_tenant_snapshots(
    limit: int = 50,
    ctx: TenantContext = Depends(require_tenant_admin_for_export),
    repo: SQLAlchemyDataSnapshotRepository = Depends(get_data_snapshot_repo),
) -> dict[str, object]:
    items = await repo.list_by_tenant(ctx.tenant_id, limit=limit)
    return {"snapshots": items, "total": len(items)}
