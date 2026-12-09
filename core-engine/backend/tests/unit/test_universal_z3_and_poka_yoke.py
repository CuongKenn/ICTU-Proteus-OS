# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Unit tests cho Z3 Formal Verification & Poka-Yoke đa phân hệ (Official & AI Studio)."""

from __future__ import annotations

import uuid
from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.external.local_manifest_parser import LocalManifestParser
from app.adapters.external.z3_adapter import Z3Adapter
from app.ai.studio_blueprint import (
    build_manifest_and_sql_from_ui_schema,
    choose_domain_blueprint,
    publish_studio_plugin,
)
from app.core.domain.entities import AICommandStatus, PluginStatus, TenantContext
from app.core.domain.exceptions import DSLInvalidParametersError
from app.core.use_cases.ai_command import AICommandDTO, AICommandUseCase
from app.core.use_cases.plugin_records import PluginRecordsUseCase
from app.core.use_cases.studio_ai_bridge import _validate_studio_write_values
from app.infrastructure.config import settings


def _mapping_result(*, all_rows=None, first_row=None):
    res = MagicMock()
    res.all.return_value = all_rows if all_rows is not None else []
    mapping = MagicMock()
    mapping.all.return_value = all_rows if all_rows is not None else []
    mapping.first.return_value = first_row
    res.mappings.return_value = mapping
    return res


def test_z3_adapter_universal_studio_stock_negative_pct_and_dates():
    adapter = Z3Adapter()

    # 1. Stock / inventory bounds cho plugin Studio
    unsat_stock = adapter.verify_with_proof(
        {
            "action": "thu-vien.wf_thu_vien_loans_create",
            "effect": "write",
            "parameters": {"quantity": 10, "available_qty": 3},
        },
        context_tenant_id="t-lib",
    )
    assert unsat_stock["status"] == "UNSAT"
    assert unsat_stock["verified"] is False
    assert (
        "0 < quantity (10) <= available_qty (3)" == unsat_stock["violated_constraint"]
    )

    sat_stock = adapter.verify_with_proof(
        {
            "action": "thu-vien.wf_thu_vien_loans_create",
            "effect": "write",
            "parameters": {"quantity": 2, "available_qty": 3},
        },
        context_tenant_id="t-lib",
    )
    assert sat_stock["status"] == "SAT"
    assert sat_stock["verified"] is True

    # 2. Giá âm hoặc tồn kho âm -> UNSAT
    unsat_neg_price = adapter.verify_with_proof(
        {
            "action": "kho.wf_kho_items_create",
            "effect": "write",
            "parameters": {"price": -50_000},
        },
        context_tenant_id="t-inv",
    )
    assert unsat_neg_price["status"] == "UNSAT"
    assert "price (-50000) >= 0" in unsat_neg_price["violated_constraint"]

    unsat_neg_stock = adapter.verify_with_proof(
        {
            "action": "kho.wf_kho_items_create",
            "effect": "write",
            "parameters": {"stock_qty": -1},
        },
        context_tenant_id="t-inv",
    )
    assert unsat_neg_stock["status"] == "UNSAT"
    assert "stock_qty (-1) >= 0" in unsat_neg_stock["violated_constraint"]

    # 3. Phần trăm ngoài [0, 100] -> UNSAT, hợp lệ -> SAT
    unsat_pct_high = adapter.verify_with_proof(
        {
            "action": "project.wf_milestone_update",
            "effect": "write",
            "parameters": {"progress": 150},
        },
        context_tenant_id="t-prj",
    )
    assert unsat_pct_high["status"] == "UNSAT"
    assert "0 <= progress (150) <= 100" == unsat_pct_high["violated_constraint"]

    unsat_pct_neg = adapter.verify_with_proof(
        {
            "action": "project.wf_milestone_update",
            "effect": "write",
            "parameters": {"completion_pct": -10},
        },
        context_tenant_id="t-prj",
    )
    assert unsat_pct_neg["status"] == "UNSAT"

    sat_pct = adapter.verify_with_proof(
        {
            "action": "project.wf_milestone_update",
            "effect": "write",
            "parameters": {"progress": 80},
        },
        context_tenant_id="t-prj",
    )
    assert sat_pct["status"] == "SAT"

    # 4. Thứ tự ngày: start_date > end_date -> UNSAT, <= -> SAT
    unsat_date = adapter.verify_with_proof(
        {
            "action": "contract.wf_contract_create",
            "effect": "write",
            "parameters": {"start_date": "2026-12-20", "end_date": "2026-12-10"},
        },
        context_tenant_id="t-ctr",
    )
    assert unsat_date["status"] == "UNSAT"
    assert (
        "start_date (2026-12-20) <= end_date (2026-12-10)"
        in unsat_date["violated_constraint"]
    )

    sat_date = adapter.verify_with_proof(
        {
            "action": "contract.wf_contract_create",
            "effect": "write",
            "parameters": {"start_date": "2026-12-10", "end_date": "2026-12-20"},
        },
        context_tenant_id="t-ctr",
    )
    assert sat_date["status"] == "SAT"


@pytest.mark.asyncio
async def test_ai_command_hydrates_meeting_room_capacity_and_blocks_overflow(
    monkeypatch,
):
    monkeypatch.setattr(settings, "MATTERMOST_SYSTEM_CHANNEL_ID", "ch-sys")
    tid = uuid.uuid4()
    session = MagicMock(spec=AsyncSession)
    session.execute = AsyncMock(
        side_effect=[
            _mapping_result(),  # set_config RLS
            _mapping_result(
                all_rows=[
                    {"id": uuid.uuid4(), "name": "Phòng Họp Nhỏ B2", "capacity": 10},
                    {"id": uuid.uuid4(), "name": "Phòng Họp Lớn A1", "capacity": 50},
                ]
            ),
        ]
    )
    plugin_repo = AsyncMock()
    plugin_repo.get_tenant_plugin_status_by_code.return_value = PluginStatus.ACTIVE
    mattermost = AsyncMock()
    uc = AICommandUseCase(
        plugin_repo=plugin_repo,
        ai_command_repo=AsyncMock(),
        dsl_dry_run_repo=AsyncMock(),
        role_repo=AsyncMock(),
        mattermost_adapter=mattermost,
        n8n_adapter=AsyncMock(),
        manifest_parser=LocalManifestParser(),
        z3_adapter=Z3Adapter(),
        session=session,
    )
    ctx = TenantContext(
        tenant_id=tid,
        user_id=uuid.uuid4(),
        roles=["tenant_admin"],
        email="u@ictu.edu.vn",
    )
    status, msg, res = await uc.execute(
        AICommandDTO(
            command_id=uuid.uuid4(),
            dsl_version="1.0",
            action="meeting.bookings.create",
            effect="write",
            parameters={"raw_input": "đặt phòng họp nhỏ B2 cho 30 người"},
        ),
        ctx,
    )
    assert status == AICommandStatus.FAILED
    assert "30" in msg and "10" in msg
    assert "UNSAT" in msg
    assert res["z3_verification"]["status"] == "UNSAT"
    mattermost.send_interactive_message.assert_not_called()


@pytest.mark.asyncio
async def test_ai_command_hydrates_finance_budget_and_blocks_overspend(monkeypatch):
    monkeypatch.setattr(settings, "MATTERMOST_SYSTEM_CHANNEL_ID", "ch-sys")
    tid = uuid.uuid4()
    session = MagicMock(spec=AsyncSession)
    session.execute = AsyncMock(
        side_effect=[
            _mapping_result(),  # set_config RLS
            _mapping_result(
                all_rows=[
                    {
                        "category": "IT",
                        "month": "2026-12",
                        "allocated_amount": 100_000_000,
                        "spent_amount": 40_000_000,
                    }
                ]
            ),
        ]
    )
    plugin_repo = AsyncMock()
    plugin_repo.get_tenant_plugin_status_by_code.return_value = PluginStatus.ACTIVE
    mattermost = AsyncMock()
    uc = AICommandUseCase(
        plugin_repo=plugin_repo,
        ai_command_repo=AsyncMock(),
        dsl_dry_run_repo=AsyncMock(),
        role_repo=AsyncMock(),
        mattermost_adapter=mattermost,
        n8n_adapter=AsyncMock(),
        manifest_parser=LocalManifestParser(),
        z3_adapter=Z3Adapter(),
        session=session,
    )
    ctx = TenantContext(
        tenant_id=tid,
        user_id=uuid.uuid4(),
        roles=["tenant_admin"],
        email="u@ictu.edu.vn",
    )
    status, msg, res = await uc.execute(
        AICommandDTO(
            command_id=uuid.uuid4(),
            dsl_version="1.0",
            action="finance.expense_requests.create",
            effect="write",
            parameters={"amount": 90_000_000, "category": "IT"},
        ),
        ctx,
    )
    assert status == AICommandStatus.FAILED
    assert "60000000" in msg
    assert "UNSAT" in msg
    assert res["z3_verification"]["status"] == "UNSAT"
    mattermost.send_interactive_message.assert_not_called()


@pytest.mark.asyncio
async def test_newly_generated_studio_library_hydrates_stock_and_blocks_exceeding_borrow(
    tmp_path, monkeypatch
):
    """Plugin Studio mới sinh (Thư viện) tự động đối chiếu cột copies từ DB trước Z3."""
    monkeypatch.setattr(settings, "MATTERMOST_SYSTEM_CHANNEL_ID", "ch-sys")

    official_dir = tmp_path / "official"
    runtime_dir = tmp_path / "runtime"
    official_dir.mkdir()
    runtime_dir.mkdir()
    parser = LocalManifestParser()
    parser._plugins_dir = official_dir
    parser._runtime_plugins_dir = runtime_dir

    bp = choose_domain_blueprint(
        "Tên phân hệ: Quản lý Thư viện. Mô tả nghiệp vụ: Sách, bạn đọc và mượn trả"
    )
    m_yaml, s_sql = build_manifest_and_sql_from_ui_schema(
        code_name=bp["code_name"],
        display_name=bp["display_name"],
        description=bp["description"],
        ui_schema=bp["ui_schema"],
        seed_rows=bp["seed_rows"],
    )
    repo_pub = AsyncMock()
    repo_pub.get_by_code_name.return_value = SimpleNamespace(id=uuid.uuid4())
    await publish_studio_plugin(
        code_name=bp["code_name"],
        display_name=bp["display_name"],
        description=bp["description"],
        manifest_yaml=m_yaml,
        seed_sql=s_sql,
        ui_schema=bp["ui_schema"],
        reviewed=True,
        plugin_repo=repo_pub,
        parser=parser,
    )

    tid = uuid.uuid4()
    loans_wf = next(
        w
        for w in parser.parse(bp["code_name"]).workflows
        if w.id.endswith("_loans_create")
    )
    action_name = f"quan-ly-thu-vien.{loans_wf.id}"

    def _make_uc():
        session = MagicMock(spec=AsyncSession)
        session.execute = AsyncMock(
            side_effect=[
                _mapping_result(),  # set_config RLS
                _mapping_result(
                    all_rows=[
                        {
                            "id": uuid.uuid4(),
                            "isbn": "ICTU-DB-02",
                            "name": "PostgreSQL & Bảo mật Đa thuê bao",
                            "copies": 3,
                            "status": "PENDING",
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
        mattermost.send_interactive_message.return_value = "mm-lib-1"
        return AICommandUseCase(
            plugin_repo=plugin_repo,
            ai_command_repo=AsyncMock(),
            dsl_dry_run_repo=dry_run_repo,
            role_repo=AsyncMock(),
            mattermost_adapter=mattermost,
            n8n_adapter=AsyncMock(),
            manifest_parser=parser,
            z3_adapter=Z3Adapter(),
            session=session,
        )

    ctx = TenantContext(
        tenant_id=tid,
        user_id=uuid.uuid4(),
        roles=["tenant_admin"],
        email="u@ictu.edu.vn",
    )

    # Mượn 10 cuốn khi trong kho chỉ còn 3 cuốn -> Z3 UNSAT
    uc_fail = _make_uc()
    st_fail, msg_fail, res_fail = await uc_fail.execute(
        AICommandDTO(
            command_id=uuid.uuid4(),
            dsl_version="1.0",
            action=action_name,
            effect="write",
            parameters={
                "book_title": "PostgreSQL & Bảo mật Đa thuê bao",
                "raw_input": "mượn 10 cuốn sách PostgreSQL & Bảo mật Đa thuê bao",
            },
        ),
        ctx,
    )
    assert st_fail == AICommandStatus.FAILED
    assert "10" in msg_fail and "3" in msg_fail
    assert "UNSAT" in msg_fail
    assert res_fail["z3_verification"]["status"] == "UNSAT"
    uc_fail.mattermost_adapter.send_interactive_message.assert_not_called()

    # Mượn 2 cuốn -> Z3 SAT -> tạo PENDING_APPROVAL
    uc_ok = _make_uc()
    st_ok, _, res_ok = await uc_ok.execute(
        AICommandDTO(
            command_id=uuid.uuid4(),
            dsl_version="1.0",
            action=action_name,
            effect="write",
            parameters={
                "name": "Nguyễn Văn A",
                "book_title": "PostgreSQL & Bảo mật Đa thuê bao",
                "due_date": "2026-12-20",
                "raw_input": "mượn 2 cuốn sách PostgreSQL & Bảo mật Đa thuê bao",
            },
        ),
        ctx,
    )
    assert st_ok == AICommandStatus.PENDING_APPROVAL
    assert res_ok["z3_verification"]["status"] == "SAT"
    assert res_ok["z3_verification"]["verified"] is True


@pytest.mark.asyncio
async def test_plugin_records_universal_guards_and_studio_required_fields(tmp_path):
    official_dir = tmp_path / "official"
    runtime_dir = tmp_path / "runtime"
    official_dir.mkdir()
    runtime_dir.mkdir()
    parser = LocalManifestParser()
    parser._plugins_dir = official_dir
    parser._runtime_plugins_dir = runtime_dir

    bp = choose_domain_blueprint(
        "Tên phân hệ: Quản lý Thư viện. Mô tả nghiệp vụ: Sách và bạn đọc"
    )
    m_yaml, s_sql = build_manifest_and_sql_from_ui_schema(
        code_name=bp["code_name"],
        display_name=bp["display_name"],
        description=bp["description"],
        ui_schema=bp["ui_schema"],
        seed_rows=bp["seed_rows"],
    )
    repo_pub = AsyncMock()
    repo_pub.get_by_code_name.return_value = SimpleNamespace(id=uuid.uuid4())
    await publish_studio_plugin(
        code_name=bp["code_name"],
        display_name=bp["display_name"],
        description=bp["description"],
        manifest_yaml=m_yaml,
        seed_sql=s_sql,
        ui_schema=bp["ui_schema"],
        reviewed=True,
        plugin_repo=repo_pub,
        parser=parser,
    )

    code_name = bp["code_name"]
    books_tab = bp["ui_schema"]["tabs"][0]
    books_table = books_tab["table"]
    loans_tab = next(t for t in bp["ui_schema"]["tabs"] if t["id"] == "loans")
    loans_table = loans_tab["table"]

    ctx = TenantContext(
        tenant_id=uuid.uuid4(), user_id=uuid.uuid4(), roles=["tenant_admin"]
    )
    plugin_repo = AsyncMock()
    plugin_repo.get_by_code_name.return_value = SimpleNamespace(id=uuid.uuid4())
    plugin_repo.get_installation_status.return_value = PluginStatus.ACTIVE

    # 1. Thiếu trường bắt buộc trên tab Studio -> DSLInvalidParametersError
    cols_books = _mapping_result(
        all_rows=[
            ("id", "uuid"),
            ("isbn", "character varying"),
            ("name", "character varying"),
            ("copies", "integer"),
            ("status", "character varying"),
        ]
    )
    session1 = AsyncMock()
    session1.execute.side_effect = [cols_books]
    uc1 = PluginRecordsUseCase(
        plugin_repo=plugin_repo,
        manifest_parser=parser,
        role_repo=AsyncMock(),
        session=session1,
    )
    with pytest.raises(DSLInvalidParametersError, match="Thiếu thông tin bắt buộc"):
        await uc1.create_record(ctx, code_name, books_table, {"copies": 5})

    # 2. Giá trị âm (copies = -2) -> DSLInvalidParametersError
    session2 = AsyncMock()
    session2.execute.side_effect = [cols_books]
    uc2 = PluginRecordsUseCase(
        plugin_repo=plugin_repo,
        manifest_parser=parser,
        role_repo=AsyncMock(),
        session=session2,
    )
    with pytest.raises(DSLInvalidParametersError, match="không được nhỏ hơn 0"):
        await uc2.create_record(
            ctx,
            code_name,
            books_table,
            {"isbn": "ISBN-1", "name": "Sách A", "copies": -2, "status": "ACTIVE"},
        )

    # 3. Phần trăm > 100 hoặc ngày kết thúc < ngày bắt đầu trên plugin official
    simple_parser = MagicMock()
    simple_parser.parse.return_value = SimpleNamespace(
        database=SimpleNamespace(tables=["project_projects", "project_milestones"])
    )
    cols_proj = _mapping_result(
        all_rows=[
            ("id", "uuid"),
            ("code", "character varying"),
            ("name", "character varying"),
            ("start_date", "date"),
            ("end_date", "date"),
            ("budget", "numeric"),
            ("completion_pct", "numeric"),
        ]
    )
    for bad_payload, err_pat in (
        (
            {
                "code": "P1",
                "name": "Proj",
                "start_date": "2026-12-20",
                "end_date": "2026-12-01",
            },
            "Ngày kết thúc",
        ),
        (
            {"code": "P2", "name": "Proj", "completion_pct": 120},
            "0 đến 100",
        ),
        (
            {"code": "P3", "name": "Proj", "budget": -1000},
            "không được nhỏ hơn 0",
        ),
    ):
        sess = AsyncMock()
        sess.execute.side_effect = [cols_proj]
        uc_p = PluginRecordsUseCase(
            plugin_repo=plugin_repo,
            manifest_parser=simple_parser,
            role_repo=AsyncMock(),
            session=sess,
        )
        with pytest.raises(DSLInvalidParametersError, match=err_pat):
            await uc_p.create_record(
                ctx, "project-module", "project_projects", bad_payload
            )

    # 4. Studio phiếu mượn vượt quá số bản copies trong sibling catalog table
    cols_loans = _mapping_result(
        all_rows=[
            ("id", "uuid"),
            ("name", "character varying"),
            ("book_title", "character varying"),
            ("due_date", "date"),
            ("quantity", "integer"),
            ("status", "character varying"),
        ]
    )
    sess_loan = AsyncMock()
    sess_loan.execute.side_effect = [
        cols_loans,
        _mapping_result(first_row={"item_label": "Sách Z3", "cap_val": 3}),
    ]
    uc_loan = PluginRecordsUseCase(
        plugin_repo=plugin_repo,
        manifest_parser=parser,
        role_repo=AsyncMock(),
        session=sess_loan,
    )
    with pytest.raises(DSLInvalidParametersError, match="vượt quá tồn kho"):
        await uc_loan.create_record(
            ctx,
            code_name,
            loans_table,
            {
                "name": "Sinh viên A",
                "book_title": "Sách Z3",
                "due_date": "2026-12-20",
                "quantity": 10,
                "status": "PENDING",
            },
        )


def test_studio_ai_bridge_validates_domain_values():
    with pytest.raises(ValueError, match="không được âm"):
        _validate_studio_write_values({"budget": -500})
    with pytest.raises(ValueError, match="0 đến 100"):
        _validate_studio_write_values({"progress": 110})
    with pytest.raises(ValueError, match="không được nhỏ hơn ngày bắt đầu"):
        _validate_studio_write_values(
            {"start_date": date(2026, 12, 20), "end_date": date(2026, 12, 10)}
        )
