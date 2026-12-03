# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Unit tests phủ Poka-Yoke toàn bộ 9 plugin chính thức, no_open_children và contract verifier."""

from __future__ import annotations

import importlib.util
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.adapters.external.local_manifest_parser import LocalManifestParser
from app.core.domain.entities import PluginStatus, TenantContext
from app.core.domain.exceptions import DSLInvalidParametersError
from app.core.use_cases.manifest_validator import ManifestValidator
from app.core.use_cases.plugin_records import PluginRecordsUseCase

REPO_ROOT = Path(__file__).resolve().parents[4]
PLUGINS_DIR = REPO_ROOT / "plugins"

OFFICIAL_9_PLUGINS = (
    "asset-module",
    "crm-module",
    "document-module",
    "finance-module",
    "hr-module",
    "it-helpdesk-module",
    "meeting-module",
    "procurement-module",
    "project-module",
)


def _load_verifier_module():
    script_path = REPO_ROOT / "scripts" / "verify_plugin_contracts.py"
    spec = importlib.util.spec_from_file_location(
        "verify_plugin_contracts", script_path
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _make_use_case(
    *,
    plugin_code: str,
    columns: list[tuple[str, str]],
    existing_row: dict,
    roles: list[str] | None = None,
    open_children_count: int = 0,
):
    ctx = TenantContext(
        tenant_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        roles=roles or [],
        full_name="Tester",
    )
    plugin_repo = AsyncMock()
    plugin_repo.get_by_code_name.return_value = SimpleNamespace(
        id=uuid.uuid4(), code_name=plugin_code
    )
    plugin_repo.get_installation_status.return_value = PluginStatus.ACTIVE

    role_repo = AsyncMock()
    role_repo.get_user_permissions.return_value = [f"{plugin_code.split('-')[0]}:*"]

    captured: dict = {}
    session = AsyncMock()

    async def fake_execute(stmt, params=None):
        sql = str(stmt)
        res = MagicMock()
        if "information_schema.columns" in sql:
            res.all.return_value = columns
            return res
        if "SELECT * FROM" in sql:
            m = MagicMock()
            m.first.return_value = existing_row
            res.mappings.return_value = m
            return res
        if "SELECT COUNT(*) FROM" in sql:
            res.scalar.return_value = open_children_count
            return res
        if "UPDATE" in sql:
            captured["params"] = params or {}
            updated = {**existing_row, **(params or {})}
            updated.pop("rid", None)
            m = MagicMock()
            m.first.return_value = updated
            res.mappings.return_value = m
            return res
        return res

    session.execute = AsyncMock(side_effect=fake_execute)
    uc = PluginRecordsUseCase(
        plugin_repo=plugin_repo,
        manifest_parser=LocalManifestParser(),
        role_repo=role_repo,
        session=session,
    )
    return ctx, uc, captured


def test_all_9_official_plugins_have_valid_process_and_sla_manifests():
    validator = ManifestValidator()
    for code in OFFICIAL_9_PLUGINS:
        manifest_yaml = (PLUGINS_DIR / code / "manifest.yaml").read_text(
            encoding="utf-8"
        )
        ent = validator.validate_yaml_string(manifest_yaml)
        assert ent.process is not None, f"{code} thiếu khối process"
        assert len(ent.process.entities) > 0, f"{code} process.entities rỗng"
        assert ent.sla is not None, f"{code} thiếu khối sla"
        assert len(ent.sla.rules) > 0, f"{code} sla.rules rỗng"


@pytest.mark.asyncio
async def test_poka_yoke_asset_disposal_and_handover_guards():
    record_id = uuid.uuid4()
    asset_id = uuid.uuid4()
    approver_id = uuid.uuid4()

    # 1. Duyệt thanh lý thiếu inventory_report_ref → chặn
    ctx, uc, _ = _make_use_case(
        plugin_code="asset-module",
        columns=[
            ("id", "uuid"),
            ("asset_id", "uuid"),
            ("reason", "text"),
            ("inventory_report_ref", "character varying"),
            ("approved_by", "uuid"),
            ("status", "character varying"),
        ],
        existing_row={
            "id": record_id,
            "asset_id": asset_id,
            "reason": "Hết khấu hao, hỏng bo mạch",
            "inventory_report_ref": None,
            "approved_by": None,
            "status": "PENDING",
        },
        roles=["asset_admin"],
    )
    with pytest.raises(DSLInvalidParametersError, match="inventory_report_ref"):
        await uc.update_record(
            ctx,
            "asset-module",
            "asset_disposal_requests",
            str(record_id),
            {"status": "APPROVED", "approved_by": str(approver_id)},
        )

    # 2. Bàn giao (FULFILLED) thiếu người nhận (requester_name) hoặc assigned_asset_id → chặn
    ctx_req, uc_req, _ = _make_use_case(
        plugin_code="asset-module",
        columns=[
            ("id", "uuid"),
            ("requester_name", "character varying"),
            ("asset_type", "character varying"),
            ("assigned_asset_id", "uuid"),
            ("status", "character varying"),
        ],
        existing_row={
            "id": record_id,
            "requester_name": None,
            "asset_type": "Laptop",
            "assigned_asset_id": None,
            "status": "APPROVED",
        },
        roles=["asset_admin"],
    )
    with pytest.raises(DSLInvalidParametersError, match="requester_name"):
        await uc_req.update_record(
            ctx_req,
            "asset-module",
            "asset_requests",
            str(record_id),
            {"status": "FULFILLED", "assigned_asset_id": str(asset_id)},
        )

    # 3. Đủ người nhận và tài sản được gán với role asset_admin → cho phép bàn giao
    ok_res = await uc_req.update_record(
        ctx_req,
        "asset-module",
        "asset_requests",
        str(record_id),
        {
            "status": "FULFILLED",
            "requester_name": "Nguyễn Văn A",
            "assigned_asset_id": str(asset_id),
        },
    )
    assert ok_res["status"] == "FULFILLED"
    assert ok_res["requester_name"] == "Nguyễn Văn A"


@pytest.mark.asyncio
async def test_poka_yoke_document_publish_requires_so_van_ban_and_nguoi_ky():
    doc_id = uuid.uuid4()
    signer_id = uuid.uuid4()
    ctx, uc, _ = _make_use_case(
        plugin_code="document-module",
        columns=[
            ("id", "uuid"),
            ("so_van_ban", "character varying"),
            ("nguoi_ky", "uuid"),
            ("ngay_phat_hanh", "date"),
            ("file_url", "character varying"),
            ("status", "character varying"),
        ],
        existing_row={
            "id": doc_id,
            "so_van_ban": None,
            "nguoi_ky": None,
            "ngay_phat_hanh": None,
            "file_url": "https://wiki.proteus.local/files/qd-01.pdf",
            "status": "approved",
        },
        roles=["document_clerk"],
    )

    with pytest.raises(DSLInvalidParametersError, match="so_van_ban"):
        await uc.update_record(
            ctx,
            "document-module",
            "document_outgoing",
            str(doc_id),
            {"status": "published"},
        )

    published = await uc.update_record(
        ctx,
        "document-module",
        "document_outgoing",
        str(doc_id),
        {
            "status": "published",
            "so_van_ban": "123/QĐ-ICTU",
            "nguoi_ky": str(signer_id),
            "ngay_phat_hanh": "2026-12-03",
        },
    )
    assert published["status"] == "published"
    assert published["so_van_ban"] == "123/QĐ-ICTU"


@pytest.mark.asyncio
async def test_poka_yoke_meeting_complete_requires_minutes_and_cancel_requires_reason():
    booking_id = uuid.uuid4()
    ctx, uc, _ = _make_use_case(
        plugin_code="meeting-module",
        columns=[
            ("id", "uuid"),
            ("minutes_summary", "text"),
            ("cancel_reason", "text"),
            ("status", "character varying"),
        ],
        existing_row={
            "id": booking_id,
            "minutes_summary": None,
            "cancel_reason": None,
            "status": "IN_PROGRESS",
        },
        roles=["meeting_organizer"],
    )

    with pytest.raises(DSLInvalidParametersError, match="minutes_summary"):
        await uc.update_record(
            ctx,
            "meeting-module",
            "meeting_bookings",
            str(booking_id),
            {"status": "COMPLETED"},
        )

    with pytest.raises(DSLInvalidParametersError, match="cancel_reason"):
        await uc.update_record(
            ctx,
            "meeting-module",
            "meeting_bookings",
            str(booking_id),
            {"status": "CANCELLED"},
        )

    done = await uc.update_record(
        ctx,
        "meeting-module",
        "meeting_bookings",
        str(booking_id),
        {
            "status": "COMPLETED",
            "minutes_summary": "Thống nhất kế hoạch triển khai DX-OS quý I.",
        },
    )
    assert done["status"] == "COMPLETED"


@pytest.mark.asyncio
async def test_poka_yoke_project_close_blocks_missing_acceptance_report_and_open_tasks():
    project_id = uuid.uuid4()
    manager_id = uuid.uuid4()
    cols = [
        ("id", "uuid"),
        ("manager_id", "uuid"),
        ("acceptance_report_url", "character varying"),
        ("status", "character varying"),
    ]
    existing = {
        "id": project_id,
        "manager_id": manager_id,
        "acceptance_report_url": None,
        "status": "ACTIVE",
    }

    # 1. Thiếu acceptance_report_url → chặn
    ctx1, uc1, _ = _make_use_case(
        plugin_code="project-module",
        columns=cols,
        existing_row=existing,
        roles=["project_manager"],
        open_children_count=0,
    )
    with pytest.raises(DSLInvalidParametersError, match="acceptance_report_url"):
        await uc1.update_record(
            ctx1,
            "project-module",
            "project_projects",
            str(project_id),
            {"status": "COMPLETED"},
        )

    # 2. Đủ acceptance_report_url nhưng còn 2 task chưa DONE → chặn bởi no_open_children
    ctx2, uc2, _ = _make_use_case(
        plugin_code="project-module",
        columns=cols,
        existing_row=existing,
        roles=["project_manager"],
        open_children_count=2,
    )
    with pytest.raises(DSLInvalidParametersError, match="project_tasks"):
        await uc2.update_record(
            ctx2,
            "project-module",
            "project_projects",
            str(project_id),
            {
                "status": "COMPLETED",
                "acceptance_report_url": "https://wiki.proteus.local/doc/bbnt-01.pdf",
            },
        )

    # 3. Đủ acceptance_report_url và toàn bộ task đã DONE (open_children_count=0) → cho đóng dự án
    ctx3, uc3, _ = _make_use_case(
        plugin_code="project-module",
        columns=cols,
        existing_row=existing,
        roles=["project_manager"],
        open_children_count=0,
    )
    completed = await uc3.update_record(
        ctx3,
        "project-module",
        "project_projects",
        str(project_id),
        {
            "status": "COMPLETED",
            "acceptance_report_url": "https://wiki.proteus.local/doc/bbnt-01.pdf",
        },
    )
    assert completed["status"] == "COMPLETED"


def test_contract_verifier_catches_invalid_process_and_sla_contracts(tmp_path: Path):
    verifier = _load_verifier_module()
    plugin_dir = tmp_path / "custom-module"
    (plugin_dir / "db").mkdir(parents=True)
    (plugin_dir / "db" / "seed_data.sql").write_text(
        "CREATE TABLE IF NOT EXISTS custom_items ("
        "id UUID PRIMARY KEY, title VARCHAR(100), status VARCHAR(30));\n"
        "CREATE TABLE IF NOT EXISTS custom_tasks ("
        "id UUID PRIMARY KEY, item_id UUID, status VARCHAR(30));\n",
        encoding="utf-8",
    )
    (plugin_dir / "manifest.yaml").write_text(
        """
name: "custom-module"
display_name: "Custom"
version: "1.0.0"
description: "Test invalid process & sla contracts"
author: "ICTU"
license: "AGPL-3.0-or-later"
database:
  tables:
    - "custom_items"
    - "custom_tasks"
  seed_file: "db/seed_data.sql"
roles:
  - name: "custom_user"
    permissions: ["custom:items:write"]
ngsi:
  entities:
    - table: "custom_items"
      type: "CustomItem"
      attributes:
        - column: "title"
          target: "title"
process:
  entities:
    - table: "custom_items"
      status_field: "status"
      initial_state: "OPEN"
      states: ["OPEN", "CLOSED"]
      transitions:
        - from: "OPEN"
          to: "CLOSED"
          required_fields:
            - "nonexistent_col"
          guard:
            allowed_roles:
              - "ghost_role"
            no_open_children:
              - table: "missing_child_table"
                foreign_key: "item_id"
                closed_states: ["DONE"]
sla:
  rules:
    - table: "custom_items"
      response_hours: 12
      resolve_hours: 4
      escalate_to_role: "ghost_manager"
""".strip(),
        encoding="utf-8",
    )

    errs = verifier.verify_all_plugins(tmp_path)
    joined = "\n".join(errs)
    assert "nonexistent_col" in joined
    assert "ghost_role" in joined
    assert "missing_child_table" in joined
    assert "response_hours (12) không được lớn hơn resolve_hours (4)" in joined
    assert "ghost_manager" in joined
