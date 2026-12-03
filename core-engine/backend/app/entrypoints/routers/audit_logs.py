# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Entrypoint — Audit Log Explorer & Compliance Export (SHA-256) Router."""

import csv
import hashlib
import io
import json
import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.repositories.audit_log_repo import SQLAlchemyAuditLogRepository
from app.core.domain.entities import TenantContext
from app.entrypoints.dependencies import require_permission
from app.infrastructure.database import get_db_readonly

router = APIRouter(prefix="/audit-logs", tags=["Audit & Compliance"])


def _parse_optional_datetime(
    raw: str | None, *, end_of_day: bool = False
) -> datetime | None:
    if not raw or not raw.strip():
        return None
    cleaned = raw.strip()
    try:
        if len(cleaned) == 10:
            suffix = "T23:59:59+00:00" if end_of_day else "T00:00:00+00:00"
            return datetime.fromisoformat(cleaned + suffix)
        dt = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Định dạng thời gian không hợp lệ: '{raw}'. Dùng ISO-8601 (YYYY-MM-DD).",
        ) from exc


def _render_compliance_report(
    items: list[dict[str, Any]],
    *,
    export_format: Literal["json", "csv"],
    tenant_id: uuid.UUID,
) -> tuple[bytes, str, str]:
    """Kết xuất biên bản kiểm toán JSON hoặc CSV kèm mã băm SHA-256."""
    timestamp_tag = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    if export_format == "csv":
        buf = io.StringIO()
        fieldnames = [
            "id",
            "created_at",
            "action",
            "actor_type",
            "user_id",
            "resource_type",
            "resource_id",
            "status",
            "ip_address",
            "payload",
            "result",
        ]
        writer = csv.DictWriter(buf, fieldnames=fieldnames)
        writer.writeheader()
        for row in items:
            writer.writerow(
                {
                    "id": row.get("id") or "",
                    "created_at": row.get("created_at") or "",
                    "action": row.get("action") or "",
                    "actor_type": row.get("actor_type") or "",
                    "user_id": row.get("user_id") or "",
                    "resource_type": row.get("resource_type") or "",
                    "resource_id": row.get("resource_id") or "",
                    "status": row.get("status") or "",
                    "ip_address": row.get("ip_address") or "",
                    "payload": (
                        json.dumps(row.get("payload"), ensure_ascii=False, default=str)
                        if row.get("payload") is not None
                        else ""
                    ),
                    "result": (
                        json.dumps(row.get("result"), ensure_ascii=False, default=str)
                        if row.get("result") is not None
                        else ""
                    ),
                }
            )
        content_bytes = buf.getvalue().encode("utf-8")
        filename = f"proteus_audit_{tenant_id}_{timestamp_tag}.csv"
    else:
        report_obj = {
            "tenant_id": str(tenant_id),
            "generated_at": datetime.now(UTC).isoformat(),
            "record_count": len(items),
            "items": items,
        }
        content_bytes = json.dumps(
            report_obj, ensure_ascii=False, indent=2, sort_keys=True, default=str
        ).encode("utf-8")
        filename = f"proteus_audit_{tenant_id}_{timestamp_tag}.json"

    sha256_hex = hashlib.sha256(content_bytes).hexdigest()
    return content_bytes, sha256_hex, filename


@router.get(
    "",
    summary="Tra cứu nhật ký kiểm toán (Audit Logs Explorer) theo tenant",
)
async def list_audit_logs(
    action: str | None = Query(
        default=None,
        description="Lọc theo hành động (VD: OFFBOARD, DSAR, POKA_YOKE, EXPORT)",
    ),
    actor_id: uuid.UUID | None = Query(
        default=None, description="Lọc theo UUID người thao tác"
    ),
    actor_type: str | None = Query(default=None),
    resource_type: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ctx: TenantContext = Depends(require_permission("users.read")),
    db: AsyncSession = Depends(get_db_readonly),
) -> dict[str, Any]:
    dt_from = _parse_optional_datetime(date_from, end_of_day=False)
    dt_to = _parse_optional_datetime(date_to, end_of_day=True)
    repo = SQLAlchemyAuditLogRepository(session=db)
    items, total = await repo.query_logs(
        tenant_id=ctx.tenant_id,
        action=action,
        user_id=actor_id,
        actor_type=actor_type,
        resource_type=resource_type,
        status=status_filter,
        date_from=dt_from,
        date_to=dt_to,
        limit=limit,
        offset=offset,
    )
    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get(
    "/export",
    summary="Xuất biên bản kiểm toán & tuân thủ (JSON/CSV kèm checksum SHA-256)",
)
async def export_audit_logs(
    action: str | None = Query(default=None),
    actor_id: uuid.UUID | None = Query(default=None),
    actor_type: str | None = Query(default=None),
    resource_type: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    format: Literal["json", "csv"] = Query(default="json"),
    envelope: bool = Query(
        default=False,
        description="Nếu true, trả JSON chứa content + sha256 để UI hiển thị trực tiếp",
    ),
    limit: int = Query(default=1000, ge=1, le=5000),
    ctx: TenantContext = Depends(require_permission("users.read")),
    db: AsyncSession = Depends(get_db_readonly),
):
    dt_from = _parse_optional_datetime(date_from, end_of_day=False)
    dt_to = _parse_optional_datetime(date_to, end_of_day=True)
    repo = SQLAlchemyAuditLogRepository(session=db)
    items, _total = await repo.query_logs(
        tenant_id=ctx.tenant_id,
        action=action,
        user_id=actor_id,
        actor_type=actor_type,
        resource_type=resource_type,
        status=status_filter,
        date_from=dt_from,
        date_to=dt_to,
        limit=limit,
        offset=0,
    )
    content_bytes, sha256_hex, filename = _render_compliance_report(
        items, export_format=format, tenant_id=ctx.tenant_id
    )
    if envelope:
        return {
            "filename": filename,
            "format": format,
            "record_count": len(items),
            "sha256": sha256_hex,
            "generated_at": datetime.now(UTC).isoformat(),
            "content": content_bytes.decode("utf-8"),
        }
    media_type = "text/csv; charset=utf-8" if format == "csv" else "application/json"
    return Response(
        content=content_bytes,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Compliance-SHA256": sha256_hex,
            "X-Record-Count": str(len(items)),
        },
    )
