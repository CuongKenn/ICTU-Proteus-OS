# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Unit tests cho One-Click Ecosystem Offboarding (Mục 4.2.1 & 10.5.2 DX-OS)."""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from app.adapters.external.mattermost_adapter import MattermostAdapter
from app.adapters.external.outline_adapter import OutlineAdapter
from app.core.domain.entities import TenantContext, UserEntity
from app.core.use_cases.user_offboarding import UserOffboardingUseCase


@pytest.mark.asyncio
async def test_one_click_offboarding_revokes_all_services_and_writes_audit_log():
    tenant_id = uuid.uuid4()
    actor_kid = uuid.uuid4()
    target_id = uuid.uuid4()
    target_kid = uuid.uuid4()

    actor_ctx = TenantContext(
        tenant_id=tenant_id,
        user_id=actor_kid,
        roles=["tenant_admin"],
        email="admin@ictu.vn",
        full_name="Admin",
    )
    target_user = UserEntity(
        id=target_id,
        tenant_id=tenant_id,
        keycloak_id=target_kid,
        email="staff@ictu.vn",
        full_name="Nhân viên A",
        roles=["user"],
        is_active=True,
    )

    user_repo = AsyncMock()
    user_repo.get.return_value = target_user
    audit_repo = AsyncMock()
    keycloak = AsyncMock()
    mattermost = AsyncMock()
    mattermost.deactivate_user_by_email.return_value = {
        "status": "revoked",
        "external_id": "mm-u-1",
        "detail": "Đã khóa Mattermost",
    }
    outline = AsyncMock()
    outline.suspend_user_by_email.return_value = {
        "status": "revoked",
        "external_id": "ol-u-1",
        "detail": "Đã đình chỉ Outline",
    }
    session = AsyncMock()

    use_case = UserOffboardingUseCase(
        user_repo=user_repo,
        audit_log_repo=audit_repo,
        keycloak_adapter=keycloak,
        mattermost_adapter=mattermost,
        outline_adapter=outline,
        session=session,
    )

    report = await use_case.execute(
        target_user_id=target_id,
        actor_context=actor_ctx,
        realm="proteus",
        reason="Nghỉ việc",
        ip_address="10.0.0.5",
    )

    assert report.database.status == "revoked"
    assert report.keycloak.status == "revoked"
    assert report.mattermost.status == "revoked"
    assert report.outline.status == "revoked"
    assert report.audit_logged is True

    keycloak.disable_user.assert_awaited_once_with(
        realm="proteus", user_id=str(target_kid)
    )
    keycloak.logout_user.assert_awaited_once_with(
        realm="proteus", user_id=str(target_kid)
    )
    mattermost.deactivate_user_by_email.assert_awaited_once_with("staff@ictu.vn")
    outline.suspend_user_by_email.assert_awaited_once_with("staff@ictu.vn")
    user_repo.deactivate.assert_awaited_once_with(user_id=target_id)
    audit_repo.insert_log.assert_awaited_once()
    assert audit_repo.insert_log.call_args.kwargs["action"] == "user.offboard.one_click"
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_one_click_offboarding_resilient_when_mattermost_and_outline_fail():
    tenant_id = uuid.uuid4()
    target_id = uuid.uuid4()
    actor_ctx = TenantContext(
        tenant_id=tenant_id,
        user_id=uuid.uuid4(),
        roles=["tenant_admin"],
        email="admin@ictu.vn",
        full_name="Admin",
    )
    target_user = UserEntity(
        id=target_id,
        tenant_id=tenant_id,
        keycloak_id=uuid.uuid4(),
        email="staff@ictu.vn",
        full_name="Staff",
        roles=["user"],
        is_active=True,
    )

    user_repo = AsyncMock()
    user_repo.get.return_value = target_user
    keycloak = AsyncMock()
    mattermost = AsyncMock()
    mattermost.deactivate_user_by_email.side_effect = RuntimeError("MM down")
    outline = AsyncMock()
    outline.suspend_user_by_email.side_effect = RuntimeError("Outline down")
    audit_repo = AsyncMock()
    session = AsyncMock()

    use_case = UserOffboardingUseCase(
        user_repo=user_repo,
        audit_log_repo=audit_repo,
        keycloak_adapter=keycloak,
        mattermost_adapter=mattermost,
        outline_adapter=outline,
        session=session,
    )

    report = await use_case.execute(
        target_user_id=target_id,
        actor_context=actor_ctx,
        realm="proteus",
    )

    assert report.database.status == "revoked"
    assert report.keycloak.status == "revoked"
    assert report.mattermost.status == "failed"
    assert report.outline.status == "failed"
    user_repo.deactivate.assert_awaited_once_with(user_id=target_id)


@pytest.mark.asyncio
async def test_mattermost_and_outline_user_revocation_adapters():
    def mm_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v4/users/search":
            return httpx.Response(200, json=[{"id": "mm-123", "email": "nv@ictu.vn"}])
        if request.url.path == "/api/v4/users/mm-123/sessions/revoke/all":
            return httpx.Response(200, json={"status": "OK"})
        if request.url.path == "/api/v4/users/mm-123" and request.method == "DELETE":
            return httpx.Response(200, json={"status": "OK"})
        return httpx.Response(404)

    mm_client = httpx.AsyncClient(transport=httpx.MockTransport(mm_handler))
    mm_adapter = MattermostAdapter(client=mm_client)
    mm_adapter.token = "test-token"
    mm_res = await mm_adapter.deactivate_user_by_email("nv@ictu.vn")
    assert mm_res["status"] == "revoked"
    assert mm_res["external_id"] == "mm-123"
    await mm_client.aclose()

    def outline_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/users.list":
            return httpx.Response(
                200, json={"data": [{"id": "ol-999", "email": "nv@ictu.vn"}]}
            )
        if request.url.path == "/api/users.suspend":
            return httpx.Response(
                200, json={"data": {"id": "ol-999", "isSuspended": True}}
            )
        return httpx.Response(404)

    ol_client = httpx.AsyncClient(transport=httpx.MockTransport(outline_handler))
    ol_adapter = OutlineAdapter(client=ol_client)
    ol_adapter.api_key = "ol-key"
    ol_res = await ol_adapter.suspend_user_by_email("nv@ictu.vn")
    assert ol_res["status"] == "revoked"
    assert ol_res["external_id"] == "ol-999"
    await ol_client.aclose()
