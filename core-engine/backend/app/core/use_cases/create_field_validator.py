# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Kiểm tra trường bắt buộc trước khi đưa lệnh tạo mới vào hàng đợi duyệt HITL.

Áp dụng tổng quát cho HR Onboarding, toàn bộ AI Plugin Studio (hiện có & tương lai),
và các plugin built-in/viết tay có bảng DB. Hỗ trợ cơ chế `"bổ sung sau"` cho các
trường phụ (không cho phép bỏ trống trường định danh chính).
"""

from __future__ import annotations

import json
import re
import unicodedata
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.use_cases.action_catalog import split_plugin_action
from app.core.use_cases.studio_ai_bridge import (
    _extract_vn_pair,
    _is_update_intent,
    _match_create_tab,
    _safe_ident,
    _tenant_schema,
)
from app.infrastructure.database import set_session_tenant

_DEFER_PHRASES: tuple[str, ...] = (
    "bo sung sau",
    "cap nhat sau",
    "dien sau",
    "chua co",
    "de trong",
    "tam chua co",
    "se bo sung",
    "tbd",
)

_GLOBAL_DEFER_PHRASES: tuple[str, ...] = (
    "thong tin khac bo sung sau",
    "con lai bo sung sau",
    "cac truong khac bo sung sau",
    "thieu gi bo sung sau",
    "cac muc khac bo sung sau",
    "phan con lai bo sung sau",
    "khac bo sung sau",
    "bo sung sau het",
)

_AUTO_SYSTEM_COLS: frozenset[str] = frozenset(
    {
        "id",
        "tenant_id",
        "status",
        "created_at",
        "updated_at",
        "deleted_at",
        "created_by",
        "updated_by",
        "code",
        "employee_code",
        "request_code",
        "doc_code",
        "so_van_ban",
        "contract_code",
    }
)

_HR_ONBOARDING_FIELDS: tuple[tuple[str, str, str, bool], ...] = (
    ("full_name", "Họ tên nhân viên", "text", True),
    ("department", "Phòng ban", "text", False),
    ("position", "Chức vụ / Vị trí", "text", False),
    ("hire_date", "Ngày bắt đầu làm việc", "date", False),
    ("email", "Email công việc", "email", False),
)

_FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "full_name": (
        "full_name",
        "employee_name",
        "name",
        "ho_ten",
        "ho ten",
        "ten nhan vien",
    ),
    "department": (
        "department",
        "department_name",
        "phong_ban",
        "phong ban",
        "phong",
        "bo phan",
    ),
    "position": ("position", "chuc_vu", "vi_tri", "role", "chuc vu", "vi tri"),
    "hire_date": (
        "hire_date",
        "start_date",
        "ngay_bat_dau",
        "ngay bat dau",
        "ngay vao lam",
        "bat dau",
    ),
    "email": ("email", "mail", "email cong viec"),
    "name": ("name", "title", "target_name", "record_name", "ten"),
    "partner_name": (
        "partner_name",
        "doi tac",
        "ten doi tac",
        "khach hang",
        "nha cung cap",
    ),
    "effective_date": ("effective_date", "ngay hieu luc", "hieu luc"),
    "expiry_date": ("expiry_date", "ngay het han", "het han"),
    "contract_value": ("contract_value", "gia tri", "gia tri hop dong"),
    "amount": ("amount", "total_amount", "so tien", "gia tri"),
}

_PRIMARY_KEY_NAMES: frozenset[str] = frozenset(
    {"name", "title", "full_name", "subject", "ten"}
)

_EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
_ISO_DATE_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_DMY_DATE_RE = re.compile(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b")
_NUMBER_RE = re.compile(r"(?<![a-zA-Z0-9_-])\d+(?:[.,]\d+)?(?![a-zA-Z0-9_-])")
_GENERIC_CREATE_NOISE_RE = re.compile(
    r"^(?:xin\s+|hay\s+|vui\s+long\s+|giup\s+(?:anh|chi|em|toi|minh)\s+)?"
    r"(?:them|tao|lap|dang\s*ky|khoi\s*tao|mo|bo\s*sung)\s+"
    r"(?:moi\s+)?(?:mot\s+|1\s+)?"
    r"(?:nhan\s*su|nhan\s*vien|hop\s*dong|ban\s*ghi|don|yeu\s*cau|muc|ho\s*so|du\s*an|tai\s*san|khoa\s*hoc|van\s*ban)?\s*"
    r"(?:moi\b\s*)?$",
    re.IGNORECASE,
)


@dataclass
class RequiredFieldSpec:
    key: str
    label: str
    ftype: str = "text"
    primary: bool = False


@dataclass
class CreateFieldCheckResult:
    valid: bool
    missing_fields: list[tuple[str, str]] = field(default_factory=list)
    deferred_fields: list[tuple[str, str]] = field(default_factory=list)
    target_label: str = ""
    message: str | None = None


def _fold(text_in: Any) -> str:
    raw = str(text_in or "").replace("đ", "d").replace("Đ", "D")
    nfkd = unicodedata.normalize("NFKD", raw)
    stripped = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", stripped).strip().lower()


def _is_defer_text(text_in: Any) -> bool:
    folded = _fold(text_in)
    if not folded:
        return False
    return any(p in folded for p in _DEFER_PHRASES)


def _split_clauses(raw_input: str) -> list[str]:
    return [c.strip() for c in re.split(r"[,;\n]+", raw_input or "") if c.strip()]


def _field_keywords(spec: RequiredFieldSpec) -> list[str]:
    kws: list[str] = []
    for k in (spec.key, spec.key.replace("_", " "), _fold(spec.label)):
        fk = _fold(k)
        if fk and fk not in kws:
            kws.append(fk)
    for alias in _FIELD_ALIASES.get(spec.key, ()):
        fa = _fold(alias)
        if fa and fa not in kws:
            kws.append(fa)
    return kws


def _clause_mentions_field(clause_folded: str, spec: RequiredFieldSpec) -> bool:
    for kw in _field_keywords(spec):
        if len(kw) < 2:
            continue
        if re.search(rf"\b{re.escape(kw)}\b", clause_folded):
            return True
    return False


def _has_any_date(text_in: str) -> bool:
    if _ISO_DATE_RE.search(text_in) or _DMY_DATE_RE.search(text_in):
        return True
    folded = _fold(text_in)
    return bool(re.search(r"\b(?:hom nay|ngay mai|hom qua)\b", folded))


def _strip_dates_for_number_check(text_in: str) -> str:
    cleaned = _ISO_DATE_RE.sub(" ", text_in)
    return _DMY_DATE_RE.sub(" ", cleaned)


def _extract_primary_name_from_raw(raw_input: str) -> str:
    if not raw_input:
        return ""
    first_clause = (
        _split_clauses(raw_input)[0] if _split_clauses(raw_input) else raw_input.strip()
    )
    if not first_clause or _is_defer_text(first_clause):
        return ""
    folded_first = _fold(first_clause)
    if _GENERIC_CREATE_NOISE_RE.match(folded_first):
        return ""
    # Bỏ động từ đầu câu + danh từ loại trên bản không dấu (VD: "thêm hợp đồng Bảo trì Server" -> "bao tri server")
    stripped = re.sub(
        r"^(?:xin\s+|hay\s+|vui\s+long\s+|giup\s+(?:anh|chi|em|toi|minh)\s+)?"
        r"(?:them|tao|lap|dang\s*ky|khoi\s*tao|mo)\s+(?:moi\s+)?",
        "",
        folded_first.strip(),
        flags=re.IGNORECASE,
    ).strip()
    stripped = re.sub(
        r"^(?:nhan\s*su|nhan\s*vien|hop\s*dong|ban\s*ghi|ho\s*so|du\s*an|tai\s*san|khoa\s*hoc|van\s*ban|don)\s+(?:moi\s+)?",
        "",
        stripped,
        flags=re.IGNORECASE,
    ).strip(" :,-")
    if not stripped or _is_defer_text(stripped):
        return ""
    if _fold(stripped) in {"moi", "record", "ban ghi", "item"}:
        return ""
    return stripped


def _extract_hr_employee_name(params: dict[str, Any], raw_input: str) -> str:
    for k in ("full_name", "employee_name", "name"):
        val = str(params.get(k) or "").strip()
        if val and not _is_defer_text(val):
            return val
    try:
        from app.core.use_cases.hr_ai_bridge import _extract_new_employee_name

        cand = _extract_new_employee_name({"raw_input": raw_input})
        if cand and not _is_defer_text(cand):
            # Cắt bỏ phần ngày bắt đầu / email / bổ sung sau nếu regex gom quá dài
            cand = re.split(
                r"\s+(?:ngay\s+bat\s+dau|chuc\s+vu|vi\s+tri|bo\s+sung\s+sau|email)\b",
                cand,
                maxsplit=1,
                flags=re.IGNORECASE,
            )[0].strip(" ,.-:")
            return cand
    except ValueError:
        return ""
    return ""


def _has_explicit_value(
    spec: RequiredFieldSpec,
    flat_params: dict[str, Any],
    raw_input: str,
    *,
    is_hr_onboarding: bool,
    all_specs: list[RequiredFieldSpec],
) -> bool:
    # 1. Kiểm tra trực tiếp trong parameters & aliases
    candidates = [spec.key, *_FIELD_ALIASES.get(spec.key, ())]
    for cand_key in candidates:
        if cand_key not in flat_params:
            continue
        val = flat_params.get(cand_key)
        if val is not None and str(val).strip() != "":
            if _is_defer_text(val):
                return False
            return True

    if not raw_input.strip():
        return False

    folded_raw = _fold(raw_input)
    clauses = _split_clauses(raw_input)

    # 2. Trường hợp đặc thù HR Onboarding
    if is_hr_onboarding:
        if spec.key == "full_name":
            return bool(_extract_hr_employee_name(flat_params, raw_input))
        if spec.key == "email":
            return bool(_EMAIL_RE.search(raw_input))
        if spec.key == "hire_date":
            return _has_any_date(raw_input)
        if spec.key == "department":
            return bool(
                re.search(
                    r"\b(?:phong|bo phan|ban|it|cong nghe|nhan su|hr|marketing|ke toan|tai chinh|kinh doanh|sales)\b",
                    folded_raw,
                )
            )
        if spec.key == "position":
            return bool(
                re.search(
                    r"\b(?:chuc vu|vi tri|nhan vien|truong phong|quan ly|manager|developer|dev|engineer|ky su|chuyen vien|ke toan|giam doc|thuc tap)\b",
                    folded_raw,
                )
            )

    # 3. Các plugin Studio / Built-in dùng chung
    if spec.primary or spec.key in _PRIMARY_KEY_NAMES:
        pair_primary, _ = _extract_vn_pair(raw_input)
        if pair_primary and not _GENERIC_CREATE_NOISE_RE.match(_fold(pair_primary)):
            return True
        return bool(_extract_primary_name_from_raw(raw_input))

    if spec.ftype == "email" or "email" in spec.key:
        return bool(_EMAIL_RE.search(raw_input))

    if (
        spec.ftype == "date"
        or spec.key.endswith("_date")
        or spec.key.startswith("ngay_")
    ):
        for cl in clauses:
            if _clause_mentions_field(_fold(cl), spec):
                return _has_any_date(cl)
        date_specs = [
            s for s in all_specs if s.ftype == "date" or s.key.endswith("_date")
        ]
        if len(date_specs) == 1 and not _is_field_deferred(
            spec, flat_params, raw_input
        ):
            return _has_any_date(raw_input)
        return False

    if spec.ftype == "number":
        for cl in clauses:
            if _clause_mentions_field(_fold(cl), spec):
                if _is_defer_text(cl):
                    return False
                return bool(_NUMBER_RE.search(_strip_dates_for_number_check(cl)))
        num_specs = [s for s in all_specs if s.ftype == "number"]
        if len(num_specs) == 1 and not _is_field_deferred(spec, flat_params, raw_input):
            return bool(_NUMBER_RE.search(_strip_dates_for_number_check(raw_input)))
        return False

    # Text phụ (VD: partner_name, course_name...): kiểm tra theo mệnh đề chứa từ khóa hoặc cặp "X vào/cho Y"
    _, pair_secondary = _extract_vn_pair(raw_input)
    if pair_secondary and not _is_defer_text(pair_secondary):
        return True

    for cl in clauses:
        cl_fold = _fold(cl)
        if _clause_mentions_field(cl_fold, spec):
            if _is_defer_text(cl_fold):
                return False
            # Đảm bảo mệnh đề có giá trị đi sau tên cột (VD: "đối tác Công ty Minh Anh")
            for kw in _field_keywords(spec):
                m = re.search(rf"\b{re.escape(kw)}\b\s*[:=-]?\s*(.+)$", cl_fold)
                if m and m.group(1).strip() and not _is_defer_text(m.group(1)):
                    return True
    return False


def _is_field_deferred(
    spec: RequiredFieldSpec,
    flat_params: dict[str, Any],
    raw_input: str,
) -> bool:
    if spec.primary:
        return False

    for cand_key in (spec.key, *_FIELD_ALIASES.get(spec.key, ())):
        if cand_key in flat_params and _is_defer_text(flat_params.get(cand_key)):
            return True

    folded_raw = _fold(raw_input)
    if not folded_raw:
        return False

    if any(gp in folded_raw for gp in _GLOBAL_DEFER_PHRASES):
        return True

    for cl in _split_clauses(raw_input):
        cl_fold = _fold(cl)
        if _clause_mentions_field(cl_fold, spec) and _is_defer_text(cl_fold):
            return True

    # Câu chứa "bo sung sau" không gắn vào 1 trường riêng biệt khác (VD: "..., bo sung sau")
    if any(p in folded_raw for p in _DEFER_PHRASES):
        for cl in _split_clauses(raw_input):
            cl_fold = _fold(cl)
            if _is_defer_text(cl_fold) and _fold(cl_fold) in _DEFER_PHRASES:
                return True
    return False


async def _load_required_specs(
    *,
    action: str,
    manifest_parser: Any,
    session: AsyncSession | None,
    tenant_id: Any,
    params: dict[str, Any],
) -> tuple[list[RequiredFieldSpec], str, bool]:
    """Trả về `(specs, target_label, is_hr_onboarding)` từ schema thật của plugin."""
    if action == "hr.wf_employee_onboarding":
        specs = [
            RequiredFieldSpec(key=k, label=lbl, ftype=ft, primary=prim)
            for k, lbl, ft, prim in _HR_ONBOARDING_FIELDS
        ]
        return specs, "Nhân sự HR", True

    if manifest_parser is None:
        return [], "", False

    split = split_plugin_action(action, manifest_parser=manifest_parser)
    if split is None:
        return [], "", False
    plugin_code, workflow_id = split

    try:
        manifest = manifest_parser.parse(plugin_code)
    except Exception:
        return [], "", False

    display_name = str(getattr(manifest, "display_name", None) or plugin_code)
    prefix = plugin_code.removesuffix("-module").replace("-", "_")

    # Nguồn B: ui_schema.json (tất cả plugin AI Studio hiện có & tương lai)
    plugin_dir: Path | None = None
    resolver = getattr(manifest_parser, "resolve_plugin_dir", None)
    if callable(resolver):
        try:
            plugin_dir = resolver(plugin_code)
        except Exception:
            plugin_dir = None

    if plugin_dir is not None and (Path(plugin_dir) / "ui_schema.json").is_file():
        try:
            ui_data = json.loads(
                (Path(plugin_dir) / "ui_schema.json").read_text(encoding="utf-8-sig")
            )
            tabs = [t for t in (ui_data.get("tabs") or []) if isinstance(t, dict)]
        except Exception:
            tabs = []
        if tabs:
            tab = _match_create_tab(tabs, workflow_id, prefix)
            cols = [c for c in (tab.get("columns") or []) if isinstance(c, dict)]
            req_cols = [
                c
                for c in cols
                if c.get("required")
                and str(c.get("key") or "") not in _AUTO_SYSTEM_COLS
            ]
            if not req_cols:
                return [], str(tab.get("label") or display_name), False
            specs: list[RequiredFieldSpec] = []
            primary_assigned = False
            for c in req_cols:
                k = str(c["key"])
                ft = str(c.get("type") or "text").lower()
                is_prim = False
                if k in _PRIMARY_KEY_NAMES and not primary_assigned:
                    is_prim = True
                    primary_assigned = True
                specs.append(
                    RequiredFieldSpec(
                        key=k,
                        label=str(c.get("label") or k),
                        ftype=ft,
                        primary=is_prim,
                    )
                )
            if specs and not primary_assigned:
                specs[0].primary = True
            return specs, str(tab.get("label") or display_name), False

    # Nguồn C: PostgreSQL information_schema.columns (cho built-in / plugin viết tay tương lai)
    tables = [
        str(t)
        for t in (getattr(getattr(manifest, "database", None), "tables", None) or [])
        if t
    ]
    if not tables or not isinstance(session, AsyncSession) or not tenant_id:
        return [], display_name, False

    wf_lower = workflow_id.lower()
    target_table = str(params.get("table") or "").strip()
    if not target_table or target_table not in tables:
        target_table = next(
            (
                t
                for t in tables
                if t.lower() in wf_lower or t.split("_", 1)[-1] in wf_lower
            ),
            tables[0],
        )
    try:
        safe_tbl = _safe_ident(target_table, "Table")
        schema = _tenant_schema(uuid.UUID(str(tenant_id)))
        await set_session_tenant(session, str(tenant_id))
        q = text(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_schema = :s AND table_name = :t "
            "AND is_nullable = 'NO' AND column_default IS NULL "
            "ORDER BY ordinal_position ASC LIMIT 50"
        )
        res = await session.execute(q, {"s": schema, "t": safe_tbl})
        rows = res.all()
    except Exception:
        return [], display_name, False

    specs_db: list[RequiredFieldSpec] = []
    primary_assigned = False
    for r in rows:
        col_name = str(r[0])
        dtype = str(r[1] or "").lower()
        if col_name in _AUTO_SYSTEM_COLS or col_name.endswith("_id"):
            continue
        ft = (
            "date"
            if "date" in dtype or "time" in dtype
            else (
                "number"
                if any(x in dtype for x in ("int", "num", "dec", "float"))
                else "text"
            )
        )
        is_prim = False
        if col_name in _PRIMARY_KEY_NAMES and not primary_assigned:
            is_prim = True
            primary_assigned = True
        specs_db.append(
            RequiredFieldSpec(
                key=col_name,
                label=col_name.replace("_", " ").capitalize(),
                ftype=ft,
                primary=is_prim,
            )
        )
    if specs_db and not primary_assigned:
        specs_db[0].primary = True
    return specs_db, display_name, False


async def validate_create_required_fields(
    *,
    action: str,
    params: dict[str, Any] | None,
    manifest_parser: Any = None,
    session: AsyncSession | None = None,
    tenant_id: Any = None,
) -> CreateFieldCheckResult:
    """Kiểm tra đủ trường bắt buộc trước khi gửi duyệt HITL (hỗ trợ `bổ sung sau`)."""
    flat_params = dict(params or {})
    nested = flat_params.get("parameters")
    if isinstance(nested, dict):
        for k, v in nested.items():
            flat_params.setdefault(k, v)
    raw_input = str(flat_params.get("raw_input") or "")

    is_create_action = False
    if action == "hr.wf_employee_onboarding":
        is_create_action = True
    elif "." in (action or ""):
        parts = action.split(".")
        if len(parts) == 2 and parts[1].endswith("_create"):
            is_create_action = not _is_update_intent(raw_input, flat_params)
        elif (
            len(parts) >= 3
            and parts[-1] == "create"
            and action != "hr.leave_requests.create"
        ):
            is_create_action = True

    if not is_create_action:
        return CreateFieldCheckResult(valid=True)

    specs, target_label, is_hr_onboarding = await _load_required_specs(
        action=action,
        manifest_parser=manifest_parser,
        session=session,
        tenant_id=tenant_id,
        params=flat_params,
    )
    if not specs:
        return CreateFieldCheckResult(valid=True)

    missing: list[tuple[str, str]] = []
    deferred: list[tuple[str, str]] = []

    for spec in specs:
        if _has_explicit_value(
            spec,
            flat_params,
            raw_input,
            is_hr_onboarding=is_hr_onboarding,
            all_specs=specs,
        ):
            continue
        if _is_field_deferred(spec, flat_params, raw_input):
            deferred.append((spec.key, spec.label))
            continue
        missing.append((spec.key, spec.label))

    if not missing:
        return CreateFieldCheckResult(
            valid=True,
            deferred_fields=deferred,
            target_label=target_label,
        )

    missing_lines = "\n".join(f"- **{lbl}**" for _, lbl in missing)
    has_only_primary = all(
        any(s.key == k and s.primary for s in specs) for k, _ in missing
    )
    hint = (
        "Vui lòng cung cấp đầy đủ các thông tin trên trước khi gửi đơn duyệt."
        if has_only_primary
        else (
            "Vui lòng bổ sung các thông tin còn thiếu ở trên trước khi gửi đơn duyệt, "
            "hoặc ghi rõ **`bổ sung sau`** cho mục chưa có "
            "(VD: *`email bổ sung sau`*, hoặc *`thông tin khác bổ sung sau`*)."
        )
    )
    msg = (
        f"⚠️ Chưa thể gửi yêu cầu duyệt thêm mới vào **{target_label or 'hệ thống'}** "
        f"vì còn thiếu thông tin bắt buộc:\n{missing_lines}\n\n{hint}"
    )
    return CreateFieldCheckResult(
        valid=False,
        missing_fields=missing,
        deferred_fields=deferred,
        target_label=target_label,
        message=msg,
    )
