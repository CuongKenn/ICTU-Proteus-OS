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


@pytest.mark.asyncio
async def test_hr_bridge_rejects_leave_request_exceeding_annual_leave_balance():
    tid = uuid.uuid4()
    approver_id = uuid.uuid4()
    emp_id = uuid.uuid4()

    session = MagicMock(spec=AsyncSession)
    session.execute = AsyncMock(
        side_effect=[
            _scalar_result(),  # set_config RLS
            _scalar_result(
                rows=[
                    {
                        "id": emp_id,
                        "employee_code": "NV004",
                        "full_name": "Nguyễn Thành Trung",
                        "email": "trung@company.local",
                        "annual_leave_balance": 12,
                        "department_id": uuid.uuid4(),
                    }
                ]
            ),
        ]
    )
    repo = MagicMock(_session=session)
    approver = MagicMock(id=approver_id, email="admin@ictu.edu.vn")

    with pytest.raises(ValueError, match="Không đủ ngày phép năm"):
        await execute_hr_write_action(
            repo,
            "hr.wf_leave_request",
            tid,
            approver,
            {
                "operation": "create",
                "employee_name": "Nguyễn Thành Trung",
                "duration_days": 15,
            },
        )


@pytest.mark.asyncio
async def test_hr_bridge_allows_unpaid_leave_even_above_balance():
    tid = uuid.uuid4()
    emp_id = uuid.uuid4()
    req_id = uuid.uuid4()

    session = MagicMock(spec=AsyncSession)
    session.execute = AsyncMock(
        side_effect=[
            _scalar_result(),
            _scalar_result(
                rows=[
                    {
                        "id": emp_id,
                        "employee_code": "NV004",
                        "full_name": "Nguyễn Thành Trung",
                        "email": "trung@company.local",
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
                    "end_date": date(2026, 12, 23),
                    "duration_days": 15,
                }
            ),
        ]
    )
    repo = MagicMock(_session=session)
    handled, res = await execute_hr_write_action(
        repo,
        "hr.wf_leave_request",
        tid,
        MagicMock(id=uuid.uuid4(), email="admin@ictu.edu.vn"),
        {
            "operation": "create",
            "employee_name": "Nguyễn Thành Trung",
            "duration_days": 15,
            "raw_input": "tạo đơn nghỉ không lương 15 ngày cho Nguyễn Thành Trung",
        },
    )
    assert handled is True
    assert res["status"] == "PENDING_APPROVAL"
    assert res["duration_days"] == 15


@pytest.mark.asyncio
async def test_z3_ai_command_hydrates_leave_balance_and_blocks_exceeding_days(
    monkeypatch,
):
    from app.adapters.external.local_manifest_parser import LocalManifestParser
    from app.adapters.external.z3_adapter import Z3Adapter
    from app.core.domain.entities import PluginStatus, TenantContext
    from app.core.use_cases.ai_command import AICommandDTO, AICommandUseCase
    from app.infrastructure.config import settings

    monkeypatch.setattr(settings, "MATTERMOST_SYSTEM_CHANNEL_ID", "ch-sys")
    tid = uuid.uuid4()
    emp_id = uuid.uuid4()
    manifest_parser = LocalManifestParser()

    def _make_uc(balance: int):
        session = MagicMock(spec=AsyncSession)
        session.execute = AsyncMock(
            side_effect=[
                _scalar_result(),  # set_config RLS
                _scalar_result(
                    rows=[
                        {
                            "id": emp_id,
                            "employee_code": "NV004",
                            "full_name": "Nguyễn Thành Trung",
                            "email": "trung@company.local",
                            "annual_leave_balance": balance,
                            "department_id": uuid.uuid4(),
                        }
                    ]
                ),
            ]
        )
        plugin_repo = AsyncMock()
        plugin_repo.get_tenant_plugin_status_by_code.return_value = PluginStatus.ACTIVE
        dry_run_repo = AsyncMock()
        dry_run_repo.execute_dry_run.return_value = {"affected_count": 1, "preview": []}
        mattermost = AsyncMock()
        mattermost.send_interactive_message.return_value = "mm-1"
        return AICommandUseCase(
            plugin_repo=plugin_repo,
            ai_command_repo=AsyncMock(),
            dsl_dry_run_repo=dry_run_repo,
            role_repo=AsyncMock(),
            mattermost_adapter=mattermost,
            n8n_adapter=AsyncMock(),
            manifest_parser=manifest_parser,
            z3_adapter=Z3Adapter(),
            session=session,
        )

    ctx = TenantContext(
        tenant_id=tid,
        user_id=uuid.uuid4(),
        roles=["tenant_admin"],
        email="hr@ictu.edu.vn",
    )

    # 1. Xin 15 ngày khi còn 12 ngày phép -> Z3 UNSAT chặn ngay trước HITL
    uc_fail = _make_uc(balance=12)
    status_fail, msg_fail, res_fail = await uc_fail.execute(
        AICommandDTO(
            command_id=uuid.uuid4(),
            dsl_version="1.0",
            action="hr.wf_leave_request",
            effect="write",
            parameters={
                "operation": "create",
                "duration_days": 15,
                "employee_name": "Nguyễn Thành Trung",
            },
        ),
        ctx,
    )
    assert status_fail == AICommandStatus.FAILED
    assert "Nguyễn Thành Trung" in msg_fail
    assert "12" in msg_fail
    assert "15" in msg_fail
    assert "UNSAT" in msg_fail
    assert res_fail["z3_verification"]["status"] == "UNSAT"
    assert res_fail["z3_verification"]["verified"] is False
    uc_fail.mattermost_adapter.send_interactive_message.assert_not_called()

    # 2. Xin 5 ngày khi còn 12 ngày phép -> Z3 SAT -> tạo PENDING_APPROVAL
    uc_ok = _make_uc(balance=12)
    status_ok, _, res_ok = await uc_ok.execute(
        AICommandDTO(
            command_id=uuid.uuid4(),
            dsl_version="1.0",
            action="hr.wf_leave_request",
            effect="write",
            parameters={
                "operation": "create",
                "duration_days": 5,
                "employee_name": "Nguyễn Thành Trung",
            },
        ),
        ctx,
    )
    assert status_ok == AICommandStatus.PENDING_APPROVAL
    assert res_ok["z3_verification"]["status"] == "SAT"
    assert res_ok["z3_verification"]["verified"] is True


@pytest.mark.asyncio
async def test_plugin_records_hr_leave_requests_blocks_exceeding_balance():
    from types import SimpleNamespace

    from app.core.domain.entities import PluginStatus, TenantContext
    from app.core.domain.exceptions import DSLInvalidParametersError
    from app.core.use_cases.plugin_records import PluginRecordsUseCase

    ctx = TenantContext(
        tenant_id=uuid.uuid4(), user_id=uuid.uuid4(), roles=["hr_manager"]
    )
    parser = MagicMock()
    parser.parse.return_value = SimpleNamespace(
        database=SimpleNamespace(tables=["hr_leave_requests", "hr_employees"])
    )
    plugin_repo = AsyncMock()
    plugin_repo.get_by_code_name.return_value = SimpleNamespace(id=uuid.uuid4())
    plugin_repo.get_installation_status.return_value = PluginStatus.ACTIVE
    role_repo = AsyncMock()
    role_repo.get_user_permissions.return_value = ["hr:*:read", "hr:*:write"]

    cols_res = MagicMock()
    cols_res.all.return_value = [
        ("id", "uuid"),
        ("employee_id", "uuid"),
        ("duration_days", "integer"),
        ("status", "character varying"),
    ]
    emp_res = MagicMock()
    emp_map = MagicMock()
    emp_map.first.return_value = {
        "full_name": "Nguyễn Thành Trung",
        "employee_code": "NV004",
        "annual_leave_balance": 12,
    }
    emp_res.mappings.return_value = emp_map

    session = AsyncMock()
    session.execute.side_effect = [cols_res, emp_res]

    uc = PluginRecordsUseCase(
        plugin_repo=plugin_repo,
        manifest_parser=parser,
        role_repo=role_repo,
        session=session,
    )
    with pytest.raises(DSLInvalidParametersError, match="Không đủ ngày phép năm"):
        await uc.create_record(
            ctx,
            "hr-module",
            "hr_leave_requests",
            {"employee_id": str(uuid.uuid4()), "duration_days": 15},
        )


@pytest.mark.asyncio
async def test_hr_bridge_onboarding_deferred_placeholders_generate_unique_pending_email():
    tid = uuid.uuid4()
    new_emp_id = uuid.uuid4()

    session = MagicMock(spec=AsyncSession)
    session.execute = AsyncMock(
        side_effect=[
            _scalar_result(),  # set_config RLS
            _scalar_result(
                rows=[
                    {
                        "id": uuid.uuid4(),
                        "employee_code": "NV001",
                        "full_name": "Nhân viên cũ 1",
                        "email": "bổ sung sau",
                        "annual_leave_balance": 12,
                        "department_id": None,
                    },
                    {
                        "id": uuid.uuid4(),
                        "employee_code": "NV002",
                        "full_name": "Lê Khải Cũ",
                        "email": "bo-sung-sau.lekhai@pending.local",
                        "annual_leave_balance": 12,
                        "department_id": None,
                    },
                ]
            ),
            _scalar_result(
                rows=[
                    {
                        "id": uuid.uuid4(),
                        "code": "MKT",
                        "name": "Phòng Marketing",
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
        {
            "employee_name": "Lê Khải",
            "email": "bổ sung sau",
            "department": "bổ sung sau",
            "employee_code": "bổ sung sau",
            "position": "nhân viên",
            "_deferred_fields": ["email", "department"],
            "raw_input": (
                "thêm nhân sự Lê Khải phòng ban bổ sung sau vị trí nhân viên email bổ sung sau"
            ),
        },
    )

    assert handled is True
    assert res["employee_code"] == "NV003"
    assert res["email"] == "Bổ sung sau"
    assert res["username"] == "bo-sung-sau.lekhai2"
    insert_bind = session.execute.await_args_list[3].args[1]
    assert insert_bind["email"] == "bo-sung-sau.lekhai2@pending.local"
    assert insert_bind["code"] == "NV003"
    assert insert_bind["did"] is None
    assert insert_bind["pos"] == "nhân viên"
