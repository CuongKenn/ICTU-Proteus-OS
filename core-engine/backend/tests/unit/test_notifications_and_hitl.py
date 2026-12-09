# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Unit tests cho Persistent Notification Center & In-App HITL Approval (#937)."""

from __future__ import annotations

import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.adapters.repositories.notification_repo import is_notification_visible_to_user
from app.core.domain.entities import AICommandStatus, TenantContext
from app.core.use_cases.ai_command import AICommandDTO, AICommandUseCase
from app.entrypoints.dependencies import (
    get_ai_command_use_case,
    get_audit_log_repo,
    get_current_tenant_context,
    get_notification_repo,
    get_notification_repo_write,
    get_plugin_records_use_case,
)
from main import app


def test_migration_enforces_force_rls_on_notifications_and_sla_events():
    backend_root = Path(__file__).resolve().parents[2]
    mig_path = (
        backend_root
        / "migrations"
        / "versions"
        / "t4o5p6q7r8s0_add_notifications_and_sla_events.py"
    )
    assert mig_path.exists()
    content = mig_path.read_text(encoding="utf-8")
    for table in ("notifications", "sla_events"):
        assert f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;" in content
        assert f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;" in content
        assert f"tenant_isolation_policy_{table}" in content
        assert (
            "NULLIF(current_setting('app.current_tenant_id', true), '')::uuid"
            in content
        )
        assert "__system__" in content


def test_notification_visibility_filter_rules():
    uid = uuid.uuid4()
    other_uid = uuid.uuid4()

    assert is_notification_visible_to_user(
        {"user_id": str(uid), "target_role": None}, uid, ["user"]
    )
    assert not is_notification_visible_to_user(
        {"user_id": str(other_uid), "target_role": None}, uid, ["tenant_admin"]
    )
    assert is_notification_visible_to_user(
        {"user_id": None, "target_role": "hr_manager"}, uid, ["hr_manager"]
    )
    assert not is_notification_visible_to_user(
        {"user_id": None, "target_role": "hr_manager"}, uid, ["employee"]
    )
    assert is_notification_visible_to_user(
        {"user_id": None, "target_role": "hr_manager"}, uid, ["tenant_admin"]
    )


@pytest.mark.asyncio
async def test_ai_command_creates_persistent_notification_even_when_mattermost_fails():
    tenant_id = uuid.uuid4()
    user_id = uuid.uuid4()
    ctx = TenantContext(
        tenant_id=tenant_id,
        user_id=user_id,
        roles=["tenant_admin"],
        full_name="Admin",
    )

    plugin_repo = AsyncMock()
    plugin_repo.list_installed.return_value = ([], 0)
    ai_command_repo = AsyncMock()
    dsl_dry_run_repo = AsyncMock()
    role_repo = AsyncMock()
    mattermost_adapter = AsyncMock()
    mattermost_adapter.send_interactive_message.side_effect = RuntimeError(
        "Mattermost disabled in DX-Lite"
    )
    n8n_adapter = AsyncMock()
    notification_repo = AsyncMock()
    notification_repo.create_notification.return_value = {
        "id": str(uuid.uuid4()),
        "tenant_id": str(tenant_id),
        "category": "AI_APPROVAL",
        "action_status": "PENDING",
    }
    redis_client = AsyncMock()

    uc = AICommandUseCase(
        plugin_repo=plugin_repo,
        ai_command_repo=ai_command_repo,
        dsl_dry_run_repo=dsl_dry_run_repo,
        role_repo=role_repo,
        mattermost_adapter=mattermost_adapter,
        n8n_adapter=n8n_adapter,
        z3_adapter=SimpleNamespace(
            verify_action=AsyncMock(return_value={"verified": True})
        ),
        notification_repo=notification_repo,
        redis_client=redis_client,
    )
    uc.dry_run_engine = MagicMock()
    uc.dry_run_engine.execute_dry_run = AsyncMock(return_value={"preview": "Tạo user"})

    cmd = AICommandDTO(
        command_id=uuid.uuid4(),
        dsl_version="1.0",
        action="core.users.invite",
        effect="write",
        parameters={"email": "a@example.com"},
        approval_message="Mời nhân sự mới",
    )

    st, _msg, _dry = await uc.execute(cmd, ctx)
    assert st == AICommandStatus.PENDING_APPROVAL
    notification_repo.create_notification.assert_awaited_once()
    kwargs = notification_repo.create_notification.call_args.kwargs
    assert kwargs["category"] == "AI_APPROVAL"
    assert kwargs["action_type"] == "ai_command_approval"
    assert kwargs["action_status"] == "PENDING"
    assert kwargs["dedup_key"] == f"ai_cmd:{cmd.command_id}"
    redis_client.publish.assert_awaited_once()


@pytest.mark.asyncio
async def test_notifications_endpoints_and_in_app_hitl_actions():
    tenant_id = uuid.uuid4()
    user_id = uuid.uuid4()
    notif_ai_id = uuid.uuid4()
    notif_plugin_id = uuid.uuid4()
    cmd_id = uuid.uuid4()
    record_id = uuid.uuid4()

    ctx = TenantContext(
        tenant_id=tenant_id,
        user_id=user_id,
        roles=["tenant_admin"],
        full_name="Admin",
    )

    ai_notif = {
        "id": str(notif_ai_id),
        "tenant_id": str(tenant_id),
        "user_id": None,
        "target_role": "tenant_admin",
        "category": "AI_APPROVAL",
        "severity": "warning",
        "title": "Phê duyệt AI: core.users.invite",
        "message": "Mời user mới",
        "action_type": "ai_command_approval",
        "action_payload": {"command_id": str(cmd_id)},
        "action_status": "PENDING",
        "is_read": False,
    }
    plugin_notif = {
        "id": str(notif_plugin_id),
        "tenant_id": str(tenant_id),
        "user_id": None,
        "target_role": "hr_manager",
        "category": "PLUGIN_APPROVAL",
        "severity": "warning",
        "title": "Duyệt đơn nghỉ",
        "message": "Đơn nghỉ phép 2 ngày",
        "action_type": "plugin_record_approval",
        "action_payload": {
            "plugin_code": "hr-module",
            "table": "hr_leave_requests",
            "record_id": str(record_id),
            "approve_status": "APPROVED",
            "reject_status": "REJECTED",
            "reject_reason_field": "reviewer_note",
        },
        "action_status": "PENDING",
        "is_read": False,
    }

    fake_repo = AsyncMock()
    fake_repo.list_for_user.return_value = [ai_notif, plugin_notif]
    fake_repo.count_unread.return_value = 2
    fake_repo.count_pending_actions.return_value = 2
    fake_repo.mark_read.return_value = True
    fake_repo.mark_all_read.return_value = 2

    async def fake_get_by_id(_tid, nid):
        if str(nid) == str(notif_ai_id):
            return dict(ai_notif)
        if str(nid) == str(notif_plugin_id):
            return dict(plugin_notif)
        return None

    async def fake_update_action_status(_tid, nid, status_val, _uid):
        base = dict(ai_notif if str(nid) == str(notif_ai_id) else plugin_notif)
        base["action_status"] = status_val
        base["is_read"] = True
        return base

    fake_repo.get_by_id.side_effect = fake_get_by_id
    fake_repo.update_action_status.side_effect = fake_update_action_status

    fake_ai_uc = AsyncMock()
    fake_ai_uc.process_approval.return_value = "approved"

    fake_records_uc = AsyncMock()
    fake_records_uc.update_record.return_value = {
        "id": str(record_id),
        "status": "REJECTED",
    }
    fake_audit_repo = AsyncMock()

    app.dependency_overrides[get_current_tenant_context] = lambda: ctx
    app.dependency_overrides[get_notification_repo] = lambda: fake_repo
    app.dependency_overrides[get_notification_repo_write] = lambda: fake_repo
    app.dependency_overrides[get_ai_command_use_case] = lambda: fake_ai_uc
    app.dependency_overrides[get_plugin_records_use_case] = lambda: fake_records_uc
    app.dependency_overrides[get_audit_log_repo] = lambda: fake_audit_repo

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            res_list = await client.get("/api/v1/notifications")
            assert res_list.status_code == 200
            data = res_list.json()
            assert data["unread_count"] == 2
            assert data["pending_count"] == 2
            assert len(data["items"]) == 2

            res_read = await client.patch(f"/api/v1/notifications/{notif_ai_id}/read")
            assert res_read.status_code == 200
            assert res_read.json()["is_read"] is True

            res_read_all = await client.post("/api/v1/notifications/read-all")
            assert res_read_all.status_code == 200
            assert res_read_all.json()["marked_count"] == 2

            res_act_ai = await client.post(
                f"/api/v1/notifications/{notif_ai_id}/action",
                json={"decision": "approve"},
            )
            assert res_act_ai.status_code == 200
            assert res_act_ai.json()["status"] == "approved"
            assert res_act_ai.json()["notification"]["action_status"] == "APPROVED"
            fake_ai_uc.process_approval.assert_awaited_once_with(
                str(cmd_id),
                str(user_id),
                "approve",
                approver_roles=ctx.roles,
                approver_email=ctx.email,
                reject_reason=None,
            )

            res_act_plugin = await client.post(
                f"/api/v1/notifications/{notif_plugin_id}/action",
                json={"decision": "reject", "reason": "Thiếu bàn giao"},
            )
            assert res_act_plugin.status_code == 200
            assert res_act_plugin.json()["status"] == "rejected"
            fake_records_uc.update_record.assert_awaited_once_with(
                ctx=ctx,
                plugin_code="hr-module",
                table="hr_leave_requests",
                record_id=str(record_id),
                data={"status": "REJECTED", "reviewer_note": "Thiếu bàn giao"},
            )

            res_ai_direct = await client.post(f"/api/v1/ai/commands/{cmd_id}/approve")
            assert res_ai_direct.status_code == 200
            assert res_ai_direct.json()["status"] == "approved"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_notification_resolve_effective_roles_grants_wildcard_director_access():
    from unittest.mock import patch

    from app.adapters.repositories.notification_repo import (
        SQLAlchemyNotificationRepository,
    )

    tenant_id = uuid.uuid4()
    director_id = uuid.uuid4()
    staff_id = uuid.uuid4()

    repo = SQLAlchemyNotificationRepository(session=AsyncMock())

    with (
        patch(
            "app.adapters.repositories.user_repo.SQLAlchemyUserRepository.get_by_keycloak_id",
            new=AsyncMock(
                return_value=SimpleNamespace(
                    id=director_id,
                    tenant_id=tenant_id,
                    is_active=True,
                    roles=["general_manager"],
                )
            ),
        ),
        patch(
            "app.adapters.repositories.role_repo.RoleRepository.get_user_permissions",
            new=AsyncMock(return_value=["*"]),
        ),
    ):
        director_roles = await repo.resolve_effective_roles(
            tenant_id, director_id, ["user"]
        )
    assert "general_manager" in director_roles
    assert "tenant_admin" in director_roles
    assert is_notification_visible_to_user(
        {"user_id": None, "target_role": "tenant_admin"},
        director_id,
        director_roles,
    )

    with (
        patch(
            "app.adapters.repositories.user_repo.SQLAlchemyUserRepository.get_by_keycloak_id",
            new=AsyncMock(
                return_value=SimpleNamespace(
                    id=staff_id,
                    tenant_id=tenant_id,
                    is_active=True,
                    roles=["staff"],
                )
            ),
        ),
        patch(
            "app.adapters.repositories.role_repo.RoleRepository.get_user_permissions",
            new=AsyncMock(return_value=["hr:leave_requests:read"]),
        ),
    ):
        staff_roles = await repo.resolve_effective_roles(tenant_id, staff_id, ["user"])
    assert "tenant_admin" not in staff_roles
    assert not is_notification_visible_to_user(
        {"user_id": None, "target_role": "tenant_admin"},
        staff_id,
        staff_roles,
    )


@pytest.mark.asyncio
async def test_notifications_action_returns_reason_on_403_and_502_on_n8n_error():
    from app.adapters.external.n8n_adapter import N8nAdapterError

    tenant_id = uuid.uuid4()
    user_id = uuid.uuid4()
    notif_id = uuid.uuid4()
    cmd_id = uuid.uuid4()

    ctx = TenantContext(
        tenant_id=tenant_id,
        user_id=user_id,
        roles=["general_manager"],
        email="giamdoc@example.com",
        full_name="Giám đốc",
    )
    ai_notif = {
        "id": str(notif_id),
        "tenant_id": str(tenant_id),
        "user_id": None,
        "target_role": "tenant_admin",
        "category": "AI_APPROVAL",
        "action_type": "ai_command_approval",
        "action_payload": {"command_id": str(cmd_id)},
        "action_status": "PENDING",
        "is_read": False,
    }
    fake_repo = AsyncMock()
    fake_repo.get_by_id.return_value = ai_notif
    fake_repo.resolve_effective_roles.return_value = ["general_manager", "tenant_admin"]

    fake_ai_uc = AsyncMock()
    fake_ai_uc.process_approval.return_value = "denied"
    fake_ai_uc._last_approval_error = "không được tự duyệt lệnh của chính mình"

    app.dependency_overrides[get_current_tenant_context] = lambda: ctx
    app.dependency_overrides[get_notification_repo_write] = lambda: fake_repo
    app.dependency_overrides[get_ai_command_use_case] = lambda: fake_ai_uc
    app.dependency_overrides[get_plugin_records_use_case] = lambda: AsyncMock()
    app.dependency_overrides[get_audit_log_repo] = lambda: AsyncMock()

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            res_403 = await client.post(
                f"/api/v1/notifications/{notif_id}/action",
                json={"decision": "approve"},
            )
            assert res_403.status_code == 403
            assert "không được tự duyệt" in res_403.json()["detail"]

            fake_ai_uc.process_approval.side_effect = ValueError(
                "Email 'trung@company.local' đã được sử dụng bởi nhân viên khác."
            )
            res_400 = await client.post(
                f"/api/v1/notifications/{notif_id}/action",
                json={"decision": "approve"},
            )
            assert res_400.status_code == 400
            assert "Không thể thực thi yêu cầu phê duyệt" in res_400.json()["detail"]
            assert "trung@company.local" in res_400.json()["detail"]

            fake_ai_uc.process_approval.side_effect = N8nAdapterError(
                "HTTP 404 webhook not registered"
            )
            res_502 = await client.post(
                f"/api/v1/notifications/{notif_id}/action",
                json={"decision": "approve"},
            )
            assert res_502.status_code == 502
            assert "thực thi workflow thất bại" in res_502.json()["detail"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_process_approval_director_roles_wildcard_and_multi_segment(tmp_path):
    from app.adapters.external.local_manifest_parser import LocalManifestParser

    official_dir = tmp_path / "official"
    runtime_dir = tmp_path / "runtime"
    official_dir.mkdir()
    runtime_dir.mkdir()
    parser = LocalManifestParser()
    parser._plugins_dir = official_dir
    parser._runtime_plugins_dir = runtime_dir

    plugin_dir = runtime_dir / "training-internal-module"
    plugin_dir.mkdir()
    (plugin_dir / "manifest.yaml").write_text(
        """
name: "training-internal-module"
display_name: "Đào tạo Nội bộ"
version: "1.0.0"
description: "Đào tạo"
author: "Proteus AI"
license: "AGPL-3.0-or-later"
category: "Operations"
compatibility:
  proteus_os_min_version: "1.0.0"
workflows:
  - id: "wf_training_internal_enrollments_create"
    file: "workflows/enrollments_create.json"
    name: "Tạo đăng ký"
    trigger: "webhook"
""".strip() + "\n",
        encoding="utf-8",
    )
    wf_dir = plugin_dir / "workflows"
    wf_dir.mkdir()
    (wf_dir / "enrollments_create.json").write_text(
        '{"nodes": [{"type": "n8n-nodes-base.webhook", "parameters": {"path": "training-enroll"}}]}',
        encoding="utf-8",
    )

    tenant_id = uuid.uuid4()
    requester_id = uuid.uuid4()
    approver_id = uuid.uuid4()
    cmd_id = uuid.uuid4()

    ai_repo = AsyncMock()
    ai_repo.update_command_approval.return_value = 1
    role_repo = AsyncMock()
    user_repo = AsyncMock()
    n8n_adapter = AsyncMock()
    n8n_adapter.trigger_webhook.return_value = {"ok": True}

    uc = AICommandUseCase(
        plugin_repo=AsyncMock(),
        ai_command_repo=ai_repo,
        dsl_dry_run_repo=AsyncMock(),
        role_repo=role_repo,
        mattermost_adapter=AsyncMock(),
        n8n_adapter=n8n_adapter,
        manifest_parser=parser,
        user_repo=user_repo,
    )
    uc.mattermost_adapter.get_user_by_id = AsyncMock(return_value=None)

    base_cmd = {
        "id": cmd_id,
        "tenant_id": tenant_id,
        "issued_by_user_id": requester_id,
        "status": "PENDING_APPROVAL",
        "effect": "write",
        "action": "training.wf_training_internal_enrollments_create",
        "parameters": {"name": "Nguyễn Thành Trung"},
        "approved_by_user_id": None,
    }

    # 1. Giám đốc chỉ có role JWT tenant_admin (approver.roles rỗng trong DB)
    ai_repo.get_command_by_id.return_value = dict(base_cmd)
    user_repo.get_by_keycloak_id = AsyncMock(
        return_value=SimpleNamespace(
            id=approver_id, tenant_id=tenant_id, roles=[], is_active=True
        )
    )
    role_repo.get_user_permissions.return_value = []
    assert (
        await uc.process_approval(
            str(cmd_id),
            str(approver_id),
            "approve",
            approver_roles=["tenant_admin"],
        )
        == "approved"
    )

    # 2. Giám đốc mang role DB general_manager với quyền wildcard ["*"]
    ai_repo.get_command_by_id.return_value = dict(base_cmd)
    user_repo.get_by_keycloak_id = AsyncMock(
        return_value=SimpleNamespace(
            id=approver_id,
            tenant_id=tenant_id,
            roles=["general_manager"],
            is_active=True,
        )
    )
    role_repo.get_user_permissions.return_value = ["*"]
    assert (
        await uc.process_approval(str(cmd_id), str(approver_id), "approve")
        == "approved"
    )

    # 3. Quản lý phân hệ multi-segment (training_internal:*:write) duyệt lệnh training.*
    ai_repo.get_command_by_id.return_value = dict(base_cmd)
    role_repo.get_user_permissions.return_value = ["training_internal:*:write"]
    assert (
        await uc.process_approval(str(cmd_id), str(approver_id), "approve")
        == "approved"
    )

    # 4. Người tự duyệt vẫn bị chặn và lưu _last_approval_error rõ ràng
    ai_repo.get_command_by_id.return_value = {
        **base_cmd,
        "issued_by_user_id": approver_id,
    }
    assert (
        await uc.process_approval(
            str(cmd_id),
            str(approver_id),
            "approve",
            approver_roles=["tenant_admin"],
        )
        == "denied"
    )
    assert uc._last_approval_error == "không được tự duyệt lệnh của chính mình"


@pytest.mark.asyncio
async def test_get_current_tenant_context_merges_db_roles():
    from unittest.mock import patch

    from fastapi.security import HTTPAuthorizationCredentials

    from app.core.domain.entities import UserEntity
    from app.entrypoints.dependencies import get_current_tenant_context

    tenant_id = uuid.uuid4()
    user_sub = uuid.uuid4()
    mock_kc = AsyncMock()
    mock_kc.verify_and_decode_token = AsyncMock(
        return_value={
            "tenant_id": str(tenant_id),
            "sub": str(user_sub),
            "realm_access": {"roles": ["user", "uma_authorization"]},
            "email": "giamdoc@example.com",
            "name": "Giám Đốc",
        }
    )
    db_user = UserEntity(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        keycloak_id=user_sub,
        email="giamdoc@example.com",
        full_name="Giám Đốc",
        roles=["general_manager", "user"],
        is_active=True,
    )
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials="tok")
    with (
        patch("app.infrastructure.database.set_session_tenant", new=AsyncMock()),
        patch(
            "app.entrypoints.dependencies.SQLAlchemyUserRepository.get_by_keycloak_id",
            new=AsyncMock(return_value=db_user),
        ),
    ):
        ctx = await get_current_tenant_context(
            creds, keycloak_adapter=mock_kc, db=AsyncMock()
        )
    assert ctx.roles == ["user", "uma_authorization", "general_manager"]


@pytest.mark.asyncio
async def test_rich_ai_approval_payload_and_two_way_requester_feedback():
    tenant_id = uuid.uuid4()
    requester_id = uuid.uuid4()
    requester_kc_id = uuid.uuid4()
    approver_id = uuid.uuid4()
    cmd_id = uuid.uuid4()

    ctx = TenantContext(
        tenant_id=tenant_id,
        user_id=requester_kc_id,
        roles=["hr_manager"],
        email="haluu@ictu.edu.vn",
        full_name="Hà Lưu",
    )

    plugin_repo = AsyncMock()
    plugin_repo.list_installed.return_value = ([], 0)
    ai_command_repo = AsyncMock()
    ai_command_repo.update_command_approval.return_value = 1
    role_repo = AsyncMock()
    role_repo.get_user_permissions.return_value = ["core:users:invite"]
    user_repo = AsyncMock()
    notification_repo = AsyncMock()
    notification_repo.create_notification.return_value = {
        "id": str(uuid.uuid4()),
        "tenant_id": str(tenant_id),
        "category": "AI_APPROVAL",
        "action_status": "PENDING",
    }
    notification_repo.sync_ai_command_status.return_value = [
        {
            "id": str(uuid.uuid4()),
            "tenant_id": str(tenant_id),
            "user_id": None,
            "target_role": "tenant_admin",
            "action_status": "REJECTED",
        }
    ]
    redis_client = AsyncMock()

    uc = AICommandUseCase(
        plugin_repo=plugin_repo,
        ai_command_repo=ai_command_repo,
        dsl_dry_run_repo=AsyncMock(),
        role_repo=role_repo,
        mattermost_adapter=AsyncMock(),
        n8n_adapter=AsyncMock(),
        user_repo=user_repo,
        z3_adapter=SimpleNamespace(
            verify_action=AsyncMock(return_value={"verified": True})
        ),
        notification_repo=notification_repo,
        redis_client=redis_client,
    )
    uc.dry_run_engine = MagicMock()
    uc.dry_run_engine.execute_dry_run = AsyncMock(
        return_value={"preview": "Không thể thực hiện dry run"}
    )

    cmd = AICommandDTO(
        command_id=cmd_id,
        dsl_version="1.0",
        action="core.users.invite",
        effect="write",
        parameters={
            "raw_input": "Mời nhân sự Nguyễn Thành Trung",
            "email": "trung@ictu.edu.vn",
            "secret": "should-not-leak",
        },
        approval_message=None,
    )
    await uc.execute(cmd, ctx)

    create_kwargs = notification_repo.create_notification.call_args.kwargs
    payload = create_kwargs["action_payload"]
    assert payload["issued_by_name"] == "Hà Lưu"
    assert payload["issued_by_email"] == "haluu@ictu.edu.vn"
    assert payload["plugin_code"] == "core"
    assert payload["href"] == "/ai"
    assert payload["raw_input"] == "Mời nhân sự Nguyễn Thành Trung"
    assert payload["parameters"] == {"email": "trung@ictu.edu.vn"}
    assert "secret" not in payload["parameters"]
    assert create_kwargs["message"] == "Mời nhân sự Nguyễn Thành Trung"

    # Reject có lý do -> đồng bộ approval + gửi thông báo cá nhân AI_RESULT về người gửi
    notification_repo.create_notification.reset_mock()
    ai_command_repo.get_command_by_id.return_value = {
        "id": cmd_id,
        "tenant_id": tenant_id,
        "issued_by_user_id": requester_id,
        "status": "PENDING_APPROVAL",
        "effect": "write",
        "action": "core.users.invite",
        "parameters": {"email": "trung@ictu.edu.vn"},
        "approved_by_user_id": None,
    }
    user_repo.get_by_keycloak_id = AsyncMock(
        return_value=SimpleNamespace(
            id=approver_id,
            tenant_id=tenant_id,
            roles=["tenant_admin"],
            full_name="Giám Đốc",
            email="gd@ictu.edu.vn",
            is_active=True,
        )
    )
    user_repo.get = AsyncMock(
        return_value=SimpleNamespace(
            id=requester_id,
            keycloak_id=requester_kc_id,
            tenant_id=tenant_id,
            is_active=True,
        )
    )

    outcome = await uc.process_approval(
        str(cmd_id),
        str(approver_id),
        "reject",
        approver_roles=["tenant_admin"],
        reject_reason="Thiếu thông tin phòng ban",
    )
    assert outcome == "rejected"
    sync_kwargs = notification_repo.sync_ai_command_status.call_args.kwargs
    assert sync_kwargs["action_status"] == "REJECTED"
    assert sync_kwargs["payload_patch"] == {
        "acted_by_name": "Giám Đốc",
        "reject_reason": "Thiếu thông tin phòng ban",
    }
    res_kwargs = notification_repo.create_notification.call_args.kwargs
    assert res_kwargs["category"] == "AI_RESULT"
    assert res_kwargs["user_id"] == requester_kc_id
    assert "Thiếu thông tin phòng ban" in res_kwargs["message"]
    assert res_kwargs["action_payload"]["reject_reason"] == "Thiếu thông tin phòng ban"


def test_notification_visibility_supports_extra_user_ids():
    jwt_uid = uuid.uuid4()
    internal_uid = uuid.uuid4()
    assert is_notification_visible_to_user(
        {"user_id": str(internal_uid), "target_role": None},
        jwt_uid,
        ["user"],
        extra_user_ids=[internal_uid],
    )
    assert not is_notification_visible_to_user(
        {"user_id": str(uuid.uuid4()), "target_role": None},
        jwt_uid,
        ["tenant_admin"],
        extra_user_ids=[internal_uid],
    )


@pytest.mark.asyncio
async def test_expired_ai_command_syncs_expired_notification():
    from datetime import UTC, datetime, timedelta

    tenant_id = uuid.uuid4()
    cmd_id = uuid.uuid4()
    requester_id = uuid.uuid4()

    ai_repo = AsyncMock()
    ai_repo.get_command_by_id.return_value = {
        "id": cmd_id,
        "tenant_id": tenant_id,
        "issued_by_user_id": requester_id,
        "status": "PENDING_APPROVAL",
        "effect": "write",
        "action": "hr.leave_requests.approve",
        "approval_deadline": datetime.now(UTC) - timedelta(minutes=5),
    }
    notif_repo = AsyncMock()
    notif_repo.sync_ai_command_status.return_value = []
    notif_repo.create_notification.return_value = {"id": str(uuid.uuid4())}

    uc = AICommandUseCase(
        plugin_repo=AsyncMock(),
        ai_command_repo=ai_repo,
        dsl_dry_run_repo=AsyncMock(),
        role_repo=AsyncMock(),
        mattermost_adapter=AsyncMock(),
        n8n_adapter=AsyncMock(),
        notification_repo=notif_repo,
    )
    outcome = await uc.process_approval(str(cmd_id), str(uuid.uuid4()), "approve")
    assert outcome == "invalid"
    assert (
        notif_repo.sync_ai_command_status.call_args.kwargs["action_status"] == "EXPIRED"
    )
    assert notif_repo.create_notification.call_args.kwargs["action_status"] == "EXPIRED"


@pytest.mark.asyncio
async def test_ai_approval_routes_to_plugin_manager_and_admin_visibility(tmp_path):
    from unittest.mock import patch

    from app.adapters.external.local_manifest_parser import LocalManifestParser
    from app.adapters.repositories.notification_repo import (
        SQLAlchemyNotificationRepository,
    )
    from app.core.domain.entities import PluginStatus

    official_dir = tmp_path / "official"
    runtime_dir = tmp_path / "runtime"
    official_dir.mkdir()
    runtime_dir.mkdir()
    parser = LocalManifestParser()
    parser._plugins_dir = official_dir
    parser._runtime_plugins_dir = runtime_dir

    plugin_dir = runtime_dir / "training-internal-module"
    plugin_dir.mkdir()
    (plugin_dir / "manifest.yaml").write_text(
        """
name: "training-internal-module"
display_name: "Đào tạo Nội bộ"
version: "1.0.0"
description: "Đào tạo"
author: "Proteus AI"
license: "AGPL-3.0-or-later"
category: "Operations"
compatibility:
  proteus_os_min_version: "1.0.0"
workflows:
  - id: "wf_training_internal_enrollments_create"
    file: "workflows/enrollments_create.json"
    name: "Tạo đăng ký"
    trigger: "webhook"
roles:
  - name: "training_internal_manager"
    permissions: ["training_internal:*:read", "training_internal:*:write", "training_internal:*:approve"]
  - name: "training_internal_viewer"
    permissions: ["training_internal:*:read"]
""".strip() + "\n",
        encoding="utf-8",
    )

    tenant_id = uuid.uuid4()
    requester_id = uuid.uuid4()
    plugin_repo = AsyncMock()
    plugin_repo.get_tenant_plugin_status_by_code.return_value = PluginStatus.ACTIVE
    role_repo = AsyncMock()
    role_repo.get_user_permissions.return_value = ["training_internal:*:write"]
    notif_repo = AsyncMock()
    notif_repo.create_notification.return_value = {"id": str(uuid.uuid4())}

    uc = AICommandUseCase(
        plugin_repo=plugin_repo,
        ai_command_repo=AsyncMock(),
        dsl_dry_run_repo=AsyncMock(),
        role_repo=role_repo,
        mattermost_adapter=AsyncMock(),
        n8n_adapter=AsyncMock(),
        manifest_parser=parser,
        z3_adapter=SimpleNamespace(
            verify_action=AsyncMock(return_value={"verified": True})
        ),
        notification_repo=notif_repo,
    )
    uc.dry_run_engine = MagicMock()
    uc.dry_run_engine.execute_dry_run = AsyncMock(return_value={"preview": "OK"})

    assert uc._resolve_approval_target_role("core.users.invite") == "tenant_admin"

    cmd = AICommandDTO(
        command_id=uuid.uuid4(),
        dsl_version="1.0",
        action="training.wf_training_internal_enrollments_create",
        effect="write",
        parameters={"raw_input": "Thêm học viên"},
    )
    ctx = TenantContext(
        tenant_id=tenant_id,
        user_id=requester_id,
        roles=["hr_viewer"],
        full_name="Tester",
    )
    st, _msg, _dry = await uc.execute(cmd, ctx)
    assert st == AICommandStatus.PENDING_APPROVAL

    notif_kwargs = notif_repo.create_notification.call_args.kwargs
    assert notif_kwargs["target_role"] == "training_internal_manager"
    sample_notif = {
        "user_id": None,
        "target_role": notif_kwargs["target_role"],
    }

    assert is_notification_visible_to_user(
        sample_notif, uuid.uuid4(), ["training_internal_manager"]
    )
    assert is_notification_visible_to_user(sample_notif, uuid.uuid4(), ["tenant_admin"])
    assert not is_notification_visible_to_user(
        sample_notif, uuid.uuid4(), ["training_internal_viewer"]
    )
    assert not is_notification_visible_to_user(
        sample_notif, uuid.uuid4(), ["crm_manager"]
    )

    # Role tùy biến mang quyền :approve/:write cũng nhìn thấy thông báo phân hệ, :read thì không
    repo = SQLAlchemyNotificationRepository(session=AsyncMock())
    lead_id = uuid.uuid4()
    viewer_id = uuid.uuid4()

    with (
        patch(
            "app.adapters.repositories.user_repo.SQLAlchemyUserRepository.get_by_keycloak_id",
            new=AsyncMock(
                return_value=SimpleNamespace(
                    id=lead_id,
                    tenant_id=tenant_id,
                    is_active=True,
                    roles=["training_lead"],
                )
            ),
        ),
        patch(
            "app.adapters.repositories.role_repo.RoleRepository.get_user_permissions",
            new=AsyncMock(return_value=["training_internal:*:approve"]),
        ),
    ):
        lead_roles = await repo.resolve_effective_roles(tenant_id, lead_id, ["user"])
    assert "training_internal_manager" in lead_roles
    assert is_notification_visible_to_user(sample_notif, lead_id, lead_roles)

    with (
        patch(
            "app.adapters.repositories.user_repo.SQLAlchemyUserRepository.get_by_keycloak_id",
            new=AsyncMock(
                return_value=SimpleNamespace(
                    id=viewer_id,
                    tenant_id=tenant_id,
                    is_active=True,
                    roles=["training_internal_viewer"],
                )
            ),
        ),
        patch(
            "app.adapters.repositories.role_repo.RoleRepository.get_user_permissions",
            new=AsyncMock(return_value=["training_internal:*:read"]),
        ),
    ):
        viewer_roles = await repo.resolve_effective_roles(
            tenant_id, viewer_id, ["user"]
        )
    assert "training_internal_manager" not in viewer_roles
    assert not is_notification_visible_to_user(sample_notif, viewer_id, viewer_roles)


@pytest.mark.asyncio
async def test_count_pending_and_unread_exclude_expired_and_self_issued():
    from datetime import UTC, datetime, timedelta
    from unittest.mock import patch

    from app.adapters.repositories.notification_repo import (
        SQLAlchemyNotificationRepository,
        _serialize_notification,
    )

    tenant_id = uuid.uuid4()
    kc_uid = uuid.uuid4()
    db_uid = uuid.uuid4()
    other_uid = uuid.uuid4()
    now = datetime.now(UTC)
    future_dl = (now + timedelta(hours=2)).isoformat()
    past_dl = (now - timedelta(minutes=10)).isoformat()

    def _row(
        *,
        category="AI_APPROVAL",
        action_type="ai_command_approval",
        action_status="PENDING",
        is_read=False,
        payload=None,
    ):
        return SimpleNamespace(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            user_id=None,
            target_role="training_internal_manager",
            category=category,
            severity="warning",
            title="Test",
            message="Msg",
            action_type=action_type,
            action_payload=payload or {},
            action_status=action_status,
            dedup_key=None,
            is_read=is_read,
            read_at=None,
            acted_by=None,
            acted_at=None,
            created_at=now,
            updated_at=now,
        )

    expired_row = _row(payload={"approval_deadline": past_dl})
    own_by_id = _row(
        payload={"approval_deadline": future_dl, "issued_by_user_id": str(db_uid)}
    )
    own_by_email = _row(
        payload={
            "approval_deadline": future_dl,
            "issued_by_email": "ha@ictu.edu.vn",
        }
    )
    actionable_row = _row(
        payload={
            "approval_deadline": future_dl,
            "issued_by_user_id": str(other_uid),
            "issued_by_email": "other@ictu.edu.vn",
        }
    )
    info_result_row = _row(
        category="AI_RESULT",
        action_type=None,
        action_status="APPROVED",
        is_read=False,
        payload={},
    )

    # 1. Expired PENDING serializes as EXPIRED & is_read=True
    serialized_exp = _serialize_notification(expired_row, now=now)
    assert serialized_exp["action_status"] == "EXPIRED"
    assert serialized_exp["is_read"] is True

    # 2. count_pending_actions & count_unread ignore expired + self-issued
    rows_pending = [expired_row, own_by_id, own_by_email, actionable_row]
    rows_unread = [
        expired_row,
        own_by_id,
        own_by_email,
        actionable_row,
        info_result_row,
    ]
    fake_session = AsyncMock()
    fake_session.execute.side_effect = [
        SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: rows_pending)),
        SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: rows_unread)),
    ]
    repo = SQLAlchemyNotificationRepository(session=fake_session)

    with (
        patch.object(
            repo,
            "_resolve_visibility_context",
            new=AsyncMock(
                return_value=([kc_uid, db_uid], ["training_internal_manager"])
            ),
        ),
        patch.object(
            repo,
            "_resolve_user_email",
            new=AsyncMock(return_value="ha@ictu.edu.vn"),
        ),
    ):
        pending_cnt = await repo.count_pending_actions(
            tenant_id, kc_uid, ["training_internal_manager"]
        )
        unread_cnt = await repo.count_unread(
            tenant_id, kc_uid, ["training_internal_manager"]
        )

    assert pending_cnt == 1  # only actionable_row
    assert unread_cnt == 2  # actionable_row + info_result_row


@pytest.mark.asyncio
async def test_ai_command_routes_mattermost_to_tenant_notify_channel_and_syncs_post():
    from app.adapters.external.mattermost_adapter import MattermostAdapter

    tenant_id = uuid.uuid4()
    proposer_id = uuid.uuid4()
    approver_id = uuid.uuid4()
    cmd_id = uuid.uuid4()

    ctx = TenantContext(
        tenant_id=tenant_id,
        user_id=proposer_id,
        roles=["training_internal_manager"],
        full_name="Hà Lưu",
        email="ha@ictu.edu.vn",
    )

    plugin_repo = AsyncMock()
    plugin_repo.list_installed.return_value = ([], 0)
    ai_command_repo = AsyncMock()
    dsl_dry_run_repo = AsyncMock()
    role_repo = AsyncMock()
    role_repo.get_user_permissions.return_value = ["core:users:invite"]
    tenant_repo = AsyncMock()
    tenant_repo.get_by_id.return_value = SimpleNamespace(
        id=tenant_id,
        notify_channel_id="mm-qtech-alerts-chan",
    )
    mattermost_adapter = AsyncMock()
    mattermost_adapter.send_interactive_message.return_value = "mm-post-42"
    n8n_adapter = AsyncMock()
    n8n_adapter.trigger_webhook.return_value = {"ok": True}
    notification_repo = AsyncMock()
    notification_repo.create_notification.return_value = {
        "id": str(uuid.uuid4()),
        "tenant_id": str(tenant_id),
        "category": "AI_APPROVAL",
        "action_status": "PENDING",
    }
    notification_repo.sync_ai_command_status.return_value = []

    uc = AICommandUseCase(
        plugin_repo=plugin_repo,
        ai_command_repo=ai_command_repo,
        dsl_dry_run_repo=dsl_dry_run_repo,
        role_repo=role_repo,
        mattermost_adapter=mattermost_adapter,
        n8n_adapter=n8n_adapter,
        z3_adapter=SimpleNamespace(
            verify_action=AsyncMock(return_value={"verified": True})
        ),
        notification_repo=notification_repo,
        tenant_repo=tenant_repo,
    )
    uc.dry_run_engine = MagicMock()
    uc.dry_run_engine.execute_dry_run = AsyncMock(return_value={"preview": "Mời user"})

    cmd = AICommandDTO(
        command_id=cmd_id,
        dsl_version="1.0",
        action="core.users.invite",
        effect="write",
        parameters={"email": "new@ictu.edu.vn"},
        approval_message="Mời nhân sự",
    )
    st, _msg, _dry = await uc.execute(cmd, ctx)
    assert st == AICommandStatus.PENDING_APPROVAL

    # 1. Interactive message must target tenant.notify_channel_id, not global fallback
    send_kwargs = mattermost_adapter.send_interactive_message.call_args.kwargs
    assert send_kwargs["channel_id"] == "mm-qtech-alerts-chan"
    assert "Hà Lưu (ha@ictu.edu.vn)" in send_kwargs["text"]
    assert "mm-post-42" == str(
        ai_command_repo.update_command_approval.call_args.kwargs[
            "mattermost_message_id"
        ]
    )

    # 2. Approving on Web syncs status back to Mattermost post with props={}
    user_repo = AsyncMock()
    user_repo.get_by_keycloak_id = AsyncMock(
        return_value=SimpleNamespace(
            id=approver_id,
            tenant_id=tenant_id,
            roles=["general_manager"],
            full_name="Giám Đốc",
            email="director@ictu.edu.vn",
            is_active=True,
        )
    )
    uc.user_repo = user_repo
    ai_command_repo.get_command_by_id = AsyncMock(
        return_value={
            "id": cmd_id,
            "tenant_id": tenant_id,
            "user_id": proposer_id,
            "issued_by_user_id": proposer_id,
            "status": "PENDING_APPROVAL",
            "effect": "write",
            "action": "core.users.invite",
            "parameters": {"email": "new@ictu.edu.vn"},
            "mattermost_message_id": "mm-post-42",
        }
    )
    ai_command_repo.update_command_approval = AsyncMock(return_value=1)

    with patch.object(
        uc,
        "_execute_core_write_action",
        new=AsyncMock(return_value=(True, {"message": "OK"})),
    ):
        outcome = await uc.process_approval(
            str(cmd_id),
            str(approver_id),
            "approve",
            approver_roles=["general_manager"],
        )

    assert outcome == "approved"
    mattermost_adapter.update_message.assert_awaited_once()
    upd_args, upd_kwargs = mattermost_adapter.update_message.call_args
    assert upd_args[0] == "mm-post-42"
    assert "Đã phê duyệt" in upd_args[1]
    assert upd_kwargs["props"] == {}

    # 3. MattermostAdapter.update_message sends props={} explicitly when props is {}
    mm = MattermostAdapter(client=AsyncMock())
    mm.token = "tok"
    mm._call = AsyncMock()
    await mm.update_message("p-1", "done", props={})
    mm._call.assert_awaited_once_with(
        "PUT",
        "/api/v4/posts/p-1",
        json={"id": "p-1", "message": "done", "props": {}},
    )


@pytest.mark.asyncio
async def test_ai_command_routes_mattermost_to_tenant_integration_alerts_channel_id():
    tenant_id = uuid.uuid4()
    proposer_id = uuid.uuid4()
    cmd_id = uuid.uuid4()

    ctx = TenantContext(
        tenant_id=tenant_id,
        user_id=proposer_id,
        roles=["training_internal_manager"],
        full_name="Hà Lưu",
        email="ha@ictu.edu.vn",
    )

    plugin_repo = AsyncMock()
    plugin_repo.list_installed.return_value = ([], 0)
    ai_command_repo = AsyncMock()
    role_repo = AsyncMock()
    role_repo.get_user_permissions.return_value = ["core:users:invite"]
    tenant_repo = AsyncMock()
    tenant_repo.get_by_id.return_value = SimpleNamespace(
        id=tenant_id,
        notify_channel_id=None,
    )
    tenant_repo.get_integration_by_provider.return_value = SimpleNamespace(
        config={
            "team_id": "t-qtech",
            "team_name": "tenant-qtech-4",
            "alerts_channel_id": "mm-qtech-canh-bao-ch",
        }
    )
    mattermost_adapter = AsyncMock()
    mattermost_adapter.send_interactive_message.return_value = "mm-post-integ-1"

    uc = AICommandUseCase(
        plugin_repo=plugin_repo,
        ai_command_repo=ai_command_repo,
        dsl_dry_run_repo=AsyncMock(),
        role_repo=role_repo,
        mattermost_adapter=mattermost_adapter,
        n8n_adapter=AsyncMock(),
        z3_adapter=SimpleNamespace(
            verify_action=AsyncMock(return_value={"verified": True})
        ),
        notification_repo=AsyncMock(),
        tenant_repo=tenant_repo,
    )
    uc.dry_run_engine = MagicMock()
    uc.dry_run_engine.execute_dry_run = AsyncMock(return_value={"preview": "Mời user"})

    cmd = AICommandDTO(
        command_id=cmd_id,
        dsl_version="1.0",
        action="core.users.invite",
        effect="write",
        parameters={"email": "new@ictu.edu.vn"},
        approval_message="Mời nhân sự",
    )
    st, _msg, _dry = await uc.execute(cmd, ctx)
    assert st == AICommandStatus.PENDING_APPROVAL
    send_kwargs = mattermost_adapter.send_interactive_message.call_args.kwargs
    assert send_kwargs["channel_id"] == "mm-qtech-canh-bao-ch"


@pytest.mark.asyncio
async def test_resolve_tenant_mattermost_channel_id_self_heals_from_mattermost_when_missing():
    from app.core.use_cases.tenant_onboarding import (
        resolve_tenant_mattermost_channel_id,
    )

    tenant_id = uuid.uuid4()
    tenant_repo = AsyncMock()
    tenant_repo.get_by_id.return_value = SimpleNamespace(
        id=tenant_id,
        name="QTech",
        slug="qtech-4",
        notify_channel_id=None,
    )
    tenant_repo.get_integration_by_provider.return_value = None

    mm_adapter = AsyncMock()
    mm_adapter.token = "bot-tok"
    mm_adapter.get_team_by_name.return_value = {
        "id": "team-1",
        "name": "tenant-qtech-4",
    }
    mm_adapter.create_channel.return_value = {"id": "mm-auto-healed-ch"}
    mm_adapter.get_bot_user_id.return_value = "bot-uid-1"

    resolved = await resolve_tenant_mattermost_channel_id(
        tenant_repo, tenant_id, mm_adapter=mm_adapter, fallback=""
    )
    assert resolved == "mm-auto-healed-ch"
    tenant_repo.upsert_integration_config.assert_awaited_once()
    tenant_repo.update.assert_awaited_once_with(
        tenant_id, {"notify_channel_id": "mm-auto-healed-ch"}
    )
    mm_adapter.add_user_to_channel.assert_awaited_once_with(
        "mm-auto-healed-ch", "bot-uid-1"
    )
