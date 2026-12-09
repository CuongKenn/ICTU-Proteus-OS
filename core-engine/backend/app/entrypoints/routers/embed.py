# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Entrypoint Router — Embed URLs & BI Sync (Metabase)

from __future__ import annotations

import json
import logging
import re
import time
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from jose import JWTError, jwt
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.external.local_manifest_parser import LocalManifestParser
from app.adapters.external.metabase_adapter import MetabaseAdapter
from app.core.domain.entities import TenantContext
from app.core.domain.permissions import has_admin_role, has_superadmin_role
from app.core.use_cases.metabase_dashboard_builder import (
    build_default_metabase_dashboard,
    import_dashboard_with_tenant,
)
from app.entrypoints.dependencies import (
    get_db_readonly,
    get_db_transactional,
    get_metabase_adapter,
    require_permission,
)
from app.infrastructure.config import settings
from app.infrastructure.database import set_session_tenant

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/embed")

_SCHEMA_RE = re.compile(r"^tenant_[0-9a-f_]+$")
_IDENT_RE = re.compile(r"^[a-z][a-z0-9_]{0,62}$")


def _resolve_metabase_config() -> tuple[str, str]:
    secret_key = settings.METABASE_SECRET_KEY or settings.METABASE_EMBEDDING_KEY or ""
    public_url = getattr(settings, "METABASE_PUBLIC_URL", None)
    if not public_url or not isinstance(public_url, str):
        public_url = settings.METABASE_SITE_URL
    site_url = str(public_url or "").rstrip("/")
    return str(secret_key), site_url


def _parse_config_override(conf: Any) -> dict[str, Any]:
    if not conf:
        return {}
    if isinstance(conf, dict):
        return dict(conf)
    if isinstance(conf, str):
        try:
            parsed = json.loads(conf)
            return dict(parsed) if isinstance(parsed, dict) else {}
        except Exception:
            return {}
    return {}


def _extract_valid_dashboard_ids(conf: Any) -> list[int]:
    """Trích xuất các dashboard_id nguyên dương hợp lệ (loại bỏ chuỗi rác như skipped-metabase-dashboard)."""
    data = _parse_config_override(conf)
    mb = data.get("metabase")
    if not mb:
        return []
    raw_items = mb if isinstance(mb, list) else [mb]
    valid: list[int] = []
    seen: set[int] = set()
    for item in raw_items:
        if isinstance(item, bool):
            continue
        s = str(item or "").strip()
        if not s.isdigit():
            continue
        num = int(s)
        if num > 0 and num not in seen:
            seen.add(num)
            valid.append(num)
    return valid


def _verify_metabase_token(token: str, secret_key: str) -> dict:
    """M11: verify JWT embed (tenant binding). Raise 403 nếu sai tenant/hết hạn."""
    try:
        payload = jwt.decode(token, secret_key, algorithms=["HS256"])
    except JWTError as e:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Embed token không hợp lệ: {e}",
        ) from e
    return payload


async def _verify_tenant_dashboard_ownership(
    db: AsyncSession, tenant_id: uuid.UUID, dashboard_id: int
) -> bool:
    """Kiểm tra dashboard_id có thuộc về plugin ACTIVE nào của tenant không (#734)."""
    if dashboard_id <= 0:
        return False
    try:
        stmt = text(
            "SELECT config_override FROM tenant_plugins "
            "WHERE tenant_id = :tenant_id AND status = 'ACTIVE' AND deleted_at IS NULL"
        )
        result = await db.execute(stmt, {"tenant_id": tenant_id})
        rows = result.scalars().all()
    except Exception:
        return False

    if not rows:
        return False

    for conf in rows:
        if dashboard_id in _extract_valid_dashboard_ids(conf):
            return True

    return False


async def _query_tenant_active_plugins(
    db: AsyncSession, tenant_id: uuid.UUID
) -> list[dict[str, Any]]:
    stmt = text(
        "SELECT tp.id AS tp_id, tp.config_override, p.code_name, p.display_name "
        "FROM tenant_plugins tp "
        "JOIN plugins p ON p.id = tp.plugin_id "
        "WHERE tp.tenant_id = :tenant_id "
        "AND tp.status = 'ACTIVE' AND tp.deleted_at IS NULL "
        "ORDER BY p.display_name ASC"
    )
    res = await db.execute(stmt, {"tenant_id": tenant_id})
    return [dict(r) for r in res.mappings().all()]


def _build_dashboards_list(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    dashboards: list[dict[str, Any]] = []
    seen_ids: set[int] = set()
    for row in rows:
        code = str(row.get("code_name") or "")
        pname = str(row.get("display_name") or code)
        valid_ids = [
            did
            for did in _extract_valid_dashboard_ids(row.get("config_override"))
            if did not in seen_ids
        ]
        for idx, did in enumerate(valid_ids):
            seen_ids.add(did)
            title = (
                f"{pname} — Tổng quan BI"
                if len(valid_ids) == 1
                else f"{pname} — Tổng quan BI #{idx + 1}"
            )
            dashboards.append(
                {
                    "dashboard_id": did,
                    "plugin_code": code,
                    "plugin_name": pname,
                    "title": title,
                }
            )
    return dashboards


async def _introspect_tenant_tables(
    db: AsyncSession, schema: str, tables: list[str]
) -> dict[str, list[str]]:
    if not _SCHEMA_RE.match(schema) or not tables:
        return {}
    result: dict[str, list[str]] = {}
    for tbl in tables:
        if not _IDENT_RE.match(tbl):
            continue
        try:
            q = text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = :s AND table_name = :t "
                "ORDER BY ordinal_position ASC LIMIT 200"
            )
            res = await db.execute(q, {"s": schema, "t": tbl})
            cols = [
                str(r[0])
                for r in res.all()
                if len(r) > 0 and _IDENT_RE.match(str(r[0]))
            ]
            if cols:
                result[tbl] = cols
        except Exception:
            continue
    return result


@router.get("/metabase/dashboards", summary="List tenant Metabase dashboards")
async def list_tenant_metabase_dashboards(
    ctx: TenantContext = Depends(require_permission("analytics.view")),
    db: AsyncSession = Depends(get_db_readonly),
):
    """Liệt kê tất cả dashboard Metabase hợp lệ của các plugin ACTIVE thuộc tenant."""
    rows = await _query_tenant_active_plugins(db, ctx.tenant_id)
    dashboards = _build_dashboards_list(rows)
    secret_key, site_url = _resolve_metabase_config()
    return {
        "dashboards": dashboards,
        "metabase_url": site_url,
        "configured": bool(secret_key and site_url),
    }


@router.post("/metabase/sync", summary="Sync Metabase dashboards for active plugins")
async def sync_tenant_metabase_dashboards(
    ctx: TenantContext = Depends(require_permission("analytics.view")),
    db: AsyncSession = Depends(get_db_transactional),
    metabase_adapter: MetabaseAdapter = Depends(get_metabase_adapter),
):
    """Đồng bộ / khởi tạo dashboard Metabase cho các plugin đã cài sẵn của tenant."""
    if not has_admin_role(list(ctx.roles or [])):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ quản trị viên mới có quyền đồng bộ dashboard Metabase.",
        )

    tenant_id_str = str(ctx.tenant_id)
    tenant_schema = f"tenant_{tenant_id_str.replace('-', '_')}"
    await set_session_tenant(db, tenant_id_str)

    parser = LocalManifestParser()
    rows = await _query_tenant_active_plugins(db, ctx.tenant_id)

    synced: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []

    for row in rows:
        code_name = str(row.get("code_name") or "").strip()
        display_name = str(row.get("display_name") or code_name)
        tp_id = row.get("tp_id")
        conf_dict = _parse_config_override(row.get("config_override"))
        existing_ids = _extract_valid_dashboard_ids(conf_dict)
        if existing_ids:
            continue

        try:
            manifest = parser.parse(code_name)
            plugin_root = parser.resolve_plugin_dir(code_name)
        except Exception as exc:
            errors.append({"plugin_code": code_name, "error": f"Manifest: {exc}"})
            continue

        dashboards_to_import: list[dict[str, Any]] = []
        if manifest and manifest.dashboards and plugin_root is not None:
            resolved_root = plugin_root.resolve()
            for db_entry in manifest.dashboards:
                db_rel = str(db_entry.file or "").strip()
                if not db_rel or ".." in db_rel or db_rel.startswith("/"):
                    continue
                db_path = (resolved_root / db_rel).resolve()
                if not db_path.is_relative_to(resolved_root) or not db_path.is_file():
                    continue
                raw_txt = db_path.read_text(encoding="utf-8-sig")
                raw_txt = raw_txt.replace("{{TENANT_SCHEMA}}", tenant_schema).replace(
                    "{{TENANT_ID}}", tenant_id_str
                )
                dashboards_to_import.append(json.loads(raw_txt))

        if not dashboards_to_import:
            tabs = None
            if plugin_root is not None and (plugin_root / "ui_schema.json").is_file():
                try:
                    ui_data = json.loads(
                        (plugin_root / "ui_schema.json").read_text(encoding="utf-8-sig")
                    )
                    tabs = ui_data.get("tabs")
                except Exception:
                    tabs = None
            manifest_tables = (
                list(manifest.database.tables)
                if manifest and getattr(manifest, "database", None)
                else []
            )
            tables_columns = await _introspect_tenant_tables(
                db, tenant_schema, manifest_tables
            )
            auto_dash = build_default_metabase_dashboard(
                plugin_code=code_name,
                display_name=display_name,
                tenant_schema=tenant_schema,
                tabs=tabs,
                tables_columns=tables_columns,
            )
            if auto_dash.get("cards"):
                dashboards_to_import.append(auto_dash)

        if not dashboards_to_import:
            skipped.append(
                {"plugin_code": code_name, "reason": "no_dashboards_or_tables"}
            )
            continue

        new_ids: list[str] = []
        for db_json in dashboards_to_import:
            try:
                did = await import_dashboard_with_tenant(
                    metabase_adapter, db_json, tenant_id=tenant_id_str
                )
                if did and str(did).strip().isdigit() and int(str(did).strip()) > 0:
                    new_ids.append(str(int(str(did).strip())))
            except Exception as exc:
                logger.warning("Sync Metabase thất bại cho %s: %s", code_name, exc)
                errors.append({"plugin_code": code_name, "error": str(exc)})

        if not new_ids:
            skipped.append({"plugin_code": code_name, "reason": "metabase_unavailable"})
            continue

        updated_conf = {**conf_dict, "metabase": new_ids}
        update_stmt = text(
            "UPDATE tenant_plugins "
            "SET config_override = CAST(:conf AS jsonb), updated_at = NOW() "
            "WHERE id = :tp_id AND tenant_id = :tenant_id"
        )
        await db.execute(
            update_stmt,
            {
                "conf": json.dumps(updated_conf, ensure_ascii=False),
                "tp_id": tp_id,
                "tenant_id": ctx.tenant_id,
            },
        )
        row["config_override"] = updated_conf
        for nid in new_ids:
            synced.append(
                {
                    "dashboard_id": int(nid),
                    "plugin_code": code_name,
                    "plugin_name": display_name,
                    "title": f"{display_name} — Tổng quan BI",
                }
            )

    await db.commit()
    all_dashboards = _build_dashboards_list(rows)
    secret_key, site_url = _resolve_metabase_config()
    return {
        "synced": synced,
        "dashboards": all_dashboards,
        "skipped": skipped,
        "errors": errors,
        "metabase_url": site_url,
        "configured": bool(secret_key and site_url),
    }


@router.get("/metabase/{dashboard_id}", summary="Get Metabase embed URL")
async def get_metabase_embed_url(
    dashboard_id: int,
    ctx: TenantContext = Depends(require_permission("analytics.view")),
    db: AsyncSession = Depends(get_db_readonly),
):
    """Tạo Signed URL cho iframe Metabase, kiểm tra quyền sở hữu đa tenant (#734)."""
    if not has_superadmin_role(ctx.roles):
        is_owned = await _verify_tenant_dashboard_ownership(
            db, ctx.tenant_id, dashboard_id
        )
        if not is_owned:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Dashboard {dashboard_id} không thuộc quyền sở hữu của tổ chức bạn.",
            )

    secret_key, site_url = _resolve_metabase_config()
    if not secret_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Metabase embed chưa được cấu hình (thiếu secret).",
        )
    if not site_url:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Metabase embed chưa được cấu hình (thiếu site URL).",
        )

    # M11: bind tenant_id vào JWT để chống cross-tenant reuse.
    payload = {
        "resource": {"dashboard": dashboard_id},
        "params": {"tenant_id": str(ctx.tenant_id)},
        "exp": int(time.time()) + 600,  # 10 phút
    }

    token = jwt.encode(payload, secret_key, algorithm="HS256")
    _verify_metabase_token(token, secret_key)

    return {"url": f"{site_url}/embed/dashboard/{token}#bordered=true&titled=true"}
