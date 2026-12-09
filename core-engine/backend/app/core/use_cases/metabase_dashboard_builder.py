# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Universal Metabase Dashboard Builder cho mọi phân hệ (Built-in & AI Studio)."""

from __future__ import annotations

import inspect
import re
from typing import Any

from app.core.use_cases.universal_read_bridge import (
    is_secret_table,
    is_sensitive_column,
)

_IDENT_RE = re.compile(r"^[a-z][a-z0-9_]{0,62}$")

_GROUP_CANDIDATES: tuple[str, ...] = (
    "department_name",
    "department",
    "category",
    "category_name",
    "partner_type",
    "type",
    "stage",
    "priority",
    "source",
    "location",
    "level",
    "role",
)

_SUM_CANDIDATES: tuple[str, ...] = (
    "total_amount",
    "amount",
    "contract_value",
    "value",
    "estimated_cost",
    "budget",
    "allocated_amount",
    "spent_amount",
    "quantity",
    "available_qty",
    "gia_tri",
    "so_luong",
)


def _safe_ident(value: Any) -> str:
    s = str(value or "").strip()
    return s if _IDENT_RE.match(s) else ""


def _native_card(
    *,
    name: str,
    display: str,
    query: str,
    has_tenant_tag: bool,
    visualization_settings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    template_tags: dict[str, Any] = {}
    if has_tenant_tag:
        template_tags["tenant_id"] = {
            "id": "tenant_id",
            "name": "tenant_id",
            "display-name": "Tenant ID",
            "type": "text",
            "required": False,
        }
    return {
        "name": name,
        "display": display,
        "dataset_query": {
            "type": "native",
            "native": {
                "query": query,
                "template-tags": template_tags,
            },
        },
        "visualization_settings": visualization_settings or {},
    }


def _normalize_sources(
    tabs: list[dict[str, Any]] | None,
    tables_columns: dict[str, list[str]] | None,
) -> list[dict[str, Any]]:
    sources: list[dict[str, Any]] = []
    seen: set[str] = set()

    if isinstance(tabs, list):
        for idx, tab in enumerate(tabs):
            if not isinstance(tab, dict):
                continue
            tbl = _safe_ident(tab.get("table"))
            if not tbl or tbl in seen or is_secret_table(tbl):
                continue
            seen.add(tbl)
            cols = [
                _safe_ident(c.get("key"))
                for c in (tab.get("columns") or [])
                if isinstance(c, dict) and _safe_ident(c.get("key"))
            ]
            # Gắn metadata chuẩn hệ thống nếu UI schema có khai báo soft_delete / tenant
            col_set = list(dict.fromkeys(cols))
            if bool(tab.get("soft_delete")) and "deleted_at" not in col_set:
                col_set.append("deleted_at")
            if "created_at" not in col_set:
                col_set.append("created_at")
            if isinstance(tables_columns, dict) and tbl in tables_columns:
                for db_col in tables_columns[tbl]:
                    c_ident = _safe_ident(db_col)
                    if c_ident and c_ident not in col_set:
                        col_set.append(c_ident)
            sources.append(
                {
                    "table": tbl,
                    "label": str(tab.get("label") or tbl),
                    "columns": [c for c in col_set if not is_sensitive_column(c)],
                }
            )

    if isinstance(tables_columns, dict):
        for raw_tbl, raw_cols in tables_columns.items():
            tbl = _safe_ident(raw_tbl)
            if not tbl or tbl in seen or is_secret_table(tbl):
                continue
            seen.add(tbl)
            safe_cols = [
                _safe_ident(c)
                for c in (raw_cols or [])
                if _safe_ident(c) and not is_sensitive_column(str(c))
            ]
            sources.append(
                {
                    "table": tbl,
                    "label": tbl.replace("_", " ").title(),
                    "columns": list(dict.fromkeys(safe_cols)),
                }
            )

    return sources


def _build_cards_for_source(
    source: dict[str, Any],
    *,
    tenant_schema: str,
    include_group_or_sum: bool = True,
) -> list[dict[str, Any]]:
    """Sinh bộ card BI (KPI, phân bổ trạng thái, xu hướng thời gian, danh mục) cho 1 bảng."""
    tbl = source["table"]
    label = source["label"]
    col_set = set(source["columns"])
    has_tenant_col = "tenant_id" in col_set
    has_deleted_col = "deleted_at" in col_set

    where_parts: list[str] = []
    if has_tenant_col:
        where_parts.append("tenant_id::text = {{tenant_id}}")
    if has_deleted_col:
        where_parts.append("deleted_at IS NULL")
    where_sql = f" WHERE {' AND '.join(where_parts)}" if where_parts else ""

    source_cards: list[dict[str, Any]] = [
        _native_card(
            name=f"Tổng số {label}",
            display="scalar",
            query=f"SELECT COUNT(*) AS total_count FROM {tenant_schema}.{tbl}{where_sql};",
            has_tenant_tag=has_tenant_col,
        )
    ]

    if "status" in col_set:
        source_cards.append(
            _native_card(
                name=f"{label} theo trạng thái",
                display="pie",
                query=(
                    f"SELECT COALESCE(status::text, 'N/A') AS status, COUNT(*) AS count "
                    f"FROM {tenant_schema}.{tbl}{where_sql} "
                    f"GROUP BY COALESCE(status::text, 'N/A') ORDER BY count DESC;"
                ),
                has_tenant_tag=has_tenant_col,
            )
        )

    time_col = next(
        (
            c
            for c in (
                "created_at",
                "start_date",
                "effective_date",
                "request_date",
                "log_time",
            )
            if c in col_set
        ),
        None,
    )
    if time_col:
        time_where_parts = list(where_parts) + [f"{time_col} IS NOT NULL"]
        time_where = f" WHERE {' AND '.join(time_where_parts)}"
        source_cards.append(
            _native_card(
                name=f"Xu hướng {label} theo thời gian",
                display="line",
                query=(
                    f"SELECT date_trunc('day', {time_col}) AS period, COUNT(*) AS total "
                    f"FROM {tenant_schema}.{tbl}{time_where} "
                    f"GROUP BY period ORDER BY period;"
                ),
                has_tenant_tag=has_tenant_col,
                visualization_settings={
                    "graph.x_axis.title_text": "Thời gian",
                    "graph.y_axis.title_text": "Số lượng",
                },
            )
        )

    if include_group_or_sum:
        group_col = next(
            (
                c
                for c in _GROUP_CANDIDATES
                if c in col_set and not is_sensitive_column(c)
            ),
            None,
        )
        sum_col = next(
            (c for c in _SUM_CANDIDATES if c in col_set and not is_sensitive_column(c)),
            None,
        )
        if group_col:
            agg_expr = (
                f"COUNT(*) AS count, COALESCE(SUM({sum_col}), 0) AS total_{sum_col}"
                if sum_col
                else "COUNT(*) AS count"
            )
            source_cards.append(
                _native_card(
                    name=f"{label} theo {group_col.replace('_', ' ')}",
                    display="bar",
                    query=(
                        f"SELECT COALESCE({group_col}::text, 'Khác') AS group_name, {agg_expr} "
                        f"FROM {tenant_schema}.{tbl}{where_sql} "
                        f"GROUP BY COALESCE({group_col}::text, 'Khác') "
                        f"ORDER BY count DESC LIMIT 12;"
                    ),
                    has_tenant_tag=has_tenant_col,
                )
            )
        elif sum_col:
            source_cards.append(
                _native_card(
                    name=f"Tổng {sum_col.replace('_', ' ')} — {label}",
                    display="scalar",
                    query=(
                        f"SELECT COALESCE(SUM({sum_col}), 0) AS total_value "
                        f"FROM {tenant_schema}.{tbl}{where_sql};"
                    ),
                    has_tenant_tag=has_tenant_col,
                )
            )

    return source_cards


def build_default_metabase_dashboard(
    *,
    plugin_code: str,
    display_name: str,
    tenant_schema: str = "{{TENANT_SCHEMA}}",
    tabs: list[dict[str, Any]] | None = None,
    tables_columns: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    """Sinh cấu trúc Metabase Dashboard JSON chuẩn cho mọi phân hệ (Built-in & Studio).

    - Tuân thủ NĐ 13/2023: loại trừ bảng SECRET và toàn bộ cột thuộc PROHIBITED_NGSI_COLUMNS.
    - Tôn trọng xóa mềm: thêm `deleted_at IS NULL` khi bảng có cột `deleted_at`.
    - Khóa tham số `tenant_id` (`tenant_id::text = {{tenant_id}}`) khi bảng có cột `tenant_id`.
    - Sinh biểu đồ cho cả bảng chính (tabs[0]) lẫn bảng giao dịch thứ 2 (tabs[1], nếu có).
    """
    title_base = str(display_name or plugin_code).strip() or plugin_code
    sources = _normalize_sources(tabs, tables_columns)
    cards: list[dict[str, Any]] = []

    if sources:
        cards.extend(
            _build_cards_for_source(
                sources[0],
                tenant_schema=tenant_schema,
                include_group_or_sum=True,
            )
        )
        if len(sources) > 1:
            sec_cards = _build_cards_for_source(
                sources[1],
                tenant_schema=tenant_schema,
                include_group_or_sum=("status" not in set(sources[1]["columns"])),
            )
            cards.extend(sec_cards)

    return {
        "name": f"{title_base} — Tổng quan BI",
        "description": f"Biểu đồ tổng quan phân hệ {title_base}",
        "collection": plugin_code,
        "parameters": [
            {
                "id": "tenant_id",
                "name": "Tenant ID",
                "slug": "tenant_id",
                "type": "string/=",
            }
        ],
        "cards": cards,
    }


async def import_dashboard_with_tenant(
    metabase_adapter: Any,
    dashboard_json: dict[str, Any],
    *,
    tenant_id: str | None = None,
) -> str | None:
    """Gọi `import_dashboard` tương thích ngược và chặn lưu chuỗi rác `skipped-metabase-dashboard`."""
    fn = metabase_adapter.import_dashboard
    accepted_kwargs = False
    try:
        sig = inspect.signature(fn)
        accepted_kwargs = "tenant_id" in sig.parameters or any(
            p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
        )
    except (TypeError, ValueError):
        accepted_kwargs = False

    if accepted_kwargs and tenant_id is not None:
        raw_id = await fn(dashboard_json, tenant_id=tenant_id)
    else:
        raw_id = await fn(dashboard_json)

    did = str(raw_id or "").strip()
    if not did or did == "skipped-metabase-dashboard":
        return None
    return did
