# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Bridge thực thi lệnh ghi AI trực tiếp vào PostgreSQL cho Studio & Plugin records."""

from __future__ import annotations

import json
import re
import unicodedata
import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.use_cases.action_catalog import (
    VIRTUAL_RECORD_UPDATE_ACTION,
    split_plugin_action,
)

_SCHEMA_RE = re.compile(r"^tenant_[0-9a-f_]+$")
_IDENT_RE = re.compile(r"^[a-z][a-z0-9_]{0,62}$")

_SERVER_OWNED_COLUMNS: frozenset[str] = frozenset(
    {
        "id",
        "tenant_id",
        "created_at",
        "updated_at",
        "deleted_at",
        "created_by",
        "updated_by",
    }
)
_IDENTIFIER_ONLY_KEYS: frozenset[str] = frozenset(
    {
        "id",
        "record_id",
        "target_name",
        "record_name",
        "employee_name",
        "full_name",
        "name",
        "title",
        "code",
        "employee_code",
    }
)
_PRIMARY_IDENTITY_FIELDS: tuple[str, ...] = (
    "name",
    "full_name",
    "title",
    "code",
    "employee_code",
    "asset_code",
    "sku",
    "email",
)
_IGNORED_MATCH_VALUE_FIELDS: frozenset[str] = frozenset(
    {
        "id",
        "tenant_id",
        "status",
        "created_at",
        "updated_at",
        "deleted_at",
        "created_by",
        "updated_by",
    }
)
_STOPWORDS: frozenset[str] = frozenset(
    {
        "sua",
        "chinh",
        "cap",
        "nhat",
        "thay",
        "doi",
        "chuyen",
        "dat",
        "nang",
        "tang",
        "giam",
        "cua",
        "cho",
        "vao",
        "voi",
        "toi",
        "den",
        "len",
        "xuong",
        "thanh",
        "sang",
        "ve",
        "la",
        "o",
        "tai",
        "trong",
        "tu",
        "khoa",
        "hoc",
        "phan",
        "muc",
        "ban",
        "ghi",
        "thong",
        "tin",
        "du",
        "lieu",
        "giup",
        "toi",
        "minh",
        "anh",
        "em",
        "vui",
        "long",
        "hay",
        "trang",
        "thai",
    }
)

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

_UPDATE_UNICODE_RE = re.compile(
    r"(?:^|\b)(?:sửa|chỉnh\s*sửa|cập\s*nhật|thay\s*đổi|"
    r"đổi\s+(?:trạng\s*thái|tiến\s*độ|tên|giá|phòng|mức|ngày|điểm|số|lượng|ghi\s*chú|mô\s*tả)|"
    r"chuyển\s+(?:trạng\s*thái|sang)|nâng\s+(?:tiến\s*độ|mức|điểm))\b",
    re.IGNORECASE,
)
_UPDATE_PREFIX_FOLDED_RE = re.compile(
    r"^\s*(?:(?:hay|vui\s+long|nho|giup|cho\s+(?:minh|toi|anh|em))\s+)?"
    r"(?:sua|chinh\s*sua|chinh|cap\s*nhat|thay\s*doi|doi|tang|giam|nang|"
    r"chuyen|dat\s+lai|update|edit|modify|patch)\b"
)
_CREATE_PREFIX_FOLDED_RE = re.compile(
    r"^\s*(?:them|tao|dang\s*ky|ghi\s*danh|bo\s*sung|lap|nhap|add|create|new)\b"
)

_NUM_PREPOSITION_RE = re.compile(
    r"(?:lên|len|xuống|xuong|thành|thanh|sang|về|ve|tới|toi|đến|den|là|la|=|:)"
    r"\s*(-?\d+(?:[.,]\d+)?)\s*(%?)",
    re.IGNORECASE,
)
_PERCENT_VALUE_RE = re.compile(r"(-?\d+(?:[.,]\d+)?)\s*%")
_ISO_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
_DMY_DATE_RE = re.compile(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b")
_TEXT_TAIL_RE = re.compile(
    r"(?:thành|thanh|sang|về|ve|là|la|:|=)\s+[\"']?(.+?)[\"']?[.!?]*\s*$",
    re.IGNORECASE,
)

_NUMERIC_SYNONYMS: dict[str, tuple[str, ...]] = {
    "progress": ("tien do", "hoan thanh", "phan tram", "%"),
    "completion": ("tien do", "hoan thanh", "phan tram", "%"),
    "percent": ("phan tram", "tien do", "%"),
    "score": ("diem", "diem so", "danh gia"),
    "rating": ("danh gia", "xep hang", "diem"),
    "quantity": ("so luong", "sl"),
    "qty": ("so luong", "sl"),
    "stock": ("ton kho", "so luong"),
    "price": ("gia", "don gia", "gia ban"),
    "cost": ("chi phi", "gia"),
    "amount": ("so tien", "gia tri", "tong tien"),
    "budget": ("ngan sach", "du toan"),
    "salary": ("luong", "muc luong"),
    "duration": ("thoi luong", "so gio", "so ngay"),
}
_TEXT_SYNONYMS: dict[str, tuple[str, ...]] = {
    "notes": ("ghi chu", "note"),
    "note": ("ghi chu", "note"),
    "description": ("mo ta", "noi dung", "chi tiet"),
    "department": ("phong ban", "bo phan"),
    "location": ("dia diem", "vi tri", "phong"),
    "course_name": ("khoa hoc", "lop hoc"),
    "instructor": ("giang vien", "nguoi day"),
    "category": ("danh muc", "phan loai", "nhom"),
    "phone": ("so dien thoai", "sdt", "dien thoai"),
}
_STATUS_SYNONYMS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("chua hoan thanh", "incomplete"), "PENDING"),
    (("hoan thanh", "hoan tat", "da xong", "xong", "completed", "done"), "COMPLETED"),
    (("dang hoc", "dang hoat dong", "hoat dong", "dang chay", "active"), "ACTIVE"),
    (("cho duyet", "cho xu ly", "pending"), "PENDING"),
    (("tu choi", "rejected"), "REJECTED"),
    (("da huy", "huy bo", "cancelled", "canceled"), "CANCELLED"),
    (("tam dung", "paused", "on hold"), "PAUSED"),
    (("qua han", "tre han", "overdue"), "OVERDUE"),
)


def _fold_text(value: Any) -> str:
    replaced = str(value or "").replace("đ", "d").replace("Đ", "D")
    nfkd = unicodedata.normalize("NFKD", replaced)
    stripped = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", stripped).strip().lower()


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


def _load_ui_schema(manifest_parser: Any, plugin_code: str) -> dict[str, Any] | None:
    ui_schema_path = _resolve_ui_schema_path(manifest_parser, plugin_code)
    if ui_schema_path is None:
        return None
    try:
        parsed = json.loads(ui_schema_path.read_text(encoding="utf-8-sig"))
        return parsed if isinstance(parsed, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def _infer_col_type(data_type: str) -> str:
    dt = (data_type or "").lower()
    if any(
        tok in dt for tok in ("int", "numeric", "decimal", "real", "double", "float")
    ):
        return "number"
    if "bool" in dt:
        return "boolean"
    if "date" in dt or "time" in dt:
        return "date"
    return "text"


async def _load_plugin_tabs(
    session: AsyncSession,
    manifest_parser: Any,
    plugin_code: str,
    manifest: Any,
    schema: str,
) -> tuple[list[dict[str, Any]], str]:
    """Tải metadata bảng/cột từ `ui_schema.json` hoặc `information_schema.columns`."""
    ui_schema = _load_ui_schema(manifest_parser, plugin_code)
    if ui_schema and isinstance(ui_schema.get("tabs"), list) and ui_schema["tabs"]:
        display_name = str(
            ui_schema.get("display_name")
            or getattr(manifest, "display_name", None)
            or plugin_code
        )
        return list(ui_schema["tabs"]), display_name

    tables = list(getattr(getattr(manifest, "database", None), "tables", None) or [])
    tabs: list[dict[str, Any]] = []
    for raw_table in tables:
        try:
            table = _safe_ident(raw_table, "Table")
        except ValueError:
            continue
        res = await session.execute(
            text(
                "SELECT column_name, data_type FROM information_schema.columns "
                "WHERE table_schema = :s AND table_name = :t "
                "ORDER BY ordinal_position"
            ),
            {"s": schema, "t": table},
        )
        rows = list(res.all())
        if not rows:
            continue
        cols = [
            {
                "key": str(col_name),
                "label": str(col_name).replace("_", " "),
                "type": _infer_col_type(str(data_type)),
                "required": False,
            }
            for col_name, data_type in rows
        ]
        tabs.append(
            {
                "id": table,
                "label": table,
                "table": table,
                "status_field": "status",
                "statuses": [],
                "columns": cols,
            }
        )
    display_name = str(getattr(manifest, "display_name", None) or plugin_code)
    return tabs, display_name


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
            normalized = str(raw_val).replace("%", "").replace(",", ".").strip()
            num = float(normalized)
            return int(num) if num.is_integer() else num
        except (TypeError, ValueError):
            return 0

    if ftype == "boolean":
        if isinstance(raw_val, bool):
            return raw_val
        folded = _fold_text(raw_val)
        if folded in ("true", "1", "yes", "co", "bat"):
            return True
        if folded in ("false", "0", "no", "khong", "tat"):
            return False
        return bool(raw_val)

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


def _is_update_intent(raw_input: str, flat_params: dict[str, Any]) -> bool:
    """Phát hiện ý định SỬA / CẬP NHẬT bản ghi hiện có để chặn tạo nhầm dòng mới."""
    op = str(flat_params.get("operation") or "").strip().lower()
    if op in {"update", "edit", "patch", "modify", "set"}:
        return True
    if op in {"create", "add", "insert", "new"}:
        return False
    if isinstance(flat_params.get("updates"), dict) and flat_params["updates"]:
        return True

    raw = (raw_input or "").strip()
    if not raw:
        return False
    folded = _fold_text(raw)
    if _UPDATE_PREFIX_FOLDED_RE.match(folded):
        return True
    if _CREATE_PREFIX_FOLDED_RE.match(folded):
        return False
    return bool(_UPDATE_UNICODE_RE.search(raw))


def _column_keywords(col: dict[str, Any]) -> list[str]:
    key = str(col.get("key") or "").lower()
    raw_label = re.sub(r"\([^)]*\)", "", str(col.get("label") or ""))
    folded_label = _fold_text(raw_label)
    keywords: list[str] = []
    if folded_label:
        keywords.append(folded_label)
    key_phrase = key.replace("_", " ").strip()
    if key_phrase and key_phrase not in keywords:
        keywords.append(key_phrase)
    for syn_key, syns in _NUMERIC_SYNONYMS.items():
        if syn_key in key:
            for s in syns:
                if s not in keywords:
                    keywords.append(s)
    for syn_key, syns in _TEXT_SYNONYMS.items():
        if syn_key == key or syn_key in key:
            for s in syns:
                if s not in keywords:
                    keywords.append(s)
    return keywords


def _tokenize_folded(value: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9]+", _fold_text(value))
    return {t for t in tokens if len(t) >= 2 and t not in _STOPWORDS}


def _score_tab_relevance(
    tab: dict[str, Any],
    *,
    preferred_tab: dict[str, Any] | None,
    explicit_table: str,
    folded_raw: str,
) -> int:
    score = 0
    table = str(tab.get("table") or "").strip().lower()
    if explicit_table and table == explicit_table:
        score += 100
    if (
        preferred_tab is not None
        and table == str(preferred_tab.get("table") or "").lower()
    ):
        score += 30
    tab_label = _fold_text(tab.get("label") or "")
    if tab_label and tab_label in folded_raw:
        score += 25
    for col in tab.get("columns") or []:
        if not isinstance(col, dict):
            continue
        for kw in _column_keywords(col):
            if kw != "%" and kw in folded_raw:
                score += 20
                break
    return score


def _score_row_match(
    row: dict[str, Any],
    *,
    explicit_id: str,
    explicit_name_folded: str,
    folded_corpus: str,
    corpus_tokens: set[str],
) -> int:
    if explicit_id and str(row.get("id") or "").strip() == explicit_id:
        return 1000

    score = 0
    matched_primary = False
    for key, val in row.items():
        key_l = str(key).lower()
        if key_l in _IGNORED_MATCH_VALUE_FIELDS or not isinstance(val, str):
            continue
        folded_val = _fold_text(val)
        if len(folded_val) < 2:
            continue
        is_primary = key_l in _PRIMARY_IDENTITY_FIELDS

        if explicit_name_folded and is_primary:
            if folded_val == explicit_name_folded:
                score += 500
                matched_primary = True
                continue
            if explicit_name_folded in folded_val or folded_val in explicit_name_folded:
                score += 280
                matched_primary = True
                continue

        if folded_val in folded_corpus:
            score += (320 if is_primary else 140) + min(len(folded_val), 60)
            if is_primary:
                matched_primary = True
            continue

        val_tokens = _tokenize_folded(folded_val)
        if val_tokens and corpus_tokens:
            overlap = len(val_tokens & corpus_tokens)
            if overlap >= 2 or (overlap == 1 and len(val_tokens) == 1 and is_primary):
                ratio_bonus = int(
                    (overlap / len(val_tokens)) * (140 if is_primary else 110)
                )
                score += ratio_bonus
                if is_primary and overlap == len(val_tokens):
                    matched_primary = True

    if explicit_name_folded and not matched_primary:
        return 0
    return score


async def _find_matching_record(
    session: AsyncSession,
    schema: str,
    tenant_uuid: uuid.UUID,
    tabs: list[dict[str, Any]],
    flat_params: dict[str, Any],
    *,
    preferred_tab: dict[str, Any] | None,
    folded_raw: str,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Tìm bản ghi khớp nhất trên các bảng của plugin để cập nhật an toàn."""
    explicit_table = (
        str(flat_params.get("table") or flat_params.get("tab") or "").strip().lower()
    )
    explicit_id = str(
        flat_params.get("id") or flat_params.get("record_id") or ""
    ).strip()
    explicit_name = str(
        flat_params.get("target_name")
        or flat_params.get("record_name")
        or flat_params.get("employee_name")
        or flat_params.get("full_name")
        or flat_params.get("name")
        or ""
    ).strip()
    explicit_name_folded = _fold_text(explicit_name)
    context_hint = str(flat_params.get("context_hint") or "").strip()
    folded_corpus = (
        f"{folded_raw} {_fold_text(context_hint)} {explicit_name_folded}".strip()
    )
    corpus_tokens = _tokenize_folded(folded_corpus)

    ranked_tabs = sorted(
        tabs,
        key=lambda t: _score_tab_relevance(
            t,
            preferred_tab=preferred_tab,
            explicit_table=explicit_table,
            folded_raw=folded_raw,
        ),
        reverse=True,
    )

    best_score = 0
    best_tab: dict[str, Any] | None = None
    best_row: dict[str, Any] | None = None

    for tab in ranked_tabs:
        raw_table = tab.get("table")
        if not raw_table:
            continue
        table = _safe_ident(raw_table, "Table")
        tab_bonus = _score_tab_relevance(
            tab,
            preferred_tab=preferred_tab,
            explicit_table=explicit_table,
            folded_raw=folded_raw,
        )
        res = await session.execute(
            text(f"SELECT * FROM {schema}.{table} LIMIT 200")  # nosec B608
        )
        for mapping in res.mappings().all():
            row = dict(mapping)
            if row.get("deleted_at") is not None:
                continue
            if row.get("tenant_id") is not None and str(row["tenant_id"]) != str(
                tenant_uuid
            ):
                continue
            row_score = _score_row_match(
                row,
                explicit_id=explicit_id,
                explicit_name_folded=explicit_name_folded,
                folded_corpus=folded_corpus,
                corpus_tokens=corpus_tokens,
            )
            if row_score < 120:
                continue
            total_score = row_score + min(tab_bonus, 120)
            if total_score > best_score:
                best_score = total_score
                best_tab = tab
                best_row = row

    return best_tab, best_row


def _is_numeric_col(col: dict[str, Any]) -> bool:
    ftype = str(col.get("type") or "").lower()
    if ftype == "number":
        return True
    key = str(col.get("key") or "").lower()
    return any(
        tok in key
        for tok in (
            "progress",
            "completion",
            "percent",
            "score",
            "rating",
            "quantity",
            "qty",
            "stock",
            "price",
            "amount",
            "cost",
            "budget",
            "salary",
            "duration",
        )
    )


def _extract_numeric_update(
    tab: dict[str, Any], raw_input: str, folded_raw: str
) -> dict[str, Any]:
    num_cols = [
        c
        for c in (tab.get("columns") or [])
        if isinstance(c, dict)
        and c.get("key")
        and str(c["key"]) not in _SERVER_OWNED_COLUMNS
        and _is_numeric_col(c)
    ]
    if not num_cols:
        return {}

    matches = list(_NUM_PREPOSITION_RE.finditer(raw_input))
    had_percent = False
    num_raw: str | None = None
    if matches:
        last_m = matches[-1]
        num_raw = last_m.group(1)
        had_percent = bool(last_m.group(2))
    else:
        pct_matches = list(_PERCENT_VALUE_RE.finditer(raw_input))
        if pct_matches:
            num_raw = pct_matches[-1].group(1)
            had_percent = True
    if not num_raw:
        return {}

    best_col: dict[str, Any] | None = None
    best_score = 0
    for col in num_cols:
        score = 0
        key = str(col.get("key") or "").lower()
        for kw in _column_keywords(col):
            if kw == "%":
                if had_percent:
                    score += 15
            elif kw in folded_raw:
                score += 20 + len(kw)
        if had_percent and any(
            tok in key for tok in ("progress", "percent", "completion", "rate")
        ):
            score += 10
        if score > best_score:
            best_score = score
            best_col = col

    if best_col is None and len(num_cols) == 1 and (matches or had_percent):
        best_col = num_cols[0]
    if best_col is None:
        return {}

    coerced = _coerce_column_value(best_col, num_raw, default_status="ACTIVE")
    return {str(best_col["key"]): coerced}


def _extract_status_update(
    tab: dict[str, Any],
    folded_raw: str,
    flat_params: dict[str, Any],
    *,
    is_status_update: bool,
) -> dict[str, Any]:
    status_field = str(tab.get("status_field") or "status")
    statuses = [s for s in (tab.get("statuses") or []) if isinstance(s, dict)]

    explicit_status = flat_params.get(status_field) or flat_params.get("status")
    if isinstance(explicit_status, str) and explicit_status.strip():
        folded_exp = _fold_text(explicit_status)
        for st in statuses:
            val = str(st.get("value") or "").strip()
            lbl = _fold_text(st.get("label") or "")
            if val and (_fold_text(val) == folded_exp or lbl == folded_exp):
                return {status_field: val}
        return {status_field: explicit_status.strip()}

    has_status_intent = is_status_update or any(
        kw in folded_raw
        for kw in (
            "trang thai",
            "tinh trang",
            "chuyen sang",
            "danh dau",
            "doi sang",
        )
    )

    best_val: str | None = None
    best_len = 0
    for st in statuses:
        val = str(st.get("value") or "").strip()
        lbl = _fold_text(st.get("label") or "")
        for cand in (lbl, _fold_text(val)):
            if not cand or len(cand) < 3:
                continue
            if has_status_intent and cand in folded_raw:
                if len(cand) > best_len:
                    best_len = len(cand)
                    best_val = val
            elif re.search(rf"(?:thanh|sang|la|:|=)\s+{re.escape(cand)}\b", folded_raw):
                if len(cand) > best_len:
                    best_len = len(cand)
                    best_val = val
    if best_val:
        return {status_field: best_val}

    if not has_status_intent and not re.search(
        r"\b(?:thanh|sang)\s+(?:hoan thanh|da xong|dang hoc|cho duyet|da huy|tam dung)\b",
        folded_raw,
    ):
        return {}

    for synonyms, canonical in _STATUS_SYNONYMS:
        if any(syn in folded_raw for syn in synonyms):
            for st in statuses:
                st_val = str(st.get("value") or "").strip()
                if st_val.upper() == canonical:
                    return {status_field: st_val}
            return {status_field: canonical}
    return {}


def _extract_date_update(
    tab: dict[str, Any], raw_input: str, folded_raw: str
) -> dict[str, Any]:
    date_cols = [
        c
        for c in (tab.get("columns") or [])
        if isinstance(c, dict)
        and c.get("key")
        and str(c["key"]) not in _SERVER_OWNED_COLUMNS
        and str(c.get("type") or "").lower() == "date"
    ]
    if not date_cols:
        return {}

    parsed_date: date | None = None
    iso_m = _ISO_DATE_RE.search(raw_input)
    if iso_m:
        try:
            parsed_date = date.fromisoformat(iso_m.group(1))
        except ValueError:
            parsed_date = None
    if parsed_date is None:
        dmy_m = _DMY_DATE_RE.search(raw_input)
        if dmy_m:
            try:
                parsed_date = date(
                    int(dmy_m.group(3)), int(dmy_m.group(2)), int(dmy_m.group(1))
                )
            except ValueError:
                parsed_date = None
    if parsed_date is None:
        return {}

    for col in date_cols:
        if any(kw in folded_raw for kw in _column_keywords(col)):
            return {str(col["key"]): parsed_date}
    if len(date_cols) == 1:
        return {str(date_cols[0]["key"]): parsed_date}
    return {}


def _extract_text_update(
    tab: dict[str, Any], raw_input: str, folded_raw: str
) -> dict[str, Any]:
    m_tail = _TEXT_TAIL_RE.search(raw_input)
    if not m_tail:
        return {}
    new_val = m_tail.group(1).strip(" \"'")
    if not new_val:
        return {}

    status_field = str(tab.get("status_field") or "status")
    text_cols = [
        c
        for c in (tab.get("columns") or [])
        if isinstance(c, dict)
        and c.get("key")
        and str(c["key"]) not in _SERVER_OWNED_COLUMNS
        and str(c["key"]) != status_field
        and str(c.get("type") or "text").lower() in ("text", "string", "textarea")
    ]
    best_col: dict[str, Any] | None = None
    best_score = 0
    prefix_portion = folded_raw[: m_tail.start()]
    for col in text_cols:
        for kw in _column_keywords(col):
            if kw in prefix_portion and len(kw) > best_score:
                best_score = len(kw)
                best_col = col
    if best_col is None:
        return {}
    return {str(best_col["key"]): new_val[:200]}


def _extract_field_updates(
    tab: dict[str, Any],
    raw_input: str,
    folded_raw: str,
    flat_params: dict[str, Any],
    existing_row: dict[str, Any],
    *,
    is_status_update: bool,
) -> dict[str, Any]:
    """Trích xuất các cột cần UPDATE từ structured `updates`, `flat_params`, và NL."""
    cols_by_key: dict[str, dict[str, Any]] = {}
    cols_by_folded_label: dict[str, dict[str, Any]] = {}
    for col in tab.get("columns") or []:
        if not isinstance(col, dict) or not col.get("key"):
            continue
        k = str(col["key"])
        if k in _SERVER_OWNED_COLUMNS:
            continue
        cols_by_key[k] = col
        lbl = _fold_text(re.sub(r"\([^)]*\)", "", str(col.get("label") or "")))
        if lbl:
            cols_by_folded_label[lbl] = col

    status_field = str(tab.get("status_field") or "status")
    statuses = [s for s in (tab.get("statuses") or []) if isinstance(s, dict)]
    default_status = (
        str(statuses[0].get("value"))
        if statuses and statuses[0].get("value")
        else "ACTIVE"
    )

    updates: dict[str, Any] = {}

    def _assign(col_key: str, raw_val: Any) -> None:
        if col_key in _SERVER_OWNED_COLUMNS:
            return
        if existing_row and col_key not in existing_row and col_key not in cols_by_key:
            return
        col_meta = cols_by_key.get(col_key, {"key": col_key, "type": "text"})
        updates[col_key] = _coerce_column_value(
            col_meta, raw_val, default_status=default_status
        )

    # 1. Explicit `updates` dict từ LLM / caller
    explicit_updates = flat_params.get("updates")
    if isinstance(explicit_updates, dict):
        for raw_k, raw_v in explicit_updates.items():
            if raw_v is None or raw_v == "":
                continue
            k_str = str(raw_k).strip()
            if k_str in cols_by_key or (existing_row and k_str in existing_row):
                _assign(k_str, raw_v)
            else:
                mapped = cols_by_folded_label.get(_fold_text(k_str))
                if mapped is not None:
                    _assign(str(mapped["key"]), raw_v)

    # 2. Direct flat column keys (không ghi đè định danh như `name`)
    if flat_params.get("new_name"):
        _assign("name", flat_params["new_name"])
    for raw_k, raw_v in flat_params.items():
        if raw_v is None or raw_v == "":
            continue
        if raw_k in _IDENTIFIER_ONLY_KEYS or raw_k in {
            "raw_input",
            "table",
            "tab",
            "context_hint",
            "operation",
            "updates",
            "parameters",
            status_field,
            "status",
        }:
            continue
        if raw_k in cols_by_key and raw_k not in updates:
            _assign(raw_k, raw_v)

    # 3. NL extraction fallback/supplement
    if status_field not in updates:
        st_upd = _extract_status_update(
            tab, folded_raw, flat_params, is_status_update=is_status_update
        )
        for k, v in st_upd.items():
            _assign(k, v)

    if raw_input:
        num_upd = _extract_numeric_update(tab, raw_input, folded_raw)
        for k, v in num_upd.items():
            if k not in updates:
                _assign(k, v)

        date_upd = _extract_date_update(tab, raw_input, folded_raw)
        for k, v in date_upd.items():
            if k not in updates:
                _assign(k, v)

        if not updates:
            text_upd = _extract_text_update(tab, raw_input, folded_raw)
            for k, v in text_upd.items():
                _assign(k, v)

    return updates


def _validate_studio_write_values(
    values: dict[str, Any],
    *,
    merged_dates: dict[str, Any] | None = None,
) -> None:
    """Rào chắn Poka-Yoke giá trị miền khi AI Studio ghi/cập nhật bản ghi."""
    strictly_pos = {
        "duration_days",
        "days",
        "hours",
        "worked_hours",
        "attendees",
        "participant_count",
        "passengers",
        "requested_qty",
        "borrow_qty",
        "order_qty",
        "issue_qty",
        "copies_requested",
        "seats_requested",
    }
    non_neg = {
        "amount",
        "total_amount",
        "estimated_amount",
        "estimated_cost",
        "cost",
        "total_cost",
        "price",
        "unit_price",
        "purchase_price",
        "budget",
        "allocated_amount",
        "spent_amount",
        "value",
        "estimated_value",
        "salary",
        "base_salary",
        "allowance",
        "stock",
        "stock_qty",
        "available_qty",
        "copies",
        "capacity",
        "max_capacity",
        "seats",
        "available_seats",
        "quantity",
        "qty",
        "score",
    }
    for k, raw in values.items():
        if raw is None or isinstance(raw, bool):
            continue
        if k.endswith(("_pct", "_percent")) or k in {
            "progress",
            "completion_rate",
            "discount_percent",
        }:
            try:
                num = float(raw)
            except (TypeError, ValueError):
                continue
            if num < 0 or num > 100:
                raise ValueError(
                    f"Giá trị phần trăm '{k}' ({raw}) phải nằm trong khoảng 0 đến 100."
                )
        elif k in strictly_pos:
            try:
                num = float(raw)
            except (TypeError, ValueError):
                continue
            if num <= 0:
                raise ValueError(f"Trường '{k}' ({raw}) phải lớn hơn 0.")
        elif k in non_neg:
            try:
                num = float(raw)
            except (TypeError, ValueError):
                continue
            if num < 0:
                raise ValueError(f"Trường '{k}' ({raw}) không được âm.")

    date_src = merged_dates if merged_dates is not None else values
    for s_key, e_key in (
        ("start_date", "end_date"),
        ("from_date", "to_date"),
        ("issue_date", "due_date"),
        ("borrow_date", "due_date"),
        ("check_in_date", "check_out_date"),
    ):
        if s_key not in values and e_key not in values:
            continue
        s_raw = date_src.get(s_key)
        e_raw = date_src.get(e_key)
        if s_raw is None or e_raw is None:
            continue
        try:
            s_d = (
                s_raw
                if isinstance(s_raw, date) and not isinstance(s_raw, datetime)
                else date.fromisoformat(str(s_raw)[:10])
            )
            e_d = (
                e_raw
                if isinstance(e_raw, date) and not isinstance(e_raw, datetime)
                else date.fromisoformat(str(e_raw)[:10])
            )
        except (TypeError, ValueError):
            continue
        if e_d < s_d:
            raise ValueError(
                f"Ngày kết thúc '{e_key}' ({e_d}) không được nhỏ hơn ngày bắt đầu '{s_key}' ({s_d})."
            )


async def _execute_record_update(
    session: AsyncSession,
    *,
    schema: str,
    tenant_uuid: uuid.UUID,
    plugin_code: str,
    display_name: str,
    tabs: list[dict[str, Any]],
    flat_params: dict[str, Any],
    preferred_tab: dict[str, Any] | None,
    is_status_update: bool,
) -> dict[str, Any]:
    raw_input = str(flat_params.get("raw_input") or "").strip()
    folded_raw = _fold_text(raw_input)

    matched_tab, matched_row = await _find_matching_record(
        session,
        schema,
        tenant_uuid,
        tabs,
        flat_params,
        preferred_tab=preferred_tab,
        folded_raw=folded_raw,
    )
    if matched_tab is None or matched_row is None:
        return {
            "ok": False,
            "operation": "update",
            "plugin": plugin_code,
            "table": str((preferred_tab or tabs[0]).get("table") or ""),
            "record": None,
            "message": (
                f"Không tìm thấy bản ghi phù hợp để cập nhật trong {display_name}."
            ),
        }

    table = _safe_ident(matched_tab.get("table"), "Table")
    updates = _extract_field_updates(
        matched_tab,
        raw_input,
        folded_raw,
        flat_params,
        matched_row,
        is_status_update=is_status_update,
    )
    if not updates:
        return {
            "ok": False,
            "operation": "update",
            "plugin": plugin_code,
            "table": table,
            "record": _serialize_row(matched_row),
            "message": (
                "Không xác định được trường hoặc giá trị mới cần cập nhật. "
                "Vui lòng nêu rõ tên trường và giá trị mới."
            ),
        }

    _validate_studio_write_values(
        updates,
        merged_dates={**matched_row, **updates},
    )

    set_clauses: list[str] = []
    bind_params: dict[str, Any] = {"rec_id": matched_row["id"]}
    for idx, (col_key, col_val) in enumerate(updates.items()):
        safe_col = _safe_ident(col_key, "Column")
        set_clauses.append(f"{safe_col} = :u_{idx}")
        bind_params[f"u_{idx}"] = col_val
    if "updated_at" in matched_row:
        set_clauses.append("updated_at = NOW()")

    set_sql = ", ".join(set_clauses)
    sql = text(
        f"UPDATE {schema}.{table} SET {set_sql} "  # nosec B608
        f"WHERE id = :rec_id RETURNING *"
    )
    res = await session.execute(sql, bind_params)
    updated_row = res.mappings().first()
    row_dict = (
        _serialize_row(updated_row)
        if updated_row is not None
        else _serialize_row({**matched_row, **updates})
    )

    col_labels = {
        str(c.get("key")): str(c.get("label") or c.get("key"))
        for c in (matched_tab.get("columns") or [])
        if isinstance(c, dict) and c.get("key")
    }
    summary_parts = [f"{col_labels.get(k, k)}: {v}" for k, v in updates.items()]
    target_label = (
        row_dict.get("name")
        or row_dict.get("full_name")
        or row_dict.get("title")
        or row_dict.get("code")
        or str(row_dict.get("id") or "")
    )
    tab_label = matched_tab.get("label") or table
    return {
        "ok": True,
        "operation": "update",
        "plugin": plugin_code,
        "table": table,
        "record": row_dict,
        "updated_fields": {k: _json_safe(v) for k, v in updates.items()},
        "message": (
            f"Đã cập nhật {target_label} ({', '.join(summary_parts)}) trong {tab_label}."
        ),
    }


_PENDING_STATUS_TOKENS: frozenset[str] = frozenset(
    {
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
)
_APPROVED_STATUS_PRIORITY: tuple[str, ...] = (
    "APPROVED",
    "DA_DUYET",
    "ACTIVE",
    "DANG_HIEU_LUC",
    "CONFIRMED",
    "IN_PROGRESS",
    "OPEN",
    "COMPLETED",
)
_NEGATIVE_STATUS_TOKENS: frozenset[str] = frozenset(
    {
        "REJECTED",
        "CANCELLED",
        "CANCELED",
        "CLOSED",
        "TERMINATED",
        "EXPIRED",
        "INACTIVE",
        "TU_CHOI",
        "DA_HUY",
    }
)


def _resolve_create_status(
    tab: dict[str, Any],
    flat_params: dict[str, Any],
    *,
    hitl_approved: bool,
) -> str:
    """Chọn trạng thái khởi tạo chuẩn; nếu đã duyệt HITL thì chốt thẳng trạng thái đã duyệt."""
    status_field = str(tab.get("status_field") or "status")
    statuses = [
        s for s in (tab.get("statuses") or []) if isinstance(s, dict) and s.get("value")
    ]
    raw_input = str(flat_params.get("raw_input") or "")
    folded_raw = _fold_text(raw_input)

    explicit = flat_params.get(status_field) or flat_params.get("status")
    if isinstance(explicit, str) and explicit.strip():
        return explicit.strip()

    if any(kw in folded_raw for kw in ("luu nhap", "ban nhap", "draft")):
        for st in statuses:
            v = str(st["value"]).strip()
            if "DRAFT" in v.upper() or "NHAP" in v.upper():
                return v

    first_val = str(statuses[0]["value"]).strip() if statuses else ""
    if not hitl_approved:
        return first_val or "ACTIVE"

    if not statuses:
        return "APPROVED"

    first_upper = first_val.upper()
    is_first_pending = first_upper in _PENDING_STATUS_TOKENS or first_upper.startswith(
        ("PENDING", "DRAFT", "WAIT", "CHO_")
    )
    if not is_first_pending:
        return first_val

    for target_upper in _APPROVED_STATUS_PRIORITY:
        for st in statuses:
            v = str(st["value"]).strip()
            if v.upper() == target_upper:
                return v

    for st in statuses:
        v = str(st["value"]).strip()
        vu = v.upper()
        if (
            vu not in _PENDING_STATUS_TOKENS
            and vu not in _NEGATIVE_STATUS_TOKENS
            and not vu.startswith(("PENDING", "DRAFT", "WAIT", "CHO_"))
        ):
            return v

    return "APPROVED"


async def _execute_record_create(
    session: AsyncSession,
    *,
    schema: str,
    plugin_code: str,
    tab: dict[str, Any],
    flat_params: dict[str, Any],
    hitl_approved: bool = False,
) -> dict[str, Any] | None:
    table = _safe_ident(tab.get("table"), "Table")
    cols = list(tab.get("columns") or [])
    if not cols:
        return None

    status_field = str(tab.get("status_field") or "status")
    default_status = _resolve_create_status(
        tab, flat_params, hitl_approved=hitl_approved
    )

    raw_input = str(flat_params.get("raw_input") or "").strip()
    extracted_primary, extracted_secondary = _extract_vn_pair(raw_input)
    deferred = {str(x) for x in (flat_params.get("_deferred_fields") or [])}

    col_keys: list[str] = []
    bind_params: dict[str, Any] = {}
    used_secondary = False

    for idx, col in enumerate(cols):
        key = _safe_ident(col.get("key"), "Column")
        ftype = str(col.get("type") or "text").lower()
        val = flat_params.get(key)

        if key in deferred and (
            val is None
            or str(val).strip() == ""
            or _fold_text(str(val))
            in {
                "bo sung sau",
                "cap nhat sau",
                "chua co",
                "de trong",
                "dien sau",
                "tbd",
            }
        ):
            coerced = "Bổ sung sau" if ftype in ("text", "string") else None
            col_keys.append(key)
            bind_params[f"p_{idx}"] = coerced
            continue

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

    _validate_studio_write_values(
        dict(zip(col_keys, [bind_params[f"p_{i}"] for i in range(len(col_keys))]))
    )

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
    return {
        "ok": bool(row_dict),
        "operation": "create",
        "plugin": plugin_code,
        "table": table,
        "record": row_dict,
        "deferred_fields": sorted(deferred),
        "message": f"Đã lưu bản ghi mới vào {label}.",
    }


async def execute_studio_write_action(
    ai_command_repo: Any,
    manifest_parser: Any,
    action: str,
    tenant_id: Any,
    params: dict[str, Any],
    *,
    hitl_approved: bool = False,
) -> tuple[bool, dict[str, Any] | None]:
    """Thực thi ghi/cập nhật PostgreSQL cho Studio plugin & `<prefix>.wf_record_update`.

    Trả về `(False, None)` nếu action không thuộc phạm vi hỗ trợ hoặc repo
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

    is_virtual_update = workflow_id == VIRTUAL_RECORD_UPDATE_ACTION
    is_status_update = workflow_id.endswith("_status_update")
    is_tab_update = workflow_id.endswith("_update") and not is_status_update
    is_create = workflow_id.endswith("_create")

    if not (is_virtual_update or is_status_update or is_tab_update or is_create):
        return False, None

    try:
        manifest = manifest_parser.parse(plugin_code)
    except Exception:
        return False, None

    tags = getattr(manifest, "tags", None) or []
    is_studio = bool(getattr(manifest, "synthesized", False)) or (
        "ai-synthesized" in tags
    )
    if not is_studio and not is_virtual_update:
        return False, None

    tenant_uuid = uuid.UUID(str(tenant_id))
    schema = _tenant_schema(tenant_uuid)
    await session.execute(
        text("SELECT set_config('app.current_tenant_id', :tid, true)"),
        {"tid": str(tenant_uuid)},
    )

    tabs, display_name = await _load_plugin_tabs(
        session, manifest_parser, plugin_code, manifest, schema
    )
    if not tabs:
        return False, None

    flat_params: dict[str, Any] = dict(params or {})
    nested = flat_params.get("parameters")
    if isinstance(nested, dict):
        for k, v in nested.items():
            flat_params.setdefault(k, v)

    prefix = plugin_code.removesuffix("-module").replace("-", "_")
    raw_input = str(flat_params.get("raw_input") or "").strip()

    preferred_tab: dict[str, Any] | None = None
    if is_create or is_tab_update:
        preferred_tab = _match_create_tab(tabs, workflow_id, prefix)
    elif is_status_update:
        preferred_tab = tabs[0]

    # Route về UPDATE khi action là update/status_update HOẶC bị LLM chọn nhầm `*_create`
    if (
        is_virtual_update
        or is_status_update
        or is_tab_update
        or (is_create and _is_update_intent(raw_input, flat_params))
    ):
        update_res = await _execute_record_update(
            session,
            schema=schema,
            tenant_uuid=tenant_uuid,
            plugin_code=plugin_code,
            display_name=display_name,
            tabs=tabs,
            flat_params=flat_params,
            preferred_tab=preferred_tab,
            is_status_update=is_status_update,
        )
        return True, update_res

    create_tab = preferred_tab or tabs[0]
    create_res = await _execute_record_create(
        session,
        schema=schema,
        plugin_code=plugin_code,
        tab=create_tab,
        flat_params=flat_params,
        hitl_approved=hitl_approved,
    )
    if create_res is None:
        return False, None
    return True, create_res
