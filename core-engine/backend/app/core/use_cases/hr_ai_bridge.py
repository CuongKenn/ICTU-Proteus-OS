# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Bridge thực thi nghiệp vụ HR thật vào PostgreSQL (tenant_<id>, FORCE RLS)
# khi AI Command được phê duyệt HITL cho các workflow HR cốt lõi:
# - hr.wf_leave_request      (tạo đơn hoặc duyệt/từ chối đơn nghỉ phép)
# - hr.wf_attendance_checkin (chấm công vào / ra)
# - hr.wf_employee_onboarding (thêm nhân sự mới + khởi tạo tác vụ onboarding)

from __future__ import annotations

import logging
import re
import unicodedata
import uuid
from datetime import date, timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

HR_BRIDGE_ACTIONS: frozenset[str] = frozenset(
    {
        "hr.wf_leave_request",
        "hr.wf_attendance_checkin",
        "hr.wf_employee_onboarding",
    }
)

_SCHEMA_RE = re.compile(r"^tenant_[0-9a-f_]+$")
_CODE_RE = re.compile(r"\b(NV\d+)\b", re.IGNORECASE)
_DAYS_RE = re.compile(r"(\d+)\s*(?:ngày|ngay|hôm|hom|days?)\b", re.IGNORECASE)
_WEEKS_RE = re.compile(r"(\d+)\s*(?:tuần|tuan|weeks?)\b", re.IGNORECASE)
_ISO_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
_DMY_DATE_RE = re.compile(r"\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?\b")
_EMAIL_RE = re.compile(r"([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})")


def _tenant_schema(tenant_id: Any) -> str:
    uid = uuid.UUID(str(tenant_id))
    schema = f"tenant_{str(uid).replace('-', '_')}"
    if not _SCHEMA_RE.match(schema):
        raise ValueError(f"Tenant schema không hợp lệ: {schema}")
    return schema


def _fold_text(value: str) -> str:
    replaced = (value or "").replace("đ", "d").replace("Đ", "D")
    nfkd = unicodedata.normalize("NFKD", replaced)
    stripped = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", stripped).strip().lower()


def _slugify_ascii(value: str) -> str:
    folded = _fold_text(value)
    return re.sub(r"[^a-z0-9]+", "", folded) or "member"


_DEFER_PLACEHOLDER_TOKENS: frozenset[str] = frozenset(
    {
        "bo sung sau",
        "cap nhat sau",
        "chua co",
        "chua biet",
        "chua xac dinh",
        "de trong",
        "dien sau",
        "them sau",
        "tbd",
        "n/a",
        "na",
        "none",
        "null",
    }
)


def _is_defer_placeholder(value: Any) -> bool:
    folded = _fold_text(str(value or ""))
    if not folded:
        return False
    return folded in _DEFER_PLACEHOLDER_TOKENS or "bo sung sau" in folded


def _to_uuid(value: Any) -> uuid.UUID | None:
    if value is None or value == "":
        return None
    if isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        return None


async def _set_tenant_rls(session: AsyncSession, tenant_uuid: uuid.UUID) -> None:
    await session.execute(
        text("SELECT set_config('app.current_tenant_id', :tid, true)"),
        {"tid": str(tenant_uuid)},
    )


async def _list_employees(
    session: AsyncSession, schema: str, tenant_uuid: uuid.UUID
) -> list[dict[str, Any]]:
    q = text(
        f"SELECT id, employee_code, full_name, email, "  # nosec B608
        f"COALESCE(annual_leave_balance, 0) AS annual_leave_balance, department_id "
        f"FROM {schema}.hr_employees WHERE tenant_id = :tid "
        f"ORDER BY employee_code ASC"
    )
    res = await session.execute(q, {"tid": tenant_uuid})
    return [dict(row) for row in res.mappings().all()]


def _match_employee(
    employees: list[dict[str, Any]],
    params: dict[str, Any],
    approver_email: str | None = None,
) -> dict[str, Any] | None:
    if not employees:
        return None

    emp_id = _to_uuid(params.get("employee_id"))
    if emp_id is not None:
        for emp in employees:
            if _to_uuid(emp.get("id")) == emp_id:
                return emp

    raw_input = str(params.get("raw_input") or "")
    code_hint = str(params.get("employee_code") or "").strip().upper()
    if not code_hint:
        m_code = _CODE_RE.search(raw_input)
        if m_code:
            code_hint = m_code.group(1).upper()
    if code_hint:
        for emp in employees:
            if str(emp.get("employee_code") or "").strip().upper() == code_hint:
                return emp

    name_hint = str(
        params.get("employee_name") or params.get("full_name") or ""
    ).strip()
    if name_hint:
        folded_hint = _fold_text(name_hint)
        for emp in employees:
            if _fold_text(str(emp.get("full_name") or "")) == folded_hint:
                return emp
        for emp in employees:
            emp_folded = _fold_text(str(emp.get("full_name") or ""))
            if emp_folded and (folded_hint in emp_folded or emp_folded in folded_hint):
                return emp

    folded_raw = _fold_text(raw_input)
    if folded_raw:
        by_len = sorted(
            employees,
            key=lambda e: len(str(e.get("full_name") or "")),
            reverse=True,
        )
        for emp in by_len:
            emp_folded = _fold_text(str(emp.get("full_name") or ""))
            if emp_folded and emp_folded in folded_raw:
                return emp

    email_hint = str(params.get("email") or "").strip().lower()
    if email_hint:
        for emp in employees:
            if str(emp.get("email") or "").strip().lower() == email_hint:
                return emp

    if approver_email and not name_hint and not code_hint and not email_hint:
        app_lower = approver_email.strip().lower()
        for emp in employees:
            if str(emp.get("email") or "").strip().lower() == app_lower:
                return emp

    return None


def _parse_single_date(raw: Any, *, ref_year: int | None = None) -> date | None:
    if isinstance(raw, date):
        return raw
    if not isinstance(raw, str):
        return None
    s = raw.strip()
    if not s:
        return None
    iso_m = _ISO_DATE_RE.search(s)
    if iso_m:
        try:
            return date.fromisoformat(iso_m.group(1))
        except ValueError:
            pass
    dmy_m = _DMY_DATE_RE.search(s)
    if dmy_m:
        try:
            day_i = int(dmy_m.group(1))
            mon_i = int(dmy_m.group(2))
            yr_raw = dmy_m.group(3)
            if yr_raw:
                yr_i = int(yr_raw)
                if yr_i < 100:
                    yr_i += 2000
            else:
                yr_i = ref_year or date.today().year
            return date(yr_i, mon_i, day_i)
        except ValueError:
            return None
    return None


def _extract_dates_from_text(raw_input: str) -> list[date]:
    found: list[date] = []
    today_yr = date.today().year
    for iso_str in _ISO_DATE_RE.findall(raw_input):
        try:
            found.append(date.fromisoformat(iso_str))
        except ValueError:
            continue
    if found:
        return found
    for d_s, m_s, y_s in _DMY_DATE_RE.findall(raw_input):
        try:
            yr = int(y_s) if y_s else today_yr
            if yr < 100:
                yr += 2000
            found.append(date(yr, int(m_s), int(d_s)))
        except ValueError:
            continue
    if len(found) >= 2 and found[1] < found[0] and not re.search(r"\d{4}", raw_input):
        try:
            found[1] = date(found[0].year + 1, found[1].month, found[1].day)
        except ValueError:
            pass
    return found


def _parse_leave_dates(params: dict[str, Any]) -> tuple[date, date, int]:
    raw_input = str(params.get("raw_input") or "")
    folded = _fold_text(raw_input)

    duration = params.get("duration_days")
    if duration is None:
        duration = params.get("days")
    days: int | None = None
    if duration is not None:
        try:
            days = max(1, int(duration))
        except (TypeError, ValueError):
            days = None
    if days is None:
        m_weeks = _WEEKS_RE.search(raw_input)
        if m_weeks:
            days = max(1, int(m_weeks.group(1)) * 7)
        else:
            m_days = _DAYS_RE.search(raw_input)
            days = max(1, int(m_days.group(1))) if m_days else 1

    text_dates = _extract_dates_from_text(raw_input) if raw_input else []
    start_val = _parse_single_date(params.get("start_date")) or (
        text_dates[0] if text_dates else None
    )
    if start_val is None:
        today = date.today()
        start_val = today if "hom nay" in folded else today + timedelta(days=1)

    end_val = _parse_single_date(params.get("end_date"), ref_year=start_val.year)
    if end_val is None and len(text_dates) >= 2:
        end_val = text_dates[1]

    if end_val is None or end_val < start_val:
        end_val = start_val + timedelta(days=days - 1)
    else:
        days = max(days, (end_val - start_val).days + 1)

    return start_val, end_val, days


def _is_unpaid_leave(params: dict[str, Any]) -> bool:
    leave_type = _fold_text(str(params.get("leave_type") or ""))
    if leave_type in {"unpaid", "khong luong", "khong_luong", "unpaid_leave"}:
        return True
    raw = _fold_text(f"{params.get('raw_input') or ''} {params.get('reason') or ''}")
    if (
        any(
            neg in raw
            for neg in ("khong phai khong luong", "co huong luong", "huong luong")
        )
        and "khong huong luong" not in raw
    ):
        return False
    return "nghi khong luong" in raw or "khong huong luong" in raw or "unpaid" in raw


async def lookup_employee_leave_balance(
    session: AsyncSession,
    tenant_id: Any,
    params: dict[str, Any],
    *,
    user_email: str | None = None,
    return_errors: bool = False,
) -> dict[str, Any] | None:
    """Tra cứu số ngày phép khả dụng thực tế (đã trừ đơn PENDING_APPROVAL) trong `tenant_<id>`."""
    tenant_uuid = _to_uuid(tenant_id)
    if tenant_uuid is None or not isinstance(params, dict):
        return (
            {
                "_error": "invalid_context",
                "message": "Thiếu thông tin tổ chức (tenant) hợp lệ.",
            }
            if return_errors
            else None
        )
    mode = _detect_leave_mode(params)
    if mode == "REJECT" or _is_unpaid_leave(params):
        return None

    schema = _tenant_schema(tenant_uuid)
    is_real_sess = type(session).__module__.startswith("sqlalchemy")
    try:
        if is_real_sess:
            async with session.begin_nested():
                res = await _lookup_leave_balance_inner(
                    session, schema, tenant_uuid, params, mode, user_email=user_email
                )
        else:
            res = await _lookup_leave_balance_inner(
                session, schema, tenant_uuid, params, mode, user_email=user_email
            )
    except Exception as exc:
        logger.warning("Không tra cứu được quỹ phép HR (Fail-Closed): %s", exc)
        return (
            {
                "_error": "db_error",
                "message": "Không thể xác minh số ngày phép còn lại từ cơ sở dữ liệu HR lúc này.",
            }
            if return_errors
            else None
        )

    if res is None:
        return (
            {
                "_error": "employee_not_found",
                "message": "Không xác định được nhân sự trong hồ sơ HR để kiểm tra quỹ phép (vui lòng nêu rõ họ tên hoặc mã NV).",
            }
            if return_errors
            else None
        )
    return res


async def _lookup_leave_balance_inner(
    session: AsyncSession,
    schema: str,
    tenant_uuid: uuid.UUID,
    params: dict[str, Any],
    mode: str,
    *,
    user_email: str | None = None,
) -> dict[str, Any] | None:
    await _set_tenant_rls(session, tenant_uuid)
    employees = await _list_employees(session, schema, tenant_uuid)
    emp = _match_employee(employees, params, approver_email=user_email)
    if emp is None:
        return None

    emp_uuid = _to_uuid(emp.get("id"))
    raw_balance = emp.get("annual_leave_balance")
    balance_float = float(raw_balance or 0)
    raw_balance_clean: int | float = (
        int(balance_float) if balance_float.is_integer() else balance_float
    )

    requested_days: int | None = None
    current_req_id = _to_uuid(params.get("request_id") or params.get("record_id"))
    if mode == "APPROVE":
        # Khi duyệt đơn nghỉ phép, luôn ưu tiên duration_days thực của đơn PENDING trong DB
        row = None
        if current_req_id is not None:
            q = text(
                f"SELECT id, duration_days FROM {schema}.hr_leave_requests "  # nosec B608
                f"WHERE id = :rid AND tenant_id = :tid "
                f"AND status = 'PENDING_APPROVAL' LIMIT 1"
            )
            row = (
                (await session.execute(q, {"rid": current_req_id, "tid": tenant_uuid}))
                .mappings()
                .first()
            )
        elif emp_uuid is not None:
            q = text(
                f"SELECT id, duration_days FROM {schema}.hr_leave_requests "  # nosec B608
                f"WHERE employee_id = :eid AND tenant_id = :tid "
                f"AND status = 'PENDING_APPROVAL' "
                f"ORDER BY created_at DESC LIMIT 1"
            )
            row = (
                (await session.execute(q, {"eid": emp_uuid, "tid": tenant_uuid}))
                .mappings()
                .first()
            )
        if row is not None and row.get("duration_days") is not None:
            requested_days = int(row["duration_days"])
            if current_req_id is None and row.get("id") is not None:
                current_req_id = _to_uuid(row["id"])

    # Trừ quỹ phép đã giữ bởi các đơn PENDING_APPROVAL/PENDING hiện có (chống cộng dồn 8 + 6 > 12)
    pending_days = 0.0
    if emp_uuid is not None:
        try:
            excl_clause = " AND id <> :excl_id" if current_req_id is not None else ""
            pending_q = text(
                f"SELECT COALESCE(SUM(duration_days), 0) AS pending_days "  # nosec B608
                f"FROM {schema}.hr_leave_requests "
                f"WHERE employee_id = :eid AND tenant_id = :tid "
                f"AND status IN ('PENDING_APPROVAL', 'PENDING'){excl_clause}"
            )
            q_params: dict[str, Any] = {"eid": emp_uuid, "tid": tenant_uuid}
            if current_req_id is not None:
                q_params["excl_id"] = current_req_id
            is_real_sess = type(session).__module__.startswith("sqlalchemy")
            if is_real_sess:
                async with session.begin_nested():
                    p_res = await session.execute(pending_q, q_params)
                    p_row = p_res.mappings().first()
            else:
                p_res = await session.execute(pending_q, q_params)
                p_row = p_res.mappings().first()
            if p_row and p_row.get("pending_days") is not None:
                pending_days = max(0.0, float(p_row["pending_days"]))
        except (StopIteration, Exception):
            pending_days = 0.0

    effective_float = max(0.0, balance_float - pending_days)
    effective_balance: int | float = (
        int(effective_float)
        if effective_float.is_integer()
        else round(effective_float, 2)
    )

    _, _, parsed_days = _parse_leave_dates(params)
    if requested_days is None:
        requested_days = parsed_days
    elif mode != "APPROVE":
        requested_days = max(requested_days, parsed_days)

    return {
        "employee_id": str(emp["id"]),
        "employee_code": str(emp.get("employee_code") or ""),
        "employee_name": str(emp.get("full_name") or ""),
        "annual_leave_balance": effective_balance,
        "raw_annual_leave_balance": raw_balance_clean,
        "pending_leave_days": (
            int(pending_days) if pending_days.is_integer() else pending_days
        ),
        "duration_days": requested_days,
        "mode": mode,
    }


def _detect_leave_mode(params: dict[str, Any]) -> str:
    op = str(params.get("operation") or "").strip().lower()
    if op in {"approve", "approved"}:
        return "APPROVE"
    if op in {"reject", "rejected"}:
        return "REJECT"
    if op in {"create", "submit", "new"}:
        return "CREATE"

    folded = _fold_text(str(params.get("raw_input") or ""))
    is_create = any(
        kw in folded for kw in ("tao", "gui", "xin nghi", "dang ky", "nop don")
    )
    if not is_create:
        if "tu choi" in folded or "reject" in folded:
            return "REJECT"
        if "duyet" in folded or "approve" in folded:
            return "APPROVE"
    return "CREATE"


def _extract_new_employee_name(params: dict[str, Any]) -> str:
    explicit = str(params.get("full_name") or params.get("employee_name") or "").strip()
    if explicit:
        return explicit

    raw = str(params.get("raw_input") or "").strip()
    patterns = [
        r"(?:tên\s+là|tên|nhân\s*sự|nhân\s*viên|cho|onboarding)\s+"
        r"([A-ZÀ-ỸĐ][^\d,;.\n]{1,60})",
        r"(?:thêm|tạo|tuyển)\s+(?:mới\s+)?(?:hồ\s*sơ\s+)?"
        r"([A-ZÀ-ỸĐ][^\d,;.\n]{1,60})",
    ]
    for pat in patterns:
        match = re.search(pat, raw)
        if match:
            cand = match.group(1).strip()
            cand = re.split(
                r"\s+(?:vào\s+phòng|phòng|bộ\s+phận|vị\s+trí|chức\s+vụ|email|với)\b",
                cand,
                maxsplit=1,
                flags=re.IGNORECASE,
            )[0].strip(" .,-:")
            if len(cand.split()) >= 2:
                return cand

    cap_groups = re.findall(
        r"\b(?:[A-ZÀ-ỸĐ][a-zà-ỹđ]+(?:\s+[A-ZÀ-ỸĐ][a-zà-ỹđ]+)+)\b",
        raw,
    )
    for grp in cap_groups:
        folded = _fold_text(grp)
        if folded not in {"phong ban", "nhan su", "cong nghe thong tin"}:
            return grp.strip()

    raise ValueError(
        "Vui lòng nêu rõ họ tên nhân sự cần thêm (VD: 'Thêm nhân sự Nguyễn Thành Trung')."
    )


def _parse_hire_date(
    params: dict[str, Any], *, is_deferred: bool = False
) -> date | None:
    """Trích xuất ngày bắt đầu làm việc từ params hoặc raw_input; trả None nếu bổ sung sau."""
    raw_val = (
        params.get("hire_date")
        or params.get("start_date")
        or params.get("ngay_bat_dau")
    )
    if isinstance(raw_val, date):
        return raw_val
    if isinstance(raw_val, str) and raw_val.strip():
        s = raw_val.strip()
        try:
            return date.fromisoformat(s[:10])
        except ValueError:
            pass
        m_dmy = re.search(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b", s)
        if m_dmy:
            try:
                return date(
                    int(m_dmy.group(3)), int(m_dmy.group(2)), int(m_dmy.group(1))
                )
            except ValueError:
                pass

    raw_input = str(params.get("raw_input") or "")
    dates = _ISO_DATE_RE.findall(raw_input)
    if dates:
        try:
            return date.fromisoformat(dates[0])
        except ValueError:
            pass
    m_dmy = re.search(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b", raw_input)
    if m_dmy:
        try:
            return date(int(m_dmy.group(3)), int(m_dmy.group(2)), int(m_dmy.group(1)))
        except ValueError:
            pass

    if is_deferred:
        return None
    return date.today()


async def _handle_leave_request(
    session: AsyncSession,
    schema: str,
    tenant_uuid: uuid.UUID,
    approver_uuid: uuid.UUID,
    approver_email: str | None,
    params: dict[str, Any],
    *,
    hitl_approved: bool = False,
) -> dict[str, Any]:
    employees = await _list_employees(session, schema, tenant_uuid)
    emp = _match_employee(employees, params, approver_email=approver_email)
    if emp is None:
        raise ValueError(
            "Không tìm thấy nhân viên phù hợp trong HR (vui lòng ghi rõ họ tên hoặc mã NV)."
        )

    emp_uuid = _to_uuid(emp["id"])
    emp_name = str(emp.get("full_name") or emp.get("employee_code") or "")
    emp_code = str(emp.get("employee_code") or "")
    emp_balance = float(emp.get("annual_leave_balance") or 0)
    unpaid_leave = _is_unpaid_leave(params)
    mode = _detect_leave_mode(params)
    note = (
        str(params.get("reason") or params.get("reviewer_note") or "").strip() or None
    )
    start_date, end_date, duration_days = _parse_leave_dates(params)

    if mode in {"APPROVE", "REJECT"}:
        req_id = _to_uuid(params.get("request_id"))
        target_status = "APPROVED" if mode == "APPROVE" else "REJECTED"
        if req_id is not None:
            find_q = text(
                f"SELECT id, duration_days, start_date, end_date "  # nosec B608
                f"FROM {schema}.hr_leave_requests "
                f"WHERE id = :rid AND tenant_id = :tid AND status = 'PENDING_APPROVAL' "
                f"LIMIT 1"
            )
            row = (
                (await session.execute(find_q, {"rid": req_id, "tid": tenant_uuid}))
                .mappings()
                .first()
            )
        else:
            find_q = text(
                f"SELECT id, duration_days, start_date, end_date "  # nosec B608
                f"FROM {schema}.hr_leave_requests "
                f"WHERE employee_id = :eid AND tenant_id = :tid "
                f"AND status = 'PENDING_APPROVAL' "
                f"ORDER BY created_at DESC LIMIT 1"
            )
            row = (
                (await session.execute(find_q, {"eid": emp_uuid, "tid": tenant_uuid}))
                .mappings()
                .first()
            )

        if row is not None:
            actual_days = int(row.get("duration_days") or duration_days)
            if mode == "APPROVE" and not unpaid_leave and actual_days > emp_balance:
                raise ValueError(
                    f"Không đủ ngày phép năm: {emp_name} ({emp_code}) chỉ còn "
                    f"{emp_balance:g} ngày phép nhưng đơn yêu cầu {actual_days} ngày."
                )
            upd_q = text(
                f"UPDATE {schema}.hr_leave_requests "  # nosec B608
                f"SET status = :st, approved_by = :aby, "
                f"reviewer_note = COALESCE(:note, reviewer_note) "
                f"WHERE id = :rid AND tenant_id = :tid "
                f"RETURNING id, status, start_date, end_date, duration_days"
            )
            updated = (
                (
                    await session.execute(
                        upd_q,
                        {
                            "st": target_status,
                            "aby": approver_uuid,
                            "note": note
                            or (
                                "Đã duyệt qua Proteus AI"
                                if mode == "APPROVE"
                                else "Từ chối qua Proteus AI"
                            ),
                            "rid": row["id"],
                            "tid": tenant_uuid,
                        },
                    )
                )
                .mappings()
                .one()
            )
            if mode == "APPROVE" and actual_days > 0 and not unpaid_leave:
                await session.execute(
                    text(
                        f"UPDATE {schema}.hr_employees "  # nosec B608
                        f"SET annual_leave_balance = GREATEST(0, COALESCE(annual_leave_balance, 0) - :d) "
                        f"WHERE id = :eid AND tenant_id = :tid"
                    ),
                    {"d": actual_days, "eid": emp_uuid, "tid": tenant_uuid},
                )
            verdict = "đã được duyệt" if mode == "APPROVE" else "đã bị từ chối"
            return {
                "ok": True,
                "mode": mode.lower(),
                "request_id": str(updated["id"]),
                "employee_id": str(emp_uuid),
                "employee_code": emp_code,
                "employee_name": emp_name,
                "start_date": str(updated["start_date"]),
                "end_date": str(updated["end_date"]),
                "duration_days": int(updated["duration_days"]),
                "status": updated["status"],
                "markdown": (
                    f"✅ Đơn nghỉ phép của **{emp_name}** ({emp_code}) "
                    f"({updated['start_date']} → {updated['end_date']}, "
                    f"{updated['duration_days']} ngày) {verdict}."
                ),
            }
        raise ValueError(
            f"Không tìm thấy đơn nghỉ phép đang chờ duyệt của {emp_name} ({emp_code})."
        )

    if (
        mode in {"CREATE", "APPROVE"}
        and not unpaid_leave
        and duration_days > emp_balance
    ):
        raise ValueError(
            f"Không đủ ngày phép năm: {emp_name} ({emp_code}) chỉ còn "
            f"{emp_balance:g} ngày phép nhưng yêu cầu nghỉ {duration_days} ngày."
        )

    final_status = (
        "APPROVED"
        if (mode == "APPROVE" or (mode == "CREATE" and hitl_approved))
        else ("REJECTED" if mode == "REJECT" else "PENDING_APPROVAL")
    )
    ins_q = text(
        f"INSERT INTO {schema}.hr_leave_requests "  # nosec B608
        f"(employee_id, start_date, end_date, duration_days, status, approved_by, reviewer_note, tenant_id) "
        f"VALUES (:eid, :sd, :ed, :days, :st, :aby, :note, :tid) "
        f"RETURNING id, status, start_date, end_date, duration_days"
    )
    created = (
        (
            await session.execute(
                ins_q,
                {
                    "eid": emp_uuid,
                    "sd": start_date,
                    "ed": end_date,
                    "days": duration_days,
                    "st": final_status,
                    "aby": (
                        approver_uuid
                        if final_status in {"APPROVED", "REJECTED"}
                        else None
                    ),
                    "note": note or str(params.get("raw_input") or "")[:300] or None,
                    "tid": tenant_uuid,
                },
            )
        )
        .mappings()
        .one()
    )

    if final_status == "APPROVED" and duration_days > 0 and not unpaid_leave:
        await session.execute(
            text(
                f"UPDATE {schema}.hr_employees "  # nosec B608
                f"SET annual_leave_balance = GREATEST(0, COALESCE(annual_leave_balance, 0) - :d) "
                f"WHERE id = :eid AND tenant_id = :tid"
            ),
            {"d": duration_days, "eid": emp_uuid, "tid": tenant_uuid},
        )

    return {
        "ok": True,
        "mode": mode.lower(),
        "request_id": str(created["id"]),
        "employee_id": str(emp_uuid),
        "employee_code": emp_code,
        "employee_name": emp_name,
        "start_date": str(created["start_date"]),
        "end_date": str(created["end_date"]),
        "duration_days": int(created["duration_days"]),
        "status": created["status"],
        "markdown": (
            f"✅ Đã ghi nhận đơn nghỉ phép vào HR cho **{emp_name}** ({emp_code}): "
            f"{created['start_date']} → {created['end_date']} ({created['duration_days']} ngày, "
            f"trạng thái `{created['status']}`)."
        ),
    }


async def _handle_attendance(
    session: AsyncSession,
    schema: str,
    tenant_uuid: uuid.UUID,
    approver_email: str | None,
    params: dict[str, Any],
) -> dict[str, Any]:
    employees = await _list_employees(session, schema, tenant_uuid)
    emp = _match_employee(employees, params, approver_email=approver_email)
    if emp is None:
        raise ValueError(
            "Không tìm thấy nhân viên phù hợp trong HR để chấm công (vui lòng ghi rõ tên hoặc mã NV)."
        )

    emp_uuid = _to_uuid(emp["id"])
    emp_name = str(emp.get("full_name") or emp.get("employee_code") or "")
    emp_code = str(emp.get("employee_code") or "")
    raw_input = str(params.get("raw_input") or "")
    folded = _fold_text(raw_input)

    ev = str(params.get("event_type") or "").strip().upper()
    if ev not in {"CHECK_IN", "CHECK_OUT"}:
        if any(k in folded for k in ("ra ca", "tan lam", "check out", "checkout")):
            ev = "CHECK_OUT"
        else:
            ev = "CHECK_IN"

    location = str(params.get("location") or "Văn phòng chính (Proteus AI)").strip()

    if ev == "CHECK_OUT":
        find_open = text(
            f"SELECT id FROM {schema}.hr_attendance_logs "  # nosec B608
            f"WHERE employee_id = :eid AND tenant_id = :tid AND check_out_time IS NULL "
            f"ORDER BY check_in_time DESC LIMIT 1"
        )
        open_row = (
            (await session.execute(find_open, {"eid": emp_uuid, "tid": tenant_uuid}))
            .mappings()
            .first()
        )
        if open_row is not None:
            upd = text(
                f"UPDATE {schema}.hr_attendance_logs "  # nosec B608
                f"SET check_out_time = NOW(), "
                f"worked_hours = ROUND(GREATEST(0.1, EXTRACT(EPOCH FROM (NOW() - check_in_time)) / 3600.0)::numeric, 2) "
                f"WHERE id = :lid AND tenant_id = :tid "
                f"RETURNING id, worked_hours"
            )
            out_row = (
                (
                    await session.execute(
                        upd, {"lid": open_row["id"], "tid": tenant_uuid}
                    )
                )
                .mappings()
                .one()
            )
            return {
                "ok": True,
                "log_id": str(out_row["id"]),
                "employee_id": str(emp_uuid),
                "employee_name": emp_name,
                "event_type": "CHECK_OUT",
                "worked_hours": float(out_row["worked_hours"]),
                "markdown": (
                    f"✅ Đã chấm công **Check-out** cho **{emp_name}** ({emp_code}) "
                    f"— Số giờ ghi nhận: {out_row['worked_hours']}h."
                ),
            }

        ins_out = text(
            f"INSERT INTO {schema}.hr_attendance_logs "  # nosec B608
            f"(employee_id, log_time, check_in_time, check_out_time, worked_hours, location, device_id, tenant_id) "
            f"VALUES (:eid, NOW() - INTERVAL '8 hours', NOW() - INTERVAL '8 hours', NOW(), 8.0, :loc, 'Proteus-AI', :tid) "
            f"RETURNING id, worked_hours"
        )
        out_row = (
            (
                await session.execute(
                    ins_out, {"eid": emp_uuid, "loc": location, "tid": tenant_uuid}
                )
            )
            .mappings()
            .one()
        )
        return {
            "ok": True,
            "log_id": str(out_row["id"]),
            "employee_id": str(emp_uuid),
            "employee_name": emp_name,
            "event_type": "CHECK_OUT",
            "worked_hours": 8.0,
            "markdown": f"✅ Đã ghi nhận **Check-out** cho **{emp_name}** ({emp_code}).",
        }

    ins_in = text(
        f"INSERT INTO {schema}.hr_attendance_logs "  # nosec B608
        f"(employee_id, log_time, check_in_time, location, device_id, tenant_id) "
        f"VALUES (:eid, NOW(), NOW(), :loc, 'Proteus-AI', :tid) "
        f"RETURNING id, check_in_time"
    )
    in_row = (
        (
            await session.execute(
                ins_in, {"eid": emp_uuid, "loc": location, "tid": tenant_uuid}
            )
        )
        .mappings()
        .one()
    )
    return {
        "ok": True,
        "log_id": str(in_row["id"]),
        "employee_id": str(emp_uuid),
        "employee_name": emp_name,
        "event_type": "CHECK_IN",
        "location": location,
        "markdown": (
            f"✅ Đã chấm công **Check-in** vào hệ thống HR cho **{emp_name}** "
            f"({emp_code}) tại `{location}`."
        ),
    }


async def _handle_onboarding(
    session: AsyncSession,
    schema: str,
    tenant_uuid: uuid.UUID,
    params: dict[str, Any],
) -> dict[str, Any]:
    employees = await _list_employees(session, schema, tenant_uuid)
    full_name = _extract_new_employee_name(params)
    raw_input = str(params.get("raw_input") or "")
    folded_raw = _fold_text(raw_input)

    dept_q = text(
        f"SELECT id, code, name FROM {schema}.hr_departments "  # nosec B608
        f"WHERE tenant_id = :tid ORDER BY code ASC"
    )
    depts = [
        dict(r)
        for r in (await session.execute(dept_q, {"tid": tenant_uuid})).mappings().all()
    ]
    deferred = set(params.get("_deferred_fields") or [])
    raw_dept_hint = str(params.get("department") or "").strip()
    dept_hint = (
        ""
        if ("department" in deferred or _is_defer_placeholder(raw_dept_hint))
        else _fold_text(raw_dept_hint)
    )
    search_ctx = "" if "department" in deferred else (dept_hint or folded_raw)

    chosen_dept = None
    if search_ctx:
        for d in depts:
            d_code = _fold_text(str(d.get("code") or ""))
            d_name = _fold_text(str(d.get("name") or ""))
            if (d_code and d_code in search_ctx) or (d_name and d_name in search_ctx):
                chosen_dept = d
                break
        if chosen_dept is None and depts:
            if any(k in search_ctx for k in ("cong nghe", "it", "ky thuat", "dev")):
                chosen_dept = next(
                    (d for d in depts if "it" in _fold_text(str(d.get("code") or ""))),
                    depts[0],
                )
            elif any(k in search_ctx for k in ("nhan su", "hr")):
                chosen_dept = next(
                    (d for d in depts if "hr" in _fold_text(str(d.get("code") or ""))),
                    depts[0],
                )
            elif any(k in search_ctx for k in ("ke toan", "tai chinh", "acc")):
                chosen_dept = next(
                    (d for d in depts if "acc" in _fold_text(str(d.get("code") or ""))),
                    depts[0],
                )
            elif "department" not in deferred:
                chosen_dept = depts[0]
    elif depts and "department" not in deferred:
        chosen_dept = depts[0]

    folded_new_name = _fold_text(full_name)
    existing = next(
        (
            e
            for e in employees
            if _fold_text(str(e.get("full_name") or "")) == folded_new_name
        ),
        None,
    )
    if existing is not None:
        emp_uuid = _to_uuid(existing["id"])
        emp_code = str(existing.get("employee_code") or "")
        emp_email = str(existing.get("email") or "")
        dept_name = str((chosen_dept or {}).get("name") or "Chưa gán")
    else:
        max_num = 0
        used_emails = {str(e.get("email") or "").strip().lower() for e in employees}
        used_codes = {
            str(e.get("employee_code") or "").strip().upper() for e in employees
        }
        for e in employees:
            m = re.match(r"^NV(\d+)$", str(e.get("employee_code") or "").strip(), re.I)
            if m:
                max_num = max(max_num, int(m.group(1)))
        raw_code = str(params.get("employee_code") or "").strip()
        explicit_code = (
            ""
            if ("employee_code" in deferred or _is_defer_placeholder(raw_code))
            else raw_code.upper()
        )
        if explicit_code and explicit_code in used_codes:
            raise ValueError(f"Mã nhân viên '{explicit_code}' đã tồn tại trong HR.")
        emp_code = explicit_code or f"NV{max_num + 1:03d}"

        email_match = _EMAIL_RE.search(raw_input)
        raw_email = str(params.get("email") or "").strip().lower()
        is_deferred_email = "email" in deferred or _is_defer_placeholder(raw_email)
        if is_deferred_email:
            candidate_email = ""
        elif _EMAIL_RE.fullmatch(raw_email):
            candidate_email = raw_email
        else:
            m_param = _EMAIL_RE.search(raw_email)
            candidate_email = (
                m_param.group(1).lower()
                if m_param
                else (email_match.group(1).lower() if email_match else "")
            )
        if candidate_email and candidate_email in used_emails:
            raise ValueError(
                f"Email '{candidate_email}' đã được sử dụng bởi nhân viên khác."
            )
        if not candidate_email:
            slug = _slugify_ascii(full_name)
            if is_deferred_email:
                candidate_email = f"bo-sung-sau.{slug}@pending.local"
                suffix = 2
                while candidate_email in used_emails:
                    candidate_email = f"bo-sung-sau.{slug}{suffix}@pending.local"
                    suffix += 1
            else:
                candidate_email = f"{slug}@company.local"
                suffix = 2
                while candidate_email in used_emails:
                    candidate_email = f"{slug}{suffix}@company.local"
                    suffix += 1
        emp_email = candidate_email
        raw_pos = str(params.get("position") or "").strip()
        if raw_pos and not _is_defer_placeholder(raw_pos):
            position = raw_pos
        elif "position" in deferred or _is_defer_placeholder(raw_pos):
            position = "Bổ sung sau"
        else:
            position = "Nhân viên"
        dept_id = _to_uuid((chosen_dept or {}).get("id"))
        dept_name = (
            "Bổ sung sau"
            if chosen_dept is None and "department" in deferred
            else str((chosen_dept or {}).get("name") or "Chưa gán")
        )
        hire_date_val = _parse_hire_date(params, is_deferred=("hire_date" in deferred))

        ins_emp = text(
            f"INSERT INTO {schema}.hr_employees "  # nosec B608
            f"(employee_code, full_name, email, department_id, position, hire_date, status, annual_leave_balance, tenant_id) "
            f"VALUES (:code, :name, :email, :did, :pos, :hdate, 'active', 12, :tid) "
            f"RETURNING id"
        )
        new_row = (
            (
                await session.execute(
                    ins_emp,
                    {
                        "code": emp_code,
                        "name": full_name,
                        "email": emp_email,
                        "did": dept_id,
                        "pos": position,
                        "hdate": hire_date_val,
                        "tid": tenant_uuid,
                    },
                )
            )
            .mappings()
            .one()
        )
        emp_uuid = _to_uuid(new_row["id"])

    tasks = (
        "Cấp tài khoản SSO & Email nội bộ",
        "Bàn giao thiết bị & định hướng hội nhập",
    )
    for task_name in tasks:
        await session.execute(
            text(
                f"INSERT INTO {schema}.hr_onboarding_tasks "  # nosec B608
                f"(employee_id, task_name, is_completed, tenant_id) "
                f"VALUES (:eid, :tname, false, :tid)"
            ),
            {"eid": emp_uuid, "tname": task_name, "tid": tenant_uuid},
        )

    first_name, _, last_name = full_name.partition(" ")
    deferred_note = (
        " (⚠️ Một số thông tin được đánh dấu **Bổ sung sau**.)" if deferred else ""
    )
    return {
        "ok": True,
        "employee_id": str(emp_uuid),
        "employee_code": emp_code,
        "employee_name": full_name,
        "full_name": full_name,
        "first_name": first_name,
        "last_name": last_name or first_name,
        "username": emp_email.split("@")[0],
        "email": "Bổ sung sau" if "email" in deferred else emp_email,
        "department_name": dept_name,
        "onboarding_tasks": list(tasks),
        "deferred_fields": sorted(deferred),
        "markdown": (
            f"✅ Đã thêm nhân sự **{full_name}** (`{emp_code}`) vào **{dept_name}** "
            f"và tạo {len(tasks)} tác vụ onboarding trong HR.{deferred_note}"
        ),
    }


async def execute_hr_write_action(
    ai_command_repo: Any,
    action: str,
    tenant_id: Any,
    approver: Any,
    params: dict[str, Any],
    *,
    hitl_approved: bool = False,
) -> tuple[bool, dict[str, Any] | None]:
    """Thực thi hành động ghi HR trực tiếp vào bảng `tenant_<id>` sau khi duyệt HITL.

    Trả về `(False, None)` khi action không thuộc HR bridge hoặc repo là mock
    không gắn `AsyncSession` thật.
    """
    if action not in HR_BRIDGE_ACTIONS:
        return False, None

    session = getattr(ai_command_repo, "_session", None) or getattr(
        ai_command_repo, "session", None
    )
    if not isinstance(session, AsyncSession):
        return False, None

    tenant_uuid = _to_uuid(tenant_id)
    if tenant_uuid is None:
        raise ValueError("Thiếu tenant_id hợp lệ để ghi dữ liệu HR.")

    approver_uuid = _to_uuid(getattr(approver, "id", None)) or tenant_uuid
    approver_email = getattr(approver, "email", None)
    schema = _tenant_schema(tenant_uuid)

    await _set_tenant_rls(session, tenant_uuid)

    if action == "hr.wf_leave_request":
        res = await _handle_leave_request(
            session,
            schema,
            tenant_uuid,
            approver_uuid,
            approver_email,
            params,
            hitl_approved=hitl_approved,
        )
        return True, res
    if action == "hr.wf_attendance_checkin":
        res = await _handle_attendance(
            session, schema, tenant_uuid, approver_email, params
        )
        return True, res
    if action == "hr.wf_employee_onboarding":
        res = await _handle_onboarding(session, schema, tenant_uuid, params)
        return True, res
    return False, None
