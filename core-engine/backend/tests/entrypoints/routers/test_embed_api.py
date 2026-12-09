# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

import json
import uuid
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.domain.entities import TenantContext
from app.entrypoints.dependencies import (
    get_current_tenant_context,
    get_db_readonly,
    get_db_transactional,
    get_metabase_adapter,
    get_role_repo,
)
from app.infrastructure.config import settings
from main import app


@pytest.fixture
def mock_tenant_context():
    return TenantContext(
        tenant_id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
        user_id=uuid.UUID("22222222-2222-2222-2222-222222222222"),
        roles=["staff"],
        email="staff@example.com",
    )


@pytest.fixture
def mock_tenant_admin_context():
    return TenantContext(
        tenant_id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
        user_id=uuid.UUID("44444444-4444-4444-4444-444444444444"),
        roles=["tenant_admin"],
        email="tadmin@ictu.edu.vn",
    )


@pytest.fixture
def mock_admin_context():
    return TenantContext(
        tenant_id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
        user_id=uuid.UUID("33333333-3333-3333-3333-333333333333"),
        roles=["superadmin"],
        email="admin@example.com",
    )


@pytest.mark.asyncio
async def test_embed_metabase_success(mock_tenant_context, monkeypatch):
    monkeypatch.setattr(settings, "METABASE_SECRET_KEY", "supersecretkey")
    monkeypatch.setattr(settings, "METABASE_SITE_URL", "http://metabase.local")
    monkeypatch.setattr(settings, "METABASE_PUBLIC_URL", "http://metabase-public.local")

    mock_db = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [
        json.dumps({"metabase": ["42", "43"]})
    ]
    mock_db.execute.return_value = mock_result

    mock_role_repo = AsyncMock()
    mock_role_repo.get_user_permissions.return_value = ["analytics.view"]

    app.dependency_overrides[get_current_tenant_context] = lambda: mock_tenant_context
    app.dependency_overrides[get_role_repo] = lambda: mock_role_repo
    app.dependency_overrides[get_db_readonly] = lambda: mock_db

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.get(
                "/api/v1/embed/metabase/42",
                headers={"Authorization": "Bearer fake-token"},
            )

        assert res.status_code == 200
        data = res.json()
        assert "url" in data
        assert "http://metabase-public.local/embed/dashboard/" in data["url"]
        assert data["url"].endswith("#bordered=true&titled=true")
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_embed_metabase_foreign_dashboard_forbidden(
    mock_tenant_context, monkeypatch
):
    monkeypatch.setattr(settings, "METABASE_SECRET_KEY", "supersecretkey")
    monkeypatch.setattr(settings, "METABASE_SITE_URL", "http://metabase.local")

    mock_db = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [
        json.dumps({"metabase": ["42"]})
    ]
    mock_db.execute.return_value = mock_result

    mock_role_repo = AsyncMock()
    mock_role_repo.get_user_permissions.return_value = ["analytics.view"]

    app.dependency_overrides[get_current_tenant_context] = lambda: mock_tenant_context
    app.dependency_overrides[get_role_repo] = lambda: mock_role_repo
    app.dependency_overrides[get_db_readonly] = lambda: mock_db

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.get(
                "/api/v1/embed/metabase/999",
                headers={"Authorization": "Bearer fake-token"},
            )

        assert res.status_code == 403
        data = res.json()
        assert "không thuộc quyền sở hữu" in data["detail"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_embed_metabase_admin_bypass_ownership(mock_admin_context, monkeypatch):
    monkeypatch.setattr(settings, "METABASE_SECRET_KEY", "supersecretkey")
    monkeypatch.setattr(settings, "METABASE_SITE_URL", "http://metabase.local")

    mock_db = AsyncMock()
    mock_role_repo = AsyncMock()

    app.dependency_overrides[get_current_tenant_context] = lambda: mock_admin_context
    app.dependency_overrides[get_role_repo] = lambda: mock_role_repo
    app.dependency_overrides[get_db_readonly] = lambda: mock_db

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.get(
                "/api/v1/embed/metabase/999",
                headers={"Authorization": "Bearer fake-token"},
            )

        assert res.status_code == 200
        data = res.json()
        assert "http://metabase.local/embed/dashboard/" in data["url"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_list_metabase_dashboards_filters_garbage_ids(
    mock_tenant_context, monkeypatch
):
    monkeypatch.setattr(settings, "METABASE_SECRET_KEY", "supersecretkey")
    monkeypatch.setattr(settings, "METABASE_SITE_URL", "http://metabase.local")

    mock_db = AsyncMock()
    res_mock = MagicMock()
    res_mock.mappings.return_value.all.return_value = [
        {
            "config_override": {"metabase": ["skipped-metabase-dashboard", "0", "15"]},
            "code_name": "asset-module",
            "display_name": "Quản lý Tài sản",
        },
        {
            "config_override": {"metabase": ["skipped-metabase-dashboard"]},
            "code_name": "hr-module",
            "display_name": "HR Core",
        },
    ]
    mock_db.execute.return_value = res_mock

    mock_role_repo = AsyncMock()
    mock_role_repo.get_user_permissions.return_value = ["analytics.view"]

    app.dependency_overrides[get_current_tenant_context] = lambda: mock_tenant_context
    app.dependency_overrides[get_role_repo] = lambda: mock_role_repo
    app.dependency_overrides[get_db_readonly] = lambda: mock_db

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.get(
                "/api/v1/embed/metabase/dashboards",
                headers={"Authorization": "Bearer fake-token"},
            )

        assert res.status_code == 200
        data = res.json()
        assert data["configured"] is True
        assert data["dashboards"] == [
            {
                "dashboard_id": 15,
                "plugin_code": "asset-module",
                "plugin_name": "Quản lý Tài sản",
                "title": "Quản lý Tài sản — Tổng quan BI",
            }
        ]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_sync_metabase_dashboards_preserves_n8n_and_blocks_non_admin(
    mock_tenant_context, mock_tenant_admin_context, monkeypatch, tmp_path
):
    monkeypatch.setattr(settings, "METABASE_SECRET_KEY", "supersecretkey")
    monkeypatch.setattr(settings, "METABASE_SITE_URL", "http://metabase.local")

    # 1. Non-admin bị 403
    mock_db_ro = AsyncMock()
    mock_role_repo = AsyncMock()
    mock_role_repo.get_user_permissions.return_value = ["analytics.view"]
    app.dependency_overrides[get_current_tenant_context] = lambda: mock_tenant_context
    app.dependency_overrides[get_role_repo] = lambda: mock_role_repo
    app.dependency_overrides[get_db_transactional] = lambda: mock_db_ro
    app.dependency_overrides[get_metabase_adapter] = lambda: AsyncMock()

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.post(
                "/api/v1/embed/metabase/sync",
                headers={"Authorization": "Bearer fake-token"},
            )
        assert res.status_code == 403
    finally:
        app.dependency_overrides.clear()

    # 2. Admin sync plugin Studio chưa có dashboard JSON -> auto build & giữ nguyên n8n/keycloak
    studio_dir = tmp_path / "studio-contracts"
    studio_dir.mkdir(parents=True)
    (studio_dir / "manifest.yaml").write_text(
        "name: studio-contracts\ndisplay_name: Hợp đồng\nversion: 1.0.0\n",
        encoding="utf-8",
    )
    (studio_dir / "ui_schema.json").write_text(
        json.dumps(
            {
                "tabs": [
                    {
                        "id": "contracts",
                        "label": "Hợp đồng",
                        "table": "studio_contracts",
                        "columns": [
                            {"key": "title", "label": "Tên", "type": "text"},
                            {"key": "status", "label": "Trạng thái", "type": "status"},
                        ],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    tp_id = uuid.uuid4()
    executed_params: list[dict] = []

    async def fake_execute(sql, bind=None):
        s = str(sql)
        if "FROM tenant_plugins tp" in s:
            r = MagicMock()
            r.mappings.return_value.all.return_value = [
                {
                    "tp_id": tp_id,
                    "config_override": {
                        "n8n": ["wf-1"],
                        "keycloak": ["role-1"],
                        "metabase": ["skipped-metabase-dashboard"],
                    },
                    "code_name": "studio-contracts",
                    "display_name": "Hợp đồng",
                }
            ]
            return r
        if "UPDATE tenant_plugins" in s:
            executed_params.append(dict(bind or {}))
        return MagicMock()

    mock_db = AsyncMock()
    mock_db.execute.side_effect = fake_execute
    mb_adapter = MagicMock(import_dashboard=AsyncMock(return_value="88"))

    fake_parser = MagicMock()
    fake_parser.parse.return_value = MagicMock(
        dashboards=[], database=MagicMock(tables=[])
    )
    fake_parser.resolve_plugin_dir.return_value = studio_dir

    app.dependency_overrides[get_current_tenant_context] = (
        lambda: mock_tenant_admin_context
    )
    app.dependency_overrides[get_role_repo] = lambda: AsyncMock()
    app.dependency_overrides[get_db_transactional] = lambda: mock_db
    app.dependency_overrides[get_metabase_adapter] = lambda: mb_adapter

    try:
        with patch(
            "app.entrypoints.routers.embed.LocalManifestParser",
            return_value=fake_parser,
        ):
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as ac:
                res = await ac.post(
                    "/api/v1/embed/metabase/sync",
                    headers={"Authorization": "Bearer fake-token"},
                )

        assert res.status_code == 200
        body = res.json()
        assert len(body["synced"]) == 1
        assert body["synced"][0]["dashboard_id"] == 88
        assert len(executed_params) == 1
        saved_conf = json.loads(executed_params[0]["conf"])
        assert saved_conf["n8n"] == ["wf-1"]
        assert saved_conf["keycloak"] == ["role-1"]
        assert saved_conf["metabase"] == ["88"]
    finally:
        app.dependency_overrides.clear()
