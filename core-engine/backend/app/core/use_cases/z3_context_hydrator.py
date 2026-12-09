# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Nạp dữ liệu thực tế đa phân hệ trước khi Z3 SMT Solver chứng minh bất biến."""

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
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.use_cases.action_catalog import (
    VIRTUAL_RECORD_UPDATE_ACTION,
    split_plugin_action,
)
from app.core.use_cases.hr_ai_bridge import (
    _fold_text,
    _set_tenant_rls,
    _tenant_schema,
    lookup_employee_leave_balance,
)
from app.core.use_cases.universal_read_bridge import (
    is_sensitive_column,
    sanitize_record,
)

logger = logging.getLogger(__name__)

_IDENT_RE = re.compile(r"^[a-z][a-z0-9_]{0,62}$")
_HR_LEAVE_ACTIONS: frozenset[str] = frozenset(
    {
        "hr.wf_leave_request",
        "hr.leave_requests.create",
        "hr.leave_requests.approve",
        "hr.leave_requests.batch_approve",
    }
)
_CANCEL_OR_REJECT_STATES: frozenset[str] = frozenset(
    {"REJECTED", "CANCELLED", "CANCELED", "VOID", "DELETED"}
)
_ATTENDEES_RE = re.compile(
    r"\b(\d+)\s*(?:người|nguoi|khách|khach|thành\s*viên|thanh\s*vien|"
    r"học\s*viên|hoc\s*vien|đại\s*biểu|dai\s*bieu|participants?|attendees?|people)\b",
    re.IGNORECASE,
)
_CONSUME_VERB_RE = re.compile(
    r"\b(?:mượn|muon|thuê|thue|đặt|dat|xuất|xuat|cấp|cap|mua|đăng\s*ký|dang\s*ky|"
    r"giữ\s*chỗ|giu\s*cho|cần|can|lấy|lay|rút|rut|xin|borrow|book|order|reserve|issue)\b",
    re.IGNORECASE,
)
_STRICT_CONSUME_VERB_RE = re.compile(
    r"\b(?:mượn|muon|thuê|thue|xuất|xuat|cấp|cap|đăng\s*ký|dang\s*ky|"
    r"giữ\s*chỗ|giu\s*cho|rút|rut|borrow|book|reserve|issue)\b",
    re.IGNORECASE,
)
_STOCK_REQUEST_KEYS: tuple[str, ...] = (
    "requested_qty",
    "borrow_qty",
    "order_qty",
    "issue_qty",
    "copies_requested",
    "seats_requested",
    "enrolled_count",
    "so_luong",
    "so_luong_muon",
    "so_luong_xuat",
    "so_luong_yeu_cau",
    "quantity",
    "qty",
    "count",
)


def _is_real_sqlalchemy_session(session: Any) -> bool:
    return session is not None and type(session).__module__.startswith("sqlalchemy")


_CONSUME_QTY_RE = re.compile(
    r"(?:mượn|muon|thuê|thue|đặt|dat|xuất|xuat|cấp|cap|mua|đăng\s*ký|dang\s*ky|"
    r"giữ\s*chỗ|giu\s*cho|cần|can|lấy|lay|rút|rut|borrow|book|order|reserve|issue)"
    r"\s+(?:thêm\s+|khoảng\s+|tổng\s+)?(\d+)\b",
    re.IGNORECASE,
)
_UNIT_QTY_RE = re.compile(
    r"\b(\d+)\s*(?:cuốn|cuon|quyển|quyen|sách|sach|bản|ban|cái|cai|chiếc|chiec|"
    r"máy|may|bộ|bo|phần|phan|suất|suat|chỗ|cho|ghế|ghe|vé|ve|người|nguoi|"
    r"học\s*viên|hoc\s*vien|lít|lit|kg|thùng|thung|hộp|hop)\b",
    re.IGNORECASE,
)

_IDENTITY_COLS: tuple[str, ...] = (
    "name",
    "title",
    "book_title",
    "item_name",
    "course_name",
    "room_name",
    "vehicle_name",
    "product_name",
    "code",
    "isbn",
    "sku",
)
_REQ_PARAM_KEYS: tuple[str, ...] = (
    "requested_qty",
    "borrow_qty",
    "order_qty",
    "issue_qty",
    "copies_requested",
    "seats_requested",
    "enrolled_count",
    "attendees",
    "participant_count",
    "attendee_count",
    "guest_count",
    "passengers",
    "so_luong",
    "so_luong_muon",
    "so_luong_xuat",
    "so_luong_yeu_cau",
    "quantity",
    "qty",
    "count",
)
_CAPACITY_COLS: tuple[str, ...] = (
    "room_capacity",
    "capacity",
    "max_capacity",
    "max_seats",
    "max_enrollments",
    "available_slots",
    "seats",
    "available_seats",
    "suc_chua",
    "so_cho",
    "so_cho_toi_da",
)
_STOCK_COLS: tuple[str, ...] = (
    "available_qty",
    "available_stock",
    "stock_qty",
    "stock",
    "remaining_qty",
    "remaining_stock",
    "available_copies",
    "copies",
    "max_quantity",
    "remaining_quota",
    "quota_limit",
    "so_luong_ton",
    "ton_kho",
    "so_luong_con_lai",
    "han_muc",
    "quantity",
)
_BUDGET_COLS: tuple[str, ...] = (
    "remaining_budget",
    "available_budget",
    "budget_remaining",
    "ngan_sach_con_lai",
    "han_muc_con_lai",
    "han_muc_chi",
    "allocated_amount",
    "budget",
)
_BUDGET_REQUEST_KEYS: tuple[str, ...] = (
    "amount",
    "total_amount",
    "estimated_amount",
    "estimated_cost",
    "budget_amount",
    "cost",
    "gia_tri",
    "so_tien",
)


def _num_or_none(value: Any) -> int | float | None:
    if isinstance(value, bool) or value is None:
        return None
    if not isinstance(value, int | float | Decimal):
        try:
            f = float(value)
        except (TypeError, ValueError):
            return None
    else:
        f = float(value)
    return int(f) if f.is_integer() else f


def _extract_consume_quantity(params: dict[str, Any]) -> int | float | None:
    for k in _REQ_PARAM_KEYS:
        val = _num_or_none(params.get(k))
        if val is not None:
            return val
    raw_input = str(params.get("raw_input") or "")
    if not raw_input:
        return None
    for pat in (_CONSUME_QTY_RE, _UNIT_QTY_RE):
        m = pat.search(raw_input)
        if m:
            try:
                return int(m.group(1))
            except ValueError:
                continue
    return None


def _is_read_or_cancel_action(action: str, params: dict[str, Any]) -> bool:
    op = str(params.get("operation") or "").strip().lower()
    if op in {
        "read",
        "list",
        "get",
        "search",
        "check",
        "summary",
        "report",
        "delete",
        "cancel",
        "reject",
        "rejected",
    }:
        return True
    tail = action.rsplit(".", 1)[-1].lower()
    return tail.endswith(
        (
            "_read",
            "_list",
            "_get",
            "_search",
            "_check",
            "_balance",
            "_summary",
            "_report",
            "_stats",
            "_export",
            "_delete",
            "_cancel",
            "_reject",
        )
    )


def _normalize_scalar(value: Any) -> Any:
    if isinstance(value, Decimal):
        f = float(value)
        return int(f) if f.is_integer() else f
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def _normalize_db_row(row: dict[str, Any]) -> dict[str, Any]:
    return {k: _normalize_scalar(v) for k, v in row.items()}


async def _exec_rows(
    session: AsyncSession,
    sql: Any,
    bind: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    if _is_real_sqlalchemy_session(session):
        async with session.begin_nested():
            res = await session.execute(sql, bind or {})
            return [dict(r) for r in res.mappings().all()]
    res = await session.execute(sql, bind or {})
    return [dict(r) for r in res.mappings().all()]


def _is_cancel_or_reject_status(params: dict[str, Any]) -> bool:
    raw_updates = (
        params.get("updates") if isinstance(params.get("updates"), dict) else {}
    )
    target_status = (
        str(
            raw_updates.get("status")
            or params.get("new_status")
            or params.get("status")
            or ""
        )
        .strip()
        .upper()
    )
    return target_status in _CANCEL_OR_REJECT_STATES


async def _hydrate_meeting(
    session: AsyncSession,
    schema: str,
    params: dict[str, Any],
    *,
    action: str = "",
) -> dict[str, Any]:
    raw_input = str(params.get("raw_input") or "")
    folded_raw = _fold_text(raw_input)

    if params.get("attendees") is None and params.get("participant_count") is None:
        m = _ATTENDEES_RE.search(raw_input)
        if m:
            params["attendees"] = int(m.group(1))

    if params.get("room_capacity") is not None or params.get("capacity") is not None:
        return {"domain": "meeting", "plugin_code": "meeting-module"}

    tail = action.rsplit(".", 1)[-1].lower()
    is_room_catalog_op = (
        tail.startswith("rooms.") or str(params.get("table") or "") == "meeting_rooms"
    )
    needs_room_check = (not is_room_catalog_op) and (
        "booking" in action.lower()
        or "book" in tail
        or params.get("attendees") is not None
        or params.get("participant_count") is not None
        or params.get("room_id") is not None
        or params.get("room_name") is not None
        or params.get("room") is not None
    )

    try:
        sql_rooms = text(
            f"SELECT id, name, capacity FROM {schema}.meeting_rooms "  # nosec B608
            f"WHERE COALESCE(is_active, true) = true LIMIT 100"
        )
        rooms = [
            r
            for r in await _exec_rows(session, sql_rooms)
            if r.get("deleted_at") is None
        ]
    except Exception as exc:
        logger.warning("Không truy vấn được meeting_rooms cho Z3: %s", exc)
        if needs_room_check:
            return {
                "domain": "meeting",
                "plugin_code": "meeting-module",
                "_z3_hydration_error": "db_error",
                "_z3_missing_context": True,
                "message": "Không thể truy vấn danh sách phòng họp từ cơ sở dữ liệu để kiểm tra sức chứa.",
            }
        return {}

    if not rooms:
        if needs_room_check:
            return {
                "domain": "meeting",
                "plugin_code": "meeting-module",
                "_z3_hydration_error": "room_not_found",
                "_z3_missing_context": True,
                "message": "Hệ thống chưa có phòng họp khả dụng để kiểm tra sức chứa trước khi đặt phòng.",
            }
        return {}

    matched: dict[str, Any] | None = None
    room_id_hint = str(params.get("room_id") or "").strip()
    if room_id_hint:
        matched = next(
            (r for r in rooms if str(r.get("id") or "") == room_id_hint), None
        )

    if matched is None:
        room_hint = _fold_text(
            str(
                params.get("room_name")
                or params.get("room")
                or params.get("name")
                or ""
            )
        )
        if room_hint:
            for r in rooms:
                rn = _fold_text(str(r.get("name") or ""))
                if rn and (room_hint == rn or room_hint in rn or rn in room_hint):
                    matched = r
                    break

    if matched is None and folded_raw:
        by_len = sorted(
            rooms, key=lambda r: len(str(r.get("name") or "")), reverse=True
        )
        for r in by_len:
            rn = _fold_text(str(r.get("name") or ""))
            if rn and rn in folded_raw:
                matched = r
                break

    if matched is None:
        if needs_room_check:
            return {
                "domain": "meeting",
                "plugin_code": "meeting-module",
                "_z3_hydration_error": "room_not_found",
                "_z3_missing_context": True,
                "message": "Không tìm thấy phòng họp phù hợp trong hệ thống để kiểm tra sức chứa. Vui lòng nêu rõ tên hoặc mã phòng họp.",
            }
        return {}
    cap = _num_or_none(matched.get("capacity"))
    if cap is None:
        if needs_room_check:
            return {
                "domain": "meeting",
                "plugin_code": "meeting-module",
                "_z3_hydration_error": "missing_capacity",
                "_z3_missing_context": True,
                "message": f"Phòng họp '{matched.get('name') or ''}' chưa có thông tin sức chứa để kiểm chứng Z3.",
            }
        return {}
    params["room_capacity"] = cap
    if not params.get("room_name") and matched.get("name"):
        params["room_name"] = str(matched["name"])
    return {
        "domain": "meeting",
        "plugin_code": "meeting-module",
        "target_label": str(matched.get("name") or "Phòng họp"),
    }


async def _hydrate_finance_budget(
    session: AsyncSession,
    schema: str,
    params: dict[str, Any],
) -> dict[str, Any]:
    if params.get("remaining_budget") is not None:
        return {"domain": "finance"}
    has_amount = any(
        _num_or_none(params.get(k)) is not None for k in _BUDGET_REQUEST_KEYS
    )
    if not has_amount:
        return {}

    try:
        sql_budgets = text(
            f"SELECT category, month, allocated_amount, spent_amount "  # nosec B608
            f"FROM {schema}.finance_budgets LIMIT 100"
        )
        rows = [
            r
            for r in await _exec_rows(session, sql_budgets)
            if r.get("deleted_at") is None
        ]
    except Exception as exc:
        logger.warning("Không truy vấn được finance_budgets cho Z3: %s", exc)
        return {
            "domain": "finance",
            "_z3_hydration_error": "db_error",
            "_z3_missing_context": True,
            "message": "Không thể truy vấn ngân sách từ cơ sở dữ liệu Tài chính để kiểm tra hạn mức chi.",
        }

    if not rows:
        return {
            "domain": "finance",
            "_z3_hydration_error": "budget_not_found",
            "_z3_missing_context": True,
            "message": "Chưa có dữ liệu ngân sách để kiểm tra hạn mức chi tiêu.",
        }

    cat_hint = _fold_text(str(params.get("category") or ""))
    raw_folded = _fold_text(str(params.get("raw_input") or ""))
    month_hint = str(params.get("month") or date.today().strftime("%Y-%m")).strip()

    matched: dict[str, Any] | None = None
    if cat_hint:
        for r in rows:
            rc = _fold_text(str(r.get("category") or ""))
            if rc and (rc == cat_hint or cat_hint in rc or rc in cat_hint):
                matched = r
                break
    if matched is None and raw_folded:
        for r in rows:
            rc = _fold_text(str(r.get("category") or ""))
            if rc and rc in raw_folded:
                matched = r
                break
    if matched is None and not cat_hint:
        month_rows = [r for r in rows if str(r.get("month") or "") == month_hint]
        if len(month_rows) == 1:
            matched = month_rows[0]
        elif len(rows) == 1:
            matched = rows[0]

    if matched is None:
        return {
            "domain": "finance",
            "_z3_hydration_error": "budget_not_found",
            "_z3_missing_context": True,
            "message": "Không tìm thấy hạng mục ngân sách tương ứng để kiểm tra hạn mức chi (vui lòng nêu rõ hạng mục ngân sách).",
        }
    alloc = _num_or_none(matched.get("allocated_amount"))
    spent = _num_or_none(matched.get("spent_amount")) or 0
    if alloc is None:
        return {
            "domain": "finance",
            "_z3_hydration_error": "missing_budget",
            "_z3_missing_context": True,
            "message": "Hạng mục ngân sách chưa khai báo định mức allocated_amount hợp lệ.",
        }
    rem = max(0.0, float(alloc) - float(spent))
    rem_clean: int | float = int(rem) if rem.is_integer() else round(rem, 2)
    params["remaining_budget"] = rem_clean
    return {
        "domain": "finance",
        "target_label": str(matched.get("category") or "Ngân sách"),
    }


async def _introspect_table_columns(
    session: AsyncSession,
    schema: str,
    table: str,
) -> list[str]:
    if not _IDENT_RE.match(table):
        return []
    try:
        sql = text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = :schema AND table_name = :tbl "
            "ORDER BY ordinal_position LIMIT 200"
        )
        rows = await _exec_rows(session, sql, {"schema": schema, "tbl": table})
        return [
            str(r["column_name"])
            for r in rows
            if isinstance(r.get("column_name"), str)
            and _IDENT_RE.match(str(r["column_name"]))
        ]
    except (StopIteration, Exception):
        return []


def _get_manifest_safe(manifest_parser: Any, plugin_code: str) -> Any:
    if manifest_parser is None:
        return None
    if hasattr(manifest_parser, "parse"):
        try:
            return manifest_parser.parse(plugin_code)
        except Exception:
            pass
    if hasattr(manifest_parser, "get_manifest"):
        try:
            return manifest_parser.get_manifest(plugin_code)
        except Exception:
            pass
    return None


async def _discover_plugin_tables_and_columns(
    session: AsyncSession,
    schema: str,
    manifest_parser: Any,
    plugin_code: str,
) -> list[dict[str, Any]]:
    tabs = _load_studio_tabs(manifest_parser, plugin_code)
    known_tables: set[str] = set()
    discovered: list[dict[str, Any]] = []
    for tab in tabs:
        tbl = str(tab.get("table") or "").strip()
        if not tbl or not _IDENT_RE.match(tbl):
            continue
        known_tables.add(tbl)
        cols = [
            c
            for c in (tab.get("columns") or [])
            if isinstance(c, dict) and c.get("key")
        ]
        if not cols:
            col_names = await _introspect_table_columns(session, schema, tbl)
            cols = [{"key": cn} for cn in col_names]
        discovered.append(
            {"id": str(tab.get("id") or tbl), "table": tbl, "columns": cols}
        )

    manifest = _get_manifest_safe(manifest_parser, plugin_code)
    db_cfg = getattr(manifest, "database", None) if manifest is not None else None
    manifest_tables = getattr(db_cfg, "tables", None) or []
    for raw_tbl in manifest_tables:
        tbl = str(raw_tbl or "").strip()
        if not tbl or not _IDENT_RE.match(tbl) or tbl in known_tables:
            continue
        col_names = await _introspect_table_columns(session, schema, tbl)
        if not col_names:
            continue
        known_tables.add(tbl)
        discovered.append(
            {
                "id": tbl,
                "table": tbl,
                "columns": [{"key": cn} for cn in col_names],
            }
        )
    return discovered


def _match_identity_columns(col_keys: list[str]) -> list[str]:
    id_cols = [c for c in _IDENTITY_COLS if c in col_keys]
    if id_cols:
        return id_cols
    return [
        c
        for c in col_keys
        if c.endswith(("_name", "_title", "_code", "_label"))
        and not is_sensitive_column(c)
    ]


def _load_studio_tabs(manifest_parser: Any, plugin_code: str) -> list[dict[str, Any]]:
    if manifest_parser is None or not hasattr(manifest_parser, "resolve_plugin_dir"):
        return []
    try:
        pdir = manifest_parser.resolve_plugin_dir(plugin_code)
    except Exception:
        return []
    if pdir is None:
        return []
    ui_file = Path(pdir) / "ui_schema.json"
    if not ui_file.is_file():
        return []
    try:
        data = json.loads(ui_file.read_text(encoding="utf-8-sig"))
        tabs = data.get("tabs")
        return (
            [t for t in tabs if isinstance(t, dict)] if isinstance(tabs, list) else []
        )
    except Exception:
        return []


def _match_catalog_row(
    rows: list[dict[str, Any]],
    id_cols: list[str],
    params: dict[str, Any],
) -> dict[str, Any] | None:
    if not rows or not id_cols:
        return None
    hints = [
        _fold_text(str(params.get(k) or ""))
        for k in (
            "book_title",
            "item_name",
            "course_name",
            "room_name",
            "vehicle_name",
            "product_name",
            "target_name",
            "record_name",
            "name",
            "title",
            "code",
            "isbn",
            "sku",
        )
        if params.get(k)
    ]
    hints = [h for h in hints if h]
    for hint in hints:
        for row in rows:
            for col in id_cols:
                cell = _fold_text(str(row.get(col) or ""))
                if cell and (cell == hint or hint in cell or cell in hint):
                    return row

    raw_folded = _fold_text(str(params.get("raw_input") or ""))
    if raw_folded:
        candidates: list[tuple[int, dict[str, Any]]] = []
        for row in rows:
            for col in id_cols:
                cell = _fold_text(str(row.get(col) or ""))
                if cell and len(cell) >= 2 and cell in raw_folded:
                    candidates.append((len(cell), row))
        if candidates:
            candidates.sort(key=lambda item: item[0], reverse=True)
            return candidates[0][1]
    return None


async def _fetch_pending_reserved_qty(
    session: AsyncSession,
    schema: str,
    tabs: list[dict[str, Any]],
    catalog_table: str,
    matched_row: dict[str, Any],
    *,
    exclude_record_id: Any = None,
) -> float:
    """Trừ bớt số lượng đang giữ chỗ (PENDING/PENDING_APPROVAL) ở bảng giao dịch anh em."""
    item_id = matched_row.get("id")
    if item_id is None:
        return 0.0
    total_reserved = 0.0
    for tab in tabs:
        tx_tbl = str(tab.get("table") or "").strip()
        if not tx_tbl or tx_tbl == catalog_table or not _IDENT_RE.match(tx_tbl):
            continue
        col_keys = [
            str(c.get("key") or "")
            for c in (tab.get("columns") or [])
            if isinstance(c, dict) and c.get("key")
        ]
        if "status" not in col_keys:
            continue
        fk_col = next(
            (
                c
                for c in col_keys
                if c.endswith("_id")
                and c
                not in {
                    "id",
                    "tenant_id",
                    "employee_id",
                    "user_id",
                    "requester_id",
                    "created_by",
                }
            ),
            None,
        )
        qty_col = next((c for c in _REQ_PARAM_KEYS if c in col_keys), None)
        if not fk_col or not qty_col:
            continue
        try:
            excl_sql = " AND id <> :excl_id" if exclude_record_id is not None else ""
            del_sql = " AND deleted_at IS NULL" if "deleted_at" in col_keys else ""
            sql = text(
                f'SELECT COALESCE(SUM("{qty_col}"), 0) AS reserved '  # nosec B608
                f'FROM "{schema}"."{tx_tbl}" '
                f'WHERE "{fk_col}" = :item_id '
                f"AND status IN ('PENDING_APPROVAL', 'PENDING'){excl_sql}{del_sql}"
            )
            bind: dict[str, Any] = {"item_id": item_id}
            if exclude_record_id is not None:
                bind["excl_id"] = exclude_record_id
            rows = await _exec_rows(session, sql, bind)
            if rows and rows[0].get("reserved") is not None:
                total_reserved += max(0.0, float(rows[0]["reserved"]))
        except (StopIteration, Exception):
            continue
    return total_reserved


async def _hydrate_studio_catalog_cap(
    session: AsyncSession,
    schema: str,
    action: str,
    params: dict[str, Any],
    manifest_parser: Any,
    *,
    transaction_table: str | None = None,
) -> dict[str, Any]:
    if manifest_parser is None:
        return {}
    split = split_plugin_action(action, manifest_parser=manifest_parser)
    if split is None:
        return {}
    plugin_code, workflow_id = split
    if plugin_code in {"hr-module", "meeting-module"}:
        return {}

    tabs = await _discover_plugin_tables_and_columns(
        session, schema, manifest_parser, plugin_code
    )
    if not tabs:
        return {}

    req_qty = _extract_consume_quantity(params)
    raw_input = str(params.get("raw_input") or "")
    has_consume_verb = bool(
        _CONSUME_VERB_RE.search(raw_input)
        if len(tabs) > 1
        else _STRICT_CONSUME_VERB_RE.search(raw_input)
    )

    primary_tab_table = str(tabs[0].get("table") or "")
    target_tab = (
        next((t for t in tabs if str(t.get("table") or "") == transaction_table), None)
        if transaction_table
        else next(
            (t for t in tabs if str(t.get("id") or "").lower() in workflow_id.lower()),
            None,
        )
    )
    is_secondary_tab = (
        target_tab is not None
        and str(target_tab.get("table") or "") != primary_tab_table
    )
    explicit_consume_key = any(
        params.get(k) is not None
        for k in (
            "requested_qty",
            "borrow_qty",
            "order_qty",
            "issue_qty",
            "copies_requested",
            "seats_requested",
            "enrolled_count",
            "attendees",
            "participant_count",
            "passengers",
            "so_luong_muon",
            "so_luong_xuat",
            "so_luong_yeu_cau",
        )
    )
    if req_qty is None:
        return {}
    if not (is_secondary_tab or has_consume_verb or explicit_consume_key):
        return {}

    strict_consume = (
        is_secondary_tab
        or explicit_consume_key
        or bool(_STRICT_CONSUME_VERB_RE.search(raw_input))
    )
    all_cap_cols = _CAPACITY_COLS + _STOCK_COLS + _BUDGET_COLS
    had_candidate_cap_table = False
    had_db_error = False
    exclude_record_id = (
        params.get("record_id") or params.get("request_id") or params.get("id")
    )

    for tab in tabs:
        tbl = str(tab.get("table") or "").strip()
        if not tbl or not _IDENT_RE.match(tbl):
            continue
        if (
            target_tab is not None
            and tbl == str(target_tab.get("table") or "")
            and len(tabs) > 1
        ):
            continue
        col_keys = [
            str(c.get("key") or "")
            for c in (tab.get("columns") or [])
            if isinstance(c, dict) and c.get("key")
        ]
        id_cols = _match_identity_columns(col_keys)
        cap_col = next((c for c in all_cap_cols if c in col_keys), None)
        if not id_cols or not cap_col:
            continue
        had_candidate_cap_table = True

        try:
            sql_tbl = text(f'SELECT * FROM "{schema}"."{tbl}" LIMIT 200')  # nosec B608
            rows = [
                r
                for r in await _exec_rows(session, sql_tbl)
                if r.get("deleted_at") is None
            ]
        except Exception as exc:
            had_db_error = True
            logger.warning(
                "Không truy vấn được catalog %s.%s cho Z3: %s", schema, tbl, exc
            )
            continue

        matched_row = _match_catalog_row(rows, id_cols, params)
        if matched_row is None:
            continue
        cap_val = _num_or_none(matched_row.get(cap_col))
        if cap_val is None:
            continue

        reserved = await _fetch_pending_reserved_qty(
            session,
            schema,
            tabs,
            tbl,
            matched_row,
            exclude_record_id=exclude_record_id,
        )
        eff_val_f = max(0.0, float(cap_val) - reserved)
        eff_val: int | float = (
            int(eff_val_f) if eff_val_f.is_integer() else round(eff_val_f, 2)
        )

        target_name = str(
            next((matched_row.get(c) for c in id_cols if matched_row.get(c)), tbl)
        )
        if cap_col in _CAPACITY_COLS:
            params["capacity"] = eff_val
            if not any(
                params.get(k) is not None
                for k in (
                    "attendees",
                    "participant_count",
                    "passengers",
                    "seats_requested",
                )
            ):
                params["seats_requested"] = req_qty
        elif cap_col in _BUDGET_COLS:
            params["remaining_budget"] = eff_val
        else:
            params["available_qty"] = eff_val
            if not any(params.get(k) is not None for k in _STOCK_REQUEST_KEYS):
                params["requested_qty"] = req_qty
        return {
            "domain": "studio",
            "plugin_code": plugin_code,
            "target_label": target_name,
            "cap_col": cap_col,
        }

    if strict_consume and (had_db_error or had_candidate_cap_table):
        return {
            "domain": "studio",
            "plugin_code": plugin_code,
            "_z3_hydration_error": "db_error" if had_db_error else "target_not_found",
            "_z3_missing_context": True,
            "message": (
                f"Không thể truy vấn tồn kho/hạn mức trong phân hệ '{plugin_code}' để kiểm chứng Z3."
                if had_db_error
                else f"Không tìm thấy đối tượng/mặt hàng phù hợp trong phân hệ '{plugin_code}' để kiểm tra tồn kho/sức chứa. Vui lòng nêu rõ tên hoặc mã."
            ),
        }

    return {}


async def _hydrate_hr_leave(
    session: AsyncSession,
    tenant_uuid: uuid.UUID,
    params: dict[str, Any],
    *,
    user_email: str | None = None,
    action: str = "",
) -> dict[str, Any]:
    lookup_params = params
    if (
        action.endswith(("approve", "batch_approve"))
        and not str(params.get("operation") or "").strip()
    ):
        lookup_params = {**params, "operation": "approve"}
    info = await lookup_employee_leave_balance(
        session,
        tenant_uuid,
        lookup_params,
        user_email=user_email,
        return_errors=True,
    )
    if info is None:
        return {}
    if "_error" in info:
        return {
            "domain": "hr",
            "plugin_code": "hr-module",
            "target_table": "hr_leave_requests",
            "_z3_hydration_error": info["_error"],
            "_z3_missing_context": True,
            "message": info.get("message")
            or "Không thể xác minh quỹ phép nhân sự từ cơ sở dữ liệu HR.",
        }
    params["remaining_leave_balance"] = info["annual_leave_balance"]
    if info.get("duration_days") is not None:
        cur_days = _num_or_none(params.get("duration_days") or params.get("days"))
        if cur_days is None or int(info["duration_days"]) > int(cur_days):
            params["duration_days"] = info["duration_days"]
    if not params.get("employee_name") and info.get("employee_name"):
        params["employee_name"] = info["employee_name"]
    return {
        "domain": "hr",
        "plugin_code": "hr-module",
        "target_table": "hr_leave_requests",
        "target_label": str(info.get("employee_name") or ""),
    }


def _resolve_update_table(
    plugin_code: str,
    workflow_id: str,
    params: dict[str, Any],
    manifest: Any,
    tabs: list[dict[str, Any]],
) -> str | None:
    explicit = str(params.get("table") or "").strip()
    if explicit and _IDENT_RE.match(explicit):
        return explicit

    if "." in workflow_id:
        candidate = workflow_id.split(".", 1)[0].strip()
        prefix = plugin_code.removesuffix("-module").replace("-", "_")
        db_tables = list(
            getattr(getattr(manifest, "database", None), "tables", None) or []
        )
        prefixed = f"{prefix}_{candidate}"
        if prefixed in db_tables:
            return prefixed
        if candidate in db_tables:
            return candidate
        for tab in tabs:
            t_tbl = str(tab.get("table") or "")
            if t_tbl in {prefixed, candidate} or str(tab.get("id") or "") == candidate:
                return t_tbl

    proc = getattr(manifest, "process", None) if manifest is not None else None
    entities = getattr(proc, "entities", None) or ([] if proc is None else [proc])
    full_action = (
        f"{plugin_code.removesuffix('-module').replace('-', '_')}.{workflow_id}"
    )
    for ent in entities:
        if ent is None or not getattr(ent, "table", None):
            continue
        for tr in getattr(ent, "transitions", None) or []:
            if getattr(tr, "action", None) in {workflow_id, full_action}:
                return str(ent.table)
    return None


def _is_update_workflow(workflow_id: str, params: dict[str, Any]) -> bool:
    if workflow_id == VIRTUAL_RECORD_UPDATE_ACTION or workflow_id.endswith(
        "_status_update"
    ):
        return True
    if str(params.get("operation") or "").strip().lower() == "update":
        return True
    tail = workflow_id.rsplit(".", 1)[-1].lower()
    return tail in {"update", "edit", "patch", "approve", "status", "batch_approve"}


async def _hydrate_existing_record_for_update(
    session: AsyncSession,
    schema: str,
    tenant_uuid: uuid.UUID,
    action: str,
    params: dict[str, Any],
    *,
    user_email: str | None = None,
    manifest_parser: Any = None,
) -> dict[str, Any]:
    split = split_plugin_action(action, manifest_parser=manifest_parser)
    if split is None:
        return {}
    plugin_code, workflow_id = split
    if not _is_update_workflow(workflow_id, params):
        return {}

    manifest = _get_manifest_safe(manifest_parser, plugin_code)
    tabs = _load_studio_tabs(manifest_parser, plugin_code)
    target_table = _resolve_update_table(
        plugin_code, workflow_id, params, manifest, tabs
    )
    record_id = params.get("record_id") or params.get("request_id") or params.get("id")
    raw_updates = (
        params.get("updates") if isinstance(params.get("updates"), dict) else {}
    )

    meta: dict[str, Any] = {
        "domain": "update",
        "plugin_code": plugin_code,
        "target_table": target_table,
    }

    if target_table and _IDENT_RE.match(target_table):
        allowed_tables = {
            str(t)
            for t in (
                getattr(getattr(manifest, "database", None), "tables", None) or []
            )
            if t
        }
        allowed_tables.update(
            str(t.get("table") or "")
            for t in tabs
            if isinstance(t, dict) and t.get("table")
        )
        if allowed_tables and target_table not in allowed_tables:
            return {
                **meta,
                "_z3_hydration_error": "invalid_table",
                "_z3_missing_context": True,
                "message": f"Bảng '{target_table}' không thuộc phạm vi phân hệ '{plugin_code}'.",
            }

        if record_id is not None and str(record_id).strip():
            bind_id: Any = str(record_id).strip()
            try:
                bind_id = uuid.UUID(bind_id)
            except ValueError:
                pass
            try:
                sql = text(
                    f'SELECT * FROM "{schema}"."{target_table}" '  # nosec B608
                    f"WHERE id = :rid LIMIT 1"
                )
                rows = await _exec_rows(session, sql, {"rid": bind_id})
            except Exception as exc:
                logger.warning(
                    "Không nạp được bản ghi %s.%s(%s) cho Z3: %s",
                    schema,
                    target_table,
                    record_id,
                    exc,
                )
                return {
                    **meta,
                    "_z3_hydration_error": "db_error",
                    "_z3_missing_context": True,
                    "message": f"Không thể truy vấn bản ghi hiện tại từ '{target_table}' để kiểm chứng ràng buộc.",
                }

            if not rows:
                return {
                    **meta,
                    "_z3_hydration_error": "record_not_found",
                    "_z3_missing_context": True,
                    "message": f"Không tìm thấy bản ghi cần cập nhật trong '{target_table}'.",
                }
            raw_row = rows[0]
            if raw_row.get("deleted_at") is not None:
                return {
                    **meta,
                    "_z3_hydration_error": "record_deleted",
                    "_z3_missing_context": True,
                    "message": f"Bản ghi trong '{target_table}' đã bị xóa, không thể cập nhật.",
                }
            clean_existing = sanitize_record(_normalize_db_row(raw_row))
            meta["existing_record"] = clean_existing

            merged_fields = {**clean_existing, **raw_updates}
            for k, v in merged_fields.items():
                if (
                    k == "updates"
                    or not _IDENT_RE.match(str(k))
                    or is_sensitive_column(str(k))
                ):
                    continue
                if k in raw_updates or params.get(k) is None:
                    if v is not None:
                        params[k] = _normalize_scalar(v)

    if _is_cancel_or_reject_status(params):
        return meta

    if target_table == "hr_leave_requests":
        hr_meta = await _hydrate_hr_leave(
            session, tenant_uuid, params, user_email=user_email
        )
        return {**meta, **hr_meta}

    if action.startswith(("finance.", "procurement.")):
        fin_meta = await _hydrate_finance_budget(session, schema, params)
        if fin_meta:
            return {**meta, **fin_meta}

    if action.startswith("meeting."):
        mtg_meta = await _hydrate_meeting(session, schema, params, action=action)
        if mtg_meta:
            return {**meta, **mtg_meta}

    if _extract_consume_quantity(params) is not None:
        cap_meta = await _hydrate_studio_catalog_cap(
            session,
            schema,
            action,
            params,
            manifest_parser,
            transaction_table=target_table,
        )
        if cap_meta:
            return {**meta, **cap_meta}

    return meta


async def hydrate_z3_parameters(
    session: AsyncSession,
    tenant_id: Any,
    action: str,
    params: dict[str, Any],
    *,
    user_email: str | None = None,
    manifest_parser: Any = None,
) -> dict[str, Any]:
    """Nạp ngữ cảnh DB thực tế (Fail-Closed) cho HR, Meeting, Finance và mọi plugin Built-in/Studio."""
    if not isinstance(params, dict) or not isinstance(action, str) or not action:
        return {}
    if _is_read_or_cancel_action(action, params):
        return {}

    try:
        tenant_uuid = uuid.UUID(str(tenant_id))
        schema = _tenant_schema(tenant_uuid)
    except Exception:
        return {
            "_z3_hydration_error": "invalid_tenant",
            "_z3_missing_context": True,
            "message": "Thiếu định danh tenant hợp lệ để kiểm chứng dữ liệu Z3.",
        }

    if action in _HR_LEAVE_ACTIONS:
        return await _hydrate_hr_leave(
            session, tenant_uuid, params, user_email=user_email, action=action
        )

    try:
        if _is_real_sqlalchemy_session(session):
            async with session.begin_nested():
                await _set_tenant_rls(session, tenant_uuid)
        else:
            await _set_tenant_rls(session, tenant_uuid)
    except Exception as exc:
        logger.warning("Không thiết lập được tenant RLS cho Z3 hydrator: %s", exc)
        return {
            "_z3_hydration_error": "rls_error",
            "_z3_missing_context": True,
            "message": "Không thể thiết lập ngữ cảnh bảo mật dữ liệu (RLS) để kiểm chứng Z3.",
        }

    update_meta = await _hydrate_existing_record_for_update(
        session,
        schema,
        tenant_uuid,
        action,
        params,
        user_email=user_email,
        manifest_parser=manifest_parser,
    )
    if update_meta:
        return update_meta

    if action.startswith("meeting."):
        return await _hydrate_meeting(session, schema, params, action=action)

    if action.startswith(("finance.", "procurement.")):
        meta = await _hydrate_finance_budget(session, schema, params)
        if meta:
            return meta

    return await _hydrate_studio_catalog_cap(
        session, schema, action, params, manifest_parser
    )
