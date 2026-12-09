# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Unit tests cho Z3 SMT & Poka-Yoke Fail-Closed, tổng quát cho mọi Built-in & Studio plugin."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.external.local_manifest_parser import LocalManifestParser
from app.ai.studio_blueprint import (
    build_manifest_and_sql_from_ui_schema,
    publish_studio_plugin,
)
from app.core.domain.entities import AICommandStatus, PluginStatus, TenantContext
from app.core.use_cases.ai_command import AICommandDTO, AICommandUseCase
from app.infrastructure.config import settings


def _mapping_result(*, all_rows=None, first_row=None):
    res = MagicMock()
    rows = all_rows if all_rows is not None else []
    res.all.return_value = rows
    mapping = MagicMock()
    mapping.all.return_value = rows
    mapping.first.return_value = (
        first_row if first_row is not None else (rows[0] if rows else None)
    )
    res.mappings.return_value = mapping
    return res


def _ctx(
    *, email: str = "staff@ictu.edu.vn", roles: list[str] | None = None
) -> TenantContext:
    return TenantContext(
        tenant_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        roles=roles or ["admin"],
        email=email,
    )


def _make_manifest(
    name: str,
    *,
    tables: list[str] | None = None,
    workflows: list[tuple[str, str]] | None = None,
    process: object | None = None,
) -> SimpleNamespace:
    prefix = name.removesuffix("-module").replace("-", "_")
    wfs = [
        SimpleNamespace(
            id=wf_id,
            name=wf_id,
            description=wf_id,
            trigger="webhook",
            webhook_path=f"{prefix}-{wf_id}",
            effect=eff,
            file=f"workflows/{wf_id}.json",
        )
        for wf_id, eff in (workflows or [])
    ]
    return SimpleNamespace(
        name=name,
        version="1.0.0",
        database=SimpleNamespace(tables=tables or []),
        workflows=wfs,
        roles=[],
        process=process,
    )


def _build_use_case(
    *,
    session: AsyncSession,
    manifest_parser: object,
    role_perms: list[str] | None = None,
) -> tuple[AICommandUseCase, MagicMock, MagicMock]:
    plugin_repo = MagicMock(
        get_tenant_plugin_status_by_code=AsyncMock(return_value=PluginStatus.ACTIVE),
        get_tenant_plugins=AsyncMock(return_value=[]),
    )
    role_repo = MagicMock(
        get_user_permissions=AsyncMock(return_value=role_perms or ["*"])
    )
    ai_cmd_repo = MagicMock(
        create_command=AsyncMock(),
        create_approval_request=AsyncMock(),
        commit=AsyncMock(),
    )
    mattermost = MagicMock(send_interactive_message=AsyncMock())
    uc = AICommandUseCase(
        plugin_repo=plugin_repo,
        ai_command_repo=ai_cmd_repo,
        dsl_dry_run_repo=MagicMock(
            execute_dry_run=AsyncMock(return_value={"affected_count": 1, "preview": []})
        ),
        role_repo=role_repo,
        mattermost_adapter=mattermost,
        n8n_adapter=MagicMock(trigger_webhook=AsyncMock()),
        manifest_parser=manifest_parser,
        audit_log_repo=MagicMock(create_log=AsyncMock()),
        session=session,
    )
    return uc, ai_cmd_repo, mattermost


def _parser_for(manifest: SimpleNamespace, plugin_dir=None):
    return SimpleNamespace(
        plugins_dir=".",
        get_manifest=lambda code: manifest if code == manifest.name else None,
        parse=lambda code: manifest if code == manifest.name else None,
        resolve_plugin_dir=lambda code: plugin_dir,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "raw_prompt,extra_params",
    [
        (
            "tạo đơn nghỉ phép 15 ngày cho Nguyễn Thành Trung",
            {"duration_days": 15, "employee_name": "Nguyễn Thành Trung"},
        ),
        (
            "nghỉ từ 01/05 đến 15/05 cho Nguyễn Thành Trung",
            {"employee_name": "Nguyễn Thành Trung"},
        ),
        ("cho Nguyễn Thành Trung nghỉ 2 tuần", {"employee_name": "Nguyễn Thành Trung"}),
    ],
)
async def test_hr_leave_exceeding_12_days_blocked_failclosed_no_hitl(
    raw_prompt, extra_params
):
    emp_id = uuid.uuid4()
    hr_manifest = _make_manifest(
        "hr-module",
        tables=["hr_employees", "hr_leave_requests"],
        workflows=[("wf_leave_request", "write")],
    )
    session = AsyncMock(spec=AsyncSession)
    session.execute.side_effect = [
        _mapping_result(),  # RLS
        _mapping_result(
            all_rows=[
                {
                    "id": emp_id,
                    "employee_code": "NV004",
                    "full_name": "Nguyễn Thành Trung",
                    "email": "trung@ictu.edu.vn",
                    "annual_leave_balance": 12,
                }
            ]
        ),
        _mapping_result(first_row={"pending_days": 0}),
    ]
    uc, cmd_repo, mm = _build_use_case(
        session=session, manifest_parser=_parser_for(hr_manifest)
    )
    status, msg, res = await uc.execute(
        AICommandDTO(
            command_id=uuid.uuid4(),
            dsl_version="1.0",
            action="hr.wf_leave_request",
            effect="write",
            parameters={"raw_input": raw_prompt, **extra_params},
        ),
        _ctx(),
    )
    assert status == AICommandStatus.FAILED
    assert res["z3_verification"]["verified"] is False
    cmd_repo.create_approval_request.assert_not_awaited()
    mm.send_interactive_message.assert_not_awaited()
    assert "12" in msg


@pytest.mark.asyncio
async def test_hr_leave_pronoun_unmatched_and_pending_stacking_and_update():
    hr_manifest = _make_manifest(
        "hr-module",
        tables=["hr_employees", "hr_leave_requests"],
        workflows=[("wf_leave_request", "write")],
    )

    # 1. "cho anh nghỉ phép 15 ngày" với tài khoản chưa có trong hr_employees -> Fail-Closed
    s1 = AsyncMock(spec=AsyncSession)
    s1.execute.side_effect = [_mapping_result(), _mapping_result(all_rows=[])]
    uc1, repo1, mm1 = _build_use_case(
        session=s1, manifest_parser=_parser_for(hr_manifest)
    )
    st1, _, res1 = await uc1.execute(
        AICommandDTO(
            command_id=uuid.uuid4(),
            dsl_version="1.0",
            action="hr.wf_leave_request",
            effect="write",
            parameters={"raw_input": "cho anh nghỉ phép 15 ngày", "duration_days": 15},
        ),
        _ctx(email="unknown@ictu.edu.vn"),
    )
    assert st1 == AICommandStatus.FAILED
    assert res1["z3_verification"]["verified"] is False
    repo1.create_approval_request.assert_not_awaited()
    mm1.send_interactive_message.assert_not_awaited()

    # 2. Còn 12 ngày, có sẵn đơn PENDING_APPROVAL 8 ngày -> xin thêm 6 ngày bị chặn (6 > 4)
    emp_id = uuid.uuid4()
    s2 = AsyncMock(spec=AsyncSession)
    s2.execute.side_effect = [
        _mapping_result(),  # RLS
        _mapping_result(
            all_rows=[
                {
                    "id": emp_id,
                    "employee_code": "NV005",
                    "full_name": "Hoàng Mạnh Cường",
                    "email": "cuong@ictu.edu.vn",
                    "annual_leave_balance": 12,
                }
            ]
        ),
        _mapping_result(first_row={"pending_days": 8}),
    ]
    uc2, repo2, _ = _build_use_case(
        session=s2, manifest_parser=_parser_for(hr_manifest)
    )
    st2, msg2, res2 = await uc2.execute(
        AICommandDTO(
            command_id=uuid.uuid4(),
            dsl_version="1.0",
            action="hr.wf_leave_request",
            effect="write",
            parameters={"raw_input": "cho em nghỉ phép 6 ngày", "duration_days": 6},
        ),
        _ctx(email="cuong@ictu.edu.vn"),
    )
    assert st2 == AICommandStatus.FAILED
    assert res2["z3_verification"]["verified"] is False
    assert "4" in msg2
    repo2.create_approval_request.assert_not_awaited()

    # 3. hr.wf_record_update tăng duration_days lên 15 -> Z3 chặn UNSAT
    req_id = uuid.uuid4()
    s3 = AsyncMock(spec=AsyncSession)
    s3.execute.side_effect = [
        _mapping_result(),  # RLS (hydrate_z3_parameters)
        _mapping_result(
            all_rows=[
                {
                    "id": req_id,
                    "employee_id": emp_id,
                    "duration_days": 3,
                    "status": "PENDING_APPROVAL",
                    "salary": 35000000,  # NĐ 13/2023 không được lộ ra
                }
            ]
        ),
        _mapping_result(),  # RLS (hr balance)
        _mapping_result(
            all_rows=[
                {
                    "id": emp_id,
                    "employee_code": "NV005",
                    "full_name": "Hoàng Mạnh Cường",
                    "email": "cuong@ictu.edu.vn",
                    "annual_leave_balance": 12,
                }
            ]
        ),
        _mapping_result(first_row={"pending_days": 0}),
    ]
    uc3, repo3, _ = _build_use_case(
        session=s3, manifest_parser=_parser_for(hr_manifest)
    )
    st3, _, res3 = await uc3.execute(
        AICommandDTO(
            command_id=uuid.uuid4(),
            dsl_version="1.0",
            action="hr.wf_record_update",
            effect="write",
            parameters={
                "table": "hr_leave_requests",
                "record_id": str(req_id),
                "updates": {"duration_days": 15},
            },
        ),
        _ctx(email="cuong@ictu.edu.vn"),
    )
    assert st3 == AICommandStatus.FAILED
    assert res3["z3_verification"]["verified"] is False
    assert "salary" not in str(res3)
    repo3.create_approval_request.assert_not_awaited()


@pytest.mark.asyncio
async def test_meeting_and_finance_failclosed_missing_and_update():
    # Meeting: phòng không tồn tại -> Fail-Closed (KHÔNG tạo HITL)
    mtg_manifest = _make_manifest(
        "meeting-module",
        tables=["meeting_rooms", "meeting_bookings"],
        workflows=[("bookings.create", "write")],
    )
    s_mtg = AsyncMock(spec=AsyncSession)
    s_mtg.execute.side_effect = [
        _mapping_result(),  # RLS
        _mapping_result(all_rows=[{"id": "r1", "name": "Phòng A1", "capacity": 20}]),
    ]
    uc_mtg, repo_mtg, _ = _build_use_case(
        session=s_mtg, manifest_parser=_parser_for(mtg_manifest)
    )
    st_mtg, _, res_mtg = await uc_mtg.execute(
        AICommandDTO(
            command_id=uuid.uuid4(),
            dsl_version="1.0",
            action="meeting.bookings.create",
            effect="write",
            parameters={"room_name": "Phòng Ma", "attendees": 50},
        ),
        _ctx(),
    )
    assert st_mtg == AICommandStatus.FAILED
    assert res_mtg["z3_verification"]["verified"] is False
    repo_mtg.create_approval_request.assert_not_awaited()

    # Finance: wf_record_update nâng amount vượt remaining_budget -> Z3 UNSAT
    fin_manifest = _make_manifest(
        "finance-module",
        tables=["finance_budgets", "finance_expenses"],
        workflows=[],
    )
    exp_id = uuid.uuid4()
    s_fin = AsyncMock(spec=AsyncSession)
    s_fin.execute.side_effect = [
        _mapping_result(),  # RLS
        _mapping_result(
            all_rows=[
                {
                    "id": exp_id,
                    "category": "Marketing",
                    "amount": 5_000_000,
                    "status": "PENDING",
                }
            ]
        ),
        _mapping_result(
            all_rows=[
                {
                    "category": "Marketing",
                    "month": "2026-12",
                    "allocated_amount": 20_000_000,
                    "spent_amount": 10_000_000,
                }
            ]
        ),
    ]
    uc_fin, repo_fin, _ = _build_use_case(
        session=s_fin, manifest_parser=_parser_for(fin_manifest)
    )
    st_fin, _, res_fin = await uc_fin.execute(
        AICommandDTO(
            command_id=uuid.uuid4(),
            dsl_version="1.0",
            action="finance.wf_record_update",
            effect="write",
            parameters={
                "table": "finance_expenses",
                "record_id": str(exp_id),
                "updates": {"amount": 25_000_000},
            },
        ),
        _ctx(),
    )
    assert st_fin == AICommandStatus.FAILED
    assert res_fin["z3_verification"]["verified"] is False
    repo_fin.create_approval_request.assert_not_awaited()


@pytest.mark.asyncio
async def test_builtin_without_ui_schema_introspects_and_blocks_date_and_stock():
    # project-module (không có ui_schema.json): sửa end_date < start_date -> UNSAT
    proj_manifest = _make_manifest(
        "project-module",
        tables=["projects"],
        workflows=[],
    )
    proj_id = uuid.uuid4()
    s_proj = AsyncMock(spec=AsyncSession)
    s_proj.execute.side_effect = [
        _mapping_result(),  # RLS
        _mapping_result(
            all_rows=[
                {
                    "id": proj_id,
                    "name": "ERP 2026",
                    "start_date": "2026-06-01",
                    "end_date": "2026-12-31",
                }
            ]
        ),
    ]
    uc_proj, repo_proj, _ = _build_use_case(
        session=s_proj, manifest_parser=_parser_for(proj_manifest)
    )
    st_p, msg_p, res_p = await uc_proj.execute(
        AICommandDTO(
            command_id=uuid.uuid4(),
            dsl_version="1.0",
            action="project.wf_record_update",
            effect="write",
            parameters={
                "table": "projects",
                "record_id": str(proj_id),
                "updates": {"end_date": "2026-05-01"},
            },
        ),
        _ctx(),
    )
    assert st_p == AICommandStatus.FAILED
    assert res_p["z3_verification"]["verified"] is False
    assert "2026-06-01" in msg_p
    repo_proj.create_approval_request.assert_not_awaited()

    # asset-module (không có ui_schema.json): introspect từ information_schema -> chặn vượt tồn kho
    asset_manifest = _make_manifest(
        "asset-module",
        tables=["asset_items"],
        workflows=[("wf_issue_asset", "write")],
    )
    s_asset = AsyncMock(spec=AsyncSession)
    s_asset.execute.side_effect = [
        _mapping_result(),  # RLS
        _mapping_result(
            all_rows=[
                {"column_name": "id"},
                {"column_name": "item_name"},
                {"column_name": "available_qty"},
            ]
        ),  # information_schema.columns
        _mapping_result(
            all_rows=[{"id": "a1", "item_name": "Laptop Dell", "available_qty": 2}]
        ),
    ]
    uc_asset, repo_asset, _ = _build_use_case(
        session=s_asset, manifest_parser=_parser_for(asset_manifest)
    )
    st_a, _, res_a = await uc_asset.execute(
        AICommandDTO(
            command_id=uuid.uuid4(),
            dsl_version="1.0",
            action="asset.wf_issue_asset",
            effect="write",
            parameters={
                "item_name": "Laptop Dell",
                "issue_qty": 5,
                "raw_input": "xuất 5 Laptop Dell",
            },
        ),
        _ctx(),
    )
    assert st_a == AICommandStatus.FAILED
    assert res_a["z3_verification"]["verified"] is False
    repo_asset.create_approval_request.assert_not_awaited()


@pytest.mark.asyncio
async def test_studio_contract_date_poka_yoke_and_missing_item_failclosed(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "MATTERMOST_SYSTEM_CHANNEL_ID", "ch-sys")
    official_dir = tmp_path / "official"
    runtime_dir = tmp_path / "runtime"
    official_dir.mkdir()
    runtime_dir.mkdir()
    parser = LocalManifestParser()
    parser._plugins_dir = official_dir
    parser._runtime_plugins_dir = runtime_dir

    ui_schema = {
        "name": "Hợp đồng & Kho",
        "prefix": "hop_dong",
        "tabs": [
            {
                "id": "contracts",
                "label": "Hợp đồng",
                "table": "hop_contracts",
                "columns": [
                    {
                        "key": "title",
                        "label": "Tên hợp đồng",
                        "type": "text",
                        "required": True,
                    },
                    {
                        "key": "signer",
                        "label": "Người ký",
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
                        "key": "expiry_date",
                        "label": "Ngày hết hạn",
                        "type": "date",
                        "required": True,
                    },
                    {"key": "available_qty", "label": "Tồn kho", "type": "number"},
                ],
                "statuses": [
                    {"value": "PENDING", "label": "Chờ duyệt"},
                    {"value": "APPROVED", "label": "Đã duyệt"},
                    {"value": "COMPLETED", "label": "Hoàn tất"},
                ],
            },
            {
                "id": "issues",
                "label": "Phiếu xuất",
                "table": "hop_contract_issues",
                "columns": [
                    {
                        "key": "title",
                        "label": "Tên hợp đồng",
                        "type": "text",
                        "required": True,
                    },
                    {
                        "key": "requested_qty",
                        "label": "Số lượng",
                        "type": "number",
                        "required": True,
                    },
                ],
            },
        ],
    }
    m_yaml, s_sql = build_manifest_and_sql_from_ui_schema(
        code_name="hop-dong",
        display_name="Quản lý Hợp đồng",
        description="Studio test plugin",
        ui_schema=ui_schema,
        seed_rows=[],
    )
    repo_pub = AsyncMock()
    repo_pub.get_by_code_name.return_value = SimpleNamespace(id=uuid.uuid4())
    await publish_studio_plugin(
        code_name="hop-dong",
        display_name="Quản lý Hợp đồng",
        description="Studio test plugin",
        manifest_yaml=m_yaml,
        seed_sql=s_sql,
        ui_schema=ui_schema,
        reviewed=True,
        plugin_repo=repo_pub,
        parser=parser,
    )
    contract_id = uuid.uuid4()

    # 1. Sửa expiry_date = 2025-12-31 trước effective_date = 2026-01-01 đang có trong DB -> Z3 UNSAT
    s_date = AsyncMock(spec=AsyncSession)
    s_date.execute.side_effect = [
        _mapping_result(),  # RLS
        _mapping_result(
            all_rows=[
                {
                    "id": contract_id,
                    "title": "HĐ Bảo trì",
                    "signer": "Trần An",
                    "effective_date": "2026-01-01",
                    "expiry_date": "2026-12-31",
                    "status": "PENDING",
                }
            ]
        ),
    ]
    uc_date, repo_date, _ = _build_use_case(session=s_date, manifest_parser=parser)
    st_d, _, res_d = await uc_date.execute(
        AICommandDTO(
            command_id=uuid.uuid4(),
            dsl_version="1.0",
            action="hop-dong.wf_record_update",
            effect="write",
            parameters={
                "table": "hop_contracts",
                "record_id": str(contract_id),
                "updates": {"expiry_date": "2025-12-31"},
            },
        ),
        _ctx(),
    )
    assert st_d == AICommandStatus.FAILED
    assert res_d["z3_verification"]["verified"] is False
    repo_date.create_approval_request.assert_not_awaited()

    # 2. Thiếu trường bắt buộc / chuyển trạng thái sai Poka-Yoke -> chặn TRƯỚC HITL
    s_py = AsyncMock(spec=AsyncSession)
    s_py.execute.side_effect = [
        _mapping_result(),  # RLS
        _mapping_result(
            all_rows=[
                {
                    "id": contract_id,
                    "title": "HĐ Bảo trì",
                    "signer": "",
                    "effective_date": "2026-01-01",
                    "expiry_date": "2026-12-31",
                    "status": "PENDING",
                }
            ]
        ),
    ]
    uc_py, repo_py, _ = _build_use_case(session=s_py, manifest_parser=parser)
    st_py, msg_py, res_py = await uc_py.execute(
        AICommandDTO(
            command_id=uuid.uuid4(),
            dsl_version="1.0",
            action="hop-dong.wf_record_update",
            effect="write",
            parameters={
                "table": "hop_contracts",
                "record_id": str(contract_id),
                "updates": {
                    "status": "COMPLETED"
                },  # PENDING -> COMPLETED bị cấm / thiếu trường
            },
        ),
        _ctx(),
    )
    assert st_py == AICommandStatus.FAILED
    assert res_py["z3_verification"]["verified"] is False
    assert "Poka-Yoke" in msg_py
    repo_py.create_approval_request.assert_not_awaited()

    # 3. Xuất vượt tồn kho hoặc không tìm thấy mặt hàng -> Fail-Closed chặn ngay
    issues_wf = next(
        w.id for w in parser.parse("hop-dong").workflows if "issues_create" in str(w.id)
    )
    s_miss = AsyncMock(spec=AsyncSession)
    s_miss.execute.side_effect = [
        _mapping_result(),  # RLS
        _mapping_result(
            all_rows=[{"id": "c1", "title": "Vật tư X", "available_qty": 3}]
        ),
    ]
    uc_miss, repo_miss, _ = _build_use_case(session=s_miss, manifest_parser=parser)
    st_m, _, res_m = await uc_miss.execute(
        AICommandDTO(
            command_id=uuid.uuid4(),
            dsl_version="1.0",
            action=f"hop-dong.{issues_wf}",
            effect="write",
            parameters={"title": "Không tồn tại", "requested_qty": 10},
        ),
        _ctx(),
    )
    assert st_m == AICommandStatus.FAILED
    assert res_m["z3_verification"]["verified"] is False
    repo_miss.create_approval_request.assert_not_awaited()


def test_z3_formal_verifier_procurement_purchase_request_sat_and_unsat():
    """Đảm bảo Z3FormalVerifier cho procurement.wf_purchase_request pass khi hợp lệ và UNSAT khi âm."""
    from app.core.formal_verification.z3_adapter import Z3FormalVerifier

    tid = uuid.uuid4()
    verifier = Z3FormalVerifier(tenant_id=str(tid), user_id=str(uuid.uuid4()))

    sat_proof = verifier.verify_with_proof(
        {
            "action": "procurement.wf_purchase_request",
            "effect": "write",
            "tenant_id": str(tid),
            "parameters": {
                "title": "5 màn hình văn phòng",
                "quantity": 5,
                "estimated_amount": 35_000_000,
            },
        },
        context_tenant_id=str(tid),
    )
    assert sat_proof["status"] == "SAT"
    assert sat_proof["verified"] is True

    unsat_proof = verifier.verify_with_proof(
        {
            "action": "procurement.wf_purchase_request",
            "effect": "write",
            "tenant_id": str(tid),
            "parameters": {
                "title": "Màn hình văn phòng",
                "quantity": -5,
                "estimated_amount": -10_000_000,
            },
        },
        context_tenant_id=str(tid),
    )
    assert unsat_proof["status"] == "UNSAT"
    assert unsat_proof["verified"] is False
    violated = str(unsat_proof.get("violated_constraint") or "")
    checked = " ".join(unsat_proof.get("invariants_checked") or [])
    assert (
        "procurement_quantity_positive" in checked
        or "finance_amount_positive" in checked
    )
    assert "quantity" in violated or "estimated_amount" in violated
