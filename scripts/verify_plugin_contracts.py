#!/usr/bin/env python3
# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Kiểm định hợp đồng tĩnh cho toàn bộ Plugin dưới `plugins/*`:
1. Không chứa UTF-8 BOM và parse JSON/YAML hợp lệ cho manifest.yaml, workflows/*.json, dashboards/*.json.
2. Đường dẫn tham chiếu trong manifest.yaml (seed_file, workflows[].file, dashboards[].file)
   tồn tại và không vượt khỏi thư mục plugin (anti path-traversal).
3. database.tables và các cột ngsi.entities trong manifest.yaml được định nghĩa đầy đủ ở CẢ HAI nơi độc lập:
   - db/seed_data.sql (cài mới / fresh install)
   - tập hợp lũy kế migrations/*.sql có version <= manifest.version (nâng cấp / upgrade), và không có file
     migration nào mang version lớn hơn manifest.version (#885).
4. workflows[].webhook_path (nếu có) khớp với node n8n-nodes-base.webhook trong file workflow tương ứng.
5. event_subscriptions tham chiếu đúng source_plugin tồn tại dưới `plugins/` và mọi event_type đăng ký đều
   được khai báo trong event_publications (hoặc events_published) của source_plugin (#885).
6. Cả 9 plugins đều khai báo khối `ngsi.entities` hợp lệ, `table` nằm trong `database.tables`,
   cột `column` khớp thực tế trong SQL và tuyệt đối không chứa cột cấm PII/nhạy cảm (#871, #887).
7. Hợp đồng Poka-Yoke (`process` + `sla`): bắt buộc cho toàn bộ 9 plugin chính thức và `_template`,
   đồng thời kiểm định tính hợp lệ của `states`, `transitions`, cột SQL `required_fields`/`non_empty_fields`,
   `allowed_roles`, `action`, `no_open_children` và ràng buộc SLA (`response_hours <= resolve_hours`, `escalate_to_role`).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import yaml

CREATE_TABLE_RE = re.compile(
    r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:[a-zA-Z0-9_]+\.)?\"?([a-zA-Z0-9_]+)\"?",
    re.IGNORECASE,
)

CREATE_TABLE_BLOCK_RE = re.compile(
    r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:[a-zA-Z0-9_]+\.)?\"?([a-zA-Z0-9_]+)\"?\s*\((.*?)\)\s*;",
    re.IGNORECASE | re.DOTALL,
)

ALTER_ADD_COLUMN_RE = re.compile(
    r"ALTER\s+TABLE\s+(?:IF\s+EXISTS\s+)?(?:[a-zA-Z0-9_]+\.)?\"?([a-zA-Z0-9_]+)\"?\s+"
    r"ADD\s+(?:COLUMN\s+)?(?:IF\s+NOT\s+EXISTS\s+)?\"?([a-zA-Z0-9_]+)\"?",
    re.IGNORECASE,
)

MIGRATION_FILE_RE = re.compile(r"^V(\d+\.\d+\.\d+)__.+\.sql$")

SQL_CONSTRAINT_KEYWORDS = frozenset(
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

PROHIBITED_NGSI_COLUMNS = frozenset(
    {
        "cccd",
        "cmnd",
        "citizen_id",
        "national_id",
        "salary",
        "base_salary",
        "net_salary",
        "gross_salary",
        "bonus",
        "allowance",
        "deduction",
        "tax",
        "tax_code",
        "bank_account",
        "bank_name",
        "password",
        "password_hash",
        "secret",
        "token",
        "api_key",
        "ssn",
        "dob",
        "date_of_birth",
        "phone",
        "personal_email",
        "address_detail",
        "medical_record",
        "fingerprint",
        "biometric",
        "id_card_number",
        "credit_card_info",
        "access_pin_code",
    }
)

EXPECTED_OFFICIAL_PLUGINS = frozenset(
    {
        "asset-module",
        "crm-module",
        "document-module",
        "finance-module",
        "hr-module",
        "it-helpdesk-module",
        "meeting-module",
        "procurement-module",
        "project-module",
    }
)

POKA_YOKE_REQUIRED_PLUGINS = EXPECTED_OFFICIAL_PLUGINS | {"_template"}

GLOBAL_ADMIN_ROLES = frozenset({"tenant_admin", "superadmin"})


def _is_positive_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0


def _verify_sql_column_exists(
    *,
    errors: list[str],
    plugin_name: str,
    context_label: str,
    table_name: str,
    col_name: str,
    has_valid_seed: bool,
    seed_file: str | None,
    seed_table_columns: dict[str, set[str]],
    has_migrations: bool,
    manifest_ver_str: str,
    mig_table_columns: dict[str, set[str]],
) -> None:
    if has_valid_seed and col_name.lower() not in seed_table_columns.get(
        table_name, set()
    ):
        errors.append(
            f"[{plugin_name}] {context_label} cột '{col_name}' không tồn tại trong '{table_name}' của {seed_file}"
        )
    if has_migrations and col_name.lower() not in mig_table_columns.get(
        table_name, set()
    ):
        errors.append(
            f"[{plugin_name}] {context_label} cột '{col_name}' không tồn tại trong '{table_name}' của migrations/*.sql (<= {manifest_ver_str})"
        )


def _verify_poka_yoke_contracts(
    *,
    errors: list[str],
    plugin_name: str,
    manifest: dict,
    is_official_repo: bool,
    declared_tables: set[str],
    declared_roles: set[str],
    declared_workflow_actions: set[str],
    has_valid_seed: bool,
    seed_file: str | None,
    seed_table_columns: dict[str, set[str]],
    has_migrations: bool,
    manifest_ver_str: str,
    mig_table_columns: dict[str, set[str]],
) -> None:
    require_poka_yoke = is_official_repo and plugin_name in POKA_YOKE_REQUIRED_PLUGINS
    valid_roles = declared_roles | GLOBAL_ADMIN_ROLES

    process_cfg = manifest.get("process")
    if process_cfg is None:
        if require_poka_yoke:
            errors.append(
                f"[{plugin_name}] Plugin chính thức/_template thiếu khối Poka-Yoke 'process' trong manifest.yaml"
            )
    elif not isinstance(process_cfg, dict):
        errors.append(f"[{plugin_name}] Khối 'process' phải là object")
    else:
        raw_entities = (
            [process_cfg]
            if "entities" not in process_cfg and "table" in process_cfg
            else process_cfg.get("entities")
        )
        if not isinstance(raw_entities, list) or len(raw_entities) == 0:
            errors.append(
                f"[{plugin_name}] 'process.entities' phải là danh sách không rỗng"
            )
        else:
            for p_idx, p_ent in enumerate(raw_entities):
                if not isinstance(p_ent, dict):
                    errors.append(
                        f"[{plugin_name}] process.entities[{p_idx}] phải là object"
                    )
                    continue
                p_table = str(p_ent.get("table") or "").strip().lower()
                if not p_table:
                    errors.append(
                        f"[{plugin_name}] process.entities[{p_idx}] thiếu 'table'"
                    )
                    continue
                if p_table not in declared_tables:
                    errors.append(
                        f"[{plugin_name}] process.entities[{p_idx}].table '{p_table}' không nằm trong database.tables"
                    )

                status_field = str(p_ent.get("status_field") or "status").strip()
                if not status_field:
                    errors.append(
                        f"[{plugin_name}] process.entities[{p_idx}] status_field không hợp lệ"
                    )
                elif p_table in declared_tables:
                    _verify_sql_column_exists(
                        errors=errors,
                        plugin_name=plugin_name,
                        context_label=f"process.entities[{p_idx}]",
                        table_name=p_table,
                        col_name=status_field,
                        has_valid_seed=has_valid_seed,
                        seed_file=seed_file,
                        seed_table_columns=seed_table_columns,
                        has_migrations=has_migrations,
                        manifest_ver_str=manifest_ver_str,
                        mig_table_columns=mig_table_columns,
                    )

                raw_states = p_ent.get("states")
                state_list: list[str] = []
                if not isinstance(raw_states, list) or len(raw_states) == 0:
                    errors.append(
                        f"[{plugin_name}] process.entities[{p_idx}].states phải là danh sách không rỗng"
                    )
                else:
                    seen_states: set[str] = set()
                    for st in raw_states:
                        st_str = str(st or "").strip()
                        if not st_str:
                            errors.append(
                                f"[{plugin_name}] process.entities[{p_idx}].states chứa giá trị rỗng"
                            )
                            continue
                        if st_str in seen_states:
                            errors.append(
                                f"[{plugin_name}] process.entities[{p_idx}].states chứa trạng thái trùng '{st_str}'"
                            )
                            continue
                        seen_states.add(st_str)
                        state_list.append(st_str)

                state_set = set(state_list)
                init_state = p_ent.get("initial_state")
                if init_state is not None:
                    init_str = str(init_state).strip()
                    if state_set and init_str not in state_set:
                        errors.append(
                            f"[{plugin_name}] process.entities[{p_idx}].initial_state '{init_str}' không nằm trong states"
                        )

                transitions = p_ent.get("transitions")
                if not isinstance(transitions, list) or len(transitions) == 0:
                    errors.append(
                        f"[{plugin_name}] process.entities[{p_idx}].transitions phải là danh sách không rỗng"
                    )
                    continue

                for t_idx, tr in enumerate(transitions):
                    tr_label = f"process.entities[{p_idx}].transitions[{t_idx}]"
                    if not isinstance(tr, dict):
                        errors.append(f"[{plugin_name}] {tr_label} phải là object")
                        continue
                    tr_from = str(tr.get("from") or "").strip()
                    tr_to = str(tr.get("to") or "").strip()
                    if state_set and tr_from != "*" and tr_from not in state_set:
                        errors.append(
                            f"[{plugin_name}] {tr_label} 'from' ('{tr_from}') không nằm trong states"
                        )
                    if state_set and tr_to not in state_set:
                        errors.append(
                            f"[{plugin_name}] {tr_label} 'to' ('{tr_to}') không nằm trong states"
                        )

                    tr_action = str(tr.get("action") or "").strip()
                    if tr_action and tr_action not in declared_workflow_actions:
                        errors.append(
                            f"[{plugin_name}] {tr_label} action '{tr_action}' chưa khai báo trong workflows"
                        )

                    req_fields: list[str] = list(tr.get("required_fields") or [])
                    guard = tr.get("guard")
                    if guard is not None:
                        if not isinstance(guard, dict):
                            errors.append(
                                f"[{plugin_name}] {tr_label}.guard phải là object"
                            )
                            guard = {}
                        else:
                            req_fields.extend(guard.get("required_fields") or [])
                            req_fields.extend(guard.get("non_empty_fields") or [])

                    if p_table in declared_tables:
                        for rf in dict.fromkeys(
                            str(f or "").strip() for f in req_fields
                        ):
                            if not rf:
                                errors.append(
                                    f"[{plugin_name}] {tr_label} chứa required_fields rỗng"
                                )
                                continue
                            _verify_sql_column_exists(
                                errors=errors,
                                plugin_name=plugin_name,
                                context_label=tr_label,
                                table_name=p_table,
                                col_name=rf,
                                has_valid_seed=has_valid_seed,
                                seed_file=seed_file,
                                seed_table_columns=seed_table_columns,
                                has_migrations=has_migrations,
                                manifest_ver_str=manifest_ver_str,
                                mig_table_columns=mig_table_columns,
                            )

                    if isinstance(guard, dict):
                        allowed_roles = guard.get("allowed_roles") or []
                        if declared_roles and isinstance(allowed_roles, list):
                            for r_name in allowed_roles:
                                r_str = str(r_name or "").strip()
                                if r_str and r_str not in valid_roles:
                                    errors.append(
                                        f"[{plugin_name}] {tr_label}.guard.allowed_roles chứa role '{r_str}' chưa khai báo trong manifest.roles"
                                    )

                        child_guards = guard.get("no_open_children") or []
                        if not isinstance(child_guards, list):
                            errors.append(
                                f"[{plugin_name}] {tr_label}.guard.no_open_children phải là danh sách"
                            )
                        else:
                            for c_idx, cg in enumerate(child_guards):
                                cg_label = f"{tr_label}.guard.no_open_children[{c_idx}]"
                                if not isinstance(cg, dict):
                                    errors.append(
                                        f"[{plugin_name}] {cg_label} phải là object"
                                    )
                                    continue
                                c_table = str(cg.get("table") or "").strip().lower()
                                c_fk = str(cg.get("foreign_key") or "").strip()
                                c_status = str(
                                    cg.get("status_field") or "status"
                                ).strip()
                                c_closed = cg.get("closed_states")
                                if not c_table or c_table not in declared_tables:
                                    errors.append(
                                        f"[{plugin_name}] {cg_label}.table '{c_table}' không nằm trong database.tables"
                                    )
                                else:
                                    if not c_fk:
                                        errors.append(
                                            f"[{plugin_name}] {cg_label} thiếu 'foreign_key'"
                                        )
                                    else:
                                        _verify_sql_column_exists(
                                            errors=errors,
                                            plugin_name=plugin_name,
                                            context_label=cg_label,
                                            table_name=c_table,
                                            col_name=c_fk,
                                            has_valid_seed=has_valid_seed,
                                            seed_file=seed_file,
                                            seed_table_columns=seed_table_columns,
                                            has_migrations=has_migrations,
                                            manifest_ver_str=manifest_ver_str,
                                            mig_table_columns=mig_table_columns,
                                        )
                                    _verify_sql_column_exists(
                                        errors=errors,
                                        plugin_name=plugin_name,
                                        context_label=cg_label,
                                        table_name=c_table,
                                        col_name=c_status,
                                        has_valid_seed=has_valid_seed,
                                        seed_file=seed_file,
                                        seed_table_columns=seed_table_columns,
                                        has_migrations=has_migrations,
                                        manifest_ver_str=manifest_ver_str,
                                        mig_table_columns=mig_table_columns,
                                    )
                                if not isinstance(c_closed, list) or not [
                                    s for s in c_closed if str(s or "").strip()
                                ]:
                                    errors.append(
                                        f"[{plugin_name}] {cg_label}.closed_states phải là danh sách chuỗi không rỗng"
                                    )

    sla_cfg = manifest.get("sla")
    if sla_cfg is None:
        if require_poka_yoke:
            errors.append(
                f"[{plugin_name}] Plugin chính thức/_template thiếu khối 'sla' trong manifest.yaml"
            )
    elif not isinstance(sla_cfg, dict):
        errors.append(f"[{plugin_name}] Khối 'sla' phải là object")
    else:
        rules = sla_cfg.get("rules")
        if not isinstance(rules, list) or len(rules) == 0:
            errors.append(f"[{plugin_name}] 'sla.rules' phải là danh sách không rỗng")
        else:
            for s_idx, rule in enumerate(rules):
                r_label = f"sla.rules[{s_idx}]"
                if not isinstance(rule, dict):
                    errors.append(f"[{plugin_name}] {r_label} phải là object")
                    continue
                s_table = str(rule.get("table") or "").strip().lower()
                if s_table and s_table not in declared_tables:
                    errors.append(
                        f"[{plugin_name}] {r_label}.table '{s_table}' không nằm trong database.tables"
                    )
                resolve_h = rule.get("resolve_hours")
                response_h = rule.get("response_hours")
                if not _is_positive_number(resolve_h):
                    errors.append(
                        f"[{plugin_name}] {r_label}.resolve_hours phải là số dương (> 0)"
                    )
                if response_h is not None:
                    if not _is_positive_number(response_h):
                        errors.append(
                            f"[{plugin_name}] {r_label}.response_hours phải là số dương (> 0)"
                        )
                    elif _is_positive_number(resolve_h) and response_h > resolve_h:
                        errors.append(
                            f"[{plugin_name}] {r_label}: response_hours ({response_h}) không được lớn hơn resolve_hours ({resolve_h})"
                        )
                warn_pct = rule.get("warning_threshold_pct")
                if warn_pct is not None and (
                    isinstance(warn_pct, bool)
                    or not isinstance(warn_pct, int)
                    or not (1 <= warn_pct <= 100)
                ):
                    errors.append(
                        f"[{plugin_name}] {r_label}.warning_threshold_pct phải là số nguyên trong [1, 100]"
                    )
                esc_role = str(rule.get("escalate_to_role") or "").strip()
                if esc_role and declared_roles and esc_role not in valid_roles:
                    errors.append(
                        f"[{plugin_name}] {r_label}.escalate_to_role '{esc_role}' chưa khai báo trong manifest.roles"
                    )


def _parse_semver(ver_str: str) -> tuple[int, int, int] | None:
    m = re.match(r"^\s*v?(\d+)\.(\d+)\.(\d+)", str(ver_str or ""))
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def _extract_tables(sql_contents: list[str]) -> set[str]:
    defined: set[str] = set()
    for sql in sql_contents:
        cleaned = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
        cleaned = re.sub(r"--[^\n]*", "", cleaned)
        defined.update(m.group(1).lower() for m in CREATE_TABLE_RE.finditer(cleaned))
    return defined


def _extract_table_columns(sql_contents: list[str]) -> dict[str, set[str]]:
    """Trích xuất danh sách cột từ CREATE TABLE và ALTER TABLE ... ADD COLUMN."""
    table_cols: dict[str, set[str]] = {}
    for sql in sql_contents:
        cleaned = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
        cleaned = re.sub(r"--[^\n]*", "", cleaned)
        for match in CREATE_TABLE_BLOCK_RE.finditer(cleaned):
            tname = match.group(1).lower()
            body = match.group(2)
            cols = table_cols.setdefault(tname, set())
            for raw_line in body.splitlines():
                line = raw_line.strip().rstrip(",").strip()
                if not line:
                    continue
                first_token = line.split()[0].strip('"').lower()
                if first_token in SQL_CONSTRAINT_KEYWORDS or first_token.startswith(
                    "("
                ):
                    continue
                if re.match(r"^[a-z_][a-z0-9_]*$", first_token):
                    cols.add(first_token)
        for alter_match in ALTER_ADD_COLUMN_RE.finditer(cleaned):
            tname = alter_match.group(1).lower()
            cname = alter_match.group(2).lower()
            if cname not in SQL_CONSTRAINT_KEYWORDS and re.match(
                r"^[a-z_][a-z0-9_]*$", cname
            ):
                table_cols.setdefault(tname, set()).add(cname)
    return table_cols


def _extract_published_events(manifest: dict) -> set[str]:
    published: set[str] = set()
    raw_pubs = (
        manifest.get("event_publications") or manifest.get("events_published") or []
    )
    if isinstance(raw_pubs, list):
        for item in raw_pubs:
            if isinstance(item, dict):
                ev = str(item.get("event_type") or item.get("name") or "").strip()
            else:
                ev = str(item or "").strip()
            if ev:
                published.add(ev)
    return published


def _check_safe_path(plugin_dir: Path, rel_path: str) -> Path | None:
    if not rel_path or ".." in Path(rel_path).parts:
        return None
    resolved = (plugin_dir / rel_path).resolve()
    if not resolved.is_relative_to(plugin_dir.resolve()):
        return None
    return resolved


def verify_all_plugins(plugins_root: Path) -> list[str]:
    errors: list[str] = []
    plugin_dirs = sorted(
        p
        for p in plugins_root.iterdir()
        if p.is_dir() and (p / "manifest.yaml").exists()
    )
    if not plugin_dirs:
        errors.append(f"Không tìm thấy plugin nào dưới {plugins_root}")
        return errors

    is_official_repo = (
        plugins_root.resolve()
        == (Path(__file__).resolve().parent.parent / "plugins").resolve()
    )
    if is_official_repo:
        found_plugin_names = {p.name for p in plugin_dirs}
        missing_official = sorted(EXPECTED_OFFICIAL_PLUGINS - found_plugin_names)
        if missing_official:
            errors.append(
                f"Thiếu plugin chính thức trong {plugins_root}: {', '.join(missing_official)}"
            )

    loaded_manifests: dict[str, dict] = {}
    manifests_by_dir: dict[Path, dict] = {}
    for plugin_dir in plugin_dirs:
        manifest_path = plugin_dir / "manifest.yaml"
        manifest_bytes = manifest_path.read_bytes()
        if manifest_bytes.startswith(b"\xef\xbb\xbf"):
            errors.append(f"[{plugin_dir.name}] File chứa UTF-8 BOM: manifest.yaml")
        try:
            manifest = yaml.safe_load(manifest_bytes.decode("utf-8")) or {}
        except Exception as exc:
            errors.append(f"[{plugin_dir.name}] Lỗi đọc manifest.yaml: {exc}")
            continue
        manifests_by_dir[plugin_dir] = manifest
        loaded_manifests[plugin_dir.name] = manifest
        m_name = str(manifest.get("name") or "").strip()
        if m_name:
            loaded_manifests[m_name] = manifest

    published_by_plugin = {
        name: _extract_published_events(mf) for name, mf in loaded_manifests.items()
    }

    for plugin_dir in plugin_dirs:
        manifest = manifests_by_dir.get(plugin_dir)
        if manifest is None:
            continue

        manifest_ver_str = str(manifest.get("version") or "").strip()
        manifest_ver = _parse_semver(manifest_ver_str)
        if manifest_ver is None:
            errors.append(
                f"[{plugin_dir.name}] manifest.version không hợp lệ (cần X.Y.Z): '{manifest_ver_str}'"
            )

        # 1. Kiểm tra UTF-8 BOM và parse JSON trong plugin
        for json_file in plugin_dir.rglob("*.json"):
            if "node_modules" in json_file.parts or "dist" in json_file.parts:
                continue
            raw = json_file.read_bytes()
            if raw.startswith(b"\xef\xbb\xbf"):
                errors.append(
                    f"[{plugin_dir.name}] File chứa UTF-8 BOM: {json_file.relative_to(plugin_dir)}"
                )
            try:
                json.loads(raw.decode("utf-8"))
            except Exception as exc:
                errors.append(
                    f"[{plugin_dir.name}] JSON không hợp lệ ({json_file.relative_to(plugin_dir)}): {exc}"
                )

        # Kiểm tra UTF-8 BOM cho các file SQL
        for sql_file in plugin_dir.rglob("*.sql"):
            if "node_modules" in sql_file.parts or "dist" in sql_file.parts:
                continue
            if sql_file.read_bytes().startswith(b"\xef\xbb\xbf"):
                errors.append(
                    f"[{plugin_dir.name}] File SQL chứa UTF-8 BOM: {sql_file.relative_to(plugin_dir)}"
                )

        # 2. Kiểm tra độc lập database.seed_file VÀ migrations/*.sql (<= manifest.version)
        db_cfg = manifest.get("database") or {}
        declared_table_list = [
            (tbl.get("name") if isinstance(tbl, dict) else str(tbl)).lower()
            for tbl in (db_cfg.get("tables") or [])
            if tbl
        ]
        declared_tables = set(declared_table_list)

        seed_file = db_cfg.get("seed_file")
        seed_sql_contents: list[str] = []
        has_valid_seed = False
        if seed_file:
            seed_path = _check_safe_path(plugin_dir, seed_file)
            if seed_path is None or not seed_path.exists():
                errors.append(
                    f"[{plugin_dir.name}] Thiếu hoặc path không hợp lệ cho seed_file: {seed_file}"
                )
            else:
                has_valid_seed = True
                seed_sql_contents.append(seed_path.read_text(encoding="utf-8"))

        migrations_dir = plugin_dir / "migrations"
        mig_sql_contents: list[str] = []
        has_migrations = migrations_dir.exists()
        if is_official_repo and plugin_dir.name in EXPECTED_OFFICIAL_PLUGINS:
            if not has_migrations or not list(migrations_dir.glob("*.sql")):
                errors.append(
                    f"[{plugin_dir.name}] Plugin chính thức thiếu thư mục migrations/*.sql"
                )

        if has_migrations:
            versioned_migs: list[tuple[tuple[int, int, int], Path]] = []
            for mig in sorted(migrations_dir.glob("*.sql")):
                m = MIGRATION_FILE_RE.match(mig.name)
                if not m:
                    errors.append(
                        f"[{plugin_dir.name}] Tên file migration không đúng chuẩn V<X.Y.Z>__<mô_tả>.sql: {mig.name}"
                    )
                    continue
                mig_ver_str = m.group(1)
                mig_ver = _parse_semver(mig_ver_str)
                assert mig_ver is not None
                if manifest_ver is not None and mig_ver > manifest_ver:
                    errors.append(
                        f"[{plugin_dir.name}] Migration '{mig.name}' có version {mig_ver_str} vượt quá manifest.version ({manifest_ver_str})"
                    )
                    continue
                versioned_migs.append((mig_ver, mig))
            versioned_migs.sort(key=lambda item: (item[0], item[1].name))
            for _, mig in versioned_migs:
                mig_sql_contents.append(mig.read_text(encoding="utf-8"))

        seed_tables = _extract_tables(seed_sql_contents)
        mig_tables = _extract_tables(mig_sql_contents)
        seed_table_columns = _extract_table_columns(seed_sql_contents)
        mig_table_columns = _extract_table_columns(mig_sql_contents)

        if has_valid_seed:
            for tname in declared_table_list:
                if tname and tname not in seed_tables:
                    errors.append(
                        f"[{plugin_dir.name}] Bảng '{tname}' trong manifest.yaml chưa có CREATE TABLE trong {seed_file}"
                    )

        if has_migrations:
            for tname in declared_table_list:
                if tname and tname not in mig_tables:
                    errors.append(
                        f"[{plugin_dir.name}] Bảng '{tname}' trong manifest.yaml chưa có CREATE TABLE trong migrations/*.sql (<= {manifest_ver_str})"
                    )

        if not has_valid_seed and not has_migrations:
            for tname in declared_table_list:
                errors.append(
                    f"[{plugin_dir.name}] Bảng '{tname}' trong manifest.yaml chưa có CREATE TABLE trong seed/migrations"
                )

        # 3. Kiểm tra workflows[].file & webhook_path
        for wf in manifest.get("workflows") or []:
            wf_file = wf.get("file")
            if not wf_file:
                continue
            wf_path = _check_safe_path(plugin_dir, wf_file)
            if wf_path is None or not wf_path.exists():
                errors.append(f"[{plugin_dir.name}] Thiếu workflow file: {wf_file}")
                continue
            try:
                wf_json = json.loads(wf_path.read_text(encoding="utf-8"))
            except Exception:
                continue
            expected_hook = (wf.get("webhook_path") or "").strip("/")
            is_webhook_trigger = wf.get("trigger") == "webhook"
            if expected_hook or is_webhook_trigger:
                webhook_paths = [
                    str((n.get("parameters") or {}).get("path", "")).strip("/")
                    for n in wf_json.get("nodes") or []
                    if n.get("type") == "n8n-nodes-base.webhook"
                ]
                if is_webhook_trigger and not webhook_paths:
                    errors.append(
                        f"[{plugin_dir.name}] Workflow '{wf_file}' trigger='webhook' nhưng thiếu node 'n8n-nodes-base.webhook'"
                    )
                if expected_hook and expected_hook not in webhook_paths:
                    errors.append(
                        f"[{plugin_dir.name}] Workflow '{wf_file}' webhook_path='{expected_hook}' không khớp node webhook ({webhook_paths})"
                    )

        # 4. Kiểm tra dashboards[].file
        for db in manifest.get("dashboards") or []:
            db_file = db.get("file")
            if db_file:
                db_path = _check_safe_path(plugin_dir, db_file)
                if db_path is None or not db_path.exists():
                    errors.append(
                        f"[{plugin_dir.name}] Thiếu dashboard file: {db_file}"
                    )

        # 5. Kiểm tra event_subscriptions đối chiếu với source_plugin & event_publications
        for s_idx, sub in enumerate(manifest.get("event_subscriptions") or []):
            if not isinstance(sub, dict):
                errors.append(
                    f"[{plugin_dir.name}] event_subscriptions[{s_idx}] phải là object"
                )
                continue
            src_plugin = str(sub.get("source_plugin") or "").strip()
            if not src_plugin:
                errors.append(
                    f"[{plugin_dir.name}] event_subscriptions[{s_idx}] thiếu 'source_plugin'"
                )
            elif src_plugin not in loaded_manifests:
                errors.append(
                    f"[{plugin_dir.name}] event_subscriptions[{s_idx}] tham chiếu source_plugin không tồn tại: '{src_plugin}'"
                )
            else:
                src_published = published_by_plugin.get(src_plugin, set())
                sub_events = sub.get("event_types")
                if not isinstance(sub_events, list) or len(sub_events) == 0:
                    errors.append(
                        f"[{plugin_dir.name}] event_subscriptions[{s_idx}].event_types phải là danh sách không rỗng"
                    )
                else:
                    for ev in sub_events:
                        ev_name = str(ev or "").strip()
                        if not ev_name:
                            errors.append(
                                f"[{plugin_dir.name}] event_subscriptions[{s_idx}] chứa event_type rỗng"
                            )
                        elif ev_name not in src_published:
                            errors.append(
                                f"[{plugin_dir.name}] event_subscriptions[{s_idx}] đăng ký event '{ev_name}' chưa được khai báo trong event_publications của '{src_plugin}'"
                            )

            handler_wf = str(sub.get("handler_workflow") or "").strip()
            if handler_wf and (
                "/" in handler_wf or "\\" in handler_wf or handler_wf.endswith(".json")
            ):
                hw_path = _check_safe_path(plugin_dir, handler_wf)
                if hw_path is None or not hw_path.exists():
                    errors.append(
                        f"[{plugin_dir.name}] event_subscriptions[{s_idx}] handler_workflow không tồn tại: '{handler_wf}'"
                    )

        # 6. Kiểm tra hợp đồng NGSI-LD cho toàn bộ plugins (#871, #885, #887)
        ngsi_cfg = manifest.get("ngsi")
        if not isinstance(ngsi_cfg, dict):
            errors.append(
                f"[{plugin_dir.name}] Thiếu khối khai báo 'ngsi' trong manifest.yaml"
            )
        else:
            ngsi_entities = ngsi_cfg.get("entities")
            if not isinstance(ngsi_entities, list) or len(ngsi_entities) == 0:
                errors.append(
                    f"[{plugin_dir.name}] 'ngsi.entities' phải là danh sách không rỗng"
                )
            else:
                for e_idx, ent in enumerate(ngsi_entities):
                    if not isinstance(ent, dict):
                        errors.append(
                            f"[{plugin_dir.name}] ngsi.entities[{e_idx}] phải là object"
                        )
                        continue
                    ent_table = str(ent.get("table") or "").strip().lower()
                    ent_type = str(ent.get("type") or "").strip()
                    if not ent_table:
                        errors.append(
                            f"[{plugin_dir.name}] ngsi.entities[{e_idx}] thiếu 'table'"
                        )
                    elif ent_table not in declared_tables:
                        errors.append(
                            f"[{plugin_dir.name}] ngsi.entities[{e_idx}].table '{ent_table}' không nằm trong database.tables"
                        )
                    if not ent_type:
                        errors.append(
                            f"[{plugin_dir.name}] ngsi.entities[{e_idx}] thiếu 'type'"
                        )

                    attrs = ent.get("attributes")
                    if not isinstance(attrs, list) or len(attrs) == 0:
                        errors.append(
                            f"[{plugin_dir.name}] ngsi.entities[{e_idx}].attributes phải là danh sách không rỗng"
                        )
                    else:
                        seed_cols = seed_table_columns.get(ent_table, set())
                        mig_cols = mig_table_columns.get(ent_table, set())
                        for a_idx, attr in enumerate(attrs):
                            if not isinstance(attr, dict):
                                errors.append(
                                    f"[{plugin_dir.name}] ngsi.entities[{e_idx}].attributes[{a_idx}] phải là object"
                                )
                                continue
                            col = str(attr.get("column") or "").strip()
                            target = str(attr.get("target") or "").strip()
                            if not col or not target:
                                errors.append(
                                    f"[{plugin_dir.name}] ngsi.entities[{e_idx}].attributes[{a_idx}] thiếu 'column' hoặc 'target'"
                                )
                                continue
                            if (
                                col.lower() in PROHIBITED_NGSI_COLUMNS
                                or target.lower() in PROHIBITED_NGSI_COLUMNS
                            ):
                                errors.append(
                                    f"[{plugin_dir.name}] ngsi.entities[{e_idx}] chứa cột cấm PII/nhạy cảm: '{col}' -> '{target}'"
                                )
                            if has_valid_seed and col.lower() not in seed_cols:
                                errors.append(
                                    f"[{plugin_dir.name}] ngsi.entities[{e_idx}] cột '{col}' không tồn tại trong '{ent_table}' của {seed_file}"
                                )
                            if has_migrations and col.lower() not in mig_cols:
                                errors.append(
                                    f"[{plugin_dir.name}] ngsi.entities[{e_idx}] cột '{col}' không tồn tại trong '{ent_table}' của migrations/*.sql (<= {manifest_ver_str})"
                                )

                    rels = ent.get("relationships") or []
                    if not isinstance(rels, list):
                        errors.append(
                            f"[{plugin_dir.name}] ngsi.entities[{e_idx}].relationships phải là danh sách"
                        )
                    else:
                        seed_cols = seed_table_columns.get(ent_table, set())
                        mig_cols = mig_table_columns.get(ent_table, set())
                        for r_idx, rel in enumerate(rels):
                            if not isinstance(rel, dict):
                                errors.append(
                                    f"[{plugin_dir.name}] ngsi.entities[{e_idx}].relationships[{r_idx}] phải là object"
                                )
                                continue
                            r_col = str(rel.get("column") or "").strip()
                            r_target = str(rel.get("target") or "").strip()
                            r_etype = str(rel.get("entity_type") or "").strip()
                            if not r_col or not r_target or not r_etype:
                                errors.append(
                                    f"[{plugin_dir.name}] ngsi.entities[{e_idx}].relationships[{r_idx}] thiếu 'column', 'target' hoặc 'entity_type'"
                                )
                                continue
                            if r_col.lower() in PROHIBITED_NGSI_COLUMNS:
                                errors.append(
                                    f"[{plugin_dir.name}] ngsi.entities[{e_idx}] relationship chứa cột cấm PII: '{r_col}'"
                                )
                            if has_valid_seed and r_col.lower() not in seed_cols:
                                errors.append(
                                    f"[{plugin_dir.name}] ngsi.entities[{e_idx}] relationship cột '{r_col}' không tồn tại trong '{ent_table}' của {seed_file}"
                                )
                            if has_migrations and r_col.lower() not in mig_cols:
                                errors.append(
                                    f"[{plugin_dir.name}] ngsi.entities[{e_idx}] relationship cột '{r_col}' không tồn tại trong '{ent_table}' của migrations/*.sql (<= {manifest_ver_str})"
                                )

        # 7. Kiểm định hợp đồng Poka-Yoke (process + sla)
        declared_roles = {
            str(r.get("name") or "").strip()
            for r in (manifest.get("roles") or [])
            if isinstance(r, dict) and str(r.get("name") or "").strip()
        }
        declared_workflow_actions = set()
        for wf in manifest.get("workflows") or []:
            if not isinstance(wf, dict):
                continue
            wf_id = str(wf.get("id") or "").strip()
            if wf_id:
                declared_workflow_actions.add(wf_id)
            wf_file = str(wf.get("file") or "").strip()
            if wf_file:
                declared_workflow_actions.add(Path(wf_file).stem)

        _verify_poka_yoke_contracts(
            errors=errors,
            plugin_name=plugin_dir.name,
            manifest=manifest,
            is_official_repo=is_official_repo,
            declared_tables=declared_tables,
            declared_roles=declared_roles,
            declared_workflow_actions=declared_workflow_actions,
            has_valid_seed=has_valid_seed,
            seed_file=seed_file,
            seed_table_columns=seed_table_columns,
            has_migrations=has_migrations,
            manifest_ver_str=manifest_ver_str,
            mig_table_columns=mig_table_columns,
        )

    return errors


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    plugins_root = repo_root / "plugins"
    errors = verify_all_plugins(plugins_root)
    if errors:
        print(f"Found {len(errors)} plugin contract error(s):", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1
    print("All plugin contracts verified successfully!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
