# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Unit tests cho Persistent Notification Center & In-App HITL Approval (#937)."""

from __future__ import annotations

import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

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
                str(cmd_id), str(user_id), "approve"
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
