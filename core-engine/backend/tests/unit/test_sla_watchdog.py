# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Unit tests cho Generic SLA Watchdog Engine 9/9 Plugin (#938)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.adapters.external.local_manifest_parser import LocalManifestParser
from app.core.domain.entities import TenantContext
from app.core.domain.plugin_manifest import ManifestSLARule
from app.core.use_cases.proactive_monitor import ProactiveMonitorAgent
from app.core.use_cases.sla_watchdog import (
    SLAWatchdogUseCase,
    calculate_elapsed_hours,
    infer_closed_states,
    match_sla_rule,
)
from app.entrypoints.dependencies import get_current_tenant_context
from app.infrastructure.database import get_db_readonly
from main import app


def test_calculate_elapsed_hours_24_7_and_business_hours():
    # Thứ 6 15:00 UTC+7 (= 08:00 UTC) -> Thứ 2 10:00 UTC+7 (= 03:00 UTC)
    # Business hours (08-17 T2-T6): Thứ 6 (2h: 15-17) + T7 (0h) + CN (0h) + T2 (2h: 08-10) = 4.0h
    start = datetime(2026, 12, 4, 8, 0, tzinfo=UTC)  # Fri 15:00 VN
    end = datetime(2026, 12, 7, 3, 0, tzinfo=UTC)  # Mon 10:00 VN

    assert calculate_elapsed_hours(start, end, business_hours_only=False) == 67.0
    assert calculate_elapsed_hours(start, end, business_hours_only=True) == 4.0


def test_all_9_official_plugins_have_valid_sla_and_inferred_closed_states():
    parser = LocalManifestParser()
    official_plugins = [
        "asset-module",
        "crm-module",
        "document-module",
        "finance-module",
        "hr-module",
        "it-helpdesk-module",
        "meeting-module",
        "procurement-module",
        "project-module",
    ]
    for code in official_plugins:
        manifest = parser.parse(code)
        assert manifest.sla is not None, f"{code} thiếu khối sla"
        assert len(manifest.sla.rules) >= 1, f"{code} thiếu sla.rules"
        for rule in manifest.sla.rules:
            assert rule.table
            closed = infer_closed_states(manifest, rule.table)
            assert len(closed) >= 1


def test_match_sla_rule_prefers_exact_priority_then_fallback():
    rules = [
        ManifestSLARule(table="it_tickets", priority="P1", resolve_hours=4),
        ManifestSLARule(table="it_tickets", priority="P3", resolve_hours=24),
        ManifestSLARule(table="hr_leave_requests", priority=None, resolve_hours=24),
    ]
    assert match_sla_rule(rules, "it_tickets", "P1").resolve_hours == 4
    assert match_sla_rule(rules, "it_tickets", "p3").resolve_hours == 24
    assert match_sla_rule(rules, "hr_leave_requests", None).resolve_hours == 24
    assert match_sla_rule(rules, "unknown_table", None) is None


@pytest.mark.asyncio
async def test_sla_watchdog_scan_tenant_detects_warning_breach_and_deduplicates():
    tenant_id = uuid.uuid4()
    now = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    warn_rec_id = uuid.uuid4()
    breach_rec_id = uuid.uuid4()
    ok_rec_id = uuid.uuid4()
    closed_rec_id = uuid.uuid4()
    resolved_old_id = str(uuid.uuid4())

    old_resolved_ev = SimpleNamespace(
        record_id=resolved_old_id,
        status="WARNING",
        notified_warning_at=now - timedelta(hours=5),
        notified_breach_at=None,
        resolved_at=None,
        updated_at=now - timedelta(hours=5),
    )

    session = AsyncMock()

    async def fake_execute(stmt, params=None):
        sql = str(stmt)
        res = MagicMock()
        if "SET LOCAL app.current_tenant_id" in sql or "set_config" in sql:
            return res
        if "information_schema.columns" in sql:
            res.all.return_value = [
                ("id",),
                ("created_at",),
                ("status",),
                ("priority",),
                ("title",),
            ]
            return res
        if 'FROM "tenant_' in sql:
            m = MagicMock()
            m.all.return_value = [
                {
                    "id": ok_rec_id,
                    "created_at": now - timedelta(hours=1),
                    "status": "OPEN",
                    "_status": "OPEN",
                    "_priority": "P1",
                    "_label": "Ticket OK",
                },
                {
                    "id": warn_rec_id,
                    "created_at": now - timedelta(hours=3.2),  # 80% of 4h -> WARNING
                    "status": "OPEN",
                    "_status": "OPEN",
                    "_priority": "P1",
                    "_label": "Ticket Cảnh Báo",
                },
                {
                    "id": breach_rec_id,
                    "created_at": now - timedelta(hours=5),  # 125% of 4h -> BREACHED
                    "status": "IN_PROGRESS",
                    "_status": "IN_PROGRESS",
                    "_priority": "P1",
                    "_label": "Ticket Quá Hạn",
                },
                {
                    "id": closed_rec_id,
                    "created_at": now - timedelta(hours=50),
                    "status": "CLOSED",
                    "_status": "CLOSED",
                    "_priority": "P1",
                    "_label": "Ticket Đã Đóng",
                },
            ]
            res.mappings.return_value = m
            return res
        if "FROM sla_events" in sql:
            sc = MagicMock()
            sc.all.return_value = [old_resolved_ev]
            res.scalars.return_value = sc
            return res
        return res

    session.execute = AsyncMock(side_effect=fake_execute)
    plugin_repo = AsyncMock()
    notification_repo = AsyncMock()
    notification_repo.create_notification.return_value = {"id": str(uuid.uuid4())}
    mattermost_adapter = AsyncMock()
    redis_client = AsyncMock()

    watchdog = SLAWatchdogUseCase(
        session=session,
        plugin_repo=plugin_repo,
        manifest_parser=LocalManifestParser(),
        notification_repo=notification_repo,
        mattermost_adapter=mattermost_adapter,
        redis_client=redis_client,
    )

    summary = await watchdog.scan_tenant(
        tenant_id,
        plugin_codes=["it-helpdesk-module"],
        now=now,
    )

    assert summary["plugins_scanned"] == 1
    assert summary["checked"] == 3
    assert summary["on_track"] == 1
    assert summary["warnings"] == 1
    assert summary["breached"] == 1
    assert summary["resolved"] == 1
    assert summary["alerts_sent"] == 2
    assert old_resolved_ev.status == "RESOLVED"
    assert notification_repo.create_notification.await_count == 2
    assert mattermost_adapter.send_message.await_count == 2


@pytest.mark.asyncio
async def test_proactive_monitor_invokes_sla_watchdog():
    plugin_repo = AsyncMock()
    plugin_repo.get_dirty_installations_older_than.return_value = []
    ai_cmd_repo = AsyncMock()
    ai_cmd_repo.get_pending_commands_expiring_soon.return_value = []
    ai_cmd_repo.count_failed_since.return_value = 0
    hr_leave_repo = AsyncMock()
    mattermost_adapter = AsyncMock()
    sla_watchdog = AsyncMock()
    sla_watchdog.scan_all_tenants.return_value = {"tenants_scanned": 1, "checked": 5}

    agent = ProactiveMonitorAgent(
        plugin_repo=plugin_repo,
        ai_command_repo=ai_cmd_repo,
        hr_leave_repo=hr_leave_repo,
        mattermost_adapter=mattermost_adapter,
        sla_watchdog=sla_watchdog,
    )
    await agent.scan_and_alert_every_30m()
    sla_watchdog.scan_all_tenants.assert_awaited_once()


@pytest.mark.asyncio
async def test_sla_compliance_and_scan_endpoints():
    tenant_id = uuid.uuid4()
    ctx_user = TenantContext(
        tenant_id=tenant_id,
        user_id=uuid.uuid4(),
        roles=["user"],
        full_name="User",
    )
    fake_db = AsyncMock()
    empty_scalars = MagicMock()
    empty_scalars.all.return_value = []
    empty_res = MagicMock()
    empty_res.scalars.return_value = empty_scalars
    fake_db.execute = AsyncMock(return_value=empty_res)

    async def fake_readonly():
        yield fake_db

    app.dependency_overrides[get_current_tenant_context] = lambda: ctx_user
    app.dependency_overrides[get_db_readonly] = fake_readonly

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            res = await client.get("/api/v1/sla/compliance")
            assert res.status_code == 200
            data = res.json()
            assert data["overall_compliance_pct"] == 100.0
            assert "by_plugin" in data

            res_scan_denied = await client.post("/api/v1/sla/scan")
            assert res_scan_denied.status_code == 403
    finally:
        app.dependency_overrides.clear()
