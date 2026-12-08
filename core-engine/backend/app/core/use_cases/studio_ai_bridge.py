# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Bridge thực thi lệnh ghi AI trực tiếp vào PostgreSQL cho plugin sinh từ AI Studio."""

from __future__ import annotations

import json
import re
import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.use_cases.action_catalog import split_plugin_action

_SCHEMA_RE = re.compile(r"^tenant_[0-9a-f_]+$")
_IDENT_RE = re.compile(r"^[a-z][a-z0-9_]{0,62}$")

_ADD_INTO_RE = re.compile(
    r"^\s*(?:thêm|them|đăng\s*ký|dang\s*ky|ghi\s*danh|bổ\s*sung|bo\s*sung|nhập|nhap)\s+"
    r"(.+?)\s+(?:vào|vao|với|voi|tới|toi)\s+(.+?)[.!?]*\s*$",
    re.IGNORECASE,
)
_CREATE_FOR_RE = re.compile(
    r"^\s*(?:tạo|tao|lập|lap)\s+(?:(?:đề\s*xuất|de\s*xuat|đơn|don|yêu\s*cầu|yeu\s*cau|phiếu|phieu)\s+)?"
    r"(.+?)\s+(?:cho|của|cua|vào|vao)\s+(.+?)[.!?]*\s*$",
    re.IGNORECASE,
)


def _tenant_schema(tenant_id: Any) -> str:
    uid = uuid.UUID(str(tenant_id))
    schema = f"tenant_{str(uid).replace('-', '_')}"
    if not _SCHEMA_RE.match(schema):
        raise ValueError(f"Tenant schema không hợp lệ: {schema}")
    return schema


def _safe_ident(value: Any, kind: str) -> str:
    s = str(value or "").strip()
    if not _IDENT_RE.match(s):
        raise ValueError(f"{kind} không hợp lệ: {value!r}")
    return s


def _json_safe(val: Any) -> Any:
    if isinstance(val, uuid.UUID):
        return str(val)
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    return val


def _serialize_row(row: Any) -> dict[str, Any]:
    return {str(k): _json_safe(v) for k, v in dict(row).items()}


def _resolve_ui_schema_path(manifest_parser: Any, plugin_code: str) -> Path | None:
    resolve_fn = getattr(manifest_parser, "resolve_plugin_dir", None)
    if callable(resolve_fn):
        plugin_dir = resolve_fn(plugin_code)
        if isinstance(plugin_dir, Path):
            candidate = plugin_dir / "ui_schema.json"
            if candidate.is_file():
                return candidate
    for attr in ("runtime_plugins_dir", "plugins_dir", "_plugins_dir"):
        base = getattr(manifest_parser, attr, None)
        if isinstance(base, Path):
            candidate = base / plugin_code / "ui_schema.json"
            if candidate.is_file():
                return candidate
    return None


def _tab_slug(tab: dict[str, Any], idx: int) -> str:
    raw = str(tab.get("id") or f"tab_{idx + 1}")
    cleaned = re.sub(r"[^a-z0-9_]+", "_", raw.lower()).strip("_")
    return cleaned or f"tab_{idx + 1}"


def _extract_vn_pair(raw_input: str) -> tuple[str | None, str | None]:
    text_in = (raw_input or "").strip()
    if not text_in:
        return None, None
    for pattern in (_ADD_INTO_RE, _CREATE_FOR_RE):
        m = pattern.match(text_in)
        if m:
            first = m.group(1).strip(" \"'")
            second = m.group(2).strip(" \"'")
            if first and second:
                return first[:200], second[:200]
    return None, None


def _match_create_tab(
    tabs: list[dict[str, Any]], workflow_id: str, prefix: str
) -> dict[str, Any]:
    for idx, tab in enumerate(tabs):
        slug = _tab_slug(tab, idx)
        if workflow_id == f"wf_{prefix}_{slug}_create" or f"_{slug}_" in workflow_id:
            return tab
    return tabs[0]


def _coerce_column_value(
    col: dict[str, Any], raw_val: Any, *, default_status: str
) -> Any:
    key = str(col.get("key") or "")
    ftype = str(col.get("type") or "text").lower()

    if key == "status":
        s = str(raw_val or "").strip()
        return s or default_status

    if ftype == "number":
        if raw_val is None or raw_val == "":
            return 0
        try:
            num = float(raw_val)
            return int(num) if num.is_integer() else num
        except (TypeError, ValueError):
            return 0

    if ftype == "date":
        if isinstance(raw_val, date) and not isinstance(raw_val, datetime):
            return raw_val
        if isinstance(raw_val, datetime):
            return raw_val.date()
        if isinstance(raw_val, str) and raw_val.strip():
            try:
                return date.fromisoformat(raw_val.strip()[:10])
            except ValueError:
                pass
        return date.today() if col.get("required") else None

    if raw_val is None:
        return None
    cleaned = str(raw_val).strip()
    return cleaned or None


async def execute_studio_write_action(
    ai_command_repo: Any,
    manifest_parser: Any,
    action: str,
    tenant_id: Any,
    params: dict[str, Any],
) -> tuple[bool, dict[str, Any] | None]:
    """Thực thi ghi trực tiếp PostgreSQL cho plugin Studio (`synthesized: true`).

    Trả về `(False, None)` nếu không phải action của Studio plugin hoặc repo
    không giữ `AsyncSession` thật (nhằm giữ nguyên behavior cho mock unit tests).
    """
    session = getattr(ai_command_repo, "_session", None)
    if not isinstance(session, AsyncSession):
        return False, None
    if manifest_parser is None or not isinstance(action, str) or not action:
        return False, None

    split = split_plugin_action(action, manifest_parser=manifest_parser)
    if split is None:
        return False, None
    plugin_code, workflow_id = split

    try:
        manifest = manifest_parser.parse(plugin_code)
    except Exception:
        return False, None

    tags = getattr(manifest, "tags", None) or []
    is_studio = bool(getattr(manifest, "synthesized", False)) or (
        "ai-synthesized" in tags
    )
    if not is_studio:
        return False, None

    ui_schema_path = _resolve_ui_schema_path(manifest_parser, plugin_code)
    if ui_schema_path is None:
        return False, None

    try:
        ui_schema = json.loads(ui_schema_path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return False, None

    tabs = list(ui_schema.get("tabs") or [])
    if not tabs:
        return False, None

    if not (workflow_id.endswith("_create") or workflow_id.endswith("_status_update")):
        return False, None

    tenant_uuid = uuid.UUID(str(tenant_id))
    schema = _tenant_schema(tenant_uuid)
    await session.execute(
        text("SELECT set_config('app.current_tenant_id', :tid, true)"),
        {"tid": str(tenant_uuid)},
    )

    flat_params: dict[str, Any] = dict(params or {})
    nested = flat_params.get("parameters")
    if isinstance(nested, dict):
        for k, v in nested.items():
            flat_params.setdefault(k, v)

    prefix = plugin_code.removesuffix("-module").replace("-", "_")

    if workflow_id.endswith("_status_update"):
        tab = tabs[0]
        table = _safe_ident(tab.get("table"), "Table")
        status_field = _safe_ident(tab.get("status_field") or "status", "Status column")
        target_status = (
            str(flat_params.get("status") or "COMPLETED").strip() or "COMPLETED"
        )
        ident = str(
            flat_params.get("id")
            or flat_params.get("name")
            or flat_params.get("raw_input")
            or ""
        ).strip()
        sql = text(
            f"UPDATE {schema}.{table} "  # nosec B608
            f"SET {status_field} = :status_val, updated_at = NOW() "
            f"WHERE id::text = :ident "
            f"OR (:ident <> '' AND LOWER(COALESCE(name, '')) LIKE LOWER(:pattern)) "
            f"RETURNING *"
        )
        res = await session.execute(
            sql,
            {
                "status_val": target_status,
                "ident": ident,
                "pattern": f"%{ident}%",
            },
        )
        row = res.mappings().first()
        if row is None:
            return True, {
                "ok": False,
                "plugin": plugin_code,
                "table": table,
                "record": None,
                "message": "Không tìm thấy bản ghi phù hợp để cập nhật trạng thái.",
            }
        row_dict = _serialize_row(row)
        return True, {
            "ok": True,
            "plugin": plugin_code,
            "table": table,
            "record": row_dict,
            "message": f"Đã cập nhật trạng thái bản ghi trong {tab.get('label') or table}.",
        }

    # Create workflow
    tab = _match_create_tab(tabs, workflow_id, prefix)
    table = _safe_ident(tab.get("table"), "Table")
    cols = list(tab.get("columns") or [])
    if not cols:
        return False, None

    status_field = str(tab.get("status_field") or "status")
    statuses = tab.get("statuses") or []
    default_status = (
        str(statuses[0].get("value"))
        if statuses and isinstance(statuses[0], dict) and statuses[0].get("value")
        else "ACTIVE"
    )

    raw_input = str(flat_params.get("raw_input") or "").strip()
    extracted_primary, extracted_secondary = _extract_vn_pair(raw_input)

    col_keys: list[str] = []
    bind_params: dict[str, Any] = {}
    used_secondary = False

    for idx, col in enumerate(cols):
        key = _safe_ident(col.get("key"), "Column")
        ftype = str(col.get("type") or "text").lower()
        val = flat_params.get(key)

        if (val is None or val == "") and key == "name":
            val = (
                extracted_primary
                or (raw_input[:200] if raw_input else None)
                or f"Bản ghi {tab.get('singular') or tab.get('label') or 'mới'}"
            )
        elif (
            (val is None or val == "")
            and not used_secondary
            and extracted_secondary
            and key not in ("name", "status", status_field)
            and ftype in ("text", "string")
        ):
            val = extracted_secondary
            used_secondary = True

        coerced = _coerce_column_value(col, val, default_status=default_status)
        if coerced is None and col.get("required") and ftype in ("text", "string"):
            coerced = extracted_secondary or raw_input[:200] or "N/A"

        col_keys.append(key)
        bind_params[f"p_{idx}"] = coerced

    cols_sql = ", ".join(col_keys)
    vals_sql = ", ".join(f":p_{idx}" for idx in range(len(col_keys)))
    sql = text(
        f"INSERT INTO {schema}.{table} ({cols_sql}) "  # nosec B608
        f"VALUES ({vals_sql}) RETURNING *"
    )
    res = await session.execute(sql, bind_params)
    row = res.mappings().first()
    row_dict = _serialize_row(row) if row is not None else {}
    label = tab.get("label") or table
    return True, {
        "ok": bool(row_dict),
        "plugin": plugin_code,
        "table": table,
        "record": row_dict,
        "message": f"Đã lưu bản ghi mới vào {label}.",
    }
