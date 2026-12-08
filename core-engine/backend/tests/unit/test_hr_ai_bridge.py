# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Unit tests cho hr_ai_bridge và phân tích thống kê AI HR (#965)."""

import uuid
from datetime import date
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.domain.entities import AICommandStatus
from app.core.use_cases.ai_chat import AIChatDTO, AIChatUseCase
from app.core.use_cases.hr_ai_bridge import execute_hr_write_action


def _scalar_result(rows=None, first_row=None, one_row=None):
    res = MagicMock()
    mapping = MagicMock()
    mapping.all.return_value = rows if rows is not None else []
    mapping.first.return_value = first_row
    mapping.one.return_value = one_row
    res.mappings.return_value = mapping
    return res


@pytest.mark.asyncio
async def test_hr_bridge_returns_false_for_non_async_session():
    fake_repo = MagicMock(_session=MagicMock())
    handled, res = await execute_hr_write_action(
        fake_repo,
        "hr.wf_leave_request",
        uuid.uuid4(),
        MagicMock(id=uuid.uuid4(), email="admin@ictu.edu.vn"),
        {"raw_input": "Xin nghỉ 1 ngày"},
    )
    assert handled is False
    assert res is None


@pytest.mark.asyncio
async def test_hr_bridge_creates_leave_request_in_tenant_schema():
    tid = uuid.uuid4()
    approver_id = uuid.uuid4()
    emp_id = uuid.uuid4()
    req_id = uuid.uuid4()

    session = MagicMock(spec=AsyncSession)
    session.execute = AsyncMock(
        side_effect=[
            _scalar_result(),  # set_config RLS
            _scalar_result(
                rows=[
                    {
                        "id": emp_id,
                        "employee_code": "NV001",
                        "full_name": "Nguyễn Văn A",
                        "email": "nva@company.com",
                        "annual_leave_balance": 12,
                        "department_id": uuid.uuid4(),
                    }
                ]
            ),
            _scalar_result(
                one_row={
                    "id": req_id,
                    "status": "PENDING_APPROVAL",
                    "start_date": date(2026, 12, 9),
                    "end_date": date(2026, 12, 10),
                    "duration_days": 2,
                }
            ),
        ]
    )
    repo = MagicMock(_session=session)
    approver = MagicMock(id=approver_id, email="admin@ictu.edu.vn")

    handled, res = await execute_hr_write_action(
        repo,
        "hr.wf_leave_request",
        tid,
        approver,
        {"raw_input": "Gửi đơn xin nghỉ phép 2 ngày cho nhân viên Nguyễn Văn A"},
    )

    assert handled is True
    assert res is not None
    assert res["ok"] is True
    assert res["status"] == "PENDING_APPROVAL"
    assert res["duration_days"] == 2
    assert res["employee_id"] == str(emp_id)
    assert "Nguyễn Văn A" in res["markdown"]
    insert_sql = str(session.execute.call_args_list[2].args[0])
    assert f"tenant_{str(tid).replace('-', '_')}.hr_leave_requests" in insert_sql


@pytest.mark.asyncio
async def test_hr_bridge_approves_existing_pending_leave_and_deducts_balance():
    tid = uuid.uuid4()
    approver_id = uuid.uuid4()
    emp_id = uuid.uuid4()
    req_id = uuid.uuid4()

    session = MagicMock(spec=AsyncSession)
    session.execute = AsyncMock(
        side_effect=[
            _scalar_result(),  # set_config RLS
            _scalar_result(
                rows=[
                    {
                        "id": emp_id,
                        "employee_code": "NV001",
                        "full_name": "Nguyễn Văn A",
                        "email": "nva@company.com",
                        "annual_leave_balance": 12,
                        "department_id": uuid.uuid4(),
                    }
                ]
            ),
            _scalar_result(
                first_row={
                    "id": req_id,
                    "duration_days": 3,
                    "start_date": date(2026, 12, 9),
                    "end_date": date(2026, 12, 11),
                }
            ),
            _scalar_result(
                one_row={
                    "id": req_id,
                    "status": "APPROVED",
                    "start_date": date(2026, 12, 9),
                    "end_date": date(2026, 12, 11),
                    "duration_days": 3,
                }
            ),
            _scalar_result(),  # balance deduction update
        ]
    )
    repo = MagicMock(_session=session)
    approver = MagicMock(id=approver_id, email="hr@ictu.edu.vn")

    handled, res = await execute_hr_write_action(
        repo,
        "hr.wf_leave_request",
        tid,
        approver,
        {"raw_input": "Duyệt đơn nghỉ phép cho nhân viên Nguyễn Văn A"},
    )

    assert handled is True
    assert res["status"] == "APPROVED"
    assert res["duration_days"] == 3
    assert "đã được duyệt" in res["markdown"]
    assert session.execute.await_count == 5


@pytest.mark.asyncio
async def test_hr_bridge_attendance_checkin_inserts_log():
    tid = uuid.uuid4()
    emp_id = uuid.uuid4()
    log_id = uuid.uuid4()

    session = MagicMock(spec=AsyncSession)
    session.execute = AsyncMock(
        side_effect=[
            _scalar_result(),
            _scalar_result(
                rows=[
                    {
                        "id": emp_id,
                        "employee_code": "NV003",
                        "full_name": "Nguyễn Văn Trung",
                        "email": "trung@company.com",
                        "annual_leave_balance": 10,
                        "department_id": uuid.uuid4(),
                    }
                ]
            ),
            _scalar_result(
                one_row={"id": log_id, "check_in_time": "2026-12-08T08:00:00Z"}
            ),
        ]
    )
    repo = MagicMock(_session=session)

    handled, res = await execute_hr_write_action(
        repo,
        "hr.wf_attendance_checkin",
        tid,
        MagicMock(id=uuid.uuid4(), email="admin@ictu.edu.vn"),
        {"raw_input": "Chấm công vào ca cho nhân viên NV003"},
    )

    assert handled is True
    assert res["event_type"] == "CHECK_IN"
    assert res["log_id"] == str(log_id)


@pytest.mark.asyncio
async def test_hr_bridge_onboarding_creates_employee_and_tasks():
    tid = uuid.uuid4()
    dept_it = uuid.uuid4()
    new_emp_id = uuid.uuid4()

    session = MagicMock(spec=AsyncSession)
    session.execute = AsyncMock(
        side_effect=[
            _scalar_result(),  # set_config RLS
            _scalar_result(
                rows=[
                    {
                        "id": uuid.uuid4(),
                        "employee_code": "NV003",
                        "full_name": "Nguyễn Văn Trung",
                        "email": "trung@company.com",
                        "annual_leave_balance": 10,
                        "department_id": dept_it,
                    }
                ]
            ),
            _scalar_result(
                rows=[
                    {
                        "id": dept_it,
                        "code": "IT",
                        "name": "Phòng Công nghệ thông tin",
                    }
                ]
            ),
            _scalar_result(one_row={"id": new_emp_id}),  # insert employee
            _scalar_result(),  # onboarding task 1
            _scalar_result(),  # onboarding task 2
        ]
    )
    repo = MagicMock(_session=session)

    handled, res = await execute_hr_write_action(
        repo,
        "hr.wf_employee_onboarding",
        tid,
        MagicMock(id=uuid.uuid4(), email="admin@ictu.edu.vn"),
        {"raw_input": "Thêm nhân sự Lê Minh Hoàng vào phòng IT"},
    )

    assert handled is True
    assert res["employee_code"] == "NV004"
    assert res["employee_name"] == "Lê Minh Hoàng"
    assert res["department_name"] == "Phòng Công nghệ thông tin"
    assert len(res["onboarding_tasks"]) == 2
    assert bool(res["markdown"])


@pytest.mark.asyncio
async def test_ai_chat_analytics_query_synthesizes_department_summary():
    llm_port = MagicMock()
    llm_port.ainvoke_json = AsyncMock(
        return_value=MagicMock(
            content='{"action":"hr.wf_hr_employees_read","effect":"read",'
            '"parameters":{"raw_input":"Thống kê nhân sự theo phòng ban"}}'
        )
    )
    llm_port.ainvoke = AsyncMock(
        return_value=MagicMock(
            content="**Thống kê theo phòng ban (3 nhân sự):**\n"
            "- Phòng Nhân sự: 1\n- Phòng CNTT: 2"
        )
    )

    ai_cmd_uc = AsyncMock()
    ai_cmd_uc.execute.return_value = (
        AICommandStatus.COMPLETED,
        "ok",
        {
            "data": [
                {"id": "NV001", "name": "A", "department": "Phòng Nhân sự"},
                {"id": "NV002", "name": "B", "department": "Phòng CNTT"},
                {"id": "NV003", "name": "C", "department": "Phòng CNTT"},
            ]
        },
    )

    chat_uc = AIChatUseCase(llm_port=llm_port, ai_command_use_case=ai_cmd_uc)
    ctx = {"tenant_id": uuid.uuid4(), "user_id": uuid.uuid4()}
    dto = AIChatDTO(
        session_id=uuid.uuid4(),
        natural_language_input="Thống kê nhân sự theo phòng ban",
    )
    status, reply, extra = await chat_uc.execute(dto, ctx)

    assert status == AICommandStatus.COMPLETED
    assert "Phòng CNTT: 2" in reply
    assert extra.get("analytics_synthesized") is True
    llm_port.ainvoke.assert_awaited_once()
