# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Unit tests cho Generic SLA Watchdog Engine (#938)."""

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
    calculate_due_at,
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


def test_calculate_due_at_24_7_and_business_hours_roundtrip():
    start = datetime(2026, 12, 4, 8, 0, tzinfo=UTC)  # Fri 15:00 VN

    due_24_7 = calculate_due_at(start, 4.0, business_hours_only=False)
    assert due_24_7 == start + timedelta(hours=4)

    due_biz = calculate_due_at(start, 4.0, business_hours_only=True)
    # 2h chiều T6 (15:00-17:00 VN) + bỏ qua T7/CN + 2h sáng T2 (08:00-10:00 VN = 03:00 UTC)
    assert due_biz == datetime(2026, 12, 7, 3, 0, tzinfo=UTC)
    assert calculate_elapsed_hours(start, due_biz, business_hours_only=True) == 4.0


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
async def test_sla_watchdog_scan_tenant_detects_warning_breach_late_resolve_and_prune():
    tenant_id = uuid.uuid4()
    now = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    warn_rec_id = uuid.uuid4()
    breach_rec_id = uuid.uuid4()
    ok_rec_id = uuid.uuid4()
    closed_on_time_id = uuid.uuid4()
    closed_late_id = uuid.uuid4()
    orphan_deleted_id = str(uuid.uuid4())

    ev_closed_on_time = SimpleNamespace(
        id=uuid.uuid4(),
        record_id=str(closed_on_time_id),
        status="WARNING",
        due_at=now - timedelta(hours=1),
        notified_warning_at=now - timedelta(hours=3),
        notified_breach_at=None,
        resolved_at=None,
        updated_at=now - timedelta(hours=3),
    )
    ev_closed_late = SimpleNamespace(
        id=uuid.uuid4(),
        record_id=str(closed_late_id),
        status="BREACHED",
        due_at=now - timedelta(hours=4),
        notified_warning_at=now - timedelta(hours=5),
        notified_breach_at=now - timedelta(hours=4),
        resolved_at=None,
        updated_at=now - timedelta(hours=4),
    )
    ev_orphan_deleted = SimpleNamespace(
        id=uuid.uuid4(),
        record_id=orphan_deleted_id,
        status="WARNING",
        due_at=now + timedelta(hours=1),
        notified_warning_at=now - timedelta(hours=1),
        notified_breach_at=None,
        resolved_at=None,
        updated_at=now - timedelta(hours=1),
    )

    session = AsyncMock()

    async def fake_execute(stmt, params=None):
        sql = str(stmt)
        res = MagicMock()
        if "SET LOCAL app.current_tenant_id" in sql or "set_config" in sql:
            return res
        if "information_schema.tables" in sql:
            res.first.return_value = None
            return res
        if "information_schema.columns" in sql:
            res.all.return_value = [
                ("id",),
                ("created_at",),
                ("updated_at",),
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
                    "id": closed_on_time_id,
                    "created_at": now - timedelta(hours=5),
                    "_status": "CLOSED",
                    "_priority": "P1",
                    "_label": "Ticket Đóng Đúng Hạn",
                    "_updated_at": now - timedelta(hours=2),
                },
                {
                    "id": closed_late_id,
                    "created_at": now - timedelta(hours=10),
                    "_status": "RESOLVED",
                    "_priority": "P1",
                    "_label": "Ticket Đóng Trễ Hạn",
                    "_updated_at": now - timedelta(hours=1),
                },
            ]
            res.mappings.return_value = m
            return res
        if "FROM sla_events" in sql:
            sc = MagicMock()
            sc.all.return_value = [
                ev_closed_on_time,
                ev_closed_late,
                ev_orphan_deleted,
            ]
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
    assert summary["resolved"] == 2
    assert summary["resolved_late"] == 1
    assert summary["pruned"] == 1
    assert summary["alerts_sent"] == 2
    assert ev_closed_on_time.status == "RESOLVED"
    assert ev_closed_late.status == "RESOLVED_LATE"
    assert notification_repo.create_notification.await_count == 2
    assert mattermost_adapter.send_message.await_count == 2


@pytest.mark.asyncio
async def test_it_helpdesk_uses_dynamic_it_sla_policies_override():
    tenant_id = uuid.uuid4()
    now = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    ticket_id = uuid.uuid4()
    session = AsyncMock()

    async def fake_execute(stmt, params=None):
        sql = str(stmt)
        res = MagicMock()
        if "SET LOCAL app.current_tenant_id" in sql or "set_config" in sql:
            return res
        if "information_schema.tables" in sql:
            res.first.return_value = (1,)
            return res
        if '."it_sla_policies"' in sql:
            m = MagicMock()
            # Override P1 xuống 1 giờ (thay vì 4 giờ trong manifest.yaml)
            m.all.return_value = [{"priority": "P1", "resolve_time_hours": 1}]
            res.mappings.return_value = m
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
        if '."it_tickets"' in sql:
            m = MagicMock()
            m.all.return_value = [
                {
                    "id": ticket_id,
                    "created_at": now
                    - timedelta(hours=2),  # 2h > 1h override -> BREACHED
                    "_status": "OPEN",
                    "_priority": "P1",
                    "_label": "Mất kết nối VPN khẩn cấp",
                }
            ]
            res.mappings.return_value = m
            return res
        if "FROM sla_events" in sql:
            sc = MagicMock()
            sc.all.return_value = []
            res.scalars.return_value = sc
            return res
        return res

    session.execute = AsyncMock(side_effect=fake_execute)
    watchdog = SLAWatchdogUseCase(
        session=session,
        plugin_repo=AsyncMock(),
        manifest_parser=LocalManifestParser(),
    )

    summary = await watchdog.scan_tenant(
        tenant_id,
        plugin_codes=["it-helpdesk-module"],
        now=now,
    )

    assert summary["checked"] == 1
    assert summary["breached"] == 1
    assert summary["on_track"] == 0


@pytest.mark.asyncio
async def test_get_compliance_summary_honest_metrics_labels_and_filtering():
    tenant_id = uuid.uuid4()
    now = datetime(2026, 12, 8, 10, 0, tzinfo=UTC)
    warn_rid = str(uuid.uuid4())
    breach_rid = str(uuid.uuid4())

    installed_plugin = SimpleNamespace(
        code_name="it-helpdesk-module",
        display_name="IT Helpdesk",
    )
    plugin_repo = AsyncMock()
    plugin_repo.list_installed.return_value = ([installed_plugin], 1)

    events = [
        SimpleNamespace(
            id=uuid.uuid4(),
            plugin_code="it-helpdesk-module",
            table_name="it_tickets",
            record_id=str(uuid.uuid4()),
            priority="P3",
            status="ON_TRACK",
            resolve_hours=24.0,
            elapsed_hours=4.0,
            due_at=now + timedelta(hours=20),
            escalate_to_role="it_manager",
            updated_at=now - timedelta(minutes=10),
        ),
        SimpleNamespace(
            id=uuid.uuid4(),
            plugin_code="it-helpdesk-module",
            table_name="it_tickets",
            record_id=warn_rid,
            priority="P2",
            status="WARNING",
            resolve_hours=8.0,
            elapsed_hours=6.8,
            due_at=now + timedelta(hours=1.2),
            escalate_to_role="it_manager",
            updated_at=now - timedelta(minutes=5),
        ),
        SimpleNamespace(
            id=uuid.uuid4(),
            plugin_code="it-helpdesk-module",
            table_name="it_tickets",
            record_id=breach_rid,
            priority="P1",
            status="BREACHED",
            resolve_hours=4.0,
            elapsed_hours=5.5,
            due_at=now - timedelta(hours=1.5),
            escalate_to_role="it_manager",
            updated_at=now,
        ),
        SimpleNamespace(
            id=uuid.uuid4(),
            plugin_code="it-helpdesk-module",
            table_name="it_tickets",
            record_id=str(uuid.uuid4()),
            priority="P2",
            status="RESOLVED_LATE",
            resolve_hours=8.0,
            elapsed_hours=10.0,
            due_at=now - timedelta(hours=2),
            escalate_to_role="it_manager",
            updated_at=now - timedelta(minutes=20),
        ),
        # Plugin đã gỡ bỏ -> phải bị lọc khỏi summary
        SimpleNamespace(
            id=uuid.uuid4(),
            plugin_code="uninstalled-plugin",
            table_name="old_table",
            record_id=str(uuid.uuid4()),
            priority="P1",
            status="BREACHED",
            resolve_hours=4.0,
            elapsed_hours=9.0,
            due_at=now - timedelta(hours=5),
            escalate_to_role=None,
            updated_at=now,
        ),
    ]

    session = AsyncMock()

    async def fake_execute(stmt, params=None):
        sql = str(stmt)
        res = MagicMock()
        if "FROM sla_events" in sql:
            sc = MagicMock()
            sc.all.return_value = events
            res.scalars.return_value = sc
            return res
        if "information_schema.columns" in sql:
            res.all.return_value = [("id",), ("title",)]
            return res
        if 'FROM "tenant_' in sql:
            m = MagicMock()
            m.all.return_value = [
                {"_id": warn_rid, "_label": "Lỗi máy in tầng 3"},
                {"_id": breach_rid, "_label": "Sập switch phòng máy chủ"},
            ]
            res.mappings.return_value = m
            return res
        return res

    session.execute = AsyncMock(side_effect=fake_execute)
    watchdog = SLAWatchdogUseCase(
        session=session,
        plugin_repo=plugin_repo,
        manifest_parser=LocalManifestParser(),
    )

    summary = await watchdog.get_compliance_summary(tenant_id)
    assert summary["totals"]["tracked"] == 4
    assert summary["totals"]["resolved_late"] == 1
    # compliant = on_track (1) + warning (1) + resolved (0) = 2 / 4 = 50.0%
    assert summary["overall_compliance_pct"] == 50.0
    assert summary["last_scanned_at"] == now.isoformat()
    assert len(summary["by_plugin"]) == 1
    assert len(summary["recent_alerts"]) == 2
    assert summary["recent_alerts"][0]["status"] == "BREACHED"
    assert summary["recent_alerts"][0]["record_label"] == "Sập switch phòng máy chủ"
    assert summary["recent_alerts"][1]["record_label"] == "Lỗi máy in tầng 3"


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
            assert data["overall_compliance_pct"] is None
            assert data["last_scanned_at"] is None
            assert "by_plugin" in data

            res_scan_denied = await client.post("/api/v1/sla/scan")
            assert res_scan_denied.status_code == 403
    finally:
        app.dependency_overrides.clear()
