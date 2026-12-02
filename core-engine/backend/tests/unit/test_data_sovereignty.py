# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Unit tests cho Epic 1 — Data Sovereignty (#889 - #894)."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.domain.entities import TenantContext
from app.core.domain.exceptions import DSLInvalidParametersError
from app.core.use_cases.data_export import (
    DataExportUseCase,
    ExportResultDTO,
    run_nightly_data_export,
)
from app.entrypoints.dependencies import (
    get_current_tenant_context,
    get_data_export_use_case,
)
from app.infrastructure.config import Settings
from main import app


def _make_mock_session(rows_by_table: dict[str, list[dict]]):
    """Tạo AsyncSession giả theo dõi SQL WHERE tenant_id và RLS SET LOCAL."""
    session = AsyncMock()
    executed_queries: list[tuple[str, dict | None]] = []

    async def fake_execute(stmt, params=None):
        sql_str = str(stmt)
        executed_queries.append((sql_str, params))
        res = MagicMock()
        if "information_schema.tables" in sql_str:
            res.fetchall.return_value = [("hr_employees",)]
            return res
        if "SELECT * FROM" in sql_str:
            matched_rows: list[dict] = []
            for tname, trows in rows_by_table.items():
                if f'"{tname}"' in sql_str:
                    tid_param = str((params or {}).get("tid", ""))
                    if tid_param:
                        matched_rows = [
                            r
                            for r in trows
                            if str(r.get("tenant_id", tid_param)) == tid_param
                        ]
                    else:
                        matched_rows = list(trows)
                    break
            mapping_res = MagicMock()
            mapping_res.all.return_value = matched_rows
            res.mappings.return_value = mapping_res
            return res
        res.fetchall.return_value = []
        return res

    session.execute = AsyncMock(side_effect=fake_execute)
    return session, executed_queries


@pytest.mark.asyncio
async def test_data_export_json_and_sha256_tenant_isolation(tmp_path: Path):
    tenant_a = uuid.uuid4()
    tenant_b = uuid.uuid4()

    rows = {
        "users": [
            {"id": str(uuid.uuid4()), "tenant_id": str(tenant_a), "email": "a@org.vn"},
            {"id": str(uuid.uuid4()), "tenant_id": str(tenant_b), "email": "b@evil.vn"},
        ],
        "roles": [
            {"id": str(uuid.uuid4()), "tenant_id": str(tenant_a), "name": "admin"},
        ],
    }
    session, queries = _make_mock_session(rows)
    snapshot_repo = AsyncMock()
    snapshot_repo.create = AsyncMock(return_value=SimpleNamespace(id=uuid.uuid4()))

    uc = DataExportUseCase(
        session=session,
        snapshot_repo=snapshot_repo,
        export_dir=tmp_path,
    )
    result = await uc.execute(
        tenant_id=tenant_a,
        tables=["users", "roles"],
        export_format="json",
    )

    assert result.tenant_id == str(tenant_a)
    assert result.format == "json"
    assert str(tenant_a) in result.filename
    assert result.filename.endswith(".json")
    assert result.row_count == 2

    written_path = Path(result.path)
    assert written_path.exists()
    raw_bytes = written_path.read_bytes()
    assert hashlib.sha256(raw_bytes).hexdigest() == result.checksum

    payload = json.loads(raw_bytes.decode("utf-8"))
    assert payload["tenant_id"] == str(tenant_a)
    assert len(payload["tables"]["users"]) == 1
    assert payload["tables"]["users"][0]["email"] == "a@org.vn"
    assert all("b@evil.vn" not in r.values() for r in payload["tables"]["users"])
    assert any(
        "set_config('app.current_tenant_id'" in q and str(tenant_a) in str(p)
        for q, p in queries
    )
    snapshot_repo.create.assert_awaited_once()


@pytest.mark.asyncio
async def test_data_export_csv_and_plugin_schema_table(tmp_path: Path):
    tenant_a = uuid.uuid4()
    rows = {
        "hr_employees": [
            {"id": str(uuid.uuid4()), "full_name": "Nguyen Van A", "status": "ACTIVE"},
        ]
    }
    session, _ = _make_mock_session(rows)
    uc = DataExportUseCase(session=session, export_dir=tmp_path)

    result = await uc.execute(
        tenant_id=tenant_a,
        tables=["hr_employees"],
        export_format="csv",
    )

    assert result.format == "csv"
    assert result.filename.endswith(".csv")
    written_path = Path(result.path)
    assert hashlib.sha256(written_path.read_bytes()).hexdigest() == result.checksum

    with written_path.open("r", encoding="utf-8") as f:
        parsed = list(csv.DictReader(f))
    assert len(parsed) == 1
    assert parsed[0]["full_name"] == "Nguyen Van A"


@pytest.mark.asyncio
async def test_data_export_rejects_disallowed_table_or_format(tmp_path: Path):
    tenant_a = uuid.uuid4()
    session, _ = _make_mock_session({})
    uc = DataExportUseCase(session=session, export_dir=tmp_path)

    with pytest.raises(DSLInvalidParametersError):
        await uc.execute(tenant_a, tables=["pg_shadow"], export_format="json")

    with pytest.raises(DSLInvalidParametersError):
        await uc.execute(tenant_a, tables=["users"], export_format="xml")


@pytest.mark.asyncio
async def test_export_router_rbac_and_missing_auth():
    tenant_id = uuid.uuid4()
    user_id = uuid.uuid4()

    # 1. Thiếu Authorization → 401/403 từ HTTPBearer
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        unauth = await client.post("/api/v1/export", json={"format": "json"})
        assert unauth.status_code in (401, 403)

    # 2. User thường không phải tenant_admin → 403 Forbidden
    viewer_ctx = TenantContext(
        tenant_id=tenant_id,
        user_id=user_id,
        roles=["employee"],
        full_name="Employee",
    )
    app.dependency_overrides[get_current_tenant_context] = lambda: viewer_ctx
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/api/v1/export",
                json={"format": "json"},
                headers={"Authorization": "Bearer fake"},
            )
            assert resp.status_code == 403
    finally:
        app.dependency_overrides.clear()

    # 3. tenant_admin → 200 OK
    admin_ctx = TenantContext(
        tenant_id=tenant_id,
        user_id=user_id,
        roles=["tenant_admin"],
        full_name="Admin",
    )
    mock_uc = AsyncMock()
    mock_uc.execute.return_value = ExportResultDTO(
        snapshot_id=str(uuid.uuid4()),
        tenant_id=str(tenant_id),
        path=f"data/exports/{tenant_id}/{tenant_id}_20261202T000000Z.json",
        filename=f"{tenant_id}_20261202T000000Z.json",
        checksum="a" * 64,
        format="json",
        tables=["users"],
        row_count=1,
        size_bytes=128,
        created_at="2026-12-02T00:00:00+00:00",
    )
    app.dependency_overrides[get_current_tenant_context] = lambda: admin_ctx
    app.dependency_overrides[get_data_export_use_case] = lambda: mock_uc
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/api/v1/export",
                json={"format": "json", "tables": ["users"]},
                headers={"Authorization": "Bearer fake"},
            )
            assert resp.status_code == 200
            body = resp.json()
            assert body["checksum"] == "a" * 64
            assert body["format"] == "json"
            assert body["tenant_id"] == str(tenant_id)
    finally:
        app.dependency_overrides.clear()


def test_export_settings_defaults_and_env_override(monkeypatch: pytest.MonkeyPatch):
    default_cfg = Settings()
    assert default_cfg.EXPORT_DIR == "data/exports"
    assert default_cfg.export_formats_list == ["json", "csv"]
    assert default_cfg.EXPORT_RETENTION_DAYS == 30

    monkeypatch.setenv("EXPORT_DIR", "custom/exports")
    monkeypatch.setenv("EXPORT_FORMATS", "csv, invalid, JSON")
    monkeypatch.setenv("EXPORT_RETENTION_DAYS", "90")
    custom_cfg = Settings()
    assert custom_cfg.EXPORT_DIR == "custom/exports"
    assert custom_cfg.export_formats_list == ["csv", "json"]
    assert custom_cfg.EXPORT_RETENTION_DAYS == 90


@pytest.mark.asyncio
async def test_nightly_data_export_and_mattermost_alert_on_failure(tmp_path: Path):
    tenant_ok = uuid.uuid4()
    tenant_fail = uuid.uuid4()

    @asynccontextmanager
    async def session_factory():
        s = AsyncMock()

        async def exec_side_effect(stmt, params=None):
            sql_str = str(stmt)
            res = MagicMock()
            if "FROM tenants" in sql_str:
                res.fetchall.return_value = [(tenant_ok,), (tenant_fail,)]
                res.all.return_value = [(tenant_ok,), (tenant_fail,)]
                return res
            if "information_schema.tables" in sql_str:
                res.fetchall.return_value = []
                return res
            if "SELECT * FROM" in sql_str:
                tid = str((params or {}).get("tid", ""))
                if tid == str(tenant_fail):
                    raise RuntimeError("Simulated DB export failure")
                m = MagicMock()
                m.all.return_value = []
                res.mappings.return_value = m
                return res
            return res

        s.execute = AsyncMock(side_effect=exec_side_effect)
        s.add = MagicMock()
        s.flush = AsyncMock()
        s.commit = AsyncMock()
        yield s

    mm = AsyncMock()
    summary = await run_nightly_data_export(
        session_factory=session_factory,
        mattermost_adapter=mm,
        export_dir=tmp_path,
        formats=["json"],
        retention_days=30,
    )

    assert summary["tenants"] == 2
    assert summary["exported"] == 1
    assert len(summary["errors"]) == 1
    assert str(tenant_fail) in summary["errors"][0]
    mm.send_message.assert_awaited_once()


def test_cleanup_expired_files_respects_retention(tmp_path: Path):
    old_file = tmp_path / "old.json"
    new_file = tmp_path / "new.json"
    old_file.write_text("{}", encoding="utf-8")
    new_file.write_text("{}", encoding="utf-8")
    old_ts = time.time() - 40 * 86400
    os.utime(old_file, (old_ts, old_ts))

    uc = DataExportUseCase(session=AsyncMock(), export_dir=tmp_path)
    removed = uc.cleanup_expired_files(retention_days=30)
    assert removed == 1
    assert not old_file.exists()
    assert new_file.exists()


def test_data_snapshots_migration_has_rls_and_append_only_guard():
    mig_path = (
        Path(__file__).resolve().parents[2]
        / "migrations"
        / "versions"
        / "r2m3n4o5p6q7_add_data_snapshots.py"
    )
    sql_src = mig_path.read_text(encoding="utf-8")
    assert "ENABLE ROW LEVEL SECURITY" in sql_src
    assert "FORCE ROW LEVEL SECURITY" in sql_src
    assert "BEFORE UPDATE OR DELETE ON data_snapshots" in sql_src
    assert "fn_prevent_data_snapshot_mutation" in sql_src
