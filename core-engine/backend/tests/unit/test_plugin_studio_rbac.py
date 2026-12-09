# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Unit tests kiểm tra RBAC cho AI Plugin Studio (chỉ Admin / Ban Giám đốc)."""

from __future__ import annotations

import uuid
from contextlib import contextmanager
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.domain.entities import TenantContext
from app.entrypoints.dependencies import (
    get_current_tenant_context,
    get_llm_port,
    get_role_repo,
)
from main import app

TENANT_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
USER_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")


@contextmanager
def _override_user(*, roles: list[str], permissions: list[str]):
    ctx = TenantContext(tenant_id=TENANT_ID, user_id=USER_ID, roles=roles)
    role_repo = AsyncMock()
    role_repo.get_user_permissions.return_value = permissions
    app.dependency_overrides[get_current_tenant_context] = lambda: ctx
    app.dependency_overrides[get_role_repo] = lambda: role_repo
    app.dependency_overrides[get_llm_port] = lambda: None
    try:
        yield
    finally:
        app.dependency_overrides.clear()


def _client():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


_PUBLISH_PAYLOAD = {
    "code_name": "demo-module",
    "display_name": "Demo Module",
    "description": "Test",
    "manifest_yaml": "name: demo-module\nversion: 1.0.0",
    "seed_sql": "CREATE TABLE IF NOT EXISTS demo_items (id UUID PRIMARY KEY);",
    "ui_schema": {"tabs": []},
    "reviewed": True,
}


@pytest.mark.asyncio
async def test_employee_is_blocked_403_on_all_studio_endpoints():
    with _override_user(roles=["staff"], permissions=["hr:leave_requests:read"]):
        async with _client() as client:
            r1 = await client.post(
                "/api/v1/plugins/synthesize",
                json={"prompt": "Tạo module quản lý kho"},
            )
            r2 = await client.post(
                "/api/v1/plugins/studio/synthesize",
                json={"prompt": "Tạo module quản lý kho"},
            )
            r3 = await client.post(
                "/api/v1/plugins/studio/publish",
                json=_PUBLISH_PAYLOAD,
            )
            r4 = await client.get("/api/v1/plugins/studio/demo-module/draft")
            r5 = await client.delete("/api/v1/plugins/studio/demo-module")

    for resp in (r1, r2, r3, r4, r5):
        assert resp.status_code == 403
        assert "Ban Giám đốc" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_plugins_install_only_cannot_access_studio_endpoints():
    with _override_user(roles=["it_support"], permissions=["plugins.install"]):
        async with _client() as client:
            r_syn = await client.post(
                "/api/v1/plugins/studio/synthesize",
                json={"prompt": "Tạo module mới"},
            )
            r_pub = await client.post(
                "/api/v1/plugins/studio/publish",
                json=_PUBLISH_PAYLOAD,
            )

    assert r_syn.status_code == 403
    assert r_pub.status_code == 403


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("roles", "permissions"),
    [
        (["general_manager"], ["*"]),
        (["tenant_admin"], []),
        (["architect"], ["plugins.studio"]),
    ],
)
async def test_director_admin_and_studio_role_can_synthesize_blueprint(
    roles: list[str], permissions: list[str]
):
    fake_bp = {
        "code_name": "demo-module",
        "display_name": "Demo Module",
        "description": "OK",
        "category": "Operations",
        "source_mode": "deterministic_fallback",
        "manifest_yaml": "name: demo-module",
        "seed_sql": "CREATE TABLE IF NOT EXISTS demo_items (id UUID PRIMARY KEY);",
        "ui_schema": {"tabs": []},
        "seed_rows": {},
        "workflows_preview": [],
    }
    with _override_user(roles=roles, permissions=permissions):
        with patch("app.ai.plugin_synthesizer.PluginSynthesizer") as synth_cls:
            synth_cls.return_value.synthesize_blueprint = AsyncMock(
                return_value=fake_bp
            )
            async with _client() as client:
                resp = await client.post(
                    "/api/v1/plugins/studio/synthesize",
                    json={"prompt": "Tạo module quản lý hợp đồng"},
                )

    assert resp.status_code == 200
    assert resp.json()["code_name"] == "demo-module"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("roles", "permissions"),
    [
        (["tenant_admin"], ["*"]),
        (["architect"], ["plugins.studio"]),
        (["staff"], ["hr:leave_requests:read"]),
    ],
)
async def test_non_director_is_blocked_403_on_delete_studio_plugin(
    roles: list[str], permissions: list[str]
):
    with _override_user(roles=roles, permissions=permissions):
        async with _client() as client:
            resp = await client.delete("/api/v1/plugins/studio/demo-module")

    assert resp.status_code == 403
    assert "Super Admin" in resp.json()["detail"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role",
    ["general_manager", "director", "giam_doc", "superadmin"],
)
async def test_director_and_superadmin_can_delete_studio_plugin(role: str):
    with _override_user(roles=[role], permissions=[]):
        with patch(
            "app.ai.studio_blueprint.delete_studio_plugin",
            new=AsyncMock(
                return_value={
                    "status": "deleted",
                    "code_name": "demo-module",
                    "message": "Đã xóa phân hệ.",
                }
            ),
        ):
            async with _client() as client:
                resp = await client.delete("/api/v1/plugins/studio/demo-module")

    assert resp.status_code == 200
    assert resp.json()["status"] == "deleted"
