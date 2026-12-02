# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Unit tests cho Epic 3 — Plugin Template, Manifest Process/SLA & Poka-Yoke (#900 - #904)."""

from __future__ import annotations

import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.adapters.external.local_manifest_parser import LocalManifestParser
from app.core.domain.entities import PluginStatus, TenantContext
from app.core.domain.exceptions import DSLInvalidParametersError
from app.core.use_cases.manifest_validator import ManifestValidator
from app.core.use_cases.plugin_action import PluginActionUseCase
from app.core.use_cases.plugin_records import PluginRecordsUseCase

REPO_ROOT = Path(__file__).resolve().parents[4]
PLUGINS_DIR = REPO_ROOT / "plugins"


def test_template_skeleton_and_it_helpdesk_pass_manifest_validator():
    validator = ManifestValidator()
    template_yaml = (PLUGINS_DIR / "_template" / "manifest.yaml").read_text(
        encoding="utf-8"
    )
    ent = validator.validate_yaml_string(template_yaml)
    assert ent.name == "template-module"
    assert ent.process is not None
    assert ent.sla is not None
    assert len(ent.sla.rules) == 2

    helpdesk_yaml = (PLUGINS_DIR / "it-helpdesk-module" / "manifest.yaml").read_text(
        encoding="utf-8"
    )
    hd = validator.validate_yaml_string(helpdesk_yaml)
    assert hd.version == "1.1.0"
    assert hd.process is not None
    assert hd.process.entities[0].table == "it_tickets"


def test_manifest_validator_rejects_invalid_process_and_sla_and_keeps_backward_compat():
    validator = ManifestValidator()

    # Manifest cũ không có process / sla vẫn hợp lệ 100%
    legacy_yaml = """
name: "legacy-module"
display_name: "Legacy"
version: "1.0.0"
description: "No process or sla"
author: "ICTU"
license: "AGPL-3.0-or-later"
compatibility:
  proteus_os_min_version: "1.0.0"
database:
  tables:
    - "legacy_items"
  seed_file: "db/seed_data.sql"
"""
    assert validator.validate_yaml_string(legacy_yaml).name == "legacy-module"

    # response_hours > resolve_hours và to state không tồn tại trong states → reject
    bad_yaml = """
name: "bad-module"
display_name: "Bad"
version: "1.0.0"
description: "Invalid process/sla"
author: "ICTU"
license: "AGPL-3.0-or-later"
compatibility:
  proteus_os_min_version: "1.0.0"
database:
  tables:
    - "bad_items"
  seed_file: "db/seed_data.sql"
process:
  entities:
    - table: "bad_items"
      states: ["OPEN", "CLOSED"]
      transitions:
        - from: "OPEN"
          to: "NON_EXISTENT"
sla:
  rules:
    - priority: "P1"
      response_hours: 10
      resolve_hours: 4
"""
    with pytest.raises(DSLInvalidParametersError):
        validator.validate_yaml_string(bad_yaml)


def test_verify_plugin_contracts_includes_template_and_helpdesk():
    import sys

    scripts_dir = str(REPO_ROOT / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    from verify_plugin_contracts import verify_all_plugins

    errors = verify_all_plugins(PLUGINS_DIR)
    assert errors == [], f"Plugin contract errors found: {errors}"


@pytest.mark.asyncio
async def test_poka_yoke_blocks_it_helpdesk_close_without_resolution():
    tenant_id = uuid.uuid4()
    ticket_id = uuid.uuid4()
    plugin_id = uuid.uuid4()
    ctx = TenantContext(
        tenant_id=tenant_id,
        user_id=uuid.uuid4(),
        roles=["tenant_admin"],
        full_name="Admin",
    )

    plugin_repo = AsyncMock()
    plugin_repo.get_by_code_name.return_value = SimpleNamespace(
        id=plugin_id, code_name="it-helpdesk-module"
    )
    plugin_repo.get_installation_status.return_value = PluginStatus.ACTIVE

    role_repo = AsyncMock()
    parser = LocalManifestParser()

    existing_ticket = {
        "id": ticket_id,
        "title": "Mất mạng LAN phòng 302",
        "status": "IN_PROGRESS",
        "resolution": None,
    }
    updated_ticket = {
        **existing_ticket,
        "status": "CLOSED",
        "resolution": "Đã bấm lại đầu cáp mạng và kiểm tra DHCP.",
    }

    session = AsyncMock()

    async def fake_execute(stmt, params=None):
        sql = str(stmt)
        res = MagicMock()
        if "information_schema.columns" in sql:
            res.all.return_value = [
                ("id", "uuid"),
                ("title", "character varying"),
                ("status", "character varying"),
                ("resolution", "text"),
                ("assignee_id", "uuid"),
            ]
            return res
        if "SELECT * FROM" in sql:
            m = MagicMock()
            m.first.return_value = existing_ticket
            res.mappings.return_value = m
            return res
        if "UPDATE" in sql:
            m = MagicMock()
            m.first.return_value = updated_ticket
            res.mappings.return_value = m
            return res
        return res

    session.execute = AsyncMock(side_effect=fake_execute)
    uc = PluginRecordsUseCase(
        plugin_repo=plugin_repo,
        manifest_parser=parser,
        role_repo=role_repo,
        session=session,
    )

    # 1. Đóng ticket thiếu resolution → Poka-Yoke chặn
    with pytest.raises(DSLInvalidParametersError, match="resolution"):
        await uc.update_record(
            ctx,
            "it-helpdesk-module",
            "it_tickets",
            str(ticket_id),
            {"status": "CLOSED"},
        )

    # 2. Đóng ticket với resolution rỗng/khoảng trắng → Poka-Yoke chặn
    with pytest.raises(DSLInvalidParametersError, match="resolution"):
        await uc.update_record(
            ctx,
            "it-helpdesk-module",
            "it_tickets",
            str(ticket_id),
            {"status": "CLOSED", "resolution": "   "},
        )

    # 3. Đóng ticket có resolution đầy đủ → cho phép cập nhật
    result = await uc.update_record(
        ctx,
        "it-helpdesk-module",
        "it_tickets",
        str(ticket_id),
        {
            "status": "CLOSED",
            "resolution": "Đã bấm lại đầu cáp mạng và kiểm tra DHCP.",
        },
    )
    assert result["status"] == "CLOSED"
    assert "DHCP" in result["resolution"]


@pytest.mark.asyncio
async def test_poka_yoke_blocks_plugin_action_missing_required_field():
    ctx = TenantContext(
        tenant_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        roles=["tenant_admin"],
        full_name="Admin",
    )
    plugin_repo = AsyncMock()
    plugin_repo.get_by_code_name.return_value = SimpleNamespace(
        id=uuid.uuid4(), code_name="it-helpdesk-module"
    )
    plugin_repo.get_installation_status.return_value = PluginStatus.ACTIVE
    n8n = AsyncMock()
    uc = PluginActionUseCase(
        plugin_repo=plugin_repo,
        manifest_parser=LocalManifestParser(),
        n8n_adapter=n8n,
        role_repo=AsyncMock(),
    )

    with pytest.raises(DSLInvalidParametersError, match="resolution"):
        await uc.execute(
            ctx,
            "it-helpdesk-module",
            "wf_ticket_feedback",
            {"ticket_id": str(uuid.uuid4()), "score": 5},
        )
    n8n.trigger_webhook.assert_not_awaited()
