# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests cho Single Approval (HITL 1 lần) & Pre-HITL Required Fields Gate + 'bổ sung sau'."""

from __future__ import annotations

import json
import uuid
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.external.local_manifest_parser import LocalManifestParser
from app.core.domain.entities import AICommandStatus, PluginStatus, TenantContext
from app.core.use_cases.ai_command import AICommandDTO, AICommandUseCase
from app.core.use_cases.hr_ai_bridge import execute_hr_write_action
from app.core.use_cases.studio_ai_bridge import execute_studio_write_action


def _scalar_result(rows=None, first_row=None, one_row=None, raw_all=None):
    res = MagicMock()
    mapping = MagicMock()
    mapping.all.return_value = rows if rows is not None else []
    mapping.first.return_value = first_row
    mapping.one.return_value = one_row
    res.mappings.return_value = mapping
    if raw_all is not None:
        res.all.return_value = raw_all
    return res


def _build_studio_plugin_dir(
    tmp_path: Path,
    *,
    code_name: str = "contract-module",
    prefix: str = "contract",
    display_name: str = "Quản lý Hợp đồng",
    statuses: list[dict[str, str]] | None = None,
    columns: list[dict] | None = None,
) -> LocalManifestParser:
    pdir = tmp_path / code_name
    wf_dir = pdir / "workflows"
    wf_dir.mkdir(parents=True)
    (wf_dir / "contracts_create.json").write_text('{"nodes": []}', encoding="utf-8")

    st_list = statuses or [
        {"value": "PENDING", "label": "Chờ duyệt"},
        {"value": "APPROVED", "label": "Đã duyệt"},
        {"value": "REJECTED", "label": "Từ chối"},
    ]
    col_list = columns or [
        {"key": "name", "label": "Tên hợp đồng", "type": "text", "required": True},
        {
            "key": "partner_name",
            "label": "Tên đối tác",
            "type": "text",
            "required": True,
        },
        {
            "key": "effective_date",
            "label": "Ngày hiệu lực",
            "type": "date",
            "required": True,
        },
        {
            "key": "contract_value",
            "label": "Giá trị hợp đồng",
            "type": "number",
            "required": True,
        },
        {"key": "status", "label": "Trạng thái", "type": "status", "required": False},
    ]

    (pdir / "manifest.yaml").write_text(
        f"""
name: "{code_name}"
display_name: "{display_name}"
version: "1.0.0"
description: "Studio test plugin"
author: "Proteus AI Studio"
license: "AGPL-3.0-or-later"
category: "Operations"
synthesized: true
tags: ["ai-synthesized"]
compatibility:
  proteus_os_min_version: "1.0.0"
database:
  tables:
    - "{prefix}_contracts"
workflows:
  - id: "wf_{prefix}_contracts_create"
    file: "workflows/contracts_create.json"
    name: "Tạo mới"
    trigger: "webhook"
roles:
  - name: "{prefix}_manager"
    permissions: ["{prefix}:*:read", "{prefix}:*:write", "{prefix}:*:approve"]
""".strip() + "\n",
        encoding="utf-8",
    )
    (pdir / "ui_schema.json").write_text(
        json.dumps(
            {
                "display_name": display_name,
                "tabs": [
                    {
                        "id": "contracts",
                        "label": "Danh mục Hợp đồng",
                        "table": f"{prefix}_contracts",
                        "statuses": st_list,
                        "columns": col_list,
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    parser = LocalManifestParser()
    parser._plugins_dir = tmp_path
    parser._runtime_plugins_dir = tmp_path
    return parser


def _make_cmd_uc(
    *,
    parser: LocalManifestParser,
    session: AsyncSession | None = None,
    permissions: list[str] | None = None,
):
    plugin_repo = AsyncMock()
    plugin_repo.get_tenant_plugin_status_by_code.return_value = PluginStatus.ACTIVE
    role_repo = AsyncMock()
    role_repo.get_user_permissions.return_value = (
        permissions if permissions is not None else ["*"]
    )
    ai_repo = AsyncMock()
    if session is not None:
        ai_repo._session = session
    notif_repo = AsyncMock()
    notif_repo.create_notification.return_value = {"id": str(uuid.uuid4())}

    uc = AICommandUseCase(
        plugin_repo=plugin_repo,
        ai_command_repo=ai_repo,
        dsl_dry_run_repo=AsyncMock(),
        role_repo=role_repo,
        mattermost_adapter=AsyncMock(),
        n8n_adapter=AsyncMock(),
        manifest_parser=parser,
        z3_adapter=SimpleNamespace(
            verify_with_proof=AsyncMock(
                return_value={"status": "SAT", "verified": True, "solve_time_ms": 0.1}
            )
        ),
        notification_repo=notif_repo,
        session=session,
    )
    uc.dry_run_engine = MagicMock()
    uc.dry_run_engine.execute_dry_run = AsyncMock(return_value={"preview": "OK"})
    return uc, ai_repo, notif_repo


# ─── 1. Single Approval (Chống duyệt 2 lần) ─────────────────────────────────


@pytest.mark.asyncio
async def test_single_approval_hr_leave_creates_approved_and_deducts_balance():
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
                    "status": "APPROVED",
                    "start_date": date(2026, 12, 10),
                    "end_date": date(2026, 12, 11),
                    "duration_days": 2,
                }
            ),
            _scalar_result(),  # UPDATE annual_leave_balance - 2
        ]
    )
    repo = MagicMock(_session=session)
    approver = MagicMock(id=approver_id, email="director@company.com")

    handled, res = await execute_hr_write_action(
        repo,
        "hr.wf_leave_request",
        tid,
        approver,
        {"raw_input": "Xin nghỉ phép 2 ngày cho Nguyễn Văn A"},
        hitl_approved=True,
    )

    assert handled is True
    assert res is not None
    assert res["status"] == "APPROVED"
    insert_params = session.execute.call_args_list[2].args[1]
    assert insert_params["st"] == "APPROVED"
    assert insert_params["aby"] == approver_id
    # Đã trừ ngày phép luôn ở bước 4
    assert session.execute.await_count == 4
    deduct_sql = str(session.execute.call_args_list[3].args[0])
    assert "annual_leave_balance" in deduct_sql


@pytest.mark.asyncio
async def test_single_approval_studio_create_auto_promotes_pending_to_approved(
    tmp_path: Path,
):
    tid = uuid.uuid4()
    parser = _build_studio_plugin_dir(tmp_path)
    inserted_row = {
        "id": uuid.uuid4(),
        "name": "Hợp đồng Bảo trì",
        "partner_name": "Công ty Minh Anh",
        "effective_date": date(2026, 5, 1),
        "contract_value": 350000000,
        "status": "APPROVED",
    }

    session = MagicMock(spec=AsyncSession)
    session.execute = AsyncMock(
        side_effect=[
            _scalar_result(),  # set_config RLS
            _scalar_result(first_row=inserted_row),  # INSERT RETURNING *
        ]
    )
    ai_repo = MagicMock(_session=session)

    handled, res = await execute_studio_write_action(
        ai_repo,
        parser,
        "contract.wf_contract_contracts_create",
        tid,
        {
            "name": "Hợp đồng Bảo trì",
            "partner_name": "Công ty Minh Anh",
            "effective_date": "2026-05-01",
            "contract_value": 350000000,
            "raw_input": "thêm hợp đồng Bảo trì",
        },
        hitl_approved=True,
    )

    assert handled is True
    assert res is not None and res["ok"] is True
    bind_vals = session.execute.call_args_list[1].args[1]
    assert "APPROVED" in bind_vals.values()
    assert "PENDING" not in bind_vals.values()

    # Nếu người dùng chủ động yêu cầu "lưu nháp" thì vẫn giữ nháp
    session_draft = MagicMock(spec=AsyncSession)
    session_draft.execute = AsyncMock(
        side_effect=[
            _scalar_result(),
            _scalar_result(first_row={**inserted_row, "status": "DRAFT"}),
        ]
    )
    parser_draft = _build_studio_plugin_dir(
        tmp_path / "draft_case",
        statuses=[
            {"value": "DRAFT", "label": "Bản nháp"},
            {"value": "APPROVED", "label": "Đã duyệt"},
        ],
    )
    handled_d, _ = await execute_studio_write_action(
        MagicMock(_session=session_draft),
        parser_draft,
        "contract.wf_contract_contracts_create",
        tid,
        {"name": "Hợp đồng A", "raw_input": "lưu nháp hợp đồng A"},
        hitl_approved=True,
    )
    assert handled_d is True
    assert "DRAFT" in session_draft.execute.call_args_list[1].args[1].values()


# ─── 2. Pre-HITL Required Fields Gate + "bổ sung sau" ───────────────────────


@pytest.mark.asyncio
async def test_hr_onboarding_blocks_missing_fields_before_hitl_and_allows_defer(
    tmp_path: Path,
):
    tid = uuid.uuid4()
    uid = uuid.uuid4()
    parser = LocalManifestParser()
    parser._plugins_dir = tmp_path
    parser._runtime_plugins_dir = tmp_path
    hr_dir = tmp_path / "hr-module"
    (hr_dir / "workflows").mkdir(parents=True)
    (hr_dir / "workflows" / "employee_onboarding.json").write_text(
        "{}", encoding="utf-8"
    )
    (hr_dir / "manifest.yaml").write_text(
        """
name: "hr-module"
display_name: "HR Core"
version: "1.0.0"
description: "Test module"
author: "ICTU Team"
license: "AGPL-3.0-or-later"
compatibility:
  proteus_os_min_version: "1.0.0"
workflows:
  - id: "wf_employee_onboarding"
    file: "workflows/employee_onboarding.json"
    name: "Onboarding"
    trigger: "webhook"
""".strip() + "\n",
        encoding="utf-8",
    )

    uc, _ai_repo, notif_repo = _make_cmd_uc(parser=parser)
    ctx = TenantContext(
        tenant_id=tid, user_id=uid, roles=["tenant_admin"], email="boss@ictu.edu.vn"
    )

    # Case A: Thiếu phòng ban, chức vụ, ngày bắt đầu, email -> CHẶN trước HITL
    st1, msg1, res1 = await uc.execute(
        AICommandDTO(
            command_id=uuid.uuid4(),
            dsl_version="1.0",
            action="hr.wf_employee_onboarding",
            effect="write",
            parameters={"raw_input": "Thêm nhân viên Nguyễn Văn X vào công ty"},
        ),
        ctx,
    )
    assert st1 == AICommandStatus.FAILED
    assert "Ngày bắt đầu làm việc" in msg1
    assert "Phòng ban" in msg1
    assert "bổ sung sau" in msg1
    assert "hire_date" in res1["missing_fields"]
    notif_repo.create_notification.assert_not_awaited()

    # Case B: Đủ thông tin + ghi rõ email "bổ sung sau" -> qua HITL + gắn cảnh báo
    cmd2 = AICommandDTO(
        command_id=uuid.uuid4(),
        dsl_version="1.0",
        action="hr.wf_employee_onboarding",
        effect="write",
        parameters={
            "raw_input": (
                "Thêm nhân viên Nguyễn Văn X, phòng IT, chức vụ Developer, "
                "ngày bắt đầu 2026-05-01, email bổ sung sau"
            )
        },
    )
    st2, _msg2, _res2 = await uc.execute(cmd2, ctx)
    assert st2 == AICommandStatus.PENDING_APPROVAL
    notif_repo.create_notification.assert_awaited_once()
    notif_payload = notif_repo.create_notification.call_args.kwargs
    assert "Bổ sung sau" in notif_payload["message"]
    assert "Email công việc" in notif_payload["message"]
    assert notif_payload["action_payload"]["parameters"]["_deferred_fields"] == [
        "email"
    ]


@pytest.mark.asyncio
async def test_hr_onboarding_handles_deferred_fields_on_execution():
    tid = uuid.uuid4()
    dept_it = uuid.uuid4()
    new_emp_id = uuid.uuid4()

    session = MagicMock(spec=AsyncSession)
    session.execute = AsyncMock(
        side_effect=[
            _scalar_result(),  # set_config RLS
            _scalar_result(rows=[]),  # existing employees
            _scalar_result(rows=[{"id": dept_it, "code": "IT", "name": "Phòng CNTT"}]),
            _scalar_result(one_row={"id": new_emp_id}),  # insert employee
            _scalar_result(),
            _scalar_result(),
        ]
    )
    repo = MagicMock(_session=session)
    handled, res = await execute_hr_write_action(
        repo,
        "hr.wf_employee_onboarding",
        tid,
        MagicMock(id=uuid.uuid4(), email="boss@company.com"),
        {
            "raw_input": "Thêm nhân sự Trần Minh B, phòng IT, thông tin khác bổ sung sau",
            "_deferred_fields": ["position", "hire_date", "email"],
        },
        hitl_approved=True,
    )
    assert handled is True
    assert res is not None
    assert res["email"] == "Bổ sung sau"
    assert "Bổ sung sau" in res["markdown"]
    insert_params = session.execute.call_args_list[3].args[1]
    assert insert_params["pos"] == "Bổ sung sau"
    assert insert_params["hdate"] is None
    assert insert_params["email"].startswith("bo-sung-sau.")


@pytest.mark.asyncio
async def test_studio_plugin_blocks_incomplete_create_and_forbids_deferring_primary_name(
    tmp_path: Path,
):
    tid = uuid.uuid4()
    uid = uuid.uuid4()
    parser = _build_studio_plugin_dir(tmp_path)
    uc, _ai_repo, notif_repo = _make_cmd_uc(parser=parser)
    ctx = TenantContext(
        tenant_id=tid, user_id=uid, roles=["tenant_admin"], email="boss@ictu.edu.vn"
    )

    # 1. Thiếu toàn bộ (câu chung chung "thêm hợp đồng mới") -> CHẶN
    st1, msg1, res1 = await uc.execute(
        AICommandDTO(
            command_id=uuid.uuid4(),
            dsl_version="1.0",
            action="contract.wf_contract_contracts_create",
            effect="write",
            parameters={"raw_input": "thêm hợp đồng mới"},
        ),
        ctx,
    )
    assert st1 == AICommandStatus.FAILED
    assert "Tên hợp đồng" in msg1
    assert "Tên đối tác" in msg1
    assert "name" in res1["missing_fields"]
    notif_repo.create_notification.assert_not_awaited()

    # 2. Cố ghi "tên hợp đồng bổ sung sau" -> VẪN CHẶN vì là trường định danh chính
    st2, msg2, res2 = await uc.execute(
        AICommandDTO(
            command_id=uuid.uuid4(),
            dsl_version="1.0",
            action="contract.wf_contract_contracts_create",
            effect="write",
            parameters={
                "raw_input": (
                    "tên hợp đồng bổ sung sau, đối tác Minh Anh, "
                    "ngày hiệu lực 2026-05-01, giá trị 100000000"
                )
            },
        ),
        ctx,
    )
    assert st2 == AICommandStatus.FAILED
    assert "name" in res2["missing_fields"]
    assert "Tên hợp đồng" in msg2

    # 3. Đủ tên chính + ghi "giá trị bổ sung sau" -> qua HITL và không bịa số 0 / "N/A"
    cmd3 = AICommandDTO(
        command_id=uuid.uuid4(),
        dsl_version="1.0",
        action="contract.wf_contract_contracts_create",
        effect="write",
        parameters={
            "raw_input": (
                "thêm hợp đồng Bảo trì Server, đối tác Công ty Minh Anh, "
                "ngày hiệu lực 2026-05-01, giá trị bổ sung sau"
            )
        },
    )
    st3, _msg3, _res3 = await uc.execute(cmd3, ctx)
    assert st3 == AICommandStatus.PENDING_APPROVAL
    notif_repo.create_notification.assert_awaited_once()
    assert cmd3.parameters["_deferred_fields"] == ["contract_value"]


@pytest.mark.asyncio
async def test_manual_plugin_without_ui_schema_validates_not_null_columns_from_db(
    tmp_path: Path,
):
    tid = uuid.uuid4()
    uid = uuid.uuid4()
    pdir = tmp_path / "fleet-module"
    (pdir / "workflows").mkdir(parents=True)
    (pdir / "workflows" / "trips_create.json").write_text("{}", encoding="utf-8")
    (pdir / "manifest.yaml").write_text(
        """
name: "fleet-module"
display_name: "Điều phối Xe"
version: "1.0.0"
description: "Test module"
author: "ICTU Team"
license: "AGPL-3.0-or-later"
compatibility:
  proteus_os_min_version: "1.0.0"
database:
  tables:
    - "fleet_trips"
workflows:
  - id: "wf_fleet_trips_create"
    file: "workflows/trips_create.json"
    name: "Tạo chuyến xe"
    trigger: "webhook"
""".strip() + "\n",
        encoding="utf-8",
    )
    parser = LocalManifestParser()
    parser._plugins_dir = tmp_path
    parser._runtime_plugins_dir = tmp_path

    async def _fleet_exec(stmt, params=None):
        sql_txt = str(stmt)
        if "information_schema.columns" in sql_txt:
            return _scalar_result(
                raw_all=[("title", "character varying"), ("departure_date", "date")]
            )
        return _scalar_result()

    session = MagicMock(spec=AsyncSession)
    session.execute = AsyncMock(side_effect=_fleet_exec)
    uc, _ai_repo, notif_repo = _make_cmd_uc(parser=parser, session=session)
    ctx = TenantContext(tenant_id=tid, user_id=uid, roles=["tenant_admin"])

    st, msg, res = await uc.execute(
        AICommandDTO(
            command_id=uuid.uuid4(),
            dsl_version="1.0",
            action="fleet.wf_fleet_trips_create",
            effect="write",
            parameters={"raw_input": "thêm chuyến xe Đi công tác Hà Nội"},
        ),
        ctx,
    )
    assert st == AICommandStatus.FAILED
    assert "departure_date" in res["missing_fields"]
    assert "Departure date" in msg
    notif_repo.create_notification.assert_not_awaited()
