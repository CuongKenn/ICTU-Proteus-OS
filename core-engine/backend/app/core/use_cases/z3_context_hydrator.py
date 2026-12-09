# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Nạp dữ liệu thực tế đa phân hệ trước khi Z3 SMT Solver chứng minh bất biến."""

from __future__ import annotations

import json
import re
import uuid
from datetime import date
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

_IDENT_RE = re.compile(r"^[a-z][a-z0-9_]{0,62}$")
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
    "passengers",
    "quantity",
    "qty",
)
_CAPACITY_COLS: tuple[str, ...] = (
    "room_capacity",
    "capacity",
    "max_capacity",
    "max_seats",
    "seats",
    "available_seats",
)
_STOCK_COLS: tuple[str, ...] = (
    "available_qty",
    "stock_qty",
    "stock",
    "remaining_qty",
    "remaining_stock",
    "available_copies",
    "copies",
    "max_quantity",
    "remaining_quota",
    "quota_limit",
    "quantity",
)
_BUDGET_COLS: tuple[str, ...] = (
    "remaining_budget",
    "available_budget",
    "budget",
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


async def _hydrate_meeting(
    session: AsyncSession,
    schema: str,
    params: dict[str, Any],
) -> dict[str, Any]:
    raw_input = str(params.get("raw_input") or "")
    folded_raw = _fold_text(raw_input)

    if params.get("attendees") is None and params.get("participant_count") is None:
        m = _ATTENDEES_RE.search(raw_input)
        if m:
            params["attendees"] = int(m.group(1))

    if params.get("room_capacity") is not None or params.get("capacity") is not None:
        return {}

    try:
        sql_rooms = text(
            f"SELECT id, name, capacity FROM {schema}.meeting_rooms "  # nosec B608
            f"WHERE COALESCE(is_active, true) = true LIMIT 100"
        )
        if _is_real_sqlalchemy_session(session):
            async with session.begin_nested():
                res = await session.execute(sql_rooms)
                rooms = [dict(r) for r in res.mappings().all()]
        else:
            res = await session.execute(sql_rooms)
            rooms = [dict(r) for r in res.mappings().all()]
    except Exception:
        return {}

    if not rooms:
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
        return {}
    cap = _num_or_none(matched.get("capacity"))
    if cap is None:
        return {}
    params["room_capacity"] = cap
    if not params.get("room_name") and matched.get("name"):
        params["room_name"] = str(matched["name"])
    return {
        "domain": "meeting",
        "target_label": str(matched.get("name") or "Phòng họp"),
    }


async def _hydrate_finance_budget(
    session: AsyncSession,
    schema: str,
    params: dict[str, Any],
) -> dict[str, Any]:
    if params.get("remaining_budget") is not None:
        return {}
    has_amount = any(
        params.get(k) is not None
        for k in ("amount", "total_amount", "estimated_amount", "estimated_cost")
    )
    if not has_amount:
        return {}

    try:
        sql_budgets = text(
            f"SELECT category, month, allocated_amount, spent_amount "  # nosec B608
            f"FROM {schema}.finance_budgets LIMIT 100"
        )
        if _is_real_sqlalchemy_session(session):
            async with session.begin_nested():
                res = await session.execute(sql_budgets)
                rows = [dict(r) for r in res.mappings().all()]
        else:
            res = await session.execute(sql_budgets)
            rows = [dict(r) for r in res.mappings().all()]
    except Exception:
        return {}

    if not rows:
        return {}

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
        return {}
    alloc = _num_or_none(matched.get("allocated_amount"))
    spent = _num_or_none(matched.get("spent_amount")) or 0
    if alloc is None:
        return {}
    rem = max(0.0, float(alloc) - float(spent))
    rem_clean: int | float = int(rem) if rem.is_integer() else round(rem, 2)
    params["remaining_budget"] = rem_clean
    return {
        "domain": "finance",
        "target_label": str(matched.get("category") or "Ngân sách"),
    }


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


async def _hydrate_studio_catalog_cap(
    session: AsyncSession,
    schema: str,
    action: str,
    params: dict[str, Any],
    manifest_parser: Any,
) -> dict[str, Any]:
    if manifest_parser is None:
        return {}
    split = split_plugin_action(action, manifest_parser=manifest_parser)
    if split is None:
        return {}
    plugin_code, workflow_id = split
    if plugin_code in {"hr-module", "meeting-module"}:
        return {}
    if workflow_id == VIRTUAL_RECORD_UPDATE_ACTION or workflow_id.endswith(
        "_status_update"
    ):
        return {}

    tabs = _load_studio_tabs(manifest_parser, plugin_code)
    if not tabs:
        return {}

    req_qty = _extract_consume_quantity(params)
    raw_input = str(params.get("raw_input") or "")
    # Trên plugin 1 tab (danh mục duy nhất), tránh chặn nhầm khi nhập/mua thêm hàng vào kho
    has_consume_verb = bool(
        _CONSUME_VERB_RE.search(raw_input)
        if len(tabs) > 1
        else _STRICT_CONSUME_VERB_RE.search(raw_input)
    )

    # Xác định xem command có nhắm tới tab thứ cấp (phiếu mượn / đơn hàng / đặt chỗ)
    # hoặc có động từ tiêu thụ/đặt chỗ rõ ràng không, để tránh chặn khi cập nhật/nhập kho chính.
    primary_tab_table = str(tabs[0].get("table") or "")
    target_tab = next(
        (t for t in tabs if str(t.get("id") or "").lower() in workflow_id.lower()),
        None,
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
        )
    )
    if req_qty is None:
        return {}
    if not (is_secondary_tab or has_consume_verb or explicit_consume_key):
        return {}

    all_cap_cols = _CAPACITY_COLS + _STOCK_COLS + _BUDGET_COLS
    for tab in tabs:
        tbl = str(tab.get("table") or "").strip()
        if not tbl or not _IDENT_RE.match(tbl):
            continue
        if (
            target_tab is not None
            and tbl == str(target_tab.get("table") or "")
            and len(tabs) > 1
        ):
            # Nếu đang tạo ở tab giao dịch, không tra chính tab giao dịch đó làm catalog
            continue
        col_keys = [
            str(c.get("key") or "")
            for c in (tab.get("columns") or [])
            if isinstance(c, dict) and c.get("key")
        ]
        id_cols = [c for c in _IDENTITY_COLS if c in col_keys]
        cap_col = next((c for c in all_cap_cols if c in col_keys), None)
        if not id_cols or not cap_col:
            continue

        try:
            sql_tbl = text(f'SELECT * FROM "{schema}"."{tbl}" LIMIT 200')  # nosec B608
            if _is_real_sqlalchemy_session(session):
                async with session.begin_nested():
                    res = await session.execute(sql_tbl)
                    rows = [dict(r) for r in res.mappings().all()]
            else:
                res = await session.execute(sql_tbl)
                rows = [dict(r) for r in res.mappings().all()]
        except Exception:
            continue

        matched_row = _match_catalog_row(rows, id_cols, params)
        if matched_row is None:
            continue
        cap_val = _num_or_none(matched_row.get(cap_col))
        if cap_val is None:
            continue

        target_name = str(
            next((matched_row.get(c) for c in id_cols if matched_row.get(c)), tbl)
        )
        if cap_col in _CAPACITY_COLS:
            params["capacity"] = cap_val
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
            params["remaining_budget"] = cap_val
        else:
            params["available_qty"] = cap_val
            if not any(params.get(k) is not None for k in _STOCK_REQUEST_KEYS):
                params["requested_qty"] = req_qty
        return {"domain": "studio", "target_label": target_name, "cap_col": cap_col}

    return {}


async def hydrate_z3_parameters(
    session: AsyncSession,
    tenant_id: Any,
    action: str,
    params: dict[str, Any],
    *,
    user_email: str | None = None,
    manifest_parser: Any = None,
) -> dict[str, Any]:
    """Nạp ngữ cảnh DB thực tế cho HR, Meeting, Finance và mọi plugin AI Studio."""
    if not isinstance(params, dict) or not isinstance(action, str) or not action:
        return {}
    if _is_read_or_cancel_action(action, params):
        return {}

    try:
        tenant_uuid = uuid.UUID(str(tenant_id))
        schema = _tenant_schema(tenant_uuid)
    except Exception:
        return {}

    if action in {
        "hr.wf_leave_request",
        "hr.leave_requests.create",
        "hr.leave_requests.approve",
    }:
        info = await lookup_employee_leave_balance(
            session,
            tenant_uuid,
            params,
            user_email=user_email,
        )
        if not isinstance(info, dict):
            return {}
        params["remaining_leave_balance"] = info["annual_leave_balance"]
        if (
            params.get("duration_days") is None
            and params.get("days") is None
            and info.get("duration_days") is not None
        ):
            params["duration_days"] = info["duration_days"]
        if not params.get("employee_name") and info.get("employee_name"):
            params["employee_name"] = info["employee_name"]
        return {"domain": "hr", "target_label": str(info.get("employee_name") or "")}

    try:
        if _is_real_sqlalchemy_session(session):
            async with session.begin_nested():
                await _set_tenant_rls(session, tenant_uuid)
        else:
            await _set_tenant_rls(session, tenant_uuid)
    except Exception:
        return {}

    if action.startswith("meeting."):
        return await _hydrate_meeting(session, schema, params)

    if action.startswith(("finance.", "procurement.")):
        meta = await _hydrate_finance_budget(session, schema, params)
        if meta:
            return meta

    return await _hydrate_studio_catalog_cap(
        session, schema, action, params, manifest_parser
    )
