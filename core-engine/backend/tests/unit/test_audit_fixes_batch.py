# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Regression unit tests cho toàn bộ 16 bug audit Group 1 + Group 2 (#1003)."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.repositories.ai_command_repo import SQLAlchemyAICommandRepository
from app.adapters.repositories.audit_log_repo import SQLAlchemyAuditLogRepository
from app.adapters.repositories.plugin_repo import SQLAlchemyPluginRepository
from app.core.domain.entities import (
    AICommandStatus,
    TenantContext,
)
from app.core.domain.exceptions import DSLInvalidParametersError
from app.core.formal_verification.z3_adapter import Z3Adapter
from app.core.use_cases.ai_command import (
    AICommandDTO,
    AICommandUseCase,
)
from app.core.use_cases.hr_ai_bridge import execute_hr_write_action
from app.core.use_cases.plugin_install import PluginInstallUseCase
from app.core.use_cases.plugin_records import PluginRecordsUseCase
from app.core.use_cases.role_management import RoleManagementUseCase
from app.entrypoints.routers.roles import assign_role_to_user
from app.entrypoints.schemas.role import RoleAssign


def _make_ctx(roles=None, email="user@ictu.edu.vn", user_id=None) -> TenantContext:
    return TenantContext(
        tenant_id=uuid.uuid4(),
        user_id=user_id or uuid.uuid4(),
        roles=roles or ["tenant_admin"],
        email=email,
    )


def _scalar_result(
    rows=None, first_row=None, one_row=None, scalar_val=None, all_rows=None
):
    res = MagicMock()
    mapping = MagicMock()
    mapping.all.return_value = rows if rows is not None else []
    mapping.first.return_value = first_row
    mapping.one.return_value = one_row
    res.mappings.return_value = mapping
    res.all.return_value = all_rows if all_rows is not None else []
    res.scalar.return_value = scalar_val
    res.first.return_value = (scalar_val,) if scalar_val is not None else first_row
    return res


# 1. Reserved system roles blocked on create/update/assign
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "bad_name", ["superadmin", "SUPER_ADMIN", "proteus_admin", "realm-admin"]
)
async def test_role_management_blocks_reserved_system_roles(bad_name: str):
    role_repo = MagicMock()
    uc = RoleManagementUseCase(role_repo=role_repo, user_repo=None)
    ctx = _make_ctx()

    with pytest.raises(ValueError):
        await uc.create_role(
            ctx.tenant_id,
            {"name": bad_name, "display_name": "X", "permissions": {}},
        )

    with pytest.raises(ValueError):
        await uc.update_role(
            uuid.uuid4(),
            ctx.tenant_id,
            {"name": bad_name},
        )


@pytest.mark.asyncio
async def test_assign_reserved_role_requires_superadmin():
    ctx = _make_ctx(roles=["tenant_admin"])
    target_role = SimpleNamespace(
        id=uuid.uuid4(),
        tenant_id=ctx.tenant_id,
        name="superadmin",
        display_name="Super Admin",
    )
    target_user = SimpleNamespace(
        id=uuid.uuid4(),
        tenant_id=ctx.tenant_id,
        keycloak_id="kc-user-1",
        email="target@ictu.edu.vn",
    )
    uc = MagicMock()
    uc.user_repo = MagicMock(get=AsyncMock(return_value=target_user))
    uc.get_role = AsyncMock(return_value=target_role)
    with pytest.raises(HTTPException) as exc:
        await assign_role_to_user(
            role_id=target_role.id,
            data=RoleAssign(user_id=target_user.id),
            tenant_context=ctx,
            use_case=uc,
            keycloak=MagicMock(),
        )
    assert exc.value.status_code == 403


# 2. Read-only viewer permissions cannot approve critical/write AI commands
@pytest.mark.asyncio
async def test_approver_allowed_blocks_read_only_permissions():
    role_repo = MagicMock()
    role_repo.get_user_permissions = AsyncMock(return_value=["hr:read", "finance.view"])
    uc = AICommandUseCase(
        plugin_repo=MagicMock(),
        ai_command_repo=MagicMock(),
        dsl_dry_run_repo=MagicMock(),
        role_repo=role_repo,
        mattermost_adapter=MagicMock(),
        n8n_adapter=MagicMock(),
        manifest_parser=MagicMock(),
        audit_log_repo=MagicMock(),
    )
    tid = uuid.uuid4()
    approver = SimpleNamespace(
        id=uuid.uuid4(),
        roles=["staff"],
        email="reader@ictu.edu.vn",
        tenant_id=tid,
    )
    cmd = {
        "tenant_id": tid,
        "action": "hr.wf_leave_request",
        "effect": "write",
        "issued_by_user_id": uuid.uuid4(),
    }
    allowed, _reason = await uc._approver_allowed(cmd, approver)
    assert allowed is False


# 3. update_command_approval omits deadline check for TIMEOUT
@pytest.mark.asyncio
async def test_update_command_approval_timeout_bypasses_deadline_guard():
    session = MagicMock()
    executed_sqls: list[str] = []

    async def fake_execute(stmt, params=None):
        executed_sqls.append(str(stmt))
        return _scalar_result(first_row={"id": uuid.uuid4(), "status": "TIMEOUT"})

    session.execute = AsyncMock(side_effect=fake_execute)
    repo = SQLAlchemyAICommandRepository(session)
    res = await repo.update_command_approval(
        uuid.uuid4(),
        "TIMEOUT",
        None,
        "expired",
    )
    assert res is not None
    assert "approval_deadline" not in executed_sqls[0]


# 4. Z3 context hydration does not mutate body.parameters & estimated_cost escalates
@pytest.mark.asyncio
async def test_hydrate_z3_context_does_not_mutate_body_parameters():
    orig_params = {"employee_name": "Nguyen Van A", "duration_days": 2}
    body = AICommandDTO(
        command_id=uuid.uuid4(),
        dsl_version="1.0",
        action="hr.wf_leave_request",
        effect="write",
        parameters=dict(orig_params),
    )
    session = MagicMock(spec=AsyncSession)
    uc = AICommandUseCase(
        plugin_repo=MagicMock(),
        ai_command_repo=MagicMock(),
        dsl_dry_run_repo=MagicMock(),
        role_repo=MagicMock(),
        mattermost_adapter=MagicMock(),
        n8n_adapter=MagicMock(),
        manifest_parser=MagicMock(),
        audit_log_repo=MagicMock(),
        session=session,
    )
    with patch(
        "app.core.use_cases.ai_command.hydrate_z3_parameters",
        new=AsyncMock(
            side_effect=lambda s, tid, act, p, **kw: p.update(
                {"remaining_leave_balance": 12}
            )
        ),
    ):
        hydrated = await uc._hydrate_z3_context(body, _make_ctx())

    assert body.parameters == orig_params
    assert hydrated["remaining_leave_balance"] == 12
    assert (
        uc._has_critical_budget_amount(
            "procurement.wf_purchase_request", {"estimated_cost": 60_000_000}
        )
        is True
    )


def test_z3_adapter_validates_updates_dict_and_estimated_cost():
    adapter = Z3Adapter()
    res = adapter.verify_with_proof(
        {
            "action": "fleet-mgmt.wf_record_update",
            "effect": "write",
            "parameters": {
                "record_id": str(uuid.uuid4()),
                "updates": {
                    "start_date": "2026-12-20",
                    "end_date": "2026-12-10",
                },
            },
        },
        "tenant-1",
    )
    assert res["verified"] is False
    assert "date_order" in " ".join(res.get("invariants_checked") or [])
    assert "start_date" in (res.get("violated_constraint") or "")

    esc = adapter.verify_with_proof(
        {
            "action": "procurement.wf_purchase_request",
            "effect": "write",
            "parameters": {
                "estimated_cost": 55_000_000,
                "remaining_budget": 100_000_000,
            },
        },
        "tenant-1",
    )
    assert esc["verified"] is True
    assert esc["escalated_to_critical"] is True


# 5. HR/Studio post-approval commits DB first, skips duplicate n8n, marks FAILED on error
@pytest.mark.asyncio
async def test_process_approval_hr_commits_before_skips_duplicate_n8n():
    tid = uuid.uuid4()
    cmd_id = uuid.uuid4()
    approver_id = uuid.uuid4()
    cmd_row = {
        "id": cmd_id,
        "tenant_id": tid,
        "action": "hr.wf_leave_request",
        "effect": "write",
        "status": AICommandStatus.PENDING_APPROVAL.value,
        "parameters": {"employee_name": "Nguyen Van A", "duration_days": 2},
        "issued_by_user_id": uuid.uuid4(),
        "approval_round": 1,
        "required_approvals": 1,
    }
    repo = MagicMock()
    repo.get_command_by_id = AsyncMock(return_value=cmd_row)
    repo.get_by_id = AsyncMock(return_value=cmd_row)
    repo.update_command_approval = AsyncMock(
        return_value={**cmd_row, "status": AICommandStatus.APPROVED.value}
    )
    repo.update_execution_result = AsyncMock()
    repo.commit = AsyncMock()
    repo.rollback = AsyncMock()

    user_repo = MagicMock()
    approver_user = SimpleNamespace(
        id=approver_id,
        tenant_id=tid,
        roles=["tenant_admin"],
        email="mgr@ictu.edu.vn",
        full_name="Manager",
        is_active=True,
    )
    user_repo.get = AsyncMock(return_value=approver_user)
    user_repo.get_by_email = AsyncMock(return_value=approver_user)
    n8n = MagicMock(trigger_webhook=AsyncMock())
    uc = AICommandUseCase(
        plugin_repo=MagicMock(),
        ai_command_repo=repo,
        dsl_dry_run_repo=MagicMock(),
        role_repo=MagicMock(),
        mattermost_adapter=MagicMock(update_message=AsyncMock()),
        n8n_adapter=n8n,
        manifest_parser=MagicMock(),
        audit_log_repo=MagicMock(insert_log=AsyncMock()),
        user_repo=user_repo,
    )
    with patch(
        "app.core.use_cases.ai_command.execute_hr_write_action",
        new=AsyncMock(return_value=(True, {"leave_id": "123", "status": "APPROVED"})),
    ):
        status = await uc.process_approval(
            str(cmd_id),
            str(approver_id),
            "approve",
            approver_roles=["tenant_admin"],
            approver_email="mgr@ictu.edu.vn",
        )

    assert status == "approved"
    repo.commit.assert_awaited()
    n8n.trigger_webhook.assert_not_awaited()


@pytest.mark.asyncio
async def test_process_approval_studio_ok_false_marks_failed():
    tid = uuid.uuid4()
    cmd_id = uuid.uuid4()
    approver_id = uuid.uuid4()
    cmd_row = {
        "id": cmd_id,
        "tenant_id": tid,
        "action": "fleet-mgmt.wf_record_update",
        "effect": "write",
        "status": AICommandStatus.PENDING_APPROVAL.value,
        "parameters": {
            "record_id": str(uuid.uuid4()),
            "updates": {"status": "COMPLETED"},
        },
        "issued_by_user_id": uuid.uuid4(),
        "approval_round": 1,
        "required_approvals": 1,
    }
    repo = MagicMock()
    repo.get_command_by_id = AsyncMock(return_value=cmd_row)
    repo.get_by_id = AsyncMock(return_value=cmd_row)
    repo.update_command_approval = AsyncMock(
        return_value={**cmd_row, "status": AICommandStatus.APPROVED.value}
    )
    repo.update_execution_result = AsyncMock()
    repo.commit = AsyncMock()
    repo.rollback = AsyncMock()
    notif_repo = MagicMock(sync_ai_command_status=AsyncMock(return_value=[]))
    approver_user = SimpleNamespace(
        id=approver_id,
        tenant_id=tid,
        roles=["tenant_admin"],
        email="mgr@ictu.edu.vn",
        full_name="Manager",
        is_active=True,
    )
    user_repo = MagicMock(
        get=AsyncMock(return_value=approver_user),
        get_by_email=AsyncMock(return_value=approver_user),
    )
    uc = AICommandUseCase(
        plugin_repo=MagicMock(),
        ai_command_repo=repo,
        dsl_dry_run_repo=MagicMock(),
        role_repo=MagicMock(),
        mattermost_adapter=MagicMock(update_message=AsyncMock()),
        n8n_adapter=MagicMock(),
        manifest_parser=MagicMock(),
        audit_log_repo=MagicMock(insert_log=AsyncMock()),
        user_repo=user_repo,
        notification_repo=notif_repo,
    )
    with (
        patch(
            "app.core.use_cases.ai_command.execute_hr_write_action",
            new=AsyncMock(return_value=(False, None)),
        ),
        patch(
            "app.core.use_cases.ai_command.execute_studio_write_action",
            new=AsyncMock(return_value=(True, {"ok": False, "error": "Z3 violation"})),
        ),
    ):
        with pytest.raises(ValueError, match="Z3 violation"):
            await uc.process_approval(
                str(cmd_id),
                str(approver_id),
                "approve",
                approver_roles=["tenant_admin"],
                approver_email="mgr@ictu.edu.vn",
            )

    repo.update_execution_result.assert_awaited()
    call_kwargs = repo.update_execution_result.await_args.kwargs
    assert call_kwargs["status"] == AICommandStatus.FAILED
    notif_repo.sync_ai_command_status.assert_awaited()
    assert (
        notif_repo.sync_ai_command_status.await_args.kwargs["action_status"] == "FAILED"
    )


# 6. HR AI bridge: missing pending leave on APPROVE raises; onboarding keyword & exact name
@pytest.mark.asyncio
async def test_hr_ai_bridge_approve_without_pending_raises():
    tid = uuid.uuid4()
    emp_id = uuid.uuid4()
    session = MagicMock(spec=AsyncSession)
    session.execute = AsyncMock(
        side_effect=[
            _scalar_result(),  # set_config
            _scalar_result(
                rows=[
                    {
                        "id": emp_id,
                        "employee_code": "NV001",
                        "full_name": "Nguyen Van A",
                        "email": "nva@company.com",
                        "annual_leave_balance": 12,
                        "department_id": uuid.uuid4(),
                    }
                ]
            ),
            _scalar_result(first_row=None),  # no pending leave row
        ]
    )
    fake_repo = MagicMock(_session=session)
    with pytest.raises(ValueError, match="chờ duyệt"):
        await execute_hr_write_action(
            fake_repo,
            "hr.wf_leave_request",
            tid,
            MagicMock(id=uuid.uuid4()),
            {
                "operation": "approve",
                "employee_name": "Nguyen Van A",
                "duration_days": 2,
            },
        )


@pytest.mark.asyncio
async def test_hr_ai_bridge_onboarding_exact_name_avoids_substring_collision():
    tid = uuid.uuid4()
    hr_id = uuid.uuid4()
    it_id = uuid.uuid4()
    new_emp_id = uuid.uuid4()
    session = MagicMock(spec=AsyncSession)
    session.execute = AsyncMock(
        side_effect=[
            _scalar_result(),  # set_config
            _scalar_result(
                rows=[
                    {
                        "id": uuid.uuid4(),
                        "employee_code": "NV001",
                        "full_name": "Nguyen Van An",
                        "email": "an@ictu.edu.vn",
                        "annual_leave_balance": 12,
                        "department_id": hr_id,
                    }
                ]
            ),  # _list_employees (existing Nguyen Van An != Nguyen Van A)
            _scalar_result(
                rows=[
                    {"id": hr_id, "code": "HR", "name": "Phong Nhan Su"},
                    {"id": it_id, "code": "IT", "name": "Phong Cong Nghe"},
                ]
            ),  # dept_q
            _scalar_result(one_row={"id": new_emp_id}),  # INSERT hr_employees RETURNING
            _scalar_result(),
            _scalar_result(),
            _scalar_result(),
            _scalar_result(),
            _scalar_result(),
        ]
    )
    fake_repo = MagicMock(_session=session)
    handled, res = await execute_hr_write_action(
        fake_repo,
        "hr.wf_employee_onboarding",
        tid,
        MagicMock(id=uuid.uuid4()),
        {
            "full_name": "Nguyen Van A",
            "email": "a.new@ictu.edu.vn",
            "department": "ky thuat",
        },
    )
    assert handled is True
    assert res is not None
    assert res["employee_code"] == "NV002"
    assert res["department_name"] == "Phong Cong Nghe"


# 7. plugin_records: UUID resolver + TZ normalization + partial PATCH check
@pytest.mark.asyncio
async def test_plugin_records_uuid_resolver_tz_and_partial_patch():
    tid = uuid.uuid4()
    uid = uuid.uuid4()
    emp_uuid = uuid.uuid4()
    ctx = _make_ctx(user_id=uid, email="approver@ictu.edu.vn")

    session = MagicMock()
    session.execute = AsyncMock(return_value=_scalar_result(scalar_val=emp_uuid))
    uc = PluginRecordsUseCase(
        plugin_repo=MagicMock(),
        manifest_parser=MagicMock(),
        role_repo=MagicMock(),
        session=session,
    )

    resolved = await uc._resolve_uuid_actor_fields(
        ctx,
        {"assignee_id": "uuid", "approved_by": "uuid"},
        {"assignee_id": "Nguyen Ky Thuat", "approved_by": "unknown"},
    )
    assert resolved["assignee_id"] == str(emp_uuid)

    # Fallback to ctx.user_id when hr_employees misses approved_by
    session.execute = AsyncMock(return_value=_scalar_result(scalar_val=None))
    resolved_fb = await uc._resolve_uuid_actor_fields(
        ctx,
        {"approved_by": "uuid"},
        {"approved_by": "Manager Display Name"},
    )
    assert resolved_fb["approved_by"] == str(uid)

    # Naive vs UTC-aware datetime comparison should not raise TypeError
    with pytest.raises(DSLInvalidParametersError, match="end_time"):
        await uc._validate_universal_record_invariants(
            ctx,
            "meeting-module",
            "meeting_bookings",
            {
                "start_time": datetime(2026, 12, 10, 10, 0),
                "end_time": datetime(2026, 12, 10, 9, 0, tzinfo=UTC),
            },
            is_create=True,
        )

    # Partial PATCH changing only start_date after existing end_date is caught
    rid = str(uuid.uuid4())
    session.execute = AsyncMock(
        side_effect=[
            _scalar_result(
                all_rows=[
                    ("start_date", "date"),
                    ("end_date", "date"),
                ]
            ),
            _scalar_result(
                first_row={
                    "id": uuid.UUID(rid),
                    "start_date": "2026-12-01",
                    "end_date": "2026-12-05",
                }
            ),
        ]
    )
    uc._resolve_table = AsyncMock()
    uc._require_active = AsyncMock()
    uc._require_table_permission = AsyncMock()
    uc.manifest_parser.parse = MagicMock(return_value=None)
    with pytest.raises(DSLInvalidParametersError, match="Ngày kết thúc"):
        await uc.update_record(
            ctx,
            "project-module",
            "projects",
            rid,
            {"start_date": "2026-12-10"},
        )


# 8. AuditLogRepository resolves Keycloak sub -> internal user_id safely
@pytest.mark.asyncio
async def test_audit_log_repo_resolves_keycloak_sub_to_internal_id():
    internal_id = uuid.uuid4()
    kc_sub = uuid.uuid4()

    class _FakeSASession:
        __module__ = "sqlalchemy.ext.asyncio.session"

        def __init__(self) -> None:
            self.execute = AsyncMock(
                side_effect=[
                    _scalar_result(scalar_val=internal_id),
                    _scalar_result(scalar_val=None),
                ]
            )

    repo = SQLAlchemyAuditLogRepository(_FakeSASession())  # type: ignore[arg-type]
    resolved = await repo._resolve_audit_user_id(kc_sub)
    assert resolved == internal_id
    missing = await repo._resolve_audit_user_id(uuid.uuid4())
    assert missing is None


# 9. plugin_install rollback calls session.rollback() + SET search_path first & commits
@pytest.mark.asyncio
async def test_plugin_install_rollback_cleans_n8n_and_metabase():
    session = MagicMock()
    session.execute = AsyncMock()
    session.commit = AsyncMock()
    n8n = MagicMock(delete_workflow=AsyncMock(), delete_credential=AsyncMock())
    mb = MagicMock(delete_dashboard=AsyncMock())
    uc = PluginInstallUseCase(
        plugin_repo=MagicMock(),
        manifest_parser=MagicMock(),
        n8n_adapter=n8n,
        metabase_adapter=mb,
        keycloak_adapter=MagicMock(),
        mattermost_adapter=MagicMock(),
        session=session,
    )
    ctx = _make_ctx()
    await uc._rollback(
        completed_steps=[],  # even if step 5/6 raised midway before appending step
        context=ctx,
        plugin_code_name="demo",
        manifest=SimpleNamespace(database=None, roles=[]),
        created_assets={"metabase": ["mb-1"], "n8n": ["wf-1"]},
    )
    n8n.delete_workflow.assert_awaited_once_with("wf-1")
    mb.delete_dashboard.assert_awaited_once_with("mb-1")


# 10. plugin_repo.list_installed(include_inactive=True)
@pytest.mark.asyncio
async def test_plugin_repo_list_installed_include_inactive_sql():
    session = MagicMock()
    session.execute = AsyncMock(
        side_effect=[
            _scalar_result(scalar_val=1),
            _scalar_result(rows=[]),
        ]
    )
    repo = SQLAlchemyPluginRepository(session)
    await repo.list_installed(uuid.uuid4(), include_inactive=True)
    sql_count = str(session.execute.await_args_list[0].args[0])
    assert "tp.status != 'DELETED'" in sql_count

    session.execute.reset_mock()
    session.execute = AsyncMock(
        side_effect=[
            _scalar_result(scalar_val=0),
            _scalar_result(rows=[]),
        ]
    )
    await repo.list_installed(uuid.uuid4(), include_inactive=False)
    sql_default = str(session.execute.await_args_list[0].args[0])
    assert "tp.status = 'ACTIVE'" in sql_default


# 11. Mattermost partially_approved preserves signed buttons
@pytest.mark.asyncio
async def test_mattermost_webhook_partially_approved_keeps_buttons():
    from fastapi import Request

    from app.entrypoints.routers.mattermost_webhook import (
        mattermost_interactive_callback,
    )

    cmd_id = str(uuid.uuid4())
    approver_id = str(uuid.uuid4())
    tenant_id = str(uuid.uuid4())
    ai_uc = MagicMock()
    ai_uc.process_approval = AsyncMock(return_value="partially_approved")
    ai_uc.mattermost_adapter = MagicMock(
        _build_signed_callback_ctx=MagicMock(
            return_value={"command_id": cmd_id, "action": "approve", "_sig": "abc"}
        )
    )
    ai_uc.audit_log_repo = MagicMock(insert_log=AsyncMock())

    body_dict = {
        "user_id": "mm-user-1",
        "post_id": "post-1",
        "context": {
            "command_id": cmd_id,
            "action_id": cmd_id,
            "action": "approve",
            "approver_id": approver_id,
            "tenant_id": tenant_id,
        },
    }
    raw_bytes = json.dumps(body_dict).encode("utf-8")
    req = MagicMock(spec=Request)
    req.headers = {}
    req.body = AsyncMock(return_value=raw_bytes)
    req.json = AsyncMock(return_value=body_dict)

    with (
        patch(
            "app.entrypoints.routers.mattermost_webhook.verify_mattermost_signature",
            return_value=True,
        ),
        patch(
            "app.entrypoints.routers.mattermost_webhook.settings",
            SimpleNamespace(
                MATTERMOST_WEBHOOK_SECRET="unit-test-secret",
                BACKEND_URL="https://api.proteus.local",
            ),
        ),
    ):
        resp = await mattermost_interactive_callback(
            request=req,
            token="unit-test-secret",
            mattermost_signature="",
            ai_command_use_case=ai_uc,
            audit_log_repo=ai_uc.audit_log_repo,
            db=MagicMock(),
        )

    update_props = resp["update"]["props"]
    assert "attachments" in update_props
    assert len(update_props["attachments"][0]["actions"]) == 2
