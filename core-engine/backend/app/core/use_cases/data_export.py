# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Core Use Case — Kết xuất dữ liệu chủ quyền (Data Sovereignty Export & Snapshot)."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import logging
import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.domain.exceptions import DSLInvalidParametersError
from app.infrastructure.config import settings
from app.infrastructure.database import set_session_tenant

logger = logging.getLogger(__name__)

_TABLE_NAME_RE = re.compile(r"^[a-z][a-z0-9_]*$")
_SCHEMA_NAME_RE = re.compile(r"^tenant_[a-z0-9_]+$")

DEFAULT_EXPORT_TABLES: tuple[str, ...] = (
    "users",
    "roles",
    "audit_logs",
    "ai_commands",
    "ai_sessions",
    "ai_messages",
    "tenant_plugins",
)
ALLOWED_CORE_TABLES: frozenset[str] = frozenset(DEFAULT_EXPORT_TABLES)
ALLOWED_EXPORT_FORMATS: frozenset[str] = frozenset({"json", "csv"})


@dataclass
class ExportResultDTO:
    """Kết quả kết xuất dữ liệu cho một tenant."""

    snapshot_id: str | None
    tenant_id: str
    path: str
    filename: str
    checksum: str
    format: str
    tables: list[str]
    row_count: int
    size_bytes: int
    created_at: str


def _jsonable_value(value: Any) -> Any:
    if value is None or isinstance(value, bool | int | float | str):
        return value
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, dict):
        return {str(k): _jsonable_value(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_jsonable_value(v) for v in value]
    return str(value)


def _jsonable_row(row: dict[str, Any]) -> dict[str, Any]:
    return {str(k): _jsonable_value(v) for k, v in row.items()}


class DataExportUseCase:
    """Kết xuất dữ liệu tenant ra định dạng mở (JSON/CSV) theo RLS + SHA-256."""

    def __init__(
        self,
        session: AsyncSession,
        snapshot_repo: Any | None = None,
        export_dir: str | Path | None = None,
    ) -> None:
        self.session = session
        self.snapshot_repo = snapshot_repo
        self.export_dir = Path(export_dir or settings.EXPORT_DIR).resolve()

    async def _list_tenant_schema_tables(self, schema: str) -> set[str]:
        if not _SCHEMA_NAME_RE.match(schema):
            return set()
        res = await self.session.execute(
            text(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = :schema AND table_type = 'BASE TABLE'"
            ),
            {"schema": schema},
        )
        return {str(r[0]).lower() for r in res.fetchall()}

    async def _query_table_rows(
        self, tenant_uuid: uuid.UUID, schema: str, table: str, is_core: bool
    ) -> list[dict[str, Any]]:
        if is_core:
            qt = f'"public"."{table}"'
            # Defense-in-depth: kết hợp RLS session context và lọc tenant_id tường minh
            sql = text(f"SELECT * FROM {qt} WHERE tenant_id = :tid")
            res = await self.session.execute(sql, {"tid": tenant_uuid})
        else:
            qt = f'"{schema}"."{table}"'
            sql = text(f"SELECT * FROM {qt}")
            res = await self.session.execute(sql)
        return [_jsonable_row(dict(r)) for r in res.mappings().all()]

    def _serialize_json(
        self, tenant_id: str, exported_at: str, data: dict[str, list[dict[str, Any]]]
    ) -> bytes:
        payload = {
            "tenant_id": tenant_id,
            "exported_at": exported_at,
            "tables": data,
        }
        return json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")

    def _serialize_csv(self, data: dict[str, list[dict[str, Any]]]) -> bytes:
        buf = io.StringIO()
        table_names = list(data.keys())
        if len(table_names) == 1:
            rows = data[table_names[0]]
            if not rows:
                buf.write("_empty\n")
            else:
                headers = sorted({k for row in rows for k in row.keys()})
                writer = csv.DictWriter(buf, fieldnames=headers, extrasaction="ignore")
                writer.writeheader()
                for row in rows:
                    flat = {
                        k: (
                            json.dumps(v, ensure_ascii=False)
                            if isinstance(v, dict | list)
                            else v
                        )
                        for k, v in row.items()
                    }
                    writer.writerow(flat)
        else:
            all_keys = sorted(
                {k for rows in data.values() for row in rows for k in row.keys()}
            )
            headers = ["_table", *all_keys]
            writer = csv.DictWriter(buf, fieldnames=headers, extrasaction="ignore")
            writer.writeheader()
            for tname, rows in data.items():
                for row in rows:
                    flat = {
                        k: (
                            json.dumps(v, ensure_ascii=False)
                            if isinstance(v, dict | list)
                            else v
                        )
                        for k, v in row.items()
                    }
                    flat["_table"] = tname
                    writer.writerow(flat)
        return buf.getvalue().encode("utf-8")

    async def execute(
        self,
        tenant_id: uuid.UUID | str,
        tables: list[str] | None = None,
        export_format: str = "json",
    ) -> ExportResultDTO:
        try:
            tenant_uuid = uuid.UUID(str(tenant_id))
        except ValueError as exc:
            raise DSLInvalidParametersError("tenant_id không hợp lệ.") from exc

        fmt = (export_format or "json").strip().lower()
        if fmt not in ALLOWED_EXPORT_FORMATS:
            raise DSLInvalidParametersError(
                f"Định dạng export '{export_format}' không được hỗ trợ. Chỉ hỗ trợ: json, csv."
            )

        requested_tables = (
            [str(t).strip().lower() for t in tables if str(t).strip()]
            if tables
            else list(DEFAULT_EXPORT_TABLES)
        )
        if not requested_tables:
            raise DSLInvalidParametersError(
                "Danh sách bảng cần kết xuất không được rỗng."
            )

        for tname in requested_tables:
            if not _TABLE_NAME_RE.match(tname):
                raise DSLInvalidParametersError(f"Tên bảng không hợp lệ: '{tname}'.")

        await set_session_tenant(self.session, tenant_uuid)
        tenant_schema = f"tenant_{tenant_uuid}".replace("-", "_")
        plugin_tables = await self._list_tenant_schema_tables(tenant_schema)

        export_data: dict[str, list[dict[str, Any]]] = {}
        total_rows = 0
        for tname in requested_tables:
            if tname in ALLOWED_CORE_TABLES:
                rows = await self._query_table_rows(
                    tenant_uuid, tenant_schema, tname, is_core=True
                )
            elif tname in plugin_tables:
                rows = await self._query_table_rows(
                    tenant_uuid, tenant_schema, tname, is_core=False
                )
            else:
                raise DSLInvalidParametersError(
                    f"Bảng '{tname}' không thuộc danh mục cho phép hoặc không tồn tại cho tenant."
                )
            export_data[tname] = rows
            total_rows += len(rows)

        now = datetime.now(UTC)
        timestamp_slug = now.strftime("%Y%m%dT%H%M%SZ")
        exported_at_iso = now.isoformat()
        filename = f"{tenant_uuid}_{timestamp_slug}.{fmt}"

        tenant_dir = (self.export_dir / str(tenant_uuid)).resolve()
        if not tenant_dir.is_relative_to(self.export_dir):
            raise DSLInvalidParametersError("Đường dẫn lưu snapshot không hợp lệ.")
        tenant_dir.mkdir(parents=True, exist_ok=True)
        target_path = (tenant_dir / filename).resolve()
        if not target_path.is_relative_to(self.export_dir):
            raise DSLInvalidParametersError("Đường dẫn file snapshot không hợp lệ.")

        if fmt == "json":
            content_bytes = self._serialize_json(
                str(tenant_uuid), exported_at_iso, export_data
            )
        else:
            content_bytes = self._serialize_csv(export_data)

        target_path.write_bytes(content_bytes)
        checksum = hashlib.sha256(content_bytes).hexdigest()
        size_bytes = len(content_bytes)

        snapshot_id: str | None = None
        if self.snapshot_repo is not None:
            snapshot = await self.snapshot_repo.create(
                tenant_id=tenant_uuid,
                path=str(target_path),
                checksum=checksum,
                export_format=fmt,
                tables=requested_tables,
                row_count=total_rows,
                size_bytes=size_bytes,
            )
            snapshot_id = str(getattr(snapshot, "id", "")) or None

        return ExportResultDTO(
            snapshot_id=snapshot_id,
            tenant_id=str(tenant_uuid),
            path=str(target_path),
            filename=filename,
            checksum=checksum,
            format=fmt,
            tables=requested_tables,
            row_count=total_rows,
            size_bytes=size_bytes,
            created_at=exported_at_iso,
        )

    def cleanup_expired_files(self, retention_days: int | None = None) -> int:
        """Xóa các file snapshot cũ quá retention_days trên đĩa (không sửa bảng data_snapshots)."""
        days = (
            retention_days
            if retention_days is not None
            else settings.EXPORT_RETENTION_DAYS
        )
        if days <= 0 or not self.export_dir.exists():
            return 0
        cutoff = datetime.now(UTC) - timedelta(days=days)
        removed = 0
        for file_path in self.export_dir.rglob("*"):
            if not file_path.is_file():
                continue
            mtime = datetime.fromtimestamp(file_path.stat().st_mtime, tz=UTC)
            if mtime < cutoff:
                file_path.unlink(missing_ok=True)
                removed += 1
        return removed


async def run_nightly_data_export(
    *,
    session_factory: Callable[[], Any],
    snapshot_repo_factory: Callable[[AsyncSession], Any] | None = None,
    mattermost_adapter: Any | None = None,
    export_dir: str | Path | None = None,
    formats: list[str] | None = None,
    retention_days: int | None = None,
) -> dict[str, Any]:
    """Job chạy hằng đêm: kết xuất snapshot mọi tenant active và cảnh báo Mattermost nếu lỗi."""
    from app.adapters.repositories.data_snapshot_repo import (
        SQLAlchemyDataSnapshotRepository,
    )

    repo_cls = snapshot_repo_factory or SQLAlchemyDataSnapshotRepository
    target_formats = formats or settings.export_formats_list
    exported_count = 0
    errors: list[str] = []

    try:
        async with session_factory() as sys_session:
            await set_session_tenant(sys_session, "__system__")
            rows = (
                await sys_session.execute(
                    text(
                        "SELECT id FROM tenants WHERE is_active = true AND deleted_at IS NULL"
                    )
                )
            ).all()
            tenant_ids = [r[0] for r in rows]
    except Exception as exc:
        msg = f"Không truy vấn được danh sách tenant để export hằng đêm: {exc}"
        logger.error(msg, exc_info=True)
        errors.append(msg)
        tenant_ids = []

    for tid in tenant_ids:
        for fmt in target_formats:
            try:
                async with session_factory() as t_session:
                    repo = repo_cls(t_session)
                    uc = DataExportUseCase(
                        session=t_session,
                        snapshot_repo=repo,
                        export_dir=export_dir,
                    )
                    await uc.execute(tid, export_format=fmt)
                    await t_session.commit()
                    exported_count += 1
            except Exception as exc:
                err = f"tenant={tid} format={fmt}: {exc}"
                logger.error("Nightly data export failed for %s", err, exc_info=True)
                errors.append(err)

    try:
        # Dọn file hết hạn theo chính sách lưu giữ
        uc_cleanup = DataExportUseCase(session=None, export_dir=export_dir)  # type: ignore[arg-type]
        cleaned_files = uc_cleanup.cleanup_expired_files(retention_days=retention_days)
    except Exception as exc:
        logger.warning("Cleanup expired export files failed: %s", exc)
        cleaned_files = 0

    if errors and mattermost_adapter is not None:
        ch_id = settings.MATTERMOST_SYSTEM_CHANNEL_ID or "system-alerts"
        summary_err = "; ".join(errors[:5])
        try:
            await mattermost_adapter.send_message(
                ch_id,
                f"🚨 Nightly Data Export thất bại ({len(errors)} lỗi): `{summary_err}`",
            )
        except Exception as alert_err:
            logger.warning("Không gửi được cảnh báo Mattermost: %s", alert_err)

    return {
        "tenants": len(tenant_ids),
        "exported": exported_count,
        "cleaned_files": cleaned_files,
        "errors": errors,
    }
