# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# AI Engine — Studio Blueprint, UI Schema & Admin HITL Publish Service
# Tách riêng logic chuẩn hóa UI Schema, sinh DDL/YAML an toàn (C4 Sandbox)
# và xuất bản plugin khai báo vào RUNTIME_PLUGINS_DIR sau khi Admin duyệt (#689).

from __future__ import annotations

import json
import os
import re
import shutil
import unicodedata
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from app.adapters.external.local_manifest_parser import LocalManifestParser
from app.core.domain.plugin_manifest import VALID_PLUGIN_CATEGORIES, PluginManifest
from app.core.use_cases.manifest_validator import (
    PROHIBITED_NGSI_COLUMNS,
    ManifestValidator,
)
from app.core.use_cases.metabase_dashboard_builder import (
    build_default_metabase_dashboard,
)
from app.core.use_cases.plugin_contract_verifier import (
    assert_runtime_plugin_contracts,
    dry_run_seed_sql_postgres,
)
from app.core.use_cases.plugin_install import (
    _split_seed_statements_safe,
    _validate_seed_statement,
)
from app.core.use_cases.universal_read_bridge import is_sensitive_column

SAFE_PLUGIN_NAME_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SAFE_IDENT_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,47}$")
MAX_PLUGIN_NAME_LENGTH = 64

PROTECTED_PLUGIN_NAMES: frozenset[str] = frozenset(
    {
        "asset-module",
        "crm-module",
        "document-module",
        "finance-module",
        "hr-module",
        "it-helpdesk-module",
        "maturity-assessment",
        "meeting-module",
        "procurement-module",
        "project-module",
        "mfe-gateway",
    }
)

_FORBIDDEN_IDENT_WORDS = frozenset(
    {
        "id",
        "tenant_id",
        "created_at",
        "updated_at",
        "deleted_at",
        "created_by",
        "updated_by",
        "set",
        "do",
        "update",
        "delete",
        "drop",
        "alter",
        "truncate",
        "grant",
        "revoke",
        "show",
        "reset",
        "copy",
        "listen",
        "notify",
        "select",
        "table",
        "user",
        "group",
        "order",
    }
)

_DEFAULT_STATUSES: list[dict[str, str]] = [
    {"value": "ACTIVE", "label": "Hoạt động", "tone": "success"},
    {"value": "PENDING", "label": "Chờ xử lý", "tone": "warning"},
    {"value": "COMPLETED", "label": "Hoàn tất", "tone": "accent"},
    {"value": "ARCHIVED", "label": "Lưu trữ", "tone": "muted"},
]

_VALID_FIELD_TYPES = frozenset({"text", "number", "date", "select", "textarea"})
_VALID_TONES = frozenset({"accent", "success", "warning", "danger", "muted"})


def slugify_vi(text: str, separator: str = "-") -> str:
    """Chuyển chuỗi tiếng Việt sang slug ASCII an toàn."""
    replaced = (text or "").replace("đ", "d").replace("Đ", "d")
    normalized = (
        unicodedata.normalize("NFD", replaced)
        .encode("ascii", "ignore")
        .decode("ascii")
        .lower()
    )
    return re.sub(r"[^a-z0-9]+", separator, normalized).strip(separator)


def sanitize_code_name(raw: str, fallback_title: str = "custom-ops") -> str:
    """Chuẩn hóa code_name dạng kebab-case, hậu tố -module, tránh trùng official."""
    base = slugify_vi(raw or fallback_title, "-") or "custom-ops"
    if not base[0].isalpha():
        base = f"mod-{base}"
    base = base[:54].strip("-")
    if not base.endswith("-module"):
        base = f"{base}-module"
    if base in PROTECTED_PLUGIN_NAMES:
        base = f"studio-{base}"[:64].strip("-")
    return base


def _safe_sql_ident(raw: str, fallback: str) -> str:
    """Làm sạch định danh SQL tránh từ khóa/chuỗi bị C4 sandbox chặn (VD `lo_`)."""
    ident = slugify_vi(raw, "_")
    ident = re.sub(r"_+", "_", ident).strip("_")
    if not ident or not ident[0].isalpha():
        ident = fallback
    # `_SEED_FORBIDDEN` chặn `lo_` làm chuỗi con cũng như các SQL keywords
    if "lo_" in ident:
        ident = ident.replace("lo_", "loc_")
    if ident in _FORBIDDEN_IDENT_WORDS or not SAFE_IDENT_PATTERN.match(ident):
        ident = f"{ident}_col"[:40].strip("_")
    if not SAFE_IDENT_PATTERN.match(ident) or ident in _FORBIDDEN_IDENT_WORDS:
        return fallback
    return ident


def _prefix_from_code(code_name: str) -> str:
    parts = [p for p in code_name.split("-") if p and p != "module"]
    joined = "_".join(parts[:2]) if parts else "ops"
    ident = _safe_sql_ident(joined, "ops")
    return ident[:18].strip("_") or "ops"


def ensure_table_prefix(
    raw_table: str,
    code_name: str,
    fallback_suffix: str = "items",
) -> str:
    """Bảo đảm tên bảng luôn bắt đầu bằng `code_name.split('-')[0] + '_'` theo đặc tả §3.2."""
    first_seg = _safe_sql_ident(code_name.split("-")[0].lower(), "mod")
    required_prefix = f"{first_seg}_"
    ident = _safe_sql_ident(raw_table, f"{required_prefix}{fallback_suffix}")
    if ident.startswith(required_prefix):
        return ident

    stripped = ident
    if "_" in ident:
        head, tail = ident.split("_", 1)
        if tail and (len(head) <= 4 or head == first_seg):
            stripped = tail
    prefixed = _safe_sql_ident(
        f"{required_prefix}{stripped}", f"{required_prefix}{fallback_suffix}"
    )
    if not prefixed.startswith(required_prefix):
        prefixed = f"{required_prefix}{fallback_suffix}"[:42].rstrip("_")
    return prefixed


def remap_seed_rows_for_ui_schema(
    seed_rows: dict[str, Any] | None,
    raw_ui: dict[str, Any] | None,
    norm_ui: dict[str, Any],
) -> dict[str, Any]:
    """Ánh xạ seed_rows từ tên bảng LLM (VD `cm_contracts`) sang tên bảng chuẩn §3.2."""
    if not isinstance(seed_rows, dict) or not seed_rows:
        return {}
    remapped: dict[str, Any] = {}
    norm_tabs = norm_ui.get("tabs") or []
    raw_tabs = (raw_ui.get("tabs") or []) if isinstance(raw_ui, dict) else []

    # 1. Khớp theo thứ tự tab giữa raw_ui và norm_ui
    raw_to_norm: dict[str, str] = {}
    for idx, norm_tab in enumerate(norm_tabs):
        norm_tbl = str(norm_tab.get("table") or "")
        if idx < len(raw_tabs) and isinstance(raw_tabs[idx], dict):
            raw_tbl = str(raw_tabs[idx].get("table") or "").strip()
            if raw_tbl and norm_tbl:
                raw_to_norm[raw_tbl] = norm_tbl
                raw_to_norm[_safe_sql_ident(raw_tbl, norm_tbl)] = norm_tbl

    code_hint = "-".join(
        (norm_tabs[0]["table"].split("_")[:1] if norm_tabs else ["mod"])
    )
    for raw_key, rows_val in seed_rows.items():
        if not isinstance(rows_val, list):
            continue
        target_tbl = raw_to_norm.get(str(raw_key)) or raw_to_norm.get(
            _safe_sql_ident(str(raw_key), "items")
        )
        if not target_tbl:
            target_tbl = ensure_table_prefix(str(raw_key), code_hint, "items")
        remapped[target_tbl] = rows_val
    return remapped


def _sql_type_for_column(field_type: str, col_key: str) -> str:
    if field_type == "number":
        if any(
            tok in col_key for tok in ("count", "qty", "quantity", "so_luong", "age")
        ):
            return "INTEGER NOT NULL DEFAULT 0"
        return "NUMERIC(14,2) NOT NULL DEFAULT 0"
    if field_type == "date":
        return "DATE"
    if field_type == "textarea":
        return "TEXT"
    if col_key == "status":
        return "VARCHAR(40) NOT NULL DEFAULT 'ACTIVE'"
    return "VARCHAR(255)"


def _normalize_sql_date(value: Any) -> str | None:
    """Chuẩn hóa ngày mẫu về YYYY-MM-DD; trả None nếu không hợp lệ để tránh lỗi SQL."""
    raw = str(value or "").strip()
    if not raw:
        return None
    iso_m = re.match(r"^(\d{4}-\d{2}-\d{2})(?:[T\s].*)?$", raw)
    if iso_m:
        candidate = iso_m.group(1)
        try:
            datetime.strptime(candidate, "%Y-%m-%d")
            return candidate
        except ValueError:
            return None
    dmy_m = re.match(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{4})$", raw)
    if dmy_m:
        day, month, year = (
            int(dmy_m.group(1)),
            int(dmy_m.group(2)),
            int(dmy_m.group(3)),
        )
        try:
            return datetime(year, month, day).strftime("%Y-%m-%d")
        except ValueError:
            return None
    return None


def _sql_literal(value: Any, field_type: str) -> str:
    if value is None or value == "":
        if field_type == "number":
            return "0"
        return "NULL"
    if field_type == "number":
        try:
            num = float(value)
            return str(int(num)) if num.is_integer() else str(num)
        except (TypeError, ValueError):
            return "0"
    if field_type == "date":
        iso = _normalize_sql_date(value)
        return f"'{iso}'" if iso else "NULL"
    escaped = str(value).replace("'", "''")
    return f"'{escaped}'"


def _preset_clinic(prefix: str) -> dict[str, Any]:
    t_patients = _safe_sql_ident(f"{prefix}_patients", "clinic_patients")
    t_appts = _safe_sql_ident(f"{prefix}_appointments", "clinic_appointments")
    t_rx = _safe_sql_ident(f"{prefix}_prescriptions", "clinic_prescriptions")
    return {
        "category": "Operations",
        "kpis": [
            {
                "label": "Tổng hồ sơ bệnh nhân",
                "table": t_patients,
                "agg": "count",
                "sub": "Đang theo dõi",
            },
            {
                "label": "Bệnh nhân đang điều trị",
                "table": t_patients,
                "agg": "count_status",
                "status": "ACTIVE",
                "sub": "Hồ sơ mở",
            },
            {
                "label": "Lịch khám chờ tiếp nhận",
                "table": t_appts,
                "agg": "count_status",
                "status": "PENDING",
                "sub": "Trong tuần",
            },
            {
                "label": "Đơn thuốc đã cấp",
                "table": t_rx,
                "agg": "count",
                "sub": "Đã đồng bộ",
            },
        ],
        "tabs": [
            {
                "id": "patients",
                "label": "Hồ sơ bệnh nhân",
                "table": t_patients,
                "singular": "Bệnh nhân",
                "search_placeholder": "Tìm theo mã BN, họ tên, SĐT...",
                "status_field": "status",
                "statuses": [
                    {"value": "ACTIVE", "label": "Đang theo dõi", "tone": "success"},
                    {"value": "PENDING", "label": "Chờ khám", "tone": "warning"},
                    {"value": "COMPLETED", "label": "Đã xuất viện", "tone": "accent"},
                ],
                "columns": [
                    {
                        "key": "patient_code",
                        "label": "Mã BN",
                        "type": "text",
                        "required": True,
                        "placeholder": "VD: BN-001",
                    },
                    {
                        "key": "name",
                        "label": "Họ và tên",
                        "type": "text",
                        "required": True,
                        "placeholder": "Nguyễn Văn An",
                    },
                    {
                        "key": "phone",
                        "label": "Số điện thoại",
                        "type": "text",
                        "required": False,
                        "placeholder": "0912345678",
                    },
                    {
                        "key": "diagnosis",
                        "label": "Chẩn đoán ban đầu",
                        "type": "textarea",
                        "required": False,
                        "placeholder": "Triệu chứng lâm sàng",
                    },
                    {
                        "key": "visit_date",
                        "label": "Ngày tiếp nhận",
                        "type": "date",
                        "required": False,
                    },
                    {
                        "key": "status",
                        "label": "Trạng thái",
                        "type": "select",
                        "required": True,
                    },
                ],
                "seed_rows": [
                    {
                        "patient_code": "BN-001",
                        "name": "Nguyễn Thị Lan",
                        "phone": "0912345671",
                        "diagnosis": "Khám tổng quát định kỳ",
                        "visit_date": "2026-12-08",
                        "status": "ACTIVE",
                    },
                    {
                        "patient_code": "BN-002",
                        "name": "Trần Minh Khoa",
                        "phone": "0987654321",
                        "diagnosis": "Viêm họng cấp nhẹ",
                        "visit_date": "2026-12-08",
                        "status": "PENDING",
                    },
                    {
                        "patient_code": "BN-003",
                        "name": "Lê Thu Hương",
                        "phone": "0903456789",
                        "diagnosis": "Tái khám huyết áp ổn định",
                        "visit_date": "2026-12-07",
                        "status": "COMPLETED",
                    },
                ],
            },
            {
                "id": "appointments",
                "label": "Lịch khám bác sĩ",
                "table": t_appts,
                "singular": "Lịch khám",
                "search_placeholder": "Tìm theo bệnh nhân, bác sĩ, phòng...",
                "status_field": "status",
                "statuses": [
                    {"value": "PENDING", "label": "Chờ khám", "tone": "warning"},
                    {"value": "ACTIVE", "label": "Đang khám", "tone": "accent"},
                    {"value": "COMPLETED", "label": "Hoàn tất", "tone": "success"},
                ],
                "columns": [
                    {
                        "key": "name",
                        "label": "Bệnh nhân",
                        "type": "text",
                        "required": True,
                    },
                    {
                        "key": "doctor_name",
                        "label": "Bác sĩ phụ trách",
                        "type": "text",
                        "required": True,
                    },
                    {
                        "key": "room_name",
                        "label": "Phòng khám",
                        "type": "text",
                        "required": False,
                    },
                    {
                        "key": "appt_date",
                        "label": "Ngày khám",
                        "type": "date",
                        "required": True,
                    },
                    {
                        "key": "status",
                        "label": "Trạng thái",
                        "type": "select",
                        "required": True,
                    },
                ],
                "seed_rows": [
                    {
                        "name": "Nguyễn Thị Lan",
                        "doctor_name": "BS. Phạm Quốc Huy",
                        "room_name": "Phòng Nội 101",
                        "appt_date": "2026-12-08",
                        "status": "ACTIVE",
                    },
                    {
                        "name": "Trần Minh Khoa",
                        "doctor_name": "BS. Đặng Hải Yến",
                        "room_name": "Phòng Tai Mũi Họng 202",
                        "appt_date": "2026-12-08",
                        "status": "PENDING",
                    },
                ],
            },
            {
                "id": "prescriptions",
                "label": "Đơn thuốc",
                "table": t_rx,
                "singular": "Đơn thuốc",
                "search_placeholder": "Tìm theo mã đơn, tên bệnh nhân, thuốc...",
                "status_field": "status",
                "statuses": [
                    {"value": "PENDING", "label": "Chờ cấp phát", "tone": "warning"},
                    {"value": "COMPLETED", "label": "Đã cấp thuốc", "tone": "success"},
                ],
                "columns": [
                    {
                        "key": "rx_code",
                        "label": "Mã đơn",
                        "type": "text",
                        "required": True,
                    },
                    {
                        "key": "name",
                        "label": "Bệnh nhân",
                        "type": "text",
                        "required": True,
                    },
                    {
                        "key": "medicine_list",
                        "label": "Danh mục thuốc & liều dùng",
                        "type": "textarea",
                        "required": True,
                    },
                    {
                        "key": "total_cost",
                        "label": "Tổng chi phí (VND)",
                        "type": "number",
                        "required": False,
                    },
                    {
                        "key": "status",
                        "label": "Trạng thái",
                        "type": "select",
                        "required": True,
                    },
                ],
                "seed_rows": [
                    {
                        "rx_code": "DT-2026-01",
                        "name": "Trần Minh Khoa",
                        "medicine_list": "Paracetamol 500mg (10 viên), Vitamin C",
                        "total_cost": 145000,
                        "status": "PENDING",
                    },
                    {
                        "rx_code": "DT-2026-02",
                        "name": "Lê Thu Hương",
                        "medicine_list": "Amlodipine 5mg (30 viên)",
                        "total_cost": 210000,
                        "status": "COMPLETED",
                    },
                ],
            },
        ],
    }


def _preset_library(prefix: str) -> dict[str, Any]:
    t_books = _safe_sql_ident(f"{prefix}_books", "lib_books")
    t_readers = _safe_sql_ident(f"{prefix}_readers", "lib_readers")
    t_loans = _safe_sql_ident(f"{prefix}_loans", "lib_loans")
    return {
        "category": "Operations",
        "kpis": [
            {
                "label": "Tổng đầu sách",
                "table": t_books,
                "agg": "count",
                "sub": "Trong thư viện",
            },
            {
                "label": "Tổng số bản sao",
                "table": t_books,
                "agg": "sum",
                "field": "copies",
                "sub": "Sẵn sàng phục vụ",
            },
            {
                "label": "Thẻ bạn đọc hoạt động",
                "table": t_readers,
                "agg": "count_status",
                "status": "ACTIVE",
                "sub": "Sinh viên & GV",
            },
            {
                "label": "Phiếu mượn đang mở",
                "table": t_loans,
                "agg": "count_status",
                "status": "PENDING",
                "sub": "Theo dõi hạn trả",
            },
        ],
        "tabs": [
            {
                "id": "books",
                "label": "Danh mục sách",
                "table": t_books,
                "singular": "Đầu sách",
                "search_placeholder": "Tìm theo mã ISBN, tên sách, tác giả...",
                "status_field": "status",
                "statuses": [
                    {"value": "ACTIVE", "label": "Còn sách", "tone": "success"},
                    {"value": "PENDING", "label": "Sắp hết", "tone": "warning"},
                    {"value": "ARCHIVED", "label": "Ngừng lưu hành", "tone": "muted"},
                ],
                "columns": [
                    {
                        "key": "isbn",
                        "label": "Mã sách / ISBN",
                        "type": "text",
                        "required": True,
                    },
                    {
                        "key": "name",
                        "label": "Nhan đề tài liệu",
                        "type": "text",
                        "required": True,
                    },
                    {
                        "key": "author_name",
                        "label": "Tác giả",
                        "type": "text",
                        "required": False,
                    },
                    {
                        "key": "copies",
                        "label": "Số lượng bản",
                        "type": "number",
                        "required": True,
                    },
                    {
                        "key": "status",
                        "label": "Trạng thái",
                        "type": "select",
                        "required": True,
                    },
                ],
                "seed_rows": [
                    {
                        "isbn": "ICTU-CS-01",
                        "name": "Kiến trúc Phần mềm Nguồn mở",
                        "author_name": "PGS. Nguyễn Minh Tuấn",
                        "copies": 24,
                        "status": "ACTIVE",
                    },
                    {
                        "isbn": "ICTU-AI-02",
                        "name": "Học máy & Hệ thống Đa tác tử",
                        "author_name": "TS. Trần Quang Hải",
                        "copies": 12,
                        "status": "ACTIVE",
                    },
                    {
                        "isbn": "ICTU-DB-03",
                        "name": "PostgreSQL & Bảo mật Đa thuê bao",
                        "author_name": "ThS. Lê Hoàng Nam",
                        "copies": 3,
                        "status": "PENDING",
                    },
                ],
            },
            {
                "id": "readers",
                "label": "Thẻ bạn đọc",
                "table": t_readers,
                "singular": "Bạn đọc",
                "search_placeholder": "Tìm theo mã thẻ, họ tên, khoa...",
                "status_field": "status",
                "statuses": [
                    {"value": "ACTIVE", "label": "Đang hoạt động", "tone": "success"},
                    {"value": "ARCHIVED", "label": "Hết hạn", "tone": "muted"},
                ],
                "columns": [
                    {
                        "key": "card_code",
                        "label": "Mã thẻ",
                        "type": "text",
                        "required": True,
                    },
                    {
                        "key": "name",
                        "label": "Họ và tên",
                        "type": "text",
                        "required": True,
                    },
                    {
                        "key": "faculty",
                        "label": "Đơn vị / Khoa",
                        "type": "text",
                        "required": False,
                    },
                    {
                        "key": "status",
                        "label": "Trạng thái",
                        "type": "select",
                        "required": True,
                    },
                ],
                "seed_rows": [
                    {
                        "card_code": "TV-2026-01",
                        "name": "Phạm Hoàng Long",
                        "faculty": "Khoa CNTT",
                        "status": "ACTIVE",
                    },
                    {
                        "card_code": "TV-2026-02",
                        "name": "Nguyễn Bảo Ngọc",
                        "faculty": "Khoa Kinh tế số",
                        "status": "ACTIVE",
                    },
                ],
            },
            {
                "id": "loans",
                "label": "Phiếu mượn trả",
                "table": t_loans,
                "singular": "Phiếu mượn",
                "search_placeholder": "Tìm theo bạn đọc, tên sách...",
                "status_field": "status",
                "statuses": [
                    {"value": "PENDING", "label": "Đang mượn", "tone": "warning"},
                    {"value": "COMPLETED", "label": "Đã trả", "tone": "success"},
                ],
                "columns": [
                    {
                        "key": "name",
                        "label": "Người mượn",
                        "type": "text",
                        "required": True,
                    },
                    {
                        "key": "book_title",
                        "label": "Tên sách",
                        "type": "text",
                        "required": True,
                    },
                    {
                        "key": "due_date",
                        "label": "Hạn trả",
                        "type": "date",
                        "required": True,
                    },
                    {
                        "key": "status",
                        "label": "Trạng thái",
                        "type": "select",
                        "required": True,
                    },
                ],
                "seed_rows": [
                    {
                        "name": "Phạm Hoàng Long",
                        "book_title": "Kiến trúc Phần mềm Nguồn mở",
                        "due_date": "2026-12-20",
                        "status": "PENDING",
                    },
                    {
                        "name": "Nguyễn Bảo Ngọc",
                        "book_title": "Học máy & Hệ thống Đa tác tử",
                        "due_date": "2026-12-05",
                        "status": "COMPLETED",
                    },
                ],
            },
        ],
    }


def _preset_warehouse(prefix: str) -> dict[str, Any]:
    t_items = _safe_sql_ident(f"{prefix}_items", "wh_items")
    t_moves = _safe_sql_ident(f"{prefix}_movements", "wh_movements")
    return {
        "category": "Operations",
        "kpis": [
            {
                "label": "Tổng mã vật tư",
                "table": t_items,
                "agg": "count",
                "sub": "Danh mục chuẩn",
            },
            {
                "label": "Tổng lượng tồn",
                "table": t_items,
                "agg": "sum",
                "field": "quantity",
                "sub": "Tất cả kho",
            },
            {
                "label": "Dưới ngưỡng tồn",
                "table": t_items,
                "agg": "count_status",
                "status": "PENDING",
                "sub": "Cần nhập thêm",
            },
            {
                "label": "Phiếu nhập / xuất",
                "table": t_moves,
                "agg": "count",
                "sub": "Trong kỳ",
            },
        ],
        "tabs": [
            {
                "id": "inventory",
                "label": "Vật tư tồn kho",
                "table": t_items,
                "singular": "Vật tư",
                "search_placeholder": "Tìm theo mã SKU, tên vật tư, vị trí kho...",
                "status_field": "status",
                "statuses": [
                    {"value": "ACTIVE", "label": "Đủ tồn kho", "tone": "success"},
                    {"value": "PENDING", "label": "Sắp hết hàng", "tone": "warning"},
                    {"value": "ARCHIVED", "label": "Ngừng kinh doanh", "tone": "muted"},
                ],
                "columns": [
                    {"key": "sku", "label": "Mã SKU", "type": "text", "required": True},
                    {
                        "key": "name",
                        "label": "Tên vật tư",
                        "type": "text",
                        "required": True,
                    },
                    {
                        "key": "quantity",
                        "label": "Số lượng tồn",
                        "type": "number",
                        "required": True,
                    },
                    {
                        "key": "warehouse_zone",
                        "label": "Kho lưu trữ",
                        "type": "text",
                        "required": False,
                    },
                    {
                        "key": "status",
                        "label": "Trạng thái",
                        "type": "select",
                        "required": True,
                    },
                ],
                "seed_rows": [
                    {
                        "sku": "VT-101",
                        "name": "Cảm biến nhiệt độ công nghiệp IoT",
                        "quantity": 45,
                        "warehouse_zone": "Kho A1 - Thái Nguyên",
                        "status": "ACTIVE",
                    },
                    {
                        "sku": "VT-102",
                        "name": "Bộ định tuyến Edge Gateway 4G",
                        "quantity": 4,
                        "warehouse_zone": "Kho B2 - Hà Nội",
                        "status": "PENDING",
                    },
                    {
                        "sku": "VT-103",
                        "name": "Cáp quang Single-mode 100m",
                        "quantity": 120,
                        "warehouse_zone": "Kho A1 - Thái Nguyên",
                        "status": "ACTIVE",
                    },
                ],
            },
            {
                "id": "movements",
                "label": "Phiếu nhập xuất",
                "table": t_moves,
                "singular": "Phiếu kho",
                "search_placeholder": "Tìm theo mã phiếu, vật tư...",
                "status_field": "status",
                "statuses": [
                    {"value": "PENDING", "label": "Chờ duyệt", "tone": "warning"},
                    {"value": "COMPLETED", "label": "Đã hạch toán", "tone": "success"},
                ],
                "columns": [
                    {
                        "key": "voucher_code",
                        "label": "Số phiếu",
                        "type": "text",
                        "required": True,
                    },
                    {
                        "key": "name",
                        "label": "Vật tư",
                        "type": "text",
                        "required": True,
                    },
                    {
                        "key": "quantity",
                        "label": "Số lượng",
                        "type": "number",
                        "required": True,
                    },
                    {
                        "key": "move_date",
                        "label": "Ngày chứng từ",
                        "type": "date",
                        "required": False,
                    },
                    {
                        "key": "status",
                        "label": "Trạng thái",
                        "type": "select",
                        "required": True,
                    },
                ],
                "seed_rows": [
                    {
                        "voucher_code": "PNK-008",
                        "name": "Bộ định tuyến Edge Gateway 4G",
                        "quantity": 20,
                        "move_date": "2026-12-08",
                        "status": "PENDING",
                    },
                    {
                        "voucher_code": "PXK-015",
                        "name": "Cảm biến nhiệt độ công nghiệp IoT",
                        "quantity": 10,
                        "move_date": "2026-12-07",
                        "status": "COMPLETED",
                    },
                ],
            },
        ],
    }


def _preset_generic(prefix: str, display_name: str, description: str) -> dict[str, Any]:
    t_items = _safe_sql_ident(f"{prefix}_items", "mod_items")
    t_tasks = _safe_sql_ident(f"{prefix}_requests", "mod_requests")
    return {
        "category": "Operations",
        "kpis": [
            {
                "label": f"Tổng {display_name}",
                "table": t_items,
                "agg": "count",
                "sub": "Bản ghi hệ thống",
            },
            {
                "label": "Đang hoạt động",
                "table": t_items,
                "agg": "count_status",
                "status": "ACTIVE",
                "sub": "Sẵn sàng",
            },
            {
                "label": "Đề xuất chờ duyệt",
                "table": t_tasks,
                "agg": "count_status",
                "status": "PENDING",
                "sub": "HITL Workflow",
            },
            {
                "label": "Đã hoàn tất",
                "table": t_tasks,
                "agg": "count_status",
                "status": "COMPLETED",
                "sub": "Đã xử lý",
            },
        ],
        "tabs": [
            {
                "id": "records",
                "label": "Danh mục chính",
                "table": t_items,
                "singular": "Bản ghi",
                "search_placeholder": "Tìm theo mã, tên, mô tả...",
                "status_field": "status",
                "statuses": list(_DEFAULT_STATUSES),
                "columns": [
                    {
                        "key": "item_code",
                        "label": "Mã hồ sơ",
                        "type": "text",
                        "required": True,
                        "placeholder": "VD: HS-001",
                    },
                    {
                        "key": "name",
                        "label": "Tên gọi",
                        "type": "text",
                        "required": True,
                        "placeholder": "Nhập tên bản ghi",
                    },
                    {
                        "key": "description",
                        "label": "Mô tả chi tiết",
                        "type": "textarea",
                        "required": False,
                    },
                    {
                        "key": "record_date",
                        "label": "Ngày hiệu lực",
                        "type": "date",
                        "required": False,
                    },
                    {
                        "key": "status",
                        "label": "Trạng thái",
                        "type": "select",
                        "required": True,
                    },
                ],
                "seed_rows": [
                    {
                        "item_code": "HS-001",
                        "name": f"Hồ sơ mẫu 1 — {display_name}",
                        "description": description[:140]
                        or "Dữ liệu khởi tạo chuẩn Proteus OS.",
                        "record_date": "2026-12-08",
                        "status": "ACTIVE",
                    },
                    {
                        "item_code": "HS-002",
                        "name": f"Hồ sơ mẫu 2 — {display_name}",
                        "description": "Đang chờ quản trị viên rà soát và phê duyệt.",
                        "record_date": "2026-12-08",
                        "status": "PENDING",
                    },
                ],
            },
            {
                "id": "workflows",
                "label": "Yêu cầu & Phê duyệt",
                "table": t_tasks,
                "singular": "Yêu cầu",
                "search_placeholder": "Tìm theo tiêu đề yêu cầu, người phụ trách...",
                "status_field": "status",
                "statuses": [
                    {"value": "PENDING", "label": "Chờ phê duyệt", "tone": "warning"},
                    {"value": "COMPLETED", "label": "Đã duyệt", "tone": "success"},
                    {"value": "ARCHIVED", "label": "Từ chối", "tone": "danger"},
                ],
                "columns": [
                    {
                        "key": "name",
                        "label": "Tiêu đề yêu cầu",
                        "type": "text",
                        "required": True,
                    },
                    {
                        "key": "assignee",
                        "label": "Người phụ trách",
                        "type": "text",
                        "required": False,
                    },
                    {
                        "key": "due_date",
                        "label": "Hạn xử lý",
                        "type": "date",
                        "required": False,
                    },
                    {
                        "key": "status",
                        "label": "Trạng thái",
                        "type": "select",
                        "required": True,
                    },
                ],
                "seed_rows": [
                    {
                        "name": f"Kiểm định quy trình {display_name}",
                        "assignee": "Quản trị viên",
                        "due_date": "2026-12-10",
                        "status": "PENDING",
                    },
                    {
                        "name": f"Khởi tạo dữ liệu {display_name}",
                        "assignee": "Proteus AI",
                        "due_date": "2026-12-08",
                        "status": "COMPLETED",
                    },
                ],
            },
        ],
    }


def choose_domain_blueprint(prompt: str) -> dict[str, Any]:
    """Tạo blueprint đa tab thông minh dựa trên từ khóa nghiệp vụ tiếng Việt."""
    lowered = prompt.lower()
    display_name = "Phân hệ Nghiệp vụ Tùy chỉnh"
    # Cố gắng tách `Tên phân hệ: ...` nếu frontend gửi kèm
    title_match = re.search(r"tên phân hệ\s*:\s*([^.\n]+)", prompt, re.IGNORECASE)
    if title_match:
        display_name = title_match.group(1).strip()
    else:
        clean_title = re.sub(
            r"^(tạo|sinh|xây dựng)\s+(plugin|phân hệ|module)\s*",
            "",
            prompt.strip(),
            flags=re.IGNORECASE,
        )
        display_name = clean_title[:60].strip() or "Phân hệ Nghiệp vụ"

    desc_match = re.search(
        r"mô tả nghiệp vụ\s*:\s*(.+)$", prompt, re.IGNORECASE | re.DOTALL
    )
    description = (desc_match.group(1).strip() if desc_match else prompt.strip())[:400]

    code_name = sanitize_code_name(display_name)
    prefix = _prefix_from_code(code_name)

    if any(
        k in lowered
        for k in ("phòng khám", "bệnh viện", "bệnh nhân", "y tế", "đơn thuốc")
    ):
        preset = _preset_clinic(prefix)
    elif any(k in lowered for k in ("thư viện", "sách", "bạn đọc", "mượn trả")):
        preset = _preset_library(prefix)
    elif any(
        k in lowered for k in ("kho", "vật tư", "tồn kho", "nhập xuất", "logistics")
    ):
        preset = _preset_warehouse(prefix)
    else:
        preset = _preset_generic(prefix, display_name, description)

    return {
        "code_name": code_name,
        "display_name": display_name,
        "description": description,
        "category": preset["category"],
        "ui_schema": {
            "display_name": display_name,
            "description": description,
            "kpis": preset["kpis"],
            "tabs": [
                {
                    "id": t["id"],
                    "label": t["label"],
                    "table": t["table"],
                    "singular": t["singular"],
                    "search_placeholder": t["search_placeholder"],
                    "status_field": t["status_field"],
                    "statuses": t["statuses"],
                    "columns": t["columns"],
                }
                for t in preset["tabs"]
            ],
        },
        "seed_rows": {t["table"]: t.get("seed_rows", []) for t in preset["tabs"]},
    }


def validate_and_normalize_ui_schema(
    raw_schema: dict[str, Any] | None,
    code_name: str,
    display_name: str,
    description: str,
    allowed_tables: list[str] | None = None,
) -> dict[str, Any]:
    """Chuẩn hóa và kiểm định UI Schema cho Dynamic MFE Renderer."""
    prefix = _prefix_from_code(code_name)
    fallback_table = _safe_sql_ident(f"{prefix}_items", "mod_items")
    schema = dict(raw_schema) if isinstance(raw_schema, dict) else {}

    norm_tabs: list[dict[str, Any]] = []
    seen_tab_ids: set[str] = set()
    seen_tables: set[str] = set()
    table_rename_map: dict[str, str] = {}
    allowed_set = set(allowed_tables) if allowed_tables else None

    for idx, raw_tab in enumerate((schema.get("tabs") or [])[:6]):
        if not isinstance(raw_tab, dict):
            continue
        label = str(raw_tab.get("label") or f"Danh mục {idx + 1}").strip()[:60]
        raw_id = str(raw_tab.get("id") or slugify_vi(label, "-") or f"tab-{idx + 1}")
        tab_id = slugify_vi(raw_id, "-") or f"tab-{idx + 1}"
        if tab_id in seen_tab_ids:
            tab_id = f"{tab_id}-{idx + 1}"
        seen_tab_ids.add(tab_id)

        raw_table = str(raw_tab.get("table") or f"{prefix}_{tab_id.replace('-', '_')}")
        if allowed_set is not None:
            table_name = _safe_sql_ident(raw_table, f"{prefix}_tbl_{idx + 1}")
            if table_name not in allowed_set:
                if allowed_tables:
                    table_name = allowed_tables[min(idx, len(allowed_tables) - 1)]
                else:
                    table_name = fallback_table
        else:
            table_name = ensure_table_prefix(
                raw_table, code_name, tab_id.replace("-", "_") or f"tbl_{idx + 1}"
            )
            if table_name in seen_tables:
                table_name = ensure_table_prefix(
                    f"{table_name}_{idx + 1}",
                    code_name,
                    f"tbl_{idx + 1}",
                )
        seen_tables.add(table_name)
        if raw_table.strip():
            table_rename_map[raw_table.strip()] = table_name
            table_rename_map[_safe_sql_ident(raw_table, table_name)] = table_name

        raw_statuses = raw_tab.get("statuses") or _DEFAULT_STATUSES
        norm_statuses: list[dict[str, str]] = []
        for st in raw_statuses[:6]:
            if isinstance(st, dict) and st.get("value"):
                tone = str(st.get("tone") or "accent")
                norm_statuses.append(
                    {
                        "value": str(st["value"]).strip()[:40],
                        "label": str(st.get("label") or st["value"]).strip()[:40],
                        "tone": tone if tone in _VALID_TONES else "accent",
                    }
                )
        if not norm_statuses:
            norm_statuses = list(_DEFAULT_STATUSES)

        raw_cols = raw_tab.get("columns") or []
        norm_cols: list[dict[str, Any]] = []
        seen_cols: set[str] = set()
        for c_idx, col in enumerate(raw_cols[:10]):
            if not isinstance(col, dict):
                continue
            raw_key = str(
                col.get("key") or col.get("label") or f"col_{c_idx + 1}"
            ).strip()
            if raw_key in {"id", "tenant_id", "created_at", "updated_at", "deleted_at"}:
                continue
            col_key = _safe_sql_ident(raw_key, f"field_{c_idx + 1}")
            if col_key in seen_cols:
                suffix = 2
                while f"{col_key}_{suffix}" in seen_cols:
                    suffix += 1
                col_key = _safe_sql_ident(
                    f"{col_key}_{suffix}", f"field_{c_idx + 1}_{suffix}"
                )
            seen_cols.add(col_key)
            ftype = str(col.get("type") or "text").lower()
            if ftype not in _VALID_FIELD_TYPES:
                ftype = "text"
            norm_cols.append(
                {
                    "key": col_key,
                    "label": str(col.get("label") or col_key).strip()[:60],
                    "type": ftype,
                    "required": bool(col.get("required", col_key == "name")),
                    "placeholder": str(col.get("placeholder") or "").strip()[:120],
                }
            )

        if not any(c["key"] == "name" for c in norm_cols):
            norm_cols.insert(
                0,
                {
                    "key": "name",
                    "label": "Tên gọi",
                    "type": "text",
                    "required": True,
                    "placeholder": "",
                },
            )
        if not any(c["key"] == "status" for c in norm_cols):
            norm_cols.append(
                {
                    "key": "status",
                    "label": "Trạng thái",
                    "type": "select",
                    "required": True,
                    "placeholder": "",
                }
            )

        norm_tabs.append(
            {
                "id": tab_id,
                "label": label,
                "table": table_name,
                "singular": str(raw_tab.get("singular") or label).strip()[:40],
                "search_placeholder": str(
                    raw_tab.get("search_placeholder") or f"Tìm kiếm trong {label}..."
                ).strip()[:120],
                "status_field": (
                    _safe_sql_ident(
                        str(raw_tab.get("status_field") or "status"), "status"
                    )
                    if str(raw_tab.get("status_field") or "status") != "status"
                    else "status"
                ),
                "statuses": norm_statuses,
                "columns": norm_cols,
            }
        )

    if not norm_tabs:
        default_tbl = allowed_tables[0] if allowed_tables else fallback_table
        norm_tabs = [
            {
                "id": "records",
                "label": "Danh mục chính",
                "table": default_tbl,
                "singular": "Bản ghi",
                "search_placeholder": "Tìm theo tên, mô tả...",
                "status_field": "status",
                "statuses": list(_DEFAULT_STATUSES),
                "columns": [
                    {
                        "key": "name",
                        "label": "Tên gọi",
                        "type": "text",
                        "required": True,
                        "placeholder": "",
                    },
                    {
                        "key": "description",
                        "label": "Mô tả",
                        "type": "textarea",
                        "required": False,
                        "placeholder": "",
                    },
                    {
                        "key": "status",
                        "label": "Trạng thái",
                        "type": "select",
                        "required": True,
                        "placeholder": "",
                    },
                ],
            }
        ]

    tab_tables = [t["table"] for t in norm_tabs]
    norm_kpis: list[dict[str, Any]] = []
    for raw_kpi in (schema.get("kpis") or [])[:4]:
        if not isinstance(raw_kpi, dict) or not raw_kpi.get("label"):
            continue
        raw_kpi_tbl = str(raw_kpi.get("table") or tab_tables[0]).strip()
        tbl = table_rename_map.get(raw_kpi_tbl) or _safe_sql_ident(
            raw_kpi_tbl, tab_tables[0]
        )
        tbl = table_rename_map.get(tbl, tbl)
        if tbl not in tab_tables:
            tbl = tab_tables[0]
        agg = str(raw_kpi.get("agg") or "count")
        if agg not in ("count", "count_status", "sum"):
            agg = "count"
        kpi_item: dict[str, Any] = {
            "label": str(raw_kpi["label"]).strip()[:60],
            "table": tbl,
            "agg": agg,
            "sub": str(raw_kpi.get("sub") or "").strip()[:80],
        }
        if agg == "count_status":
            kpi_item["status"] = str(raw_kpi.get("status") or "ACTIVE").strip()[:40]
        if agg == "sum" and raw_kpi.get("field"):
            kpi_item["field"] = _safe_sql_ident(str(raw_kpi["field"]), "quantity")
        norm_kpis.append(kpi_item)

    if not norm_kpis:
        first_tab = norm_tabs[0]
        norm_kpis = [
            {
                "label": f"Tổng {first_tab['label']}",
                "table": first_tab["table"],
                "agg": "count",
                "sub": "Toàn hệ thống",
            },
            {
                "label": "Đang hoạt động",
                "table": first_tab["table"],
                "agg": "count_status",
                "status": "ACTIVE",
                "sub": "Sẵn sàng",
            },
            {
                "label": "Chờ xử lý",
                "table": first_tab["table"],
                "agg": "count_status",
                "status": "PENDING",
                "sub": "Cần rà soát",
            },
            {
                "label": "Đã hoàn tất",
                "table": first_tab["table"],
                "agg": "count_status",
                "status": "COMPLETED",
                "sub": "Đồng bộ NGSI-LD",
            },
        ]

    return {
        "display_name": str(schema.get("display_name") or display_name).strip()[:120],
        "description": str(schema.get("description") or description).strip()[:500],
        "kpis": norm_kpis,
        "tabs": norm_tabs,
    }


_LICENSE_HEADER = "Copyright (c) 2026 CuongKenn & ICTU Team | SPDX-License-Identifier: AGPL-3.0-or-later"


def _tab_slug_for_file(tab: dict[str, Any], idx: int) -> str:
    raw = str(tab.get("id") or f"tab_{idx + 1}")
    cleaned = re.sub(r"[^a-z0-9_]+", "_", raw.lower()).strip("_")
    return cleaned or f"tab_{idx + 1}"


def _build_read_workflow(
    *,
    code_name: str,
    prefix: str,
    display_name: str,
    tab: dict[str, Any],
    tab_slug: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    from app.core.use_cases.universal_read_bridge import is_sensitive_column

    table = tab["table"]
    label = tab["label"]
    cols = [
        c["key"]
        for c in tab.get("columns", [])
        if c.get("key") and not is_sensitive_column(str(c["key"]))
    ]
    select_cols = ", ".join(["id", *cols, "created_at"])
    has_deleted_at = bool(tab.get("soft_delete")) or any(
        str(c.get("key") or "") == "deleted_at" for c in tab.get("columns", [])
    )
    where_sql = " WHERE deleted_at IS NULL" if has_deleted_at else ""
    hook_path = f"{code_name}-{tab_slug.replace('_', '-')}-read"
    wf_id = f"wf_{prefix}_{tab_slug}_read"
    rel_file = f"workflows/{tab_slug}_read.json"

    col_labels = ", ".join(
        f"{c['key']}: '{c['label']}'"
        for c in tab.get("columns", [])
        if c.get("key") and not is_sensitive_column(str(c["key"]))
    )
    js_code = (
        "const body = $('Webhook').first()?.json?.body || {};\n"
        "const raw = String(body.parameters?.keyword || body.parameters?.query || body.keyword || body.query || '').trim().toLowerCase();\n"
        "const rows = $input.all().map((item) => item.json).filter((r) => r && r.id);\n"
        "const filtered = raw ? rows.filter((r) => JSON.stringify(r).toLowerCase().includes(raw)) : rows;\n"
        f"const labels = {{{col_labels}}};\n"
        "let md = '';\n"
        "if (filtered.length === 0) {\n"
        f"  md = 'Không tìm thấy bản ghi phù hợp trong **{label}**.';\n"
        "} else {\n"
        f"  md = `**{label} (${{filtered.length}} bản ghi):**\\n`;\n"
        "  filtered.slice(0, 15).forEach((r, idx) => {\n"
        "    const title = r.name || r.id;\n"
        "    const extras = Object.entries(labels)\n"
        "      .filter(([k]) => k !== 'name' && r[k] !== null && r[k] !== undefined && r[k] !== '')\n"
        "      .map(([k, lbl]) => `${lbl}: ${r[k]}`)\n"
        "      .join(' | ');\n"
        "    md += `${idx + 1}. **${title}**${extras ? ' — ' + extras : ''}\\n`;\n"
        "  });\n"
        "}\n"
        f"return [{{ json: {{ markdown: md, data: filtered, count: filtered.length, message: filtered.length ? 'Đã lấy dữ liệu từ PostgreSQL.' : 'Chưa có dữ liệu.' }} }}];"
    )

    wf_json: dict[str, Any] = {
        "_license": _LICENSE_HEADER,
        "name": f"{display_name} - Tra cứu {label}",
        "nodes": [
            {
                "parameters": {
                    "httpMethod": "POST",
                    "path": hook_path,
                    "responseMode": "lastNode",
                    "options": {},
                },
                "name": "Webhook",
                "type": "n8n-nodes-base.webhook",
                "typeVersion": 1,
                "position": [240, 300],
                "webhookId": f"{hook_path}-wh",
            },
            {
                "parameters": {
                    "operation": "executeQuery",
                    "query": f"SELECT {select_cols} FROM {{{{TENANT_SCHEMA}}}}.{table}{where_sql} ORDER BY created_at DESC LIMIT 50;",
                    "options": {},
                },
                "name": "Query Records",
                "type": "n8n-nodes-base.postgres",
                "typeVersion": 2.1,
                "alwaysOutputData": True,
                "position": [480, 300],
                "credentials": {"postgres": {"id": "", "name": "ProteusDB_Real"}},
            },
            {
                "parameters": {"jsCode": js_code},
                "name": "Format Markdown",
                "type": "n8n-nodes-base.code",
                "typeVersion": 1,
                "position": [720, 300],
            },
        ],
        "connections": {
            "Webhook": {
                "main": [[{"node": "Query Records", "type": "main", "index": 0}]]
            },
            "Query Records": {
                "main": [[{"node": "Format Markdown", "type": "main", "index": 0}]]
            },
        },
        "active": False,
        "settings": {"executionOrder": "v1"},
    }
    manifest_entry = {
        "id": wf_id,
        "file": rel_file,
        "name": f"{display_name} - Tra cứu {label}",
        "description": f"Đọc, tìm kiếm và liệt kê danh sách {label} từ bảng {table}.",
        "trigger": "webhook",
        "webhook_path": hook_path,
    }
    return manifest_entry, {rel_file: wf_json}


def _build_create_workflow(
    *,
    code_name: str,
    prefix: str,
    display_name: str,
    tab: dict[str, Any],
    tab_slug: str,
    tab_idx: int = 0,
) -> tuple[dict[str, Any], dict[str, Any]]:
    table = tab["table"]
    label = tab["label"]
    singular = tab.get("singular") or label
    cols = list(tab.get("columns", []))
    statuses = [
        str(s.get("value") or "").strip()
        for s in (tab.get("statuses") or [])
        if isinstance(s, dict) and s.get("value")
    ]
    default_status = statuses[0] if statuses else "ACTIVE"
    _pending_st = {
        "PENDING",
        "PENDING_APPROVAL",
        "WAITING",
        "WAITING_APPROVAL",
        "DRAFT",
        "NEW",
        "SUBMITTED",
        "CHO_DUYET",
        "CHUA_DUYET",
        "NHAP",
    }
    approved_status = default_status
    if default_status.upper() in _pending_st or default_status.upper().startswith(
        ("PENDING", "DRAFT", "WAIT", "CHO_")
    ):
        approved_status = next(
            (
                v
                for pref in (
                    "APPROVED",
                    "DA_DUYET",
                    "ACTIVE",
                    "DANG_HIEU_LUC",
                    "CONFIRMED",
                    "IN_PROGRESS",
                    "OPEN",
                )
                for v in statuses
                if v.upper() == pref
            ),
            next(
                (v for v in statuses if v.upper() not in _pending_st),
                "APPROVED",
            ),
        )

    insert_cols = [c["key"] for c in cols]
    placeholders: list[str] = []
    replacements: list[str] = []
    for idx, col in enumerate(cols, start=1):
        key = col["key"]
        ftype = col.get("type", "text")
        expr_base = f"$json.body.parameters?.{key} ?? $json.body.{key}"
        if ftype == "number":
            placeholders.append(
                f"CASE WHEN NULLIF(${idx}::text, '') ~ '^-?[0-9]+(\\.[0-9]+)?$' "
                f"THEN (${idx}::text)::numeric ELSE 0 END"
            )
            replacements.append(f"({expr_base} ?? '')")
        elif ftype == "date":
            placeholders.append(
                f"CASE WHEN NULLIF(${idx}::text, '') ~ '^[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}$' "
                f"THEN (${idx}::text)::date ELSE NULL END"
            )
            replacements.append(f"({expr_base} ?? '')")
        elif key == "name":
            placeholders.append(f"COALESCE(NULLIF(${idx}::text, ''), 'Bản ghi mới')")
            replacements.append(
                f"(($json.body.parameters?.name || $json.body.name || $json.body.parameters?.raw_input || $json.body.raw_input || 'Bản ghi {singular}').toString().slice(0, 200))"
            )
        elif key == "status":
            placeholders.append(
                f"COALESCE(NULLIF(${idx}::text, ''), '{default_status}')"
            )
            replacements.append(
                f"(({expr_base}) || ($json.body.hitl_approved ? '{approved_status}' : '{default_status}'))"
            )
        else:
            placeholders.append(f"NULLIF(${idx}::text, '')")
            replacements.append(f"({expr_base} ?? '')")

    hook_path = (
        f"{code_name}-items-sync"
        if tab_idx == 0 and table.endswith("_items")
        else f"{code_name}-{tab_slug.replace('_', '-')}-create"
    )
    wf_id = f"wf_{prefix}_{tab_slug}_create"
    rel_file = f"workflows/{tab_slug}_create.json"
    insert_sql = (
        f"INSERT INTO {{{{TENANT_SCHEMA}}}}.{table} ({', '.join(insert_cols)}) "
        f"VALUES ({', '.join(placeholders)}) RETURNING *;"
    )

    wf_json: dict[str, Any] = {
        "_license": _LICENSE_HEADER,
        "name": f"{display_name} - Tạo mới {label}",
        "nodes": [
            {
                "parameters": {
                    "httpMethod": "POST",
                    "path": hook_path,
                    "responseMode": "lastNode",
                    "options": {},
                },
                "name": "Webhook",
                "type": "n8n-nodes-base.webhook",
                "typeVersion": 1,
                "position": [240, 300],
                "webhookId": f"{hook_path}-wh",
            },
            {
                "parameters": {
                    "operation": "executeQuery",
                    "query": insert_sql,
                    "options": {
                        "queryReplacement": f"={{{{[{', '.join(replacements)}]}}}}"
                    },
                },
                "name": "Insert Record",
                "type": "n8n-nodes-base.postgres",
                "typeVersion": 2.1,
                "position": [480, 300],
                "credentials": {"postgres": {"id": "", "name": "ProteusDB_Real"}},
            },
            {
                "parameters": {
                    "resource": "message",
                    "operation": "post",
                    "channelId": "YOUR_CHANNEL_ID",
                    "message": (
                        f"=🆕 **[{display_name}]** Đã tạo mới {singular}: "
                        "**{{$json.name || $json.id}}** (Trạng thái: {{$json.status || 'ACTIVE'}})"
                    ),
                },
                "name": "Notify Mattermost",
                "type": "n8n-nodes-base.mattermost",
                "typeVersion": 1,
                "continueOnFail": True,
                "position": [720, 300],
                "credentials": {"mattermostApi": {"id": "", "name": "ProteusMM"}},
            },
            {
                "parameters": {
                    "jsCode": (
                        "const rec = $('Insert Record').first()?.json || {};\n"
                        f"return [{{ json: {{ ok: Boolean(rec.id), table: '{table}', record: rec, message: 'Đã tạo mới {singular} thành công!' }} }}];"
                    )
                },
                "name": "Respond Result",
                "type": "n8n-nodes-base.code",
                "typeVersion": 1,
                "position": [960, 300],
            },
        ],
        "connections": {
            "Webhook": {
                "main": [[{"node": "Insert Record", "type": "main", "index": 0}]]
            },
            "Insert Record": {
                "main": [[{"node": "Notify Mattermost", "type": "main", "index": 0}]]
            },
            "Notify Mattermost": {
                "main": [[{"node": "Respond Result", "type": "main", "index": 0}]]
            },
        },
        "active": False,
        "settings": {"executionOrder": "v1"},
    }
    manifest_entry = {
        "id": wf_id,
        "file": rel_file,
        "name": f"{display_name} - Tạo mới {label}",
        "description": f"Thêm mới một bản ghi {singular} vào bảng {table} và gửi thông báo Mattermost.",
        "trigger": "webhook",
        "webhook_path": hook_path,
    }
    return manifest_entry, {rel_file: wf_json}


def _build_status_update_workflow(
    *,
    code_name: str,
    prefix: str,
    display_name: str,
    primary_tab: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    table = primary_tab["table"]
    singular = primary_tab.get("singular") or primary_tab["label"]
    status_field = primary_tab.get("status_field") or "status"
    hook_path = f"{code_name}-status-update"
    wf_id = f"wf_{prefix}_status_update"
    rel_file = "workflows/status_update.json"

    update_sql = (
        f"UPDATE {{{{TENANT_SCHEMA}}}}.{table} "
        f"SET {status_field} = COALESCE(NULLIF($2::text, ''), 'COMPLETED'), updated_at = NOW() "
        f"WHERE id::text = $1 OR ($1 <> '' AND LOWER(COALESCE(name, '')) LIKE LOWER('%' || $1 || '%')) "
        "RETURNING *;"
    )
    wf_json: dict[str, Any] = {
        "_license": _LICENSE_HEADER,
        "name": f"{display_name} - Phê duyệt & Cập nhật trạng thái",
        "nodes": [
            {
                "parameters": {
                    "httpMethod": "POST",
                    "path": hook_path,
                    "responseMode": "lastNode",
                    "options": {},
                },
                "name": "Webhook",
                "type": "n8n-nodes-base.webhook",
                "typeVersion": 1,
                "position": [240, 300],
                "webhookId": f"{hook_path}-wh",
            },
            {
                "parameters": {
                    "operation": "executeQuery",
                    "query": update_sql,
                    "options": {
                        "queryReplacement": (
                            "={{$json.body.parameters?.id || $json.body.id || $json.body.parameters?.name || $json.body.name || ''}},"
                            "={{$json.body.parameters?.status || $json.body.status || 'COMPLETED'}}"
                        )
                    },
                },
                "name": "Update Status",
                "type": "n8n-nodes-base.postgres",
                "typeVersion": 2.1,
                "alwaysOutputData": True,
                "position": [480, 300],
                "credentials": {"postgres": {"id": "", "name": "ProteusDB_Real"}},
            },
            {
                "parameters": {
                    "conditions": {
                        "string": [
                            {"value1": "={{$json.id}}", "operation": "isNotEmpty"}
                        ]
                    }
                },
                "name": "Record Found?",
                "type": "n8n-nodes-base.if",
                "typeVersion": 1,
                "position": [720, 300],
            },
            {
                "parameters": {
                    "resource": "message",
                    "operation": "post",
                    "channelId": "YOUR_CHANNEL_ID",
                    "message": (
                        f"=✅ **[{display_name}]** Đã cập nhật trạng thái {singular}: "
                        f"**{{{{$('Update Status').item.json.name || $('Update Status').item.json.id}}}}** → "
                        f"`{{{{$('Update Status').item.json.{status_field}}}}}`"
                    ),
                },
                "name": "Notify Mattermost",
                "type": "n8n-nodes-base.mattermost",
                "typeVersion": 1,
                "continueOnFail": True,
                "position": [960, 200],
                "credentials": {"mattermostApi": {"id": "", "name": "ProteusMM"}},
            },
            {
                "parameters": {
                    "jsCode": (
                        "const rec = $('Update Status').first()?.json || {};\n"
                        "return [{ json: { ok: true, record: rec, message: `Đã cập nhật trạng thái: ${rec.name || rec.id}` } }];"
                    )
                },
                "name": "Respond Updated",
                "type": "n8n-nodes-base.code",
                "typeVersion": 1,
                "position": [1200, 200],
            },
            {
                "parameters": {
                    "jsCode": (
                        f"return [{{ json: {{ ok: false, message: 'Không tìm thấy bản ghi {singular} phù hợp để cập nhật trạng thái.' }} }}];"
                    )
                },
                "name": "Respond Not Found",
                "type": "n8n-nodes-base.code",
                "typeVersion": 1,
                "position": [960, 420],
            },
        ],
        "connections": {
            "Webhook": {
                "main": [[{"node": "Update Status", "type": "main", "index": 0}]]
            },
            "Update Status": {
                "main": [[{"node": "Record Found?", "type": "main", "index": 0}]]
            },
            "Record Found?": {
                "main": [
                    [{"node": "Notify Mattermost", "type": "main", "index": 0}],
                    [{"node": "Respond Not Found", "type": "main", "index": 0}],
                ]
            },
            "Notify Mattermost": {
                "main": [[{"node": "Respond Updated", "type": "main", "index": 0}]]
            },
        },
        "active": False,
        "settings": {"executionOrder": "v1"},
    }
    manifest_entry = {
        "id": wf_id,
        "file": rel_file,
        "name": f"{display_name} - Phê duyệt & Cập nhật trạng thái",
        "description": f"Phê duyệt hoặc chuyển trạng thái bản ghi {singular} trong bảng {table}.",
        "trigger": "webhook",
        "webhook_path": hook_path,
    }
    return manifest_entry, {rel_file: wf_json}


def _build_pending_alert_workflow(
    *,
    prefix: str,
    display_name: str,
    primary_tab: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    table = primary_tab["table"]
    label = primary_tab["label"]
    status_field = primary_tab.get("status_field") or "status"
    wf_id = f"wf_{prefix}_pending_alert"
    rel_file = "workflows/pending_alert.json"

    wf_json: dict[str, Any] = {
        "_license": _LICENSE_HEADER,
        "name": f"{display_name} - Cảnh báo tồn đọng định kỳ",
        "nodes": [
            {
                "parameters": {
                    "rule": {
                        "interval": [
                            {"field": "cronExpression", "expression": "0 8 * * 1-5"}
                        ]
                    }
                },
                "name": "Schedule - Daily 08:00",
                "type": "n8n-nodes-base.scheduleTrigger",
                "typeVersion": 1,
                "position": [240, 300],
            },
            {
                "parameters": {
                    "operation": "executeQuery",
                    "query": (
                        f"SELECT id, name, {status_field}, created_at FROM {{{{TENANT_SCHEMA}}}}.{table} "
                        f"WHERE {status_field} = 'PENDING' ORDER BY created_at ASC LIMIT 20;"
                    ),
                    "options": {},
                },
                "name": "Query Pending Records",
                "type": "n8n-nodes-base.postgres",
                "typeVersion": 2.1,
                "alwaysOutputData": True,
                "position": [480, 300],
                "credentials": {"postgres": {"id": "", "name": "ProteusDB_Real"}},
            },
            {
                "parameters": {
                    "conditions": {
                        "number": [
                            {
                                "value1": "={{$items().filter(i => i.json && i.json.id).length}}",
                                "operation": "larger",
                                "value2": 0,
                            }
                        ]
                    }
                },
                "name": "Has Pending?",
                "type": "n8n-nodes-base.if",
                "typeVersion": 1,
                "position": [720, 300],
            },
            {
                "parameters": {
                    "resource": "message",
                    "operation": "post",
                    "channelId": "YOUR_CHANNEL_ID",
                    "message": (
                        f"=⏰ **[{display_name}]** Hiện có **{{{{$items().filter(i => i.json && i.json.id).length}}}}** "
                        f"mục `{label}` ở trạng thái `PENDING` cần xử lý."
                    ),
                },
                "name": "Alert Mattermost",
                "type": "n8n-nodes-base.mattermost",
                "typeVersion": 1,
                "continueOnFail": True,
                "position": [960, 200],
                "credentials": {"mattermostApi": {"id": "", "name": "ProteusMM"}},
            },
        ],
        "connections": {
            "Schedule - Daily 08:00": {
                "main": [
                    [{"node": "Query Pending Records", "type": "main", "index": 0}]
                ]
            },
            "Query Pending Records": {
                "main": [[{"node": "Has Pending?", "type": "main", "index": 0}]]
            },
            "Has Pending?": {
                "main": [[{"node": "Alert Mattermost", "type": "main", "index": 0}], []]
            },
        },
        "active": False,
        "settings": {"executionOrder": "v1"},
    }
    manifest_entry = {
        "id": wf_id,
        "file": rel_file,
        "name": f"{display_name} - Cảnh báo tồn đọng định kỳ",
        "description": f"Kiểm tra các mục đang chờ xử lý (PENDING) trong {label} mỗi sáng ngày làm việc.",
        "trigger": "cron",
        "cron_expression": "0 8 * * 1-5",
    }
    return manifest_entry, {rel_file: wf_json}


def build_workflows_from_ui_schema(
    code_name: str,
    display_name: str,
    ui_schema: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Sinh bộ workflows n8n hoàn chỉnh theo từng tab + 2 workflow điều phối chung."""
    prefix = _prefix_from_code(code_name)
    tabs = list(ui_schema.get("tabs") or [])
    manifest_entries: list[dict[str, Any]] = []
    files_map: dict[str, dict[str, Any]] = {}
    used_slugs: set[str] = set()

    for idx, tab in enumerate(tabs):
        tab_slug = _tab_slug_for_file(tab, idx)
        if tab_slug in used_slugs:
            tab_slug = f"{tab_slug}_{idx + 1}"
        used_slugs.add(tab_slug)

        m_read, f_read = _build_read_workflow(
            code_name=code_name,
            prefix=prefix,
            display_name=display_name,
            tab=tab,
            tab_slug=tab_slug,
        )
        m_create, f_create = _build_create_workflow(
            code_name=code_name,
            prefix=prefix,
            display_name=display_name,
            tab=tab,
            tab_slug=tab_slug,
            tab_idx=idx,
        )
        manifest_entries.extend([m_read, m_create])
        files_map.update(f_read)
        files_map.update(f_create)

    if tabs:
        m_upd, f_upd = _build_status_update_workflow(
            code_name=code_name,
            prefix=prefix,
            display_name=display_name,
            primary_tab=tabs[0],
        )
        m_cron, f_cron = _build_pending_alert_workflow(
            prefix=prefix,
            display_name=display_name,
            primary_tab=tabs[0],
        )
        manifest_entries.extend([m_upd, m_cron])
        files_map.update(f_upd)
        files_map.update(f_cron)

    return manifest_entries, files_map


def build_workflows_preview_list(
    code_name: str,
    display_name: str,
    ui_schema: dict[str, Any],
) -> list[dict[str, Any]]:
    """Tạo danh sách mô tả workflows để UI Studio hiển thị trực quan cho Admin."""
    entries, files_map = build_workflows_from_ui_schema(
        code_name, display_name, ui_schema
    )
    previews: list[dict[str, Any]] = []
    for entry in entries:
        wf_json = files_map.get(entry["file"]) or {}
        nodes = wf_json.get("nodes") or []
        previews.append(
            {
                "id": entry["id"],
                "file": entry["file"],
                "name": entry["name"],
                "trigger": entry["trigger"],
                "node_count": len(nodes),
                "nodes": [str(n.get("name") or "") for n in nodes],
                "json_content": json.dumps(wf_json, ensure_ascii=False, indent=2),
            }
        )
    return previews


def build_process_and_sla_from_ui_schema(
    code_name: str,
    ui_schema: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Tự động sinh đặc tả Poka-Yoke (`process`) và `sla` từ `ui_schema` của AI Studio."""
    prefix = _prefix_from_code(code_name)
    manager_role = f"{prefix}_manager"
    tabs = [t for t in (ui_schema.get("tabs") or []) if isinstance(t, dict)]

    pending_bucket = {"PENDING", "PENDING_APPROVAL", "DRAFT", "NEW", "QUEUED"}
    done_bucket = {
        "COMPLETED",
        "APPROVED",
        "DONE",
        "RESOLVED",
        "CLOSED",
        "PAID",
        "RETURNED",
    }
    archive_bucket = {
        "ARCHIVED",
        "REJECTED",
        "CANCELLED",
        "CANCELED",
        "INACTIVE",
        "EXPIRED",
        "SUSPENDED",
    }

    entities_by_table: dict[str, dict[str, Any]] = {}
    pending_tables: list[str] = []

    for tab_idx, tab in enumerate(tabs):
        raw_tbl = str(tab.get("table") or "").strip()
        tbl = ensure_table_prefix(raw_tbl, code_name, f"tbl_{tab_idx + 1}")
        if tbl in entities_by_table:
            continue

        status_field = _safe_sql_ident(
            str(tab.get("status_field") or "status"), "status"
        )
        raw_statuses = tab.get("statuses") or _DEFAULT_STATUSES
        states: list[str] = []
        status_labels: dict[str, str] = {}
        for st in raw_statuses:
            if not isinstance(st, dict):
                continue
            val = str(st.get("value") or "").strip()
            if not val or val in status_labels:
                continue
            states.append(val)
            status_labels[val] = str(st.get("label") or val).strip() or val
        if not states:
            states = [s["value"] for s in _DEFAULT_STATUSES]
            status_labels = {s["value"]: s["label"] for s in _DEFAULT_STATUSES}

        initial_state = "PENDING" if "PENDING" in states else states[0]

        required_fields: list[str] = []
        col_labels: dict[str, str] = {}
        all_col_keys: list[str] = []
        for col in tab.get("columns") or []:
            if not isinstance(col, dict):
                continue
            key = _safe_sql_ident(str(col.get("key") or ""), "field_col")
            if not key or key == status_field:
                continue
            all_col_keys.append(key)
            col_labels[key] = str(col.get("label") or key).strip() or key
            if (
                bool(col.get("required"))
                and key not in required_fields
                and not is_sensitive_column(key)
            ):
                required_fields.append(key)

        if not required_fields and "name" in all_col_keys:
            required_fields = ["name"]

        req_label_text = ", ".join(col_labels.get(k, k) for k in required_fields)

        pending_states = [s for s in states if s.upper() in pending_bucket]
        done_states = [s for s in states if s.upper() in done_bucket]
        archive_states = [s for s in states if s.upper() in archive_bucket]
        active_states = [
            s
            for s in states
            if s not in pending_states
            and s not in done_states
            and s not in archive_states
        ]

        if pending_states:
            pending_tables.append(tbl)

        transitions_map: dict[tuple[str, str], dict[str, Any]] = {}

        def _add_transition(
            from_st: str,
            to_st: str,
            *,
            enforce_required: bool = True,
            allowed_roles: list[str] | None = None,
        ) -> None:
            if not from_st or not to_st or from_st == to_st:
                return
            key = (from_st, to_st)
            if key in transitions_map:
                return
            req_list = list(required_fields) if enforce_required else []
            roles_list = list(allowed_roles or [])
            to_label = status_labels.get(to_st, to_st)
            if req_list:
                err_msg = (
                    f"Vui lòng điền đầy đủ thông tin bắt buộc ({req_label_text}) "
                    f"trước khi chuyển sang trạng thái '{to_label}'."
                )
            elif roles_list:
                err_msg = (
                    f"Chỉ quản trị viên phân hệ ({', '.join(roles_list)}) mới được phép "
                    f"chuyển sang trạng thái '{to_label}'."
                )
            else:
                err_msg = None

            tr: dict[str, Any] = {
                "from": from_st,
                "to": to_st,
            }
            if req_list:
                tr["required_fields"] = req_list
            if req_list or roles_list:
                guard: dict[str, Any] = {}
                if req_list:
                    guard["required_fields"] = req_list
                if roles_list:
                    guard["allowed_roles"] = roles_list
                if err_msg:
                    guard["error_message"] = err_msg
                tr["guard"] = guard
            transitions_map[key] = tr

        for p_st in pending_states:
            for a_st in active_states:
                _add_transition(p_st, a_st, enforce_required=True)
            for d_st in done_states:
                _add_transition(
                    p_st,
                    d_st,
                    enforce_required=True,
                    allowed_roles=[manager_role],
                )
            for ar_st in archive_states:
                _add_transition(
                    p_st,
                    ar_st,
                    enforce_required=False,
                    allowed_roles=[manager_role],
                )

        for a_st in active_states:
            for d_st in done_states:
                _add_transition(a_st, d_st, enforce_required=True)
            for p_st in pending_states:
                _add_transition(a_st, p_st, enforce_required=False)
            for ar_st in archive_states:
                _add_transition(
                    a_st,
                    ar_st,
                    enforce_required=True,
                    allowed_roles=[manager_role],
                )

        for d_st in done_states:
            for ar_st in archive_states:
                _add_transition(
                    d_st,
                    ar_st,
                    enforce_required=False,
                    allowed_roles=[manager_role],
                )

        reopen_target = (
            active_states[0]
            if active_states
            else (pending_states[0] if pending_states else states[0])
        )
        for ar_st in archive_states:
            _add_transition(
                ar_st,
                reopen_target,
                enforce_required=True,
                allowed_roles=[manager_role],
            )
        if not archive_states:
            for d_st in done_states:
                _add_transition(
                    d_st,
                    reopen_target,
                    enforce_required=True,
                    allowed_roles=[manager_role],
                )

        if not transitions_map and len(states) >= 2:
            for i in range(len(states) - 1):
                _add_transition(states[i], states[i + 1], enforce_required=True)
            _add_transition(
                states[-1],
                states[0],
                enforce_required=True,
                allowed_roles=[manager_role],
            )

        entities_by_table[tbl] = {
            "table": tbl,
            "status_field": status_field,
            "initial_state": initial_state,
            "states": states,
            "transitions": list(transitions_map.values()),
        }

    entities = list(entities_by_table.values())
    process_dict: dict[str, Any] = {"entities": entities}

    sla_rules: list[dict[str, Any]] = []
    if entities:
        primary_tbl = entities[0]["table"]
        sla_rules.append(
            {
                "table": primary_tbl,
                "response_hours": 4,
                "resolve_hours": 24,
                "escalate_to_role": manager_role,
                "warning_threshold_pct": 80,
            }
        )
        secondary_pending = next((t for t in pending_tables if t != primary_tbl), None)
        if secondary_pending:
            sla_rules.append(
                {
                    "table": secondary_pending,
                    "response_hours": 4,
                    "resolve_hours": 24,
                    "escalate_to_role": manager_role,
                    "warning_threshold_pct": 80,
                }
            )

    sla_dict: dict[str, Any] = {
        "business_hours_only": True,
        "rules": sla_rules,
    }
    return process_dict, sla_dict


def build_manifest_and_sql_from_ui_schema(
    code_name: str,
    display_name: str,
    description: str,
    ui_schema: dict[str, Any],
    *,
    category: str = "Operations",
    seed_rows: dict[str, list[dict[str, Any]]] | None = None,
    reviewed: bool = False,
) -> tuple[str, str]:
    """Sinh manifest.yaml + db/seed_data.sql đồng bộ 100% với UI Schema."""
    ui_schema = validate_and_normalize_ui_schema(
        ui_schema,
        code_name=code_name,
        display_name=display_name,
        description=description,
    )
    prefix = _prefix_from_code(code_name)
    norm_category = category if category in VALID_PLUGIN_CATEGORIES else "Operations"

    # Tập hợp bảng theo thứ tự tab (gộp cột nếu 2 tab cùng trỏ 1 bảng)
    table_cols: dict[str, list[dict[str, Any]]] = {}
    for tab in ui_schema.get("tabs", []):
        tbl = tab["table"]
        cols = table_cols.setdefault(tbl, [])
        seen = {c["key"] for c in cols}
        for col in tab.get("columns", []):
            if col["key"] not in seen:
                cols.append(col)
                seen.add(col["key"])

    tables = list(table_cols.keys())
    primary_table = tables[0]
    entity_type = (
        "".join(w.capitalize() for w in code_name.split("-") if w and w != "module")
        + "Item"
    )

    workflow_entries, _ = build_workflows_from_ui_schema(
        code_name, display_name, ui_schema
    )
    process_cfg, sla_cfg = build_process_and_sla_from_ui_schema(code_name, ui_schema)

    manifest_dict: dict[str, Any] = {
        "name": code_name,
        "display_name": display_name,
        "version": "1.0.0",
        "description": description
        or f"Phân hệ {display_name} sinh bởi AI Plugin Studio.",
        "author": "Proteus AI Studio",
        "license": "AGPL-3.0-or-later",
        "category": norm_category,
        "is_official": False,
        "synthesized": True,
        "reviewed": reviewed,
        "tags": [prefix, "proteus-sdk", "ai-synthesized"],
        "credentials_schema": [],
        "compatibility": {
            "proteus_os_min_version": "1.0.0",
            "dsl_spec_version": "1.0",
        },
        "database": {
            "tables": tables,
            "seed_file": "db/seed_data.sql",
            "default_config": {"require_hitl_approval": True},
        },
        "workflows": workflow_entries,
        "dashboards": [
            {
                "file": "dashboards/overview.json",
                "name": f"{display_name} — Tổng quan BI",
                "description": f"Biểu đồ tổng quan phân hệ {display_name}",
            }
        ],
        "ui": {"external_url": f"${{PLUGINS_MFE_URL}}/{code_name}"},
        "roles": [
            {
                "name": f"{prefix}_manager",
                "display_name": f"{display_name} Manager",
                "description": f"Quản trị viên phân hệ {display_name}",
                "permissions": [
                    f"{prefix}:*:read",
                    f"{prefix}:*:write",
                    f"{prefix}:*:approve",
                ],
            },
            {
                "name": f"{prefix}_viewer",
                "display_name": f"{display_name} Viewer",
                "description": f"Quyền tra cứu chỉ đọc trên phân hệ {display_name}",
                "permissions": [f"{prefix}:*:read"],
            },
        ],
        "ngsi": {
            "entities": [
                {
                    "table": primary_table,
                    "type": entity_type,
                    "id_pattern": f"urn:ngsi-ld:{entity_type}:{{tenant}}:{{id}}",
                    "attributes": [
                        {"column": col["key"], "target": col["key"], "type": "Property"}
                        for col in table_cols[primary_table]
                        if col["key"] not in PROHIBITED_NGSI_COLUMNS
                    ][:5]
                    or [{"column": "name", "target": "name", "type": "Property"}],
                    "relationships": [],
                }
            ]
        },
        "process": process_cfg,
        "sla": sla_cfg,
    }
    manifest_yaml = yaml.safe_dump(manifest_dict, allow_unicode=True, sort_keys=False)

    sql_blocks: list[str] = [
        f"-- Copyright (c) 2026 CuongKenn & ICTU Team\n"
        f"-- SPDX-License-Identifier: AGPL-3.0-or-later\n"
        f"-- Multi-Tenant Schema cho {code_name} (C4 Sandbox Ready)\n"
    ]

    for tbl_idx, tbl in enumerate(tables):
        cols = table_cols[tbl]
        col_defs = ["    id UUID PRIMARY KEY DEFAULT gen_random_uuid()"]
        for col in cols:
            col_defs.append(
                f"    {col['key']} {_sql_type_for_column(col['type'], col['key'])}"
            )
        col_defs.append("    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()")
        col_defs.append("    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()")
        create_stmt = (
            f"CREATE TABLE IF NOT EXISTS {tbl} (\n" + ",\n".join(col_defs) + "\n);"
        )
        sql_blocks.append(create_stmt)

        rows_for_tbl = (seed_rows or {}).get(tbl) or []
        if not rows_for_tbl:
            # Sinh 2 bản ghi mẫu an toàn để UI có dữ liệu thật ngay khi mở
            default_status = "ACTIVE"
            for tab in ui_schema.get("tabs", []):
                if tab["table"] == tbl and tab.get("statuses"):
                    default_status = tab["statuses"][0]["value"]
                    break
            row1: dict[str, Any] = {}
            for col in cols:
                if col["key"] == "status":
                    row1[col["key"]] = default_status
                elif col["type"] == "number":
                    row1[col["key"]] = 10
                elif col["type"] == "date":
                    row1[col["key"]] = "2026-12-08"
                elif col["key"] == "name":
                    row1[col["key"]] = f"Dữ liệu mẫu 1 — {display_name}"
                else:
                    row1[col["key"]] = f"Mẫu {col['label']}"
            rows_for_tbl = [row1]

        col_keys = ["id"] + [c["key"] for c in cols]
        col_type_map = {c["key"]: c["type"] for c in cols}
        for r_idx, row in enumerate(rows_for_tbl[:5]):
            row_uuid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{code_name}:{tbl}:{r_idx}"))
            vals = [f"'{row_uuid}'"] + [
                _sql_literal(row.get(c_key), col_type_map[c_key])
                for c_key in col_keys[1:]
            ]
            insert_stmt = (
                f"INSERT INTO {tbl} ({', '.join(col_keys)})\n"
                f"VALUES ({', '.join(vals)})\n"
                f"ON CONFLICT (id) DO NOTHING;"
            )
            sql_blocks.append(insert_stmt)

    seed_sql = "\n\n".join(sql_blocks) + "\n"
    return manifest_yaml, seed_sql


def validate_declarative_artifacts(
    code_name: str,
    manifest_yaml: str,
    seed_sql: str,
    ui_schema: dict[str, Any],
) -> tuple[PluginManifest, dict[str, Any], dict[str, Any]]:
    """Kiểm định 3 lớp: code_name + ManifestValidator + C4 SQL Sandbox + UI Schema."""
    if (
        not SAFE_PLUGIN_NAME_PATTERN.match(code_name)
        or len(code_name) > MAX_PLUGIN_NAME_LENGTH
    ):
        raise ValueError(f"Mã plugin '{code_name}' không hợp lệ (chỉ dùng kebab-case).")
    if code_name in PROTECTED_PLUGIN_NAMES:
        raise ValueError(
            f"Plugin '{code_name}' thuộc nhóm chính thức, không được ghi đè."
        )

    validator = ManifestValidator()
    validator.validate_yaml_string(manifest_yaml)
    raw_manifest = yaml.safe_load(manifest_yaml)
    if not isinstance(raw_manifest, dict):
        raise ValueError("manifest_yaml không phải YAML mapping hợp lệ.")
    if str(raw_manifest.get("name") or "").strip() != code_name:
        raise ValueError("Trường `name` trong manifest.yaml phải khớp với `code_name`.")

    manifest = PluginManifest(**raw_manifest)
    statements = _split_seed_statements_safe(seed_sql)
    if not statements:
        raise ValueError("seed_sql không được để trống.")
    for stmt in statements:
        _validate_seed_statement(stmt)

    allowed_tables = list(manifest.database.tables) if manifest.database else []
    norm_ui = validate_and_normalize_ui_schema(
        ui_schema,
        code_name=code_name,
        display_name=manifest.display_name,
        description=manifest.description,
        allowed_tables=allowed_tables,
    )
    return manifest, raw_manifest, norm_ui


async def publish_studio_plugin(
    *,
    code_name: str,
    display_name: str,
    description: str,
    manifest_yaml: str,
    seed_sql: str,
    ui_schema: dict[str, Any],
    reviewed: bool,
    plugin_repo: Any,
    parser: LocalManifestParser | None = None,
    session: Any | None = None,
) -> dict[str, Any]:
    """Lưu plugin đã được Admin duyệt (#689) vào RUNTIME_PLUGINS_DIR & upsert DB."""
    if not reviewed:
        raise ValueError(
            "Cần xác nhận kiểm duyệt của quản trị viên (Human Review #689) trước khi xuất bản."
        )

    manifest_parser = parser or LocalManifestParser()
    official_base = manifest_parser.plugins_dir.resolve()
    if (official_base / code_name).exists():
        raise ValueError(f"Plugin '{code_name}' đã tồn tại trong thư mục chính thức.")

    manifest, raw_manifest, norm_ui = validate_declarative_artifacts(
        code_name=code_name,
        manifest_yaml=manifest_yaml,
        seed_sql=seed_sql,
        ui_schema=ui_schema,
    )

    # Ghi đè cờ reviewed=true, is_official=false an toàn tuyệt đối
    raw_manifest["is_official"] = False
    raw_manifest["synthesized"] = True
    raw_manifest["reviewed"] = True
    if display_name.strip():
        raw_manifest["display_name"] = display_name.strip()
    if description.strip():
        raw_manifest["description"] = description.strip()
    if not raw_manifest.get("ui") or not isinstance(raw_manifest.get("ui"), dict):
        raw_manifest["ui"] = {"external_url": f"${{PLUGINS_MFE_URL}}/{code_name}"}
    elif not raw_manifest["ui"].get("external_url"):
        raw_manifest["ui"]["external_url"] = f"${{PLUGINS_MFE_URL}}/{code_name}"

    ui_tables: list[str] = []
    for tab in norm_ui.get("tabs") or []:
        t_name = str(tab.get("table") or "").strip()
        if t_name and t_name not in ui_tables:
            ui_tables.append(t_name)
    if ui_tables:
        db_section = raw_manifest.get("database")
        if not isinstance(db_section, dict):
            db_section = {"seed_file": "db/seed_data.sql"}
        db_section["tables"] = ui_tables
        raw_manifest["database"] = db_section
        ngsi_section = raw_manifest.get("ngsi")
        if isinstance(ngsi_section, dict) and isinstance(
            ngsi_section.get("entities"), list
        ):
            for ent in ngsi_section["entities"]:
                if isinstance(ent, dict) and ent.get("table") not in ui_tables:
                    ent["table"] = ui_tables[0]

    effective_display_name = str(
        raw_manifest.get("display_name") or manifest.display_name
    )
    generated_wf_entries, generated_wf_files = build_workflows_from_ui_schema(
        code_name, effective_display_name, norm_ui
    )
    if generated_wf_entries:
        raw_manifest["workflows"] = generated_wf_entries

    if not raw_manifest.get("dashboards"):
        raw_manifest["dashboards"] = [
            {
                "file": "dashboards/overview.json",
                "name": f"{effective_display_name} — Tổng quan BI",
                "description": f"Biểu đồ tổng quan phân hệ {effective_display_name}",
            }
        ]

    final_yaml = yaml.safe_dump(raw_manifest, allow_unicode=True, sort_keys=False)
    ManifestValidator().validate_yaml_string(final_yaml)
    manifest = PluginManifest(**yaml.safe_load(final_yaml))

    runtime_base = manifest_parser.runtime_plugins_dir.resolve()
    runtime_base.mkdir(parents=True, exist_ok=True)
    target_dir = (runtime_base / code_name).resolve()
    if not target_dir.is_relative_to(runtime_base) or target_dir == runtime_base:
        raise ValueError("Đường dẫn plugin không hợp lệ.")

    all_wf_files: dict[str, dict[str, Any]] = dict(generated_wf_files)
    for wf in raw_manifest.get("workflows") or []:
        if not isinstance(wf, dict):
            continue
        wf_rel = str(wf.get("file") or "").strip()
        if not wf_rel or ".." in Path(wf_rel).parts or Path(wf_rel).is_absolute():
            continue
        if wf_rel in all_wf_files:
            continue
        existing_wf = (target_dir / wf_rel).resolve()
        if existing_wf.is_relative_to(target_dir) and existing_wf.is_file():
            all_wf_files[wf_rel] = json.loads(
                existing_wf.read_text(encoding="utf-8-sig")
            )
        else:
            hook_path = str(wf.get("webhook_path") or f"{code_name}-items-sync").strip(
                "/"
            )
            all_wf_files[wf_rel] = {
                "_license": _LICENSE_HEADER,
                "name": str(
                    wf.get("name")
                    or f"{display_name or manifest.display_name} Sync Webhook"
                ),
                "nodes": [
                    {
                        "parameters": {
                            "httpMethod": "POST",
                            "path": hook_path,
                            "responseMode": "lastNode",
                            "options": {},
                        },
                        "name": "Webhook",
                        "type": "n8n-nodes-base.webhook",
                        "typeVersion": 1,
                        "position": [240, 300],
                    }
                ],
                "connections": {},
                "active": False,
                "settings": {"executionOrder": "v1"},
            }

    actual_db_columns: dict[str, set[str]] | None = None
    if session is not None:
        actual_db_columns = await dry_run_seed_sql_postgres(session, seed_sql)

    assert_runtime_plugin_contracts(
        code_name=code_name,
        raw_manifest=raw_manifest,
        seed_sql=seed_sql,
        ui_schema=norm_ui,
        workflow_files=all_wf_files,
        actual_db_columns=actual_db_columns,
    )

    staging_dir = (
        runtime_base / f".staging_{code_name}_{uuid.uuid4().hex[:8]}"
    ).resolve()
    if not staging_dir.is_relative_to(runtime_base) or staging_dir == runtime_base:
        raise ValueError("Đường dẫn staging plugin không hợp lệ.")

    overview_dashboard = build_default_metabase_dashboard(
        plugin_code=code_name,
        display_name=effective_display_name,
        tabs=norm_ui.get("tabs"),
    )

    try:
        staging_dir.mkdir(parents=True, exist_ok=False)
        (staging_dir / "db").mkdir(exist_ok=True)
        (staging_dir / "manifest.yaml").write_text(
            final_yaml, encoding="utf-8", newline="\n"
        )
        (staging_dir / "db" / "seed_data.sql").write_text(
            seed_sql.rstrip() + "\n", encoding="utf-8", newline="\n"
        )
        (staging_dir / "ui_schema.json").write_text(
            json.dumps(norm_ui, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )

        dashboards_dir = staging_dir / "dashboards"
        dashboards_dir.mkdir(exist_ok=True)
        (dashboards_dir / "overview.json").write_text(
            json.dumps(overview_dashboard, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )

        for wf_rel, wf_payload in all_wf_files.items():
            wf_file = (staging_dir / wf_rel).resolve()
            if not wf_file.is_relative_to(staging_dir):
                continue
            wf_file.parent.mkdir(parents=True, exist_ok=True)
            wf_file.write_text(
                json.dumps(wf_payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
                newline="\n",
            )

        if target_dir.exists():
            backup_dir = (
                runtime_base / f".backup_{code_name}_{uuid.uuid4().hex[:8]}"
            ).resolve()
            os.replace(target_dir, backup_dir)
            try:
                os.replace(staging_dir, target_dir)
            except Exception:
                if backup_dir.exists() and not target_dir.exists():
                    os.replace(backup_dir, target_dir)
                raise
            shutil.rmtree(backup_dir, ignore_errors=True)
        else:
            os.replace(staging_dir, target_dir)
    except Exception:
        shutil.rmtree(staging_dir, ignore_errors=True)
        raise

    raw_creds = [
        c.model_dump() if hasattr(c, "model_dump") else dict(c)
        for c in (manifest.credentials_schema or [])
    ]
    await plugin_repo.upsert_from_manifest(
        code_name=code_name,
        display_name=manifest.display_name,
        description=manifest.description,
        version=manifest.version,
        author=manifest.author,
        license=manifest.license,
        icon_url=manifest.icon_url,
        manifest_url=f"file:///{code_name}/manifest.yaml",
        is_official=False,
        category=manifest.category,
        tags=manifest.tags,
        screenshots=manifest.screenshots,
        long_description=manifest.long_description,
        credentials_schema=raw_creds,
        homepage_url=manifest.homepage_url,
    )
    saved = await plugin_repo.get_by_code_name(code_name)
    wf_count = len(raw_manifest.get("workflows") or [])
    return {
        "status": "published",
        "code_name": code_name,
        "display_name": manifest.display_name,
        "plugin_id": str(saved.id) if saved else None,
        "workflows_count": wf_count,
        "message": (
            f"Đã xuất bản phân hệ '{manifest.display_name}' ({code_name}) "
            f"kèm {wf_count} n8n workflows lên Marketplace."
        ),
    }


def infer_ui_schema_from_plugin(
    code_name: str,
    manifest: PluginManifest,
    plugin_dir: Path | None,
    columns_by_table: dict[str, list[tuple[str, str]]] | None = None,
) -> dict[str, Any]:
    """Đọc `ui_schema.json` nếu có, hoặc tự suy diễn từ manifest + DB schema."""
    if plugin_dir is not None:
        schema_file = plugin_dir / "ui_schema.json"
        if schema_file.exists():
            loaded = json.loads(schema_file.read_text(encoding="utf-8-sig"))
            if isinstance(loaded, dict):
                return {
                    "code_name": code_name,
                    "source": "ui_schema.json",
                    **validate_and_normalize_ui_schema(
                        loaded,
                        code_name=code_name,
                        display_name=manifest.display_name,
                        description=manifest.description,
                        allowed_tables=(
                            manifest.database.tables if manifest.database else None
                        ),
                    ),
                }

    tables = list(manifest.database.tables) if manifest.database else []
    tabs: list[dict[str, Any]] = []
    for idx, tbl in enumerate(tables[:6]):
        cols_meta = (columns_by_table or {}).get(tbl) or []
        form_cols: list[dict[str, Any]] = []
        for col_name, pg_type in cols_meta:
            if col_name in {
                "id",
                "tenant_id",
                "created_at",
                "updated_at",
                "deleted_at",
            }:
                continue
            ftype = "text"
            if pg_type in (
                "integer",
                "bigint",
                "smallint",
                "numeric",
                "decimal",
                "real",
                "double precision",
            ):
                ftype = "number"
            elif "date" in pg_type or "timestamp" in pg_type:
                ftype = "date"
            elif col_name == "status":
                ftype = "select"
            elif col_name in ("description", "notes", "reason"):
                ftype = "textarea"
            form_cols.append(
                {
                    "key": col_name,
                    "label": col_name.replace("_", " ").title(),
                    "type": ftype,
                    "required": col_name in ("name", "status"),
                }
            )
        tabs.append(
            {
                "id": slugify_vi(tbl.split("_", 1)[-1], "-") or f"tab-{idx + 1}",
                "label": tbl.split("_", 1)[-1].replace("_", " ").title(),
                "table": tbl,
                "singular": "Bản ghi",
                "search_placeholder": f"Tìm trong {tbl}...",
                "status_field": "status",
                "statuses": list(_DEFAULT_STATUSES),
                "columns": form_cols,
            }
        )

    normalized = validate_and_normalize_ui_schema(
        {
            "display_name": manifest.display_name,
            "description": manifest.description,
            "tabs": tabs,
        },
        code_name=code_name,
        display_name=manifest.display_name,
        description=manifest.description,
        allowed_tables=tables or None,
    )
    return {"code_name": code_name, "source": "manifest_inferred", **normalized}


class StudioPluginInUseError(Exception):
    """Raised when trying to delete a Studio plugin with active installations."""


def _validate_runtime_code_name(code_name: str) -> str:
    cleaned = code_name.strip()
    if (
        not SAFE_PLUGIN_NAME_PATTERN.match(cleaned)
        or len(cleaned) > MAX_PLUGIN_NAME_LENGTH
    ):
        raise ValueError(f"Mã plugin '{cleaned}' không hợp lệ (chỉ dùng kebab-case).")
    if cleaned in PROTECTED_PLUGIN_NAMES:
        raise ValueError(f"Không được phép sửa hoặc xóa plugin chính thức '{cleaned}'.")
    return cleaned


def load_studio_plugin_draft(
    code_name: str,
    parser: LocalManifestParser | None = None,
) -> dict[str, Any]:
    """Đọc toàn bộ manifest, seed SQL và UI Schema của một Studio plugin để chỉnh sửa."""
    cleaned = _validate_runtime_code_name(code_name)
    manifest_parser = parser or LocalManifestParser()
    official_base = manifest_parser.plugins_dir.resolve()
    if (official_base / cleaned).exists():
        raise ValueError(
            f"Plugin '{cleaned}' thuộc thư mục chính thức, không hỗ trợ chỉnh sửa qua Studio."
        )

    runtime_base = manifest_parser.runtime_plugins_dir.resolve()
    target_dir = (runtime_base / cleaned).resolve()
    if not target_dir.is_relative_to(runtime_base) or target_dir == runtime_base:
        raise ValueError("Đường dẫn plugin không hợp lệ.")

    manifest_file = target_dir / "manifest.yaml"
    if not manifest_file.exists():
        raise FileNotFoundError(
            f"Không tìm thấy Studio plugin '{cleaned}' trong thư mục runtime."
        )

    manifest_yaml = manifest_file.read_text(encoding="utf-8-sig")
    manifest = manifest_parser.parse(cleaned)
    if manifest.is_official:
        raise ValueError(
            f"Plugin '{cleaned}' là phân hệ chính thức, không được chỉnh sửa qua Studio."
        )

    seed_file = target_dir / "db" / "seed_data.sql"
    seed_sql = seed_file.read_text(encoding="utf-8-sig") if seed_file.exists() else ""
    ui_schema = infer_ui_schema_from_plugin(cleaned, manifest, target_dir)
    workflows_preview = build_workflows_preview_list(
        cleaned, manifest.display_name, ui_schema
    )
    return {
        "code_name": cleaned,
        "display_name": manifest.display_name,
        "description": manifest.description,
        "category": manifest.category or "Operations",
        "source_mode": "runtime_draft",
        "status": (
            "reviewed" if getattr(manifest, "reviewed", True) else "pending_review"
        ),
        "manifest_yaml": manifest_yaml,
        "seed_sql": seed_sql,
        "ui_schema": {
            "display_name": ui_schema.get("display_name") or manifest.display_name,
            "description": ui_schema.get("description") or manifest.description,
            "kpis": ui_schema.get("kpis") or [],
            "tabs": ui_schema.get("tabs") or [],
        },
        "workflows_preview": workflows_preview,
        "reviewed": True,
    }


async def delete_studio_plugin(
    *,
    code_name: str,
    plugin_repo: Any,
    parser: LocalManifestParser | None = None,
) -> dict[str, Any]:
    """Xóa sạch Studio runtime plugin khỏi đĩa và xóa mềm trên Marketplace catalog."""
    cleaned = _validate_runtime_code_name(code_name)
    manifest_parser = parser or LocalManifestParser()
    official_base = manifest_parser.plugins_dir.resolve()
    if (official_base / cleaned).exists():
        raise ValueError(
            f"Không được phép xóa plugin chính thức '{cleaned}' khỏi hệ thống."
        )

    plugin = await plugin_repo.get_by_code_name(cleaned)
    if plugin is not None and plugin.is_official:
        raise ValueError(
            f"Không được phép xóa plugin chính thức '{cleaned}' khỏi hệ thống."
        )

    if plugin is not None and hasattr(plugin_repo, "count_active_installations"):
        active_count = await plugin_repo.count_active_installations(plugin.id)
        if active_count > 0:
            raise StudioPluginInUseError(
                f"Phân hệ '{cleaned}' đang được cài đặt trên {active_count} workspace. "
                "Vui lòng gỡ cài đặt trước khi xóa khỏi Marketplace."
            )

    runtime_base = manifest_parser.runtime_plugins_dir.resolve()
    target_dir = (runtime_base / cleaned).resolve()
    if not target_dir.is_relative_to(runtime_base) or target_dir == runtime_base:
        raise ValueError("Đường dẫn plugin không hợp lệ.")

    existed_on_disk = target_dir.exists()
    if existed_on_disk:
        shutil.rmtree(target_dir)

    deleted_in_db = False
    if plugin is not None and hasattr(plugin_repo, "soft_delete_by_code_name"):
        deleted_in_db = await plugin_repo.soft_delete_by_code_name(cleaned)

    if not existed_on_disk and not deleted_in_db:
        raise FileNotFoundError(
            f"Không tìm thấy Studio plugin '{cleaned}' trên Marketplace."
        )

    return {
        "status": "deleted",
        "code_name": cleaned,
        "message": f"Đã xóa hoàn toàn phân hệ '{cleaned}' khỏi Marketplace.",
    }
