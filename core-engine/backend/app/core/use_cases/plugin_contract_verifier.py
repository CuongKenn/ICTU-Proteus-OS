# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Kiểm định hợp đồng runtime & kiểm thử SQL Dry-Run cho Plugin và n8n Workflow."""

from __future__ import annotations

import logging
import math
import re
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

_SQL_CONSTRAINT_KEYWORDS = frozenset(
    {
        "constraint",
        "primary",
        "foreign",
        "unique",
        "check",
        "exclude",
        "like",
    }
)

_CREATE_TABLE_HEAD_RE = re.compile(
    r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:[a-zA-Z0-9_]+\.)?\"?([a-zA-Z0-9_]+)\"?\s*\(",
    re.IGNORECASE,
)

_ALTER_ADD_COLUMN_RE = re.compile(
    r"ALTER\s+TABLE\s+(?:IF\s+EXISTS\s+)?(?:[a-zA-Z0-9_]+\.)?\"?([a-zA-Z0-9_]+)\"?\s+"
    r"ADD\s+(?:COLUMN\s+)?(?:IF\s+NOT\s+EXISTS\s+)?\"?([a-zA-Z0-9_]+)\"?",
    re.IGNORECASE,
)

_TENANT_TABLE_RE = re.compile(r"\{\{TENANT_SCHEMA\}\}\.([a-zA-Z0-9_]+)")
_INSERT_COLS_RE = re.compile(
    r"INSERT\s+INTO\s+\{\{TENANT_SCHEMA\}\}\.([a-zA-Z0-9_]+)\s*\(([^)]+)\)",
    re.IGNORECASE,
)
_SELECT_COLS_RE = re.compile(
    r"SELECT\s+(.*?)\s+FROM\s+\{\{TENANT_SCHEMA\}\}\.([a-zA-Z0-9_]+)\b",
    re.IGNORECASE | re.DOTALL,
)
_UPDATE_SET_RE = re.compile(
    r"UPDATE\s+\{\{TENANT_SCHEMA\}\}\.([a-zA-Z0-9_]+)\s+SET\s+(.*?)(?:\bWHERE\b|\bRETURNING\b|;|$)",
    re.IGNORECASE | re.DOTALL,
)
_SIMPLE_IDENT_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")
_DRYRUN_SCHEMA_RE = re.compile(r"^_dryrun_[0-9a-f]{16}$")
_DRYRUN_SP_RE = re.compile(r"^sp_dryrun_[0-9a-f]{12}$")
_DATE_PREFIX_RE = re.compile(r"^\d{4}-\d{2}-\d{2}(?:[T\s].*)?$")


def _strip_sql_comments(sql: str) -> str:
    no_block = re.sub(r"/\*.*?\*/", " ", sql or "", flags=re.DOTALL)
    return re.sub(r"--[^\n]*", " ", no_block)


def _split_top_level_commas(body: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    in_single = False
    in_double = False
    i = 0
    n = len(body)
    while i < n:
        ch = body[i]
        nxt = body[i : i + 2]
        if in_single:
            buf.append(ch)
            if ch == "'" and nxt == "''":
                buf.append(body[i + 1])
                i += 2
                continue
            if ch == "'":
                in_single = False
            i += 1
            continue
        if in_double:
            buf.append(ch)
            if ch == '"':
                in_double = False
            i += 1
            continue
        if ch == "'":
            in_single = True
        elif ch == '"':
            in_double = True
        elif ch == "(":
            depth += 1
        elif ch == ")" and depth > 0:
            depth -= 1
        elif ch == "," and depth == 0:
            item = "".join(buf).strip()
            if item:
                parts.append(item)
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def _find_matching_paren(sql: str, open_idx: int) -> int:
    depth = 1
    in_single = False
    in_double = False
    i = open_idx + 1
    n = len(sql)
    while i < n:
        ch = sql[i]
        nxt = sql[i : i + 2]
        if in_single:
            if ch == "'" and nxt == "''":
                i += 2
                continue
            if ch == "'":
                in_single = False
            i += 1
            continue
        if in_double:
            if ch == '"':
                in_double = False
            i += 1
            continue
        if ch == "'":
            in_single = True
        elif ch == '"':
            in_double = True
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def extract_sql_schema(seed_sql: str) -> dict[str, set[str]]:
    """Trích xuất mapping {table_name: {column_names...}} từ seed SQL."""
    cleaned = _strip_sql_comments(seed_sql)
    tables: dict[str, set[str]] = {}

    for match in _CREATE_TABLE_HEAD_RE.finditer(cleaned):
        table_name = match.group(1).lower()
        open_paren = match.end() - 1
        close_paren = _find_matching_paren(cleaned, open_paren)
        if close_paren == -1:
            continue
        body = cleaned[open_paren + 1 : close_paren]
        cols = tables.setdefault(table_name, set())
        for item in _split_top_level_commas(body):
            tokens = item.split()
            if not tokens:
                continue
            first = tokens[0].strip('"').lower()
            if first in _SQL_CONSTRAINT_KEYWORDS:
                continue
            if _SIMPLE_IDENT_RE.match(first):
                cols.add(first)

    for match in _ALTER_ADD_COLUMN_RE.finditer(cleaned):
        table_name = match.group(1).lower()
        col_name = match.group(2).lower()
        tables.setdefault(table_name, set()).add(col_name)

    return tables


async def dry_run_seed_sql_postgres(
    session: AsyncSession, seed_sql: str
) -> dict[str, set[str]]:
    """Chạy thử seed_sql trên schema tạm trong SAVEPOINT rồi luôn ROLLBACK."""
    from app.core.use_cases.plugin_install import (
        _split_seed_statements_safe,
        _validate_seed_statement,
    )

    statements = _split_seed_statements_safe(seed_sql)
    if not statements:
        raise ValueError("seed_sql không hợp lệ hoặc rỗng.")
    for stmt in statements:
        _validate_seed_statement(stmt)

    tmp_schema = f"_dryrun_{uuid.uuid4().hex[:16]}"
    sp_name = f"sp_dryrun_{uuid.uuid4().hex[:12]}"
    if not _DRYRUN_SCHEMA_RE.match(tmp_schema) or not _DRYRUN_SP_RE.match(sp_name):
        raise ValueError("Không thể khởi tạo tên schema/savepoint kiểm thử.")

    await session.execute(text(f"SAVEPOINT {sp_name}"))  # nosec B608
    try:
        await session.execute(text(f'CREATE SCHEMA "{tmp_schema}"'))  # nosec B608
        await session.execute(
            text(f'SET LOCAL search_path TO "{tmp_schema}", public')  # nosec B608
        )
        await session.execute(text("SET LOCAL statement_timeout TO '5s'"))
        for stmt in statements:
            await session.execute(text(stmt))

        res = await session.execute(
            text(
                "SELECT table_name, column_name FROM information_schema.columns "
                "WHERE table_schema = :schema"
            ),
            {"schema": tmp_schema},
        )
        cols_by_table: dict[str, set[str]] = {}
        for row in res.fetchall():
            if len(row) >= 2 and row[0] and row[1]:
                cols_by_table.setdefault(str(row[0]).lower(), set()).add(
                    str(row[1]).lower()
                )
        return cols_by_table
    except Exception as exc:
        raise ValueError(f"Kiểm thử SQL trên PostgreSQL thất bại: {exc}") from exc
    finally:
        for cleanup_sql in (
            f"ROLLBACK TO SAVEPOINT {sp_name}",
            f"RELEASE SAVEPOINT {sp_name}",
            "SET LOCAL search_path TO public, ag_catalog",
        ):
            try:
                await session.execute(text(cleanup_sql))
            except Exception as cleanup_err:  # noqa: BLE001
                logger.debug(
                    "Dry-run cleanup warning (%s): %s", cleanup_sql, cleanup_err
                )


def _check_postgres_node_sql(
    wf_name: str,
    node_name: str,
    query: str,
    *,
    declared_tables: set[str] | None,
    table_columns: dict[str, set[str]] | None,
    errors: list[str],
) -> None:
    if not query.strip():
        return
    if "users" not in query.lower() and "{{TENANT_SCHEMA}}" not in query:
        errors.append(
            f"{wf_name} [{node_name}]: query Postgres thiếu placeholder '{{{{TENANT_SCHEMA}}}}'"
        )

    referenced_tables = [t.lower() for t in _TENANT_TABLE_RE.findall(query)]
    for tbl in referenced_tables:
        if declared_tables is not None and tbl not in declared_tables:
            errors.append(
                f"{wf_name} [{node_name}]: bảng '{tbl}' chưa khai báo trong database.tables"
            )

    if table_columns is None:
        return

    for ins_m in _INSERT_COLS_RE.finditer(query):
        tbl = ins_m.group(1).lower()
        cols_in_schema = table_columns.get(tbl)
        if not cols_in_schema:
            continue
        for raw_col in ins_m.group(2).split(","):
            col = raw_col.strip().strip('"').lower()
            if col and col not in cols_in_schema:
                errors.append(
                    f"{wf_name} [{node_name}]: INSERT dùng cột '{col}' không tồn tại trong bảng '{tbl}'"
                )

    for sel_m in _SELECT_COLS_RE.finditer(query):
        select_expr = sel_m.group(1).strip()
        tbl = sel_m.group(2).lower()
        cols_in_schema = table_columns.get(tbl)
        if not cols_in_schema or select_expr == "*":
            continue
        for raw_part in _split_top_level_commas(select_expr):
            token = raw_part.strip()
            if not token or token == "*" or "(" in token or ")" in token:
                continue
            token = re.split(r"\s+AS\s+", token, maxsplit=1, flags=re.IGNORECASE)[0]
            col = token.strip().strip('"').lower()
            if _SIMPLE_IDENT_RE.match(col) and col not in cols_in_schema:
                errors.append(
                    f"{wf_name} [{node_name}]: SELECT dùng cột '{col}' không tồn tại trong bảng '{tbl}'"
                )

    for upd_m in _UPDATE_SET_RE.finditer(query):
        tbl = upd_m.group(1).lower()
        cols_in_schema = table_columns.get(tbl)
        if not cols_in_schema:
            continue
        for assign in _split_top_level_commas(upd_m.group(2)):
            if "=" not in assign:
                continue
            lhs = assign.split("=", 1)[0].strip().strip('"').lower()
            if _SIMPLE_IDENT_RE.match(lhs) and lhs not in cols_in_schema:
                errors.append(
                    f"{wf_name} [{node_name}]: UPDATE gán cột '{lhs}' không tồn tại trong bảng '{tbl}'"
                )


def verify_workflow_graph(
    wf_name: str,
    wf_json: dict[str, Any],
    *,
    expected_webhook_path: str | None = None,
    declared_tables: set[str] | None = None,
    table_columns: dict[str, set[str]] | None = None,
    trigger: str | None = None,
) -> list[str]:
    """Kiểm tra đồ thị node/connection, trigger và SQL của một workflow n8n."""
    errors: list[str] = []
    if not isinstance(wf_json, dict):
        return [f"{wf_name}: nội dung workflow phải là JSON object"]

    nodes = wf_json.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        return [f"{wf_name}: workflow phải có danh sách 'nodes' không rỗng"]

    node_names: set[str] = set()
    webhook_paths: list[str] = []
    has_cron_trigger = False

    for idx, node in enumerate(nodes):
        if not isinstance(node, dict):
            errors.append(f"{wf_name}: nodes[{idx}] phải là object")
            continue
        n_name = str(node.get("name") or "").strip()
        n_type = str(node.get("type") or "").strip()
        if not n_name:
            errors.append(f"{wf_name}: nodes[{idx}] thiếu 'name'")
        elif n_name in node_names:
            errors.append(f"{wf_name}: trùng tên node '{n_name}'")
        else:
            node_names.add(n_name)

        if not n_type:
            errors.append(f"{wf_name} [{n_name or idx}]: thiếu 'type'")

        params = node.get("parameters")
        if n_type == "n8n-nodes-base.webhook":
            raw_path = (
                str(params.get("path") or "").strip("/")
                if isinstance(params, dict)
                else ""
            )
            webhook_paths.append(raw_path)

        if "scheduletrigger" in n_type.lower() or "cron" in n_type.lower():
            has_cron_trigger = True

        if n_type == "n8n-nodes-base.postgres" and isinstance(params, dict):
            af = params.get("additionalFields")
            if isinstance(af, dict) and "queryParams" in af:
                errors.append(
                    f"{wf_name} [{n_name}]: dùng 'additionalFields.queryParams' đã lỗi thời (hãy dùng 'options.queryReplacement')"
                )
            query = str(params.get("query") or "")
            _check_postgres_node_sql(
                wf_name,
                n_name or str(idx),
                query,
                declared_tables=declared_tables,
                table_columns=table_columns,
                errors=errors,
            )

    connections = wf_json.get("connections")
    if connections is not None:
        if not isinstance(connections, dict):
            errors.append(f"{wf_name}: 'connections' phải là object")
        else:
            for src_node, conn_types in connections.items():
                if src_node not in node_names:
                    errors.append(
                        f"{wf_name}: connection xuất phát từ node không tồn tại '{src_node}'"
                    )
                    continue
                if not isinstance(conn_types, dict):
                    errors.append(
                        f"{wf_name}: connections['{src_node}'] phải là object"
                    )
                    continue
                for _conn_kind, branches in conn_types.items():
                    if not isinstance(branches, list):
                        continue
                    for branch in branches:
                        if not isinstance(branch, list):
                            continue
                        for edge in branch:
                            if not isinstance(edge, dict):
                                continue
                            tgt = str(edge.get("node") or "").strip()
                            if not tgt or tgt not in node_names:
                                errors.append(
                                    f"{wf_name}: connection từ '{src_node}' trỏ tới node không tồn tại '{tgt}'"
                                )

    if trigger == "webhook":
        if not webhook_paths:
            errors.append(
                f"{wf_name}: trigger='webhook' nhưng thiếu node 'n8n-nodes-base.webhook'"
            )
        elif expected_webhook_path:
            exp_clean = expected_webhook_path.strip("/")
            if exp_clean not in webhook_paths:
                errors.append(
                    f"{wf_name}: webhook node path {webhook_paths} không khớp manifest webhook_path '{exp_clean}'"
                )
    elif trigger == "cron" and not has_cron_trigger:
        errors.append(
            f"{wf_name}: trigger='cron' nhưng thiếu node scheduleTrigger/cron"
        )

    return errors


def verify_runtime_plugin_contracts(
    *,
    code_name: str,
    raw_manifest: dict[str, Any],
    seed_sql: str,
    ui_schema: dict[str, Any],
    workflow_files: dict[str, dict[str, Any]],
    actual_db_columns: dict[str, set[str]] | None = None,
) -> list[str]:
    """Đối chiếu chéo manifest, SQL schema, ui_schema, ngsi, process và workflow JSON."""
    errors: list[str] = []
    sql_schema = (
        actual_db_columns
        if actual_db_columns is not None
        else extract_sql_schema(seed_sql)
    )
    db_cfg = raw_manifest.get("database") or {}
    raw_tables = db_cfg.get("tables") if isinstance(db_cfg, dict) else []
    declared_tables = {
        str(t).strip().lower()
        for t in (raw_tables or [])
        if isinstance(t, str) and t.strip()
    }

    for tbl in sorted(declared_tables):
        if tbl not in sql_schema:
            errors.append(
                f"[{code_name}] Bảng '{tbl}' trong manifest.database.tables không tồn tại trong seed_sql"
            )

    for idx, tab in enumerate(ui_schema.get("tabs") or []):
        if not isinstance(tab, dict):
            continue
        tbl = str(tab.get("table") or "").strip().lower()
        if not tbl:
            errors.append(f"[{code_name}] ui_schema.tabs[{idx}] thiếu 'table'")
            continue
        if declared_tables and tbl not in declared_tables:
            errors.append(
                f"[{code_name}] ui_schema.tabs[{idx}].table '{tbl}' chưa khai báo trong database.tables"
            )
        if tbl not in sql_schema:
            errors.append(
                f"[{code_name}] ui_schema.tabs[{idx}].table '{tbl}' chưa được CREATE TABLE trong seed_sql"
            )
            continue
        cols_in_sql = sql_schema[tbl]
        status_field = str(tab.get("status_field") or "status").strip().lower()
        if status_field and status_field not in cols_in_sql:
            errors.append(
                f"[{code_name}] status_field '{status_field}' của bảng '{tbl}' không tồn tại trong seed_sql"
            )
        for col in tab.get("columns") or []:
            if not isinstance(col, dict):
                continue
            key = str(col.get("key") or "").strip().lower()
            if key and key not in cols_in_sql:
                errors.append(
                    f"[{code_name}] Cột UI '{key}' (tab '{tab.get('id') or idx}') không tồn tại trong bảng '{tbl}' của seed_sql"
                )

    ngsi_cfg = raw_manifest.get("ngsi")
    if isinstance(ngsi_cfg, dict):
        for e_idx, ent in enumerate(ngsi_cfg.get("entities") or []):
            if not isinstance(ent, dict):
                continue
            tbl = str(ent.get("table") or "").strip().lower()
            if tbl and tbl not in sql_schema:
                errors.append(
                    f"[{code_name}] ngsi.entities[{e_idx}].table '{tbl}' không tồn tại trong seed_sql"
                )
                continue
            for attr in ent.get("attributes") or []:
                if not isinstance(attr, dict):
                    continue
                col = str(attr.get("column") or "").strip().lower()
                if col and tbl in sql_schema and col not in sql_schema[tbl]:
                    errors.append(
                        f"[{code_name}] ngsi.entities[{e_idx}] cột '{col}' không tồn tại trong bảng '{tbl}'"
                    )

    process_cfg = raw_manifest.get("process")
    if isinstance(process_cfg, dict):
        for p_idx, p_ent in enumerate(process_cfg.get("entities") or []):
            if not isinstance(p_ent, dict):
                continue
            tbl = str(p_ent.get("table") or "").strip().lower()
            if tbl and tbl not in sql_schema:
                errors.append(
                    f"[{code_name}] process.entities[{p_idx}].table '{tbl}' không tồn tại trong seed_sql"
                )
                continue
            cols_in_sql = sql_schema.get(tbl, set())
            st_field = str(p_ent.get("status_field") or "status").strip().lower()
            if st_field and st_field not in cols_in_sql:
                errors.append(
                    f"[{code_name}] process.entities[{p_idx}] status_field '{st_field}' không tồn tại trong '{tbl}'"
                )
            for tr in p_ent.get("transitions") or []:
                if not isinstance(tr, dict):
                    continue
                req_fields: list[str] = list(tr.get("required_fields") or [])
                guard = tr.get("guard")
                if isinstance(guard, dict):
                    req_fields.extend(guard.get("required_fields") or [])
                    req_fields.extend(guard.get("non_empty_fields") or [])
                for rf in req_fields:
                    rf_clean = str(rf or "").strip().lower()
                    if rf_clean and rf_clean not in cols_in_sql:
                        errors.append(
                            f"[{code_name}] process.entities[{p_idx}] required_field '{rf_clean}' không tồn tại trong '{tbl}'"
                        )

    for w_idx, wf in enumerate(raw_manifest.get("workflows") or []):
        if not isinstance(wf, dict):
            continue
        wf_rel = str(wf.get("file") or "").strip()
        if not wf_rel:
            errors.append(f"[{code_name}] workflows[{w_idx}] thiếu 'file'")
            continue
        wf_json = workflow_files.get(wf_rel)
        if wf_json is None:
            errors.append(
                f"[{code_name}] workflows[{w_idx}] thiếu nội dung JSON cho '{wf_rel}'"
            )
            continue
        errors.extend(
            verify_workflow_graph(
                wf_rel,
                wf_json,
                expected_webhook_path=wf.get("webhook_path"),
                declared_tables=declared_tables or None,
                table_columns=sql_schema or None,
                trigger=wf.get("trigger"),
            )
        )

    return errors


def assert_runtime_plugin_contracts(
    *,
    code_name: str,
    raw_manifest: dict[str, Any],
    seed_sql: str,
    ui_schema: dict[str, Any],
    workflow_files: dict[str, dict[str, Any]],
    actual_db_columns: dict[str, set[str]] | None = None,
) -> None:
    """Raise ValueError nếu kiểm định hợp đồng runtime phát hiện bất kỳ lỗi nào."""
    errors = verify_runtime_plugin_contracts(
        code_name=code_name,
        raw_manifest=raw_manifest,
        seed_sql=seed_sql,
        ui_schema=ui_schema,
        workflow_files=workflow_files,
        actual_db_columns=actual_db_columns,
    )
    if errors:
        raise ValueError(
            "Kiểm định hợp đồng plugin thất bại:\n"
            + "\n".join(f"  - {err}" for err in errors)
        )


def _tab_slug(tab: dict[str, Any], idx: int) -> str:
    raw = str(tab.get("id") or f"tab_{idx + 1}")
    cleaned = re.sub(r"[^a-z0-9_]+", "_", raw.lower()).strip("_")
    return cleaned or f"tab_{idx + 1}"


def _resolve_target_tab(
    action: str, tabs: list[dict[str, Any]]
) -> dict[str, Any] | None:
    if not tabs:
        return None
    action_lower = action.lower()
    if action_lower.endswith("_status_update"):
        return tabs[0]
    for idx, tab in enumerate(tabs):
        if not isinstance(tab, dict):
            continue
        slug = _tab_slug(tab, idx)
        if f"_{slug}_" in action_lower or action_lower.endswith(f"_{slug}"):
            return tab
    if action_lower.endswith("_items_sync"):
        return tabs[0]
    return None


def validate_action_payload_against_ui_schema(
    action: str,
    payload: dict[str, Any],
    ui_schema: dict[str, Any] | None,
) -> list[str]:
    """Kiểm tra kiểu dữ liệu input (number, date, enum status) dựa trên ui_schema.json."""
    if not isinstance(ui_schema, dict) or not isinstance(payload, dict):
        return []
    tabs = [t for t in (ui_schema.get("tabs") or []) if isinstance(t, dict)]
    if not tabs:
        return []

    action_lower = (action or "").strip().lower()
    if action_lower.endswith("_read"):
        return []

    fields: dict[str, Any] = dict(payload)
    nested = payload.get("parameters")
    if isinstance(nested, dict):
        fields.update(nested)

    target_tab = _resolve_target_tab(action_lower, tabs)
    if target_tab is None:
        return []

    errors: list[str] = []
    status_field = str(target_tab.get("status_field") or "status")
    allowed_statuses = {
        str(s.get("value")).strip()
        for s in (target_tab.get("statuses") or [])
        if isinstance(s, dict) and s.get("value")
    }

    if action_lower.endswith("_status_update"):
        candidate_status = (
            fields.get(status_field)
            if fields.get(status_field) not in (None, "")
            else (
                fields.get("status")
                if fields.get("status") not in (None, "")
                else fields.get("new_status")
            )
        )
        if (
            candidate_status not in (None, "")
            and allowed_statuses
            and str(candidate_status).strip() not in allowed_statuses
        ):
            errors.append(
                f"Trạng thái '{candidate_status}' không hợp lệ "
                f"(cho phép: {', '.join(sorted(allowed_statuses))})"
            )
        return errors

    if not (action_lower.endswith("_create") or action_lower.endswith("_items_sync")):
        return []

    for col in target_tab.get("columns") or []:
        if not isinstance(col, dict):
            continue
        key = str(col.get("key") or "").strip()
        if not key or key not in fields:
            continue
        val = fields.get(key)
        if val is None or val == "":
            continue
        label = str(col.get("label") or key)
        ftype = str(col.get("type") or "text").lower()

        if ftype == "number":
            if isinstance(val, bool):
                errors.append(f"Trường '{label}' ({key}) phải là số hợp lệ")
                continue
            if isinstance(val, int | float):
                if not math.isfinite(float(val)):
                    errors.append(f"Trường '{label}' ({key}) phải là số hữu hạn")
                continue
            if isinstance(val, str):
                try:
                    parsed = float(val.strip())
                    if not math.isfinite(parsed):
                        errors.append(f"Trường '{label}' ({key}) phải là số hữu hạn")
                except ValueError:
                    errors.append(f"Trường '{label}' ({key}) phải là số hợp lệ")
            else:
                errors.append(f"Trường '{label}' ({key}) phải là số hợp lệ")

        elif ftype == "date":
            if not isinstance(val, str) or not _DATE_PREFIX_RE.match(val.strip()):
                errors.append(
                    f"Trường '{label}' ({key}) phải đúng định dạng ngày YYYY-MM-DD"
                )
                continue
            try:
                datetime.strptime(val.strip()[:10], "%Y-%m-%d")
            except ValueError:
                errors.append(
                    f"Trường '{label}' ({key}) chứa ngày không tồn tại ({val.strip()[:10]})"
                )

        if (
            key == status_field
            and allowed_statuses
            and str(val).strip() not in allowed_statuses
        ):
            errors.append(
                f"Trường '{label}' ({key}) có giá trị '{val}' không hợp lệ "
                f"(cho phép: {', '.join(sorted(allowed_statuses))})"
            )

    return errors
