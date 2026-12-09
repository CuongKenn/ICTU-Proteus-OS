# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Universal Safe Read Bridge & Privacy Sanitizer cho Proteus AI (plugin-agnostic)."""

from __future__ import annotations

import json
import logging
import re
import uuid
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import text

from app.core.domain.entities import TenantContext
from app.core.domain.exceptions import (
    DSLInvalidActionError,
    DSLPermissionDeniedError,
)
from app.core.domain.permissions import (
    filter_plugin_permissions,
    has_admin_role,
    has_wildcard_permission,
    plugin_permission_prefixes,
)
from app.core.use_cases.action_catalog import (
    VIRTUAL_RECORD_READ_ACTION,
    split_plugin_action,
)
from app.core.use_cases.manifest_validator import PROHIBITED_NGSI_COLUMNS
from app.infrastructure.database import set_session_tenant

logger = logging.getLogger(__name__)

_SCHEMA_RE = re.compile(r"^tenant_[0-9a-f_]+$")
_IDENT_RE = re.compile(r"^[a-z][a-z0-9_]{0,62}$")

PROHIBITED_COLUMN_PATTERNS: tuple[str, ...] = (
    "password",
    "passwd",
    "secret",
    "token",
    "api_key",
    "private_key",
    "hash",
    "credential",
)

SECRET_TABLE_PATTERNS: tuple[str, ...] = (
    "payroll",
    "salary",
    "secret",
    "credential",
    "password",
    "token",
    "api_key",
    "private_key",
    "bank_account",
    "payment_secret",
    "totp",
)

_MAX_READ_ROWS = 100


def is_sensitive_column(col_name: str) -> bool:
    """True nếu tên cột nằm trong danh sách cấm NĐ 13/2023 hoặc chứa pattern bí mật."""
    lower = str(col_name or "").strip().lower()
    if not lower:
        return False
    if lower in PROHIBITED_NGSI_COLUMNS:
        return True
    return any(pat in lower for pat in PROHIBITED_COLUMN_PATTERNS)


def is_secret_table(table_name: str) -> bool:
    """True nếu bảng thuộc nhóm SECRET theo NĐ 13/2023 (tên bảng hoặc metadata)."""
    lower = str(table_name or "").strip().lower()
    if not lower:
        return False
    return any(pat in lower for pat in SECRET_TABLE_PATTERNS)


def sanitize_record(obj: Any) -> Any:
    """Đệ quy loại bỏ toàn bộ trường nhạy cảm (NĐ 13/2023 & secrets)."""
    if isinstance(obj, dict):
        return {
            str(k): sanitize_record(v)
            for k, v in obj.items()
            if not is_sensitive_column(str(k))
        }
    if isinstance(obj, list):
        return [sanitize_record(item) for item in obj]
    return obj


def sanitize_read_response(response: Any) -> Any:
    """Loại bỏ cột nhạy cảm khỏi kết quả read trả về từ webhook hoặc bridge."""
    if isinstance(response, list):
        return [sanitize_record(item) for item in response]
    if isinstance(response, dict):
        cleaned = dict(response)
        for key in ("data", "rows", "items", "records"):
            if key in cleaned and isinstance(cleaned[key], list | dict):
                cleaned[key] = sanitize_record(cleaned[key])
        return cleaned
    return response


def _expand_resource_variants(name: str) -> set[str]:
    variants: set[str] = set()
    if not name:
        return variants
    variants.add(name)
    stripped_s = name.rstrip("s")
    if stripped_s:
        variants.add(stripped_s)
    if name.endswith("ies") and len(name) > 3:
        variants.add(name[:-3] + "y")
    elif name.endswith("es") and len(name) > 2:
        variants.add(name[:-2])
    elif name.endswith("s") and len(name) > 1:
        variants.add(name[:-1])
    return variants


def _resource_candidates(
    plugin_code: str, table: str
) -> tuple[tuple[str, ...], set[str]]:
    prefixes = plugin_permission_prefixes(plugin_code) or (plugin_code.split("-")[0],)
    full_resource = table
    for pfx in prefixes:
        if table.startswith(f"{pfx}_"):
            full_resource = table[len(pfx) + 1 :]
            break
    base_resources = {full_resource, table}
    if "_" in full_resource:
        parts = [seg for seg in full_resource.split("_") if seg]
        if parts:
            base_resources.add(parts[0])
        if len(parts) >= 2:
            acronym = "".join(seg[0] for seg in parts)
            if len(acronym) >= 2:
                base_resources.add(acronym)
    candidates: set[str] = set()
    for base in base_resources:
        candidates.update(_expand_resource_variants(base))
    return prefixes, candidates


async def _fetch_user_permissions(role_repo: Any, ctx: TenantContext) -> list[str]:
    if role_repo is None:
        return []
    user_id = getattr(ctx, "user_id", None)
    tenant_id = getattr(ctx, "tenant_id", None)
    try:
        perms = await role_repo.get_user_permissions(
            user_id=user_id, tenant_id=tenant_id
        )
    except TypeError:
        try:
            perms = await role_repo.get_user_permissions(user_id, tenant_id=tenant_id)
        except TypeError:
            perms = await role_repo.get_user_permissions(user_id)
    return [str(p) for p in (perms or [])]


async def check_table_read_permission(
    ctx: TenantContext,
    role_repo: Any,
    plugin_code: str,
    table: str,
    *,
    action: str = "",
) -> None:
    """Kiểm tra Table-level RBAC trước khi đọc bảng (chống leo thang sang bảng SECRET)."""
    prefixes, candidates = _resource_candidates(plugin_code, table)
    prefix = prefixes[0]

    perms = await _fetch_user_permissions(role_repo, ctx)
    user_plugin_perms = set(filter_plugin_permissions(perms, plugin_code))

    explicit_table_perms: set[str] = set()
    for pfx in prefixes:
        for r in candidates:
            explicit_table_perms.update(
                {
                    f"{pfx}:{r}:read",
                    f"{pfx}:{r}:read_all",
                    f"{pfx}:{r}:write",
                    f"{pfx}:{r}:approve",
                    f"{pfx}:{r}:manage",
                    f"{pfx}:{r}:*",
                    f"{pfx}.{r}.read",
                    f"{pfx}.{r}.read_all",
                    f"{pfx}.{r}.write",
                    f"{pfx}.{r}.approve",
                    f"{pfx}.{r}.manage",
                    f"{pfx}.{r}.*",
                }
            )

    has_explicit_table_perm = bool(user_plugin_perms & explicit_table_perms)

    if is_secret_table(table):
        if has_explicit_table_perm:
            return
        err = DSLPermissionDeniedError(
            f"Bảng '{table}' thuộc nhóm dữ liệu TUYỆT MẬT (SECRET / NĐ 13/2023), "
            f"yêu cầu quyền tường minh '{prefix}:{table}:read'."
        )
        err.plugin_code = plugin_code  # type: ignore[attr-defined]
        err.action = action or f"{prefix}.{VIRTUAL_RECORD_READ_ACTION}"  # type: ignore[attr-defined]
        raise err

    if has_admin_role(getattr(ctx, "roles", []) or []) or has_wildcard_permission(
        perms
    ):
        return

    plugin_wildcards: set[str] = set()
    for pfx in prefixes:
        plugin_wildcards.update(
            {
                f"{pfx}:*",
                f"{pfx}:*:*",
                f"{pfx}:*:read",
                f"{pfx}:*:read_all",
                f"{pfx}:*:write",
                f"{pfx}:*:approve",
                f"{pfx}:*:manage",
                f"{pfx}.*",
                f"{pfx}.*.*",
                f"{pfx}.*.read",
            }
        )

    if (user_plugin_perms & plugin_wildcards) or has_explicit_table_perm:
        return

    err = DSLPermissionDeniedError(
        f"Bạn không có quyền đọc bảng '{table}' trong phân hệ '{plugin_code}'."
    )
    err.plugin_code = plugin_code  # type: ignore[attr-defined]
    err.action = action or f"{prefix}.{VIRTUAL_RECORD_READ_ACTION}"  # type: ignore[attr-defined]
    raise err


def _is_real_sqlalchemy_session(session: Any) -> bool:
    return session is not None and type(session).__module__.startswith("sqlalchemy")


def _tenant_schema(tenant_id: Any) -> str:
    uid = uuid.UUID(str(tenant_id))
    schema = f"tenant_{str(uid).replace('-', '_')}"
    if not _SCHEMA_RE.match(schema):
        raise DSLInvalidActionError(f"Tenant schema không hợp lệ: {schema}")
    return schema


def _load_ui_schema(manifest_parser: Any, plugin_code: str) -> dict[str, Any] | None:
    if manifest_parser is None:
        return None
    resolve_fn = getattr(manifest_parser, "resolve_plugin_dir", None)
    plugin_dir: Path | None = None
    if callable(resolve_fn):
        candidate = resolve_fn(plugin_code)
        if isinstance(candidate, Path):
            plugin_dir = candidate
    if plugin_dir is None:
        for attr in ("runtime_plugins_dir", "plugins_dir", "_plugins_dir"):
            base = getattr(manifest_parser, attr, None)
            if isinstance(base, str | Path):
                cand = Path(base) / plugin_code
                if cand.is_dir():
                    plugin_dir = cand
                    break
    if plugin_dir is None:
        return None
    ui_file = plugin_dir / "ui_schema.json"
    if not ui_file.is_file():
        return None
    try:
        parsed = json.loads(ui_file.read_text(encoding="utf-8-sig"))
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


def _allowed_tables_from_manifest(
    manifest: Any, ui_schema: dict[str, Any] | None
) -> list[str]:
    ordered: list[str] = []
    seen: set[str] = set()
    for t in getattr(getattr(manifest, "database", None), "tables", None) or []:
        name = str(t or "").strip()
        if name and _IDENT_RE.match(name) and name not in seen:
            seen.add(name)
            ordered.append(name)
    if isinstance(ui_schema, dict):
        for tab in ui_schema.get("tabs") or []:
            if not isinstance(tab, dict):
                continue
            name = str(tab.get("table") or "").strip()
            if name and _IDENT_RE.match(name) and name not in seen:
                seen.add(name)
                ordered.append(name)
    return ordered


def _select_target_table(
    allowed_tables: list[str],
    ui_schema: dict[str, Any] | None,
    params: dict[str, Any],
    plugin_code: str,
) -> str:
    explicit = str(params.get("table") or "").strip()
    if explicit:
        if not _IDENT_RE.match(explicit) or explicit not in allowed_tables:
            raise DSLInvalidActionError(
                f"Bảng '{explicit}' không nằm trong manifest của plugin '{plugin_code}'."
            )
        return explicit

    non_secret = [t for t in allowed_tables if not is_secret_table(t)]
    candidates = non_secret or allowed_tables
    if not candidates:
        raise DSLInvalidActionError(
            f"Plugin '{plugin_code}' không khai báo bảng dữ liệu nào để đọc."
        )

    hint_text = " ".join(
        str(params.get(k) or "")
        for k in ("context_hint", "raw_input", "entity", "resource")
    ).lower()

    if hint_text and isinstance(ui_schema, dict):
        for tab in ui_schema.get("tabs") or []:
            if not isinstance(tab, dict):
                continue
            tname = str(tab.get("table") or "").strip()
            tlabel = str(tab.get("label") or "").strip().lower()
            tid = str(tab.get("id") or "").strip().lower()
            if tname in candidates and (
                (tlabel and tlabel in hint_text) or (tid and tid in hint_text)
            ):
                return tname

    if hint_text:
        for tname in candidates:
            short = tname.split("_", 1)[-1].replace("_", " ")
            if tname in hint_text or (len(short) >= 3 and short in hint_text):
                return tname

    return candidates[0]


def _json_safe(value: Any) -> Any:
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, Decimal):
        f = float(value)
        return int(f) if f.is_integer() else f
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


def _build_markdown(
    table: str,
    rows: list[dict[str, Any]],
    total: int,
    truncated: bool,
    ui_schema: dict[str, Any] | None,
) -> str:
    if not rows:
        return f"Chưa có bản ghi nào trong bảng **{table}**."

    label_map: dict[str, str] = {}
    table_title = table
    if isinstance(ui_schema, dict):
        for tab in ui_schema.get("tabs") or []:
            if not isinstance(tab, dict):
                continue
            if str(tab.get("table") or "").strip() == table:
                table_title = str(tab.get("label") or table).strip()
                for col in tab.get("columns") or []:
                    if isinstance(col, dict) and col.get("key") and col.get("label"):
                        label_map[str(col["key"])] = str(col["label"])
                break

    header = (
        f"**{table_title} ({len(rows)}/{total} bản ghi):**"
        if truncated
        else f"**{table_title} ({total} bản ghi):**"
    )
    lines = [header]
    skip_cols = {"id", "tenant_id", "created_at", "updated_at", "deleted_at"}
    for idx, row in enumerate(rows[:20], 1):
        title = (
            row.get("full_name")
            or row.get("name")
            or row.get("title")
            or row.get("subject")
            or row.get("employee_code")
            or row.get("code")
            or row.get("id")
            or f"#{idx}"
        )
        parts: list[str] = []
        for k, v in row.items():
            if k in skip_cols or v in (None, "") or is_sensitive_column(k):
                continue
            if str(v) == str(title) and k in {"full_name", "name", "title", "subject"}:
                continue
            lbl = label_map.get(k, k)
            parts.append(f"{lbl}: {v}")
            if len(parts) >= 5:
                break
        extra = f" — {' | '.join(parts)}" if parts else ""
        lines.append(f"{idx}. **{title}**{extra}")
    if len(rows) > 20:
        lines.append(
            f"_(Hiển thị 20/{len(rows)} bản ghi đã tải; tổng trong hệ thống: {total}.)_"
        )
    return "\n".join(lines)


async def execute_universal_record_read(
    session: Any,
    manifest_parser: Any,
    role_repo: Any,
    ctx: TenantContext,
    action: str,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Đọc bảng dữ liệu bất kỳ của plugin một cách an toàn (RLS, Table-RBAC, NĐ 13/2023)."""
    if session is None or not hasattr(session, "execute"):
        raise ValueError("Thiếu kết nối cơ sở dữ liệu để thực thi đọc dữ liệu.")

    params = dict(params or {})
    split = split_plugin_action(action, manifest_parser=manifest_parser)
    if split is None or manifest_parser is None:
        raise DSLInvalidActionError(f"Action đọc dữ liệu '{action}' không hợp lệ.")
    plugin_code, workflow_id = split
    if workflow_id != VIRTUAL_RECORD_READ_ACTION:
        raise DSLInvalidActionError(f"Action '{action}' không phải lệnh đọc tổng quát.")

    manifest = manifest_parser.parse(plugin_code)
    ui_schema = _load_ui_schema(manifest_parser, plugin_code)
    allowed_tables = _allowed_tables_from_manifest(manifest, ui_schema)
    table = _select_target_table(allowed_tables, ui_schema, params, plugin_code)

    await check_table_read_permission(ctx, role_repo, plugin_code, table, action=action)

    schema = _tenant_schema(ctx.tenant_id)
    if not _IDENT_RE.match(table):
        raise DSLInvalidActionError(f"Tên bảng '{table}' không hợp lệ.")

    await set_session_tenant(session, str(ctx.tenant_id))

    col_sql = text(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = :s AND table_name = :t "
        "ORDER BY ordinal_position ASC"
    )
    if _is_real_sqlalchemy_session(session):
        async with session.begin_nested():
            col_res = await session.execute(col_sql, {"s": schema, "t": table})
    else:
        col_res = await session.execute(col_sql, {"s": schema, "t": table})

    raw_cols: list[str] = []
    for item in col_res.all():
        if isinstance(item, dict):
            cname = str(item.get("column_name") or "").strip()
        else:
            cname = str(item[0] if len(item) > 0 else "").strip()
        if cname:
            raw_cols.append(cname)

    if not raw_cols:
        raise DSLInvalidActionError(
            f"Bảng '{table}' chưa tồn tại trong schema tenant hoặc không có cột nào."
        )

    has_deleted_at = "deleted_at" in raw_cols
    safe_cols = [
        c
        for c in raw_cols
        if _IDENT_RE.match(c)
        and not is_sensitive_column(c)
        and c not in {"tenant_id", "deleted_at"}
    ]
    if not safe_cols:
        raise DSLInvalidActionError(
            f"Bảng '{table}' không có cột an toàn nào được phép đọc."
        )

    where_clause = " WHERE deleted_at IS NULL" if has_deleted_at else ""
    order_clause = ""
    if "created_at" in raw_cols:
        order_clause = ' ORDER BY "created_at" DESC'
    elif "id" in raw_cols:
        order_clause = ' ORDER BY "id" DESC'

    cols_sql = ", ".join(f'"{c}"' for c in safe_cols)
    qt = f'"{schema}"."{table}"'
    count_stmt = text(f"SELECT COUNT(*) FROM {qt}{where_clause}")  # nosec B608
    select_stmt = text(
        f"SELECT {cols_sql} FROM {qt}{where_clause}{order_clause} LIMIT :lim"  # nosec B608
    )

    if _is_real_sqlalchemy_session(session):
        async with session.begin_nested():
            cnt_res = await session.execute(count_stmt)
            total_val = int(cnt_res.scalar() or 0)
            rows_res = await session.execute(select_stmt, {"lim": _MAX_READ_ROWS})
            fetched = [dict(r) for r in rows_res.mappings().all()]
    else:
        cnt_res = await session.execute(count_stmt)
        total_val = int(cnt_res.scalar() or 0)
        rows_res = await session.execute(select_stmt, {"lim": _MAX_READ_ROWS})
        fetched = [dict(r) for r in rows_res.mappings().all()]

    clean_rows = [
        sanitize_record({k: _json_safe(v) for k, v in row.items()}) for row in fetched
    ]
    effective_total = max(total_val, len(clean_rows))
    truncated = effective_total > len(clean_rows)
    md = _build_markdown(table, clean_rows, effective_total, truncated, ui_schema)
    return {
        "plugin": plugin_code,
        "table": table,
        "data": clean_rows,
        "total": effective_total,
        "truncated": truncated,
        "markdown": md,
        "message": (
            f"Đã đọc {len(clean_rows)}/{effective_total} bản ghi từ {table}."
            if clean_rows
            else f"Không có bản ghi nào trong {table}."
        ),
    }
