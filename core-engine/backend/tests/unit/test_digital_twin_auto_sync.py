# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Unit tests cho cơ chế tự động đồng bộ Bản sao số (Digital Twin Auto-Sync)."""

from __future__ import annotations

import json
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.adapters.external.orion_adapter import OrionAdapter
from app.adapters.repositories.outbox_repository import OutboxRecord
from app.core.domain.entities import TenantContext
from app.core.domain.plugin_manifest import (
    ManifestCompatibility,
    ManifestNGSIAttribute,
    ManifestNGSIEntity,
    ManifestNGSIRelationship,
    PluginManifest,
)
from app.core.use_cases.ai_command import AICommandDTO, AICommandUseCase
from app.core.use_cases.context_auto_sync import (
    ManifestNGSIRegistry,
    backfill_plugin_entities,
    prune_orphan_entities,
)
from app.core.use_cases.plugin_install import _extract_insert_target_table
from app.entrypoints.dependencies import (
    get_current_tenant_context,
    get_db_transactional,
    get_role_repo,
)
from app.workers.context_sync_worker import ContextSyncWorker, transform_to_ngsi_ld
from main import app


def test_manifest_ngsi_registry_loads_official_plugins():
    """ManifestNGSIRegistry tự đọc được ngsi.entities từ các plugin chính thức."""
    registry = ManifestNGSIRegistry()
    room_spec = registry.get_spec("Room")
    booking_spec = registry.get_spec("MeetingBooking")
    asset_spec = registry.get_spec("Asset")
    employee_spec = registry.get_spec("Employee")
    ticket_spec = registry.get_spec("Ticket")

    assert room_spec is not None and room_spec.table == "meeting_rooms"
    assert booking_spec is not None and booking_spec.table == "meeting_bookings"
    assert asset_spec is not None and asset_spec.table == "asset_items"
    assert employee_spec is not None and employee_spec.table == "hr_employees"
    assert ticket_spec is not None and ticket_spec.table == "it_tickets"
    assert registry.get_plugin_code("Employee") == "hr-module"
    assert registry.get_plugin_code("Room") == "meeting-module"
    assert registry.get_plugin_code("Asset") == "asset-module"


def test_transform_to_ngsi_ld_uses_manifest_relationships_and_strips_pii():
    """Mapping theo manifest chuẩn hóa quan hệ đúng EntityType và vẫn chặn PII."""
    tid = uuid.uuid4()
    booking_attrs, lon, lat = transform_to_ngsi_ld(
        {
            "id": "bk-01",
            "title": "Họp giao ban",
            "room_id": "room-a1",
            "organizer_id": "emp-009",
            "status": "SCHEDULED",
            "start_time": datetime(2026, 12, 8, 9, 0, tzinfo=UTC),
            "salary": 50000000,
            "cccd": "001099000123",
        },
        tenant_id=tid,
        entity_type="MeetingBooking",
    )

    assert lon is None and lat is None
    assert booking_attrs["heldInRoom"] == {
        "type": "Relationship",
        "object": f"urn:ngsi-ld:Room:{tid}:room-a1",
    }
    assert booking_attrs["organizedBy"] == {
        "type": "Relationship",
        "object": f"urn:ngsi-ld:Employee:{tid}:emp-009",
    }
    assert booking_attrs["startTime"] == {
        "type": "Property",
        "value": "2026-12-08T09:00:00+00:00",
    }
    assert "salary" not in booking_attrs
    assert "cccd" not in booking_attrs

    asset_attrs, _, _ = transform_to_ngsi_ld(
        {
            "id": "ast-01",
            "code": "AST-01",
            "name": "Máy chiếu 4K",
            "category_id": "cat-projector",
            "status": "IN_USE",
            "purchase_price": Decimal("12500000.00"),
            "bank_account": "99999999",
        },
        tenant_id=tid,
        entity_type="Asset",
    )
    assert asset_attrs["assetCode"] == {"type": "Property", "value": "AST-01"}
    assert asset_attrs["belongsToCategory"] == {
        "type": "Relationship",
        "object": f"urn:ngsi-ld:AssetCategory:{tid}:cat-projector",
    }
    assert "bank_account" not in asset_attrs


@pytest.mark.asyncio
async def test_context_sync_worker_orion_optional_persists_without_orion():
    """Khi orion_optional=True và Orion/Redis lỗi, entity_state vẫn được lưu & PROCESSED."""
    tid = uuid.uuid4()
    record = OutboxRecord(
        id=uuid.uuid4(),
        tenant_id=tid,
        entity_type="MeetingBooking",
        entity_id="bk-99",
        op="UPSERT",
        payload={
            "id": "bk-99",
            "title": "Họp khẩn",
            "room_id": "room-a1",
            "organizer_id": "emp-001",
            "status": "IN_PROGRESS",
        },
        status="PENDING",
        retry_count=0,
        idempotency_key="auto-key-1",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )

    mock_session = AsyncMock()
    mock_cursor = MagicMock()
    mock_cursor.fetchall.return_value = [
        (
            record.id,
            record.tenant_id,
            record.entity_type,
            record.entity_id,
            record.op,
            record.payload,
            record.status,
            record.retry_count,
            record.idempotency_key,
            record.created_at,
            record.updated_at,
        )
    ]
    mock_session.execute.return_value = mock_cursor

    mock_orion = AsyncMock(spec=OrionAdapter)
    mock_orion.upsert_entity.side_effect = RuntimeError("Orion unreachable")
    mock_redis = AsyncMock()
    mock_redis.xadd.side_effect = RuntimeError("Redis down")

    @asynccontextmanager
    async def session_factory():
        yield mock_session

    worker = ContextSyncWorker(
        session_factory=session_factory,
        orion_adapter=mock_orion,
        redis_client=mock_redis,
        orion_optional=True,
    )
    processed = await worker.process_batch()
    assert processed == 1
    mock_session.commit.assert_awaited_once()

    executed_sql = "\n".join(
        str(call.args[0]) for call in mock_session.execute.call_args_list
    )
    assert "INSERT INTO context.entity_state" in executed_sql
    assert "SET status = 'PROCESSED'" in executed_sql


@pytest.mark.asyncio
async def test_backfill_plugin_entities_reads_real_rows_and_skips_empty_tables():
    """backfill_plugin_entities đọc row thật để upsert, trả 0 nếu bảng chưa có row."""
    tid = uuid.uuid4()
    manifest = PluginManifest(
        name="meeting-module",
        display_name="Meeting",
        version="1.1.0",
        description="Meeting",
        author="ICTU",
        license="AGPL-3.0-or-later",
        compatibility=ManifestCompatibility(proteus_os_min_version="1.0.0"),
        ngsi={
            "entities": [
                ManifestNGSIEntity(
                    table="meeting_rooms",
                    type="Room",
                    attributes=[
                        ManifestNGSIAttribute(column="name", target="name"),
                        ManifestNGSIAttribute(column="capacity", target="capacity"),
                    ],
                    relationships=[
                        ManifestNGSIRelationship(
                            column="building_id",
                            target="belongsToBuilding",
                            entity_type="Building",
                        )
                    ],
                )
            ]
        },
    )

    # 1. Bảng có dữ liệu thật -> upsert vào context.entity_state
    mock_session = AsyncMock()
    res_ready = MagicMock()
    res_ready.scalar.return_value = "context.entity_state"
    res_tbl = MagicMock()
    res_tbl.fetchone.return_value = (1,)
    res_cols = MagicMock()
    res_cols.fetchall.return_value = [("id",), ("name",), ("capacity",), ("salary",)]
    res_rows = MagicMock()
    res_rows.mappings.return_value.all.return_value = [
        {
            "id": uuid.UUID("11111111-1111-1111-1111-111111111111"),
            "name": "Phòng Họp Lớn A1",
            "capacity": 50,
            "salary": 9999999,
        }
    ]
    res_sp = MagicMock()

    mock_session.execute.side_effect = [
        res_sp,  # SAVEPOINT sp_chk_entity_state
        res_ready,  # to_regclass
        res_sp,  # RELEASE SAVEPOINT
        res_sp,  # SAVEPOINT sp_backfill_meeting_rooms
        res_tbl,  # information_schema.tables
        res_cols,  # information_schema.columns
        res_rows,  # SELECT *
        res_sp,  # upsert_entity_state
        res_sp,  # RELEASE SAVEPOINT
    ]

    with patch(
        "app.core.use_cases.context_auto_sync.set_session_tenant",
        new_callable=AsyncMock,
    ):
        synced = await backfill_plugin_entities(mock_session, tid, manifest)
    assert synced == 1

    upsert_call = mock_session.execute.call_args_list[7]
    assert "INSERT INTO context.entity_state" in str(upsert_call.args[0])
    saved_payload = json.loads(upsert_call.args[1]["payload"])
    assert saved_payload["name"] == {"type": "Property", "value": "Phòng Họp Lớn A1"}
    assert "salary" not in saved_payload

    # 2. Bảng trống -> trả 0 (không tự bịa dữ liệu)
    empty_session = AsyncMock()
    res_rows_empty = MagicMock()
    res_rows_empty.mappings.return_value.all.return_value = []
    empty_session.execute.side_effect = [
        res_sp,
        res_ready,
        res_sp,
        res_sp,
        res_tbl,
        res_cols,
        res_rows_empty,
        res_sp,
    ]
    with patch(
        "app.core.use_cases.context_auto_sync.set_session_tenant",
        new_callable=AsyncMock,
    ):
        synced_empty = await backfill_plugin_entities(empty_session, tid, manifest)
    assert synced_empty == 0


@pytest.mark.asyncio
async def test_post_context_sync_endpoint_returns_reconcile_counts():
    """POST /api/v1/context/sync chạy reconcile và trả về thống kê đồng bộ."""
    tid = uuid.uuid4()
    ctx = TenantContext(
        tenant_id=tid,
        user_id=uuid.uuid4(),
        roles=["tenant_admin"],
        email="admin@ictu.vn",
    )
    mock_session = AsyncMock()

    async def _override_tx():
        yield mock_session

    app.dependency_overrides[get_current_tenant_context] = lambda: ctx
    app.dependency_overrides[get_db_transactional] = _override_tx
    app.dependency_overrides[get_role_repo] = lambda: MagicMock()

    try:
        with (
            patch(
                "app.entrypoints.routers.context.set_session_tenant",
                new_callable=AsyncMock,
            ),
            patch(
                "app.entrypoints.routers.context.reconcile_tenant_digital_twin",
                new_callable=AsyncMock,
                return_value={
                    "plugins_checked": 4,
                    "triggers_ensured": 6,
                    "entities_synced": 12,
                    "entities_pruned": 8,
                },
            ),
            patch(
                "app.entrypoints.routers.context._drain_outbox_optional",
                new_callable=AsyncMock,
                return_value=3,
            ),
        ):
            transport = ASGITransport(app=app)
            async with AsyncClient(
                transport=transport, base_url="http://test"
            ) as client:
                resp = await client.post("/api/v1/context/sync")
                assert resp.status_code == 200
                body = resp.json()
                assert body["status"] == "success"
                assert body["tenant_id"] == str(tid)
                assert body["plugins_checked"] == 4
                assert body["triggers_ensured"] == 6
                assert body["entities_synced"] == 12
                assert body["entities_pruned"] == 8
                assert body["outbox_processed"] == 3
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_ai_command_core_context_query_reads_digital_twin_without_pii():
    """core.context.query cho phép AI Copilot đọc Bản sao số và tự ẩn PII."""
    tid = uuid.uuid4()
    ctx = TenantContext(tenant_id=tid, user_id=uuid.uuid4(), roles=["user"])

    room_urn = f"urn:ngsi-ld:Room:{tid}:c1-202"
    mock_session = AsyncMock()
    mock_cursor = MagicMock()
    mock_cursor.fetchall.return_value = [
        (
            tid,
            room_urn,
            "Room",
            json.dumps(
                {
                    "id": room_urn,
                    "type": "Room",
                    "name": {"type": "Property", "value": "Phòng họp C1-202"},
                    "status": {"type": "Property", "value": "IN_USE"},
                    "salary": {"type": "Property", "value": 99999999},
                }
            ),
            json.dumps({"type": "Point", "coordinates": [105.8065, 21.5851]}),
            datetime.now(UTC),
        )
    ]
    mock_session.execute.return_value = mock_cursor

    use_case = AICommandUseCase(
        plugin_repo=MagicMock(),
        ai_command_repo=MagicMock(),
        dsl_dry_run_repo=MagicMock(),
        role_repo=MagicMock(),
        mattermost_adapter=MagicMock(),
        n8n_adapter=MagicMock(),
        session=mock_session,
    )

    with patch(
        "app.infrastructure.database.set_session_tenant",
        new_callable=AsyncMock,
    ):
        handled, result = await use_case._execute_local_read(
            AICommandDTO(
                command_id=uuid.uuid4(),
                dsl_version="1.0",
                action="core.context.query",
                effect="read",
                parameters={"type": "Room"},
            ),
            ctx,
        )

    assert handled is True
    assert result["total"] == 1
    assert result["alerts"] == 0
    assert "Phòng họp C1-202" in result["markdown"]
    assert "salary" not in result["entities"][0]["payload"]


@pytest.mark.asyncio
async def test_prune_orphan_entities_deletes_stale_and_handles_empty_valid_set():
    """prune_orphan_entities xóa thực thể demo/mồ côi không còn trong plugin."""
    tid = uuid.uuid4()
    res_ready = MagicMock()
    res_ready.scalar.return_value = "context.entity_state"
    res_sp = MagicMock()
    res_del = MagicMock()
    res_del.fetchall.return_value = [("urn:ngsi-ld:Asset:old:gpu-h100",)]

    mock_session = AsyncMock()
    mock_session.execute.side_effect = [
        res_sp,  # SAVEPOINT sp_chk_entity_state
        res_ready,  # to_regclass
        res_sp,  # RELEASE SAVEPOINT
        res_sp,  # SAVEPOINT sp_prune_orphans
        res_del,  # DELETE NOT ANY(:valid_ids)
        res_sp,  # RELEASE SAVEPOINT
    ]

    with patch(
        "app.core.use_cases.context_auto_sync.set_session_tenant",
        new_callable=AsyncMock,
    ):
        pruned = await prune_orphan_entities(
            mock_session, tid, {"urn:ngsi-ld:Room:ictu:room-1"}
        )

    assert pruned == 1
    del_call = mock_session.execute.call_args_list[4]
    assert "DELETE FROM context.entity_state" in str(del_call.args[0])
    assert "ANY(:valid_ids)" in str(del_call.args[0])

    # Trường hợp không còn thực thể hợp lệ nào -> xóa toàn bộ theo tenant
    empty_session = AsyncMock()
    res_del_all = MagicMock()
    res_del_all.fetchall.return_value = [("old-1",), ("old-2",)]
    empty_session.execute.side_effect = [
        res_sp,
        res_ready,
        res_sp,
        res_sp,
        res_del_all,
        res_sp,
    ]
    with patch(
        "app.core.use_cases.context_auto_sync.set_session_tenant",
        new_callable=AsyncMock,
    ):
        pruned_all = await prune_orphan_entities(empty_session, tid, set())

    assert pruned_all == 2
    del_all_call = empty_session.execute.call_args_list[4]
    assert "ANY(:valid_ids)" not in str(del_all_call.args[0])


@pytest.mark.asyncio
async def test_extract_insert_target_table_and_clean_install_skips_sample_rows(
    tmp_path,
):
    """PLUGIN_INSTALL_SKIP_SAMPLE_ROWS=True chỉ bỏ qua INSERT mẫu vào bảng entity."""
    assert (
        _extract_insert_target_table(
            "-- comment\nINSERT INTO meeting_rooms (id, name) VALUES ('1', 'A');"
        )
        == "meeting_rooms"
    )
    assert (
        _extract_insert_target_table(
            'INSERT INTO "public"."hr_config" (id) VALUES (1);'
        )
        == "hr_config"
    )
    assert (
        _extract_insert_target_table(
            "CREATE TABLE IF NOT EXISTS meeting_rooms (id UUID);"
        )
        is None
    )

    from app.core.use_cases.plugin_install import PluginInstallUseCase

    plugin_dir = tmp_path / "demo-module"
    (plugin_dir / "db").mkdir(parents=True)
    (plugin_dir / "db" / "seed_data.sql").write_text(
        "CREATE TABLE IF NOT EXISTS demo_config (id UUID PRIMARY KEY);\n"
        "CREATE TABLE IF NOT EXISTS demo_items (id UUID PRIMARY KEY, name TEXT);\n"
        "INSERT INTO demo_config (id) VALUES ('11111111-1111-1111-1111-111111111111');\n"
        "INSERT INTO demo_items (id, name) VALUES ('22222222-2222-2222-2222-222222222222', 'Mẫu');\n",
        encoding="utf-8",
    )

    manifest = PluginManifest(
        name="demo-module",
        display_name="Demo",
        version="1.0.0",
        description="Demo",
        author="ICTU",
        license="AGPL-3.0-or-later",
        compatibility=ManifestCompatibility(proteus_os_min_version="1.0.0"),
        database={
            "tables": ["demo_config", "demo_items"],
            "seed_file": "db/seed_data.sql",
        },
        ngsi={
            "entities": [
                ManifestNGSIEntity(
                    table="demo_items",
                    type="DemoItem",
                    attributes=[ManifestNGSIAttribute(column="name", target="name")],
                )
            ]
        },
    )

    mock_session = AsyncMock()
    res_cols = MagicMock()
    res_cols.fetchall.return_value = []
    mock_session.execute.return_value = res_cols

    mock_parser = MagicMock()
    mock_parser.plugins_dir = tmp_path
    mock_parser.resolve_plugin_dir.return_value = plugin_dir

    use_case = PluginInstallUseCase(
        plugin_repo=MagicMock(),
        manifest_parser=mock_parser,
        n8n_adapter=MagicMock(),
        metabase_adapter=MagicMock(),
        keycloak_adapter=MagicMock(),
        mattermost_adapter=MagicMock(),
        event_bus=MagicMock(),
        session=mock_session,
    )
    ctx = TenantContext(
        tenant_id=uuid.uuid4(), user_id=uuid.uuid4(), roles=["tenant_admin"]
    )

    with patch(
        "app.core.use_cases.plugin_install.settings.PLUGIN_INSTALL_SKIP_SAMPLE_ROWS",
        True,
    ):
        await use_case._step_1_database(ctx, "demo-module", manifest)

    executed_sqls = [str(call.args[0]) for call in mock_session.execute.call_args_list]
    assert any("INSERT INTO demo_config" in s for s in executed_sqls)
    assert not any("INSERT INTO demo_items" in s for s in executed_sqls)
