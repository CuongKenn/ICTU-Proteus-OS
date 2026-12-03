# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Unit tests cho Poka-Yoke Interactive UX (process + guard-preview) và Audit Log Explorer/Export."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.adapters.external.local_manifest_parser import LocalManifestParser
from app.core.domain.entities import PluginStatus, TenantContext
from app.core.use_cases.plugin_records import PluginRecordsUseCase
from app.entrypoints.dependencies import (
    get_current_tenant_context,
    get_plugin_records_use_case,
)
from app.infrastructure.database import get_db_readonly
from main import app


@pytest.mark.asyncio
async def test_get_plugin_process_endpoint_returns_state_machine_and_sla():
    ctx = TenantContext(
        tenant_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        roles=["tenant_admin"],
        full_name="Admin",
    )
    app.dependency_overrides[get_current_tenant_context] = lambda: ctx
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/api/v1/plugins/project-module/process")
            assert resp.status_code == 200
            data = resp.json()
            assert data["plugin"] == "project-module"
            assert data["process"] is not None
            proj_ent = next(
                e
                for e in data["process"]["entities"]
                if e["table"] == "project_projects"
            )
            complete_tr = next(
                t
                for t in proj_ent["transitions"]
                if t["from"] == "ACTIVE" and t["to"] == "COMPLETED"
            )
            assert "acceptance_report_url" in complete_tr["required_fields"]
            assert (
                complete_tr["guard"]["no_open_children"][0]["table"] == "project_tasks"
            )
            assert len(data["sla"]["rules"]) >= 1

            missing = await client.get("/api/v1/plugins/unknown-plugin-xyz/process")
            assert missing.status_code == 404
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_preview_transition_guard_endpoint_and_use_case():
    tenant_id = uuid.uuid4()
    project_id = uuid.uuid4()
    manager_id = uuid.uuid4()
    ctx = TenantContext(
        tenant_id=tenant_id,
        user_id=uuid.uuid4(),
        roles=["project_manager"],
        full_name="PM",
    )

    plugin_repo = AsyncMock()
    plugin_repo.get_by_code_name.return_value = SimpleNamespace(
        id=uuid.uuid4(), code_name="project-module"
    )
    plugin_repo.get_installation_status.return_value = PluginStatus.ACTIVE
    role_repo = AsyncMock()
    role_repo.get_user_permissions.return_value = ["project:*"]

    existing_row = {
        "id": project_id,
        "manager_id": manager_id,
        "acceptance_report_url": None,
        "status": "ACTIVE",
    }
    open_count_state = {"val": 2}

    session = AsyncMock()

    async def fake_execute(stmt, params=None):
        sql = str(stmt)
        res = MagicMock()
        if "information_schema.columns" in sql:
            res.all.return_value = [
                ("id", "uuid"),
                ("manager_id", "uuid"),
                ("acceptance_report_url", "character varying"),
                ("status", "character varying"),
            ]
            return res
        if "SELECT * FROM" in sql:
            m = MagicMock()
            m.first.return_value = existing_row
            res.mappings.return_value = m
            return res
        if "SELECT COUNT(*) FROM" in sql:
            res.scalar.return_value = open_count_state["val"]
            return res
        return res

    session.execute = AsyncMock(side_effect=fake_execute)
    uc = PluginRecordsUseCase(
        plugin_repo=plugin_repo,
        manifest_parser=LocalManifestParser(),
        role_repo=role_repo,
        session=session,
    )

    app.dependency_overrides[get_current_tenant_context] = lambda: ctx
    app.dependency_overrides[get_plugin_records_use_case] = lambda: uc
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get(
                f"/api/v1/plugins/project-module/records/project_projects/{project_id}/guard-preview",
                params={"target_state": "COMPLETED"},
            )
            assert resp.status_code == 200
            body = resp.json()
            assert body["can_transition"] is False
            assert body["missing_fields"] == ["acceptance_report_url"]
            assert body["open_children"][0]["open_count"] == 2
            assert set(body["valid_target_states"]) == {
                "ON_HOLD",
                "COMPLETED",
                "CANCELLED",
            }

            existing_row["acceptance_report_url"] = (
                "https://wiki.proteus.local/bbnt.pdf"
            )
            open_count_state["val"] = 0
            resp_ok = await client.get(
                f"/api/v1/plugins/project-module/records/project_projects/{project_id}/guard-preview",
                params={"target_state": "COMPLETED"},
            )
            assert resp_ok.status_code == 200
            assert resp_ok.json()["can_transition"] is True
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_audit_logs_list_and_export_sha256_endpoints():
    tenant_id = uuid.uuid4()
    actor_id = uuid.uuid4()
    log_id = uuid.uuid4()
    ctx = TenantContext(
        tenant_id=tenant_id,
        user_id=actor_id,
        roles=["tenant_admin"],
        full_name="Admin",
    )
    sample_row = {
        "id": log_id,
        "tenant_id": tenant_id,
        "user_id": actor_id,
        "actor_type": "admin",
        "action": "USER_ONE_CLICK_OFFBOARD",
        "resource_type": "user",
        "resource_id": uuid.uuid4(),
        "payload": {"reason": "Resigned"},
        "result": {"keycloak": "revoked"},
        "status": "success",
        "ip_address": "127.0.0.1",
        "created_at": datetime(2026, 12, 3, 8, 0, 0, tzinfo=UTC),
    }

    captured_params = []
    mock_session = AsyncMock()

    async def fake_execute(stmt, params=None):
        sql = str(stmt)
        captured_params.append((sql, dict(params or {})))
        res = MagicMock()
        if "SELECT COUNT(*)" in sql:
            res.scalar.return_value = 1
            return res
        m = MagicMock()
        m.all.return_value = [sample_row]
        res.mappings.return_value = m
        return res

    mock_session.execute = AsyncMock(side_effect=fake_execute)

    async def _override_db():
        yield mock_session

    app.dependency_overrides[get_current_tenant_context] = lambda: ctx
    app.dependency_overrides[get_db_readonly] = _override_db
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            list_resp = await client.get(
                "/api/v1/audit-logs",
                params={"action": "OFFBOARD", "status": "success"},
            )
            assert list_resp.status_code == 200
            list_data = list_resp.json()
            assert list_data["total"] == 1
            assert list_data["items"][0]["action"] == "USER_ONE_CLICK_OFFBOARD"
            assert any(p.get("action_like") == "%OFFBOARD%" for _, p in captured_params)

            env_resp = await client.get(
                "/api/v1/audit-logs/export",
                params={"format": "json", "envelope": "true"},
            )
            assert env_resp.status_code == 200
            env_data = env_resp.json()
            expected_sha = hashlib.sha256(
                env_data["content"].encode("utf-8")
            ).hexdigest()
            assert env_data["sha256"] == expected_sha
            parsed_content = json.loads(env_data["content"])
            assert parsed_content["record_count"] == 1

            csv_resp = await client.get(
                "/api/v1/audit-logs/export",
                params={"format": "csv", "envelope": "false"},
            )
            assert csv_resp.status_code == 200
            assert "X-Compliance-SHA256" in csv_resp.headers
            assert (
                hashlib.sha256(csv_resp.content).hexdigest()
                == csv_resp.headers["X-Compliance-SHA256"]
            )
            assert "USER_ONE_CLICK_OFFBOARD" in csv_resp.text
    finally:
        app.dependency_overrides.clear()
