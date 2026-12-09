# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Unit tests cho 6 lớp đảm bảo an toàn khi tạo Plugin & Workflow n8n."""

from __future__ import annotations

import json
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.external.local_manifest_parser import LocalManifestParser
from app.adapters.external.n8n_adapter import N8nAdapter, N8nAdapterError
from app.ai.plugin_synthesizer import PluginSynthesizer
from app.ai.studio_blueprint import (
    _build_create_workflow,
    build_manifest_and_sql_from_ui_schema,
    choose_domain_blueprint,
    publish_studio_plugin,
)
from app.core.domain.entities import PluginEntity, PluginStatus, TenantContext
from app.core.domain.exceptions import DSLInvalidParametersError
from app.core.domain.plugin_manifest import PluginManifest
from app.core.use_cases.dsl_validator import (
    DSLInvalidParametersError as ValidatorDSLInvalidParametersError,
)
from app.core.use_cases.dsl_validator import DSLValidator
from app.core.use_cases.plugin_action import PluginActionUseCase
from app.core.use_cases.plugin_contract_verifier import (
    assert_runtime_plugin_contracts,
    dry_run_seed_sql_postgres,
    extract_sql_schema,
    validate_action_payload_against_ui_schema,
    verify_runtime_plugin_contracts,
    verify_workflow_graph,
)
from app.core.use_cases.plugin_install import PluginInstallError, PluginInstallUseCase


def test_extract_sql_schema_handles_types_constraints_and_alter():
    sql = """
    -- Comment header
    CREATE TABLE IF NOT EXISTS "contract_items" (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        code VARCHAR(64) NOT NULL,
        "amount" NUMERIC(14, 2) NOT NULL DEFAULT 0,
        status VARCHAR(40) NOT NULL DEFAULT 'ACTIVE',
        CONSTRAINT uq_code UNIQUE (code)
    );
    ALTER TABLE contract_items ADD COLUMN IF NOT EXISTS notes TEXT;
    """
    schema = extract_sql_schema(sql)
    assert schema == {
        "contract_items": {"id", "code", "amount", "status", "notes"},
    }


def test_verify_workflow_graph_catches_structural_and_sql_errors():
    good_wf = {
        "nodes": [
            {
                "name": "Webhook",
                "type": "n8n-nodes-base.webhook",
                "parameters": {"path": "demo-items-read"},
            },
            {
                "name": "Query",
                "type": "n8n-nodes-base.postgres",
                "parameters": {
                    "query": "SELECT id, name, status FROM {{TENANT_SCHEMA}}.demo_items;",
                    "options": {},
                },
            },
        ],
        "connections": {
            "Webhook": {"main": [[{"node": "Query", "type": "main", "index": 0}]]}
        },
    }
    assert (
        verify_workflow_graph(
            "workflows/read.json",
            good_wf,
            expected_webhook_path="demo-items-read",
            declared_tables={"demo_items"},
            table_columns={"demo_items": {"id", "name", "status"}},
            trigger="webhook",
        )
        == []
    )

    bad_wf = {
        "nodes": [
            {"name": "Dup", "type": "n8n-nodes-base.code", "parameters": {}},
            {
                "name": "Dup",
                "type": "n8n-nodes-base.postgres",
                "parameters": {
                    "query": "INSERT INTO {{TENANT_SCHEMA}}.missing_tbl (ghost_col) VALUES ($1);",
                    "additionalFields": {"queryParams": "={{$json.id}}"},
                },
            },
        ],
        "connections": {
            "GhostSrc": {"main": [[{"node": "MissingTarget", "type": "main"}]]},
            "Dup": {"main": [[{"node": "MissingTarget", "type": "main"}]]},
        },
    }
    errs = verify_workflow_graph(
        "workflows/bad.json",
        bad_wf,
        expected_webhook_path="demo-items-read",
        declared_tables={"demo_items"},
        table_columns={"demo_items": {"id", "name", "status"}},
        trigger="webhook",
    )
    joined = "\n".join(errs)
    assert "trùng tên node" in joined
    assert "additionalFields.queryParams" in joined
    assert "TENANT_SCHEMA" not in joined  # query has {{TENANT_SCHEMA}}
    assert "missing_tbl" in joined
    assert "GhostSrc" in joined
    assert "MissingTarget" in joined
    assert "n8n-nodes-base.webhook" in joined


def test_verify_workflow_graph_checks_missing_columns_and_schema_placeholder():
    wf = {
        "nodes": [
            {
                "name": "Webhook",
                "type": "n8n-nodes-base.webhook",
                "parameters": {"path": "wrong-path"},
            },
            {
                "name": "PG1",
                "type": "n8n-nodes-base.postgres",
                "parameters": {"query": "SELECT id FROM demo_items;"},
            },
            {
                "name": "PG2",
                "type": "n8n-nodes-base.postgres",
                "parameters": {
                    "query": (
                        "INSERT INTO {{TENANT_SCHEMA}}.demo_items (name, nope_col) VALUES ($1, $2);"
                    )
                },
            },
            {
                "name": "PG3",
                "type": "n8n-nodes-base.postgres",
                "parameters": {
                    "query": "UPDATE {{TENANT_SCHEMA}}.demo_items SET nope_upd = $1 WHERE id = $2;"
                },
            },
            {
                "name": "PG4",
                "type": "n8n-nodes-base.postgres",
                "parameters": {
                    "query": "SELECT id, nope_sel FROM {{TENANT_SCHEMA}}.demo_items;"
                },
            },
        ],
        "connections": {},
    }
    errs = verify_workflow_graph(
        "workflows/bad_sql.json",
        wf,
        expected_webhook_path="expected-path",
        declared_tables={"demo_items"},
        table_columns={"demo_items": {"id", "name", "status"}},
        trigger="webhook",
    )
    joined = "\n".join(errs)
    assert "không khớp manifest webhook_path" in joined
    assert "thiếu placeholder" in joined
    assert "nope_col" in joined
    assert "nope_upd" in joined
    assert "nope_sel" in joined


def test_verify_runtime_plugin_contracts_catches_dropped_sql_column():
    bp = choose_domain_blueprint(
        "Tên phân hệ: Quản lý Thư viện Số. Mô tả nghiệp vụ: Sách và bạn đọc"
    )
    manifest_yaml, seed_sql = build_manifest_and_sql_from_ui_schema(
        code_name=bp["code_name"],
        display_name=bp["display_name"],
        description=bp["description"],
        ui_schema=bp["ui_schema"],
        seed_rows=bp["seed_rows"],
    )
    import yaml

    from app.ai.studio_blueprint import build_workflows_from_ui_schema

    raw_manifest = yaml.safe_load(manifest_yaml)
    _, wf_files = build_workflows_from_ui_schema(
        bp["code_name"], bp["display_name"], bp["ui_schema"]
    )
    assert (
        verify_runtime_plugin_contracts(
            code_name=bp["code_name"],
            raw_manifest=raw_manifest,
            seed_sql=seed_sql,
            ui_schema=bp["ui_schema"],
            workflow_files=wf_files,
        )
        == []
    )

    # Cố tình xóa cột 'author' hoặc cột đầu tiên khỏi seed_sql
    first_col = bp["ui_schema"]["tabs"][0]["columns"][0]["key"]
    broken_sql = seed_sql.replace(f"    {first_col} ", f"    renamed_{first_col} ")
    with pytest.raises(ValueError, match="Kiểm định hợp đồng plugin thất bại"):
        assert_runtime_plugin_contracts(
            code_name=bp["code_name"],
            raw_manifest=raw_manifest,
            seed_sql=broken_sql,
            ui_schema=bp["ui_schema"],
            workflow_files=wf_files,
        )


@pytest.mark.asyncio
async def test_dry_run_seed_sql_postgres_runs_in_savepoint_and_always_rolls_back():
    executed_sqls: list[str] = []

    async def _exec(stmt, *args, **kwargs):
        sql = str(stmt)
        executed_sqls.append(sql)
        res = MagicMock()
        if "information_schema.columns" in sql:
            res.fetchall.return_value = [
                ("demo_items", "id"),
                ("demo_items", "name"),
                ("demo_items", "status"),
            ]
        else:
            res.fetchall.return_value = []
        return res

    session = AsyncMock(spec=AsyncSession)
    session.execute.side_effect = _exec

    cols = await dry_run_seed_sql_postgres(
        session,
        "CREATE TABLE IF NOT EXISTS demo_items (id UUID PRIMARY KEY, name TEXT, status VARCHAR(20));",
    )
    assert cols == {"demo_items": {"id", "name", "status"}}
    assert any(s.startswith("SAVEPOINT sp_dryrun_") for s in executed_sqls)
    assert any(s.startswith('CREATE SCHEMA "_dryrun_') for s in executed_sqls)
    assert any("statement_timeout TO '5s'" in s for s in executed_sqls)
    assert any(s.startswith("ROLLBACK TO SAVEPOINT sp_dryrun_") for s in executed_sqls)
    assert any(s.startswith("RELEASE SAVEPOINT sp_dryrun_") for s in executed_sqls)

    # Lỗi SQL thật vẫn phải ROLLBACK TO SAVEPOINT
    executed_sqls.clear()

    async def _exec_fail(stmt, *args, **kwargs):
        sql = str(stmt)
        executed_sqls.append(sql)
        if sql.strip().upper().startswith("CREATE TABLE"):
            raise RuntimeError("syntax error at or near BAD")
        return MagicMock()

    session.execute.side_effect = _exec_fail
    with pytest.raises(ValueError, match="Kiểm thử SQL trên PostgreSQL thất bại"):
        await dry_run_seed_sql_postgres(
            session,
            "CREATE TABLE IF NOT EXISTS demo_items (id UUID PRIMARY KEY);",
        )
    assert any(s.startswith("ROLLBACK TO SAVEPOINT sp_dryrun_") for s in executed_sqls)


@pytest.mark.asyncio
async def test_publish_studio_plugin_dry_run_and_atomic_swap(tmp_path):
    official_dir = tmp_path / "official"
    runtime_dir = tmp_path / "runtime"
    official_dir.mkdir()
    runtime_dir.mkdir()

    parser = LocalManifestParser()
    parser._plugins_dir = official_dir
    parser._runtime_plugins_dir = runtime_dir

    bp = choose_domain_blueprint(
        "Tên phân hệ: Quản lý Phòng Khám. Mô tả nghiệp vụ: Bệnh nhân và đơn thuốc"
    )
    manifest_yaml, seed_sql = build_manifest_and_sql_from_ui_schema(
        code_name=bp["code_name"],
        display_name=bp["display_name"],
        description=bp["description"],
        ui_schema=bp["ui_schema"],
        seed_rows=bp["seed_rows"],
    )

    repo = AsyncMock()
    repo.get_by_code_name.return_value = SimpleNamespace(id=uuid.uuid4())

    # Session giả lập trả về đúng schema từ extract_sql_schema
    extracted = extract_sql_schema(seed_sql)
    info_rows = [(tbl, col) for tbl, cols in extracted.items() for col in cols]

    async def _exec(stmt, *args, **kwargs):
        res = MagicMock()
        res.fetchall.return_value = (
            info_rows if "information_schema.columns" in str(stmt) else []
        )
        return res

    session = AsyncMock(spec=AsyncSession)
    session.execute.side_effect = _exec

    res = await publish_studio_plugin(
        code_name=bp["code_name"],
        display_name=bp["display_name"],
        description=bp["description"],
        manifest_yaml=manifest_yaml,
        seed_sql=seed_sql,
        ui_schema=bp["ui_schema"],
        reviewed=True,
        plugin_repo=repo,
        parser=parser,
        session=session,
    )
    assert res["status"] == "published"
    target = runtime_dir / bp["code_name"]
    assert (target / "manifest.yaml").is_file()
    assert not list(runtime_dir.glob(".staging_*"))
    assert not list(runtime_dir.glob(".backup_*"))

    # Nếu cập nhật lỗi hợp đồng (sửa tay seed_sql mất cột), thư mục cũ vẫn nguyên vẹn
    marker = target / "marker_keep.txt"
    marker.write_text("keep-me", encoding="utf-8")
    bad_seed = seed_sql.replace(
        f"    {bp['ui_schema']['tabs'][0]['columns'][0]['key']} ",
        "    dropped_col_x ",
    )
    with pytest.raises(ValueError, match="Kiểm định hợp đồng plugin thất bại"):
        await publish_studio_plugin(
            code_name=bp["code_name"],
            display_name=bp["display_name"],
            description=bp["description"],
            manifest_yaml=manifest_yaml,
            seed_sql=bad_seed,
            ui_schema=bp["ui_schema"],
            reviewed=True,
            plugin_repo=repo,
            parser=parser,
            session=None,
        )
    assert marker.read_text(encoding="utf-8") == "keep-me"
    assert not list(runtime_dir.glob(".staging_*"))


def test_create_workflow_uses_safe_sql_casts():
    tab = {
        "id": "orders",
        "label": "Đơn hàng",
        "table": "sales_orders",
        "singular": "Đơn",
        "statuses": [{"value": "ACTIVE", "label": "Hoạt động"}],
        "columns": [
            {"key": "name", "label": "Tên", "type": "text"},
            {"key": "amount", "label": "Giá trị", "type": "number"},
            {"key": "order_date", "label": "Ngày", "type": "date"},
            {"key": "status", "label": "Trạng thái", "type": "select"},
        ],
    }
    _, files_map = _build_create_workflow(
        code_name="sales-module",
        prefix="sales",
        display_name="Bán hàng",
        tab=tab,
        tab_slug="orders",
        tab_idx=0,
    )
    wf = next(iter(files_map.values()))
    pg_node = [n for n in wf["nodes"] if n["type"] == "n8n-nodes-base.postgres"][0]
    query = pg_node["parameters"]["query"]
    assert "CASE WHEN NULLIF(" in query
    assert "::numeric ELSE 0 END" in query
    assert "::date ELSE NULL END" in query


@pytest.mark.asyncio
async def test_synthesizer_self_repair_loop_succeeds_and_falls_back():
    valid_payload = {
        "code_name": "xe-tai-module",
        "display_name": "Quản lý Đội Xe Tải",
        "description": "Theo dõi đội xe tải vận chuyển.",
        "category": "Operations",
        "ui_schema": {
            "tabs": [
                {
                    "id": "trucks",
                    "label": "Đội xe",
                    "table": "xe_trucks",
                    "singular": "Xe",
                    "status_field": "status",
                    "statuses": [
                        {"value": "ACTIVE", "label": "Hoạt động", "tone": "success"}
                    ],
                    "columns": [
                        {
                            "key": "name",
                            "label": "Biển số",
                            "type": "text",
                            "required": True,
                        },
                        {
                            "key": "status",
                            "label": "Trạng thái",
                            "type": "select",
                            "required": True,
                        },
                    ],
                }
            ]
        },
        "seed_rows": {
            "xe_trucks": [{"name": "29C-12345", "status": "ACTIVE"}],
        },
    }

    llm = AsyncMock()
    llm.ainvoke.side_effect = [
        SimpleNamespace(content="{not valid json"),
        SimpleNamespace(content=json.dumps(valid_payload)),
    ]
    synth = PluginSynthesizer(llm=llm)
    bp = await synth.synthesize_blueprint("Quản lý đội xe tải")
    assert bp["source_mode"] == "backend_ai"
    assert bp["code_name"] == "xe-tai-module"
    assert llm.ainvoke.await_count == 2

    # Hết 3 lần vẫn lỗi -> fallback deterministic
    llm2 = AsyncMock()
    llm2.ainvoke.return_value = SimpleNamespace(content="bad-json")
    synth2 = PluginSynthesizer(llm=llm2)
    bp2 = await synth2.synthesize_blueprint("Quản lý phòng khám bệnh nhân")
    assert bp2["source_mode"] == "deterministic_fallback"
    assert llm2.ainvoke.await_count == 3


def _build_install_uc(tmp_path, workflows_meta, wf_json_by_file):
    plugindir = tmp_path / "custom-module"
    (plugindir / "workflows").mkdir(parents=True, exist_ok=True)
    for rel, payload in wf_json_by_file.items():
        p = plugindir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(payload), encoding="utf-8")

    manifest = PluginManifest(
        name="custom-module",
        display_name="Custom",
        version="1.0.0",
        description="Test",
        author="Test",
        license="AGPL-3.0-or-later",
        compatibility={"proteus_os_min_version": "1.0.0"},
        workflows=workflows_meta,
    )
    plugin_repo = AsyncMock()
    plugin_repo.get_by_code_name.return_value = PluginEntity(
        id=uuid.uuid4(),
        code_name="custom-module",
        display_name="Custom",
        version="1.0.0",
    )
    plugin_repo.get_installation_status.return_value = None

    parser = MagicMock()
    parser.plugins_dir = tmp_path
    parser.resolve_plugin_dir.return_value = plugindir
    parser.parse.return_value = manifest

    n8n = AsyncMock()
    n8n.list_workflows.return_value = []
    n8n.import_workflow.return_value = "wf-101"

    session = AsyncMock(spec=AsyncSession)
    res = MagicMock()
    res.fetchone.return_value = None
    res.fetchall.return_value = []
    session.execute.return_value = res

    uc = PluginInstallUseCase(
        plugin_repo=plugin_repo,
        manifest_parser=parser,
        n8n_adapter=n8n,
        metabase_adapter=AsyncMock(),
        keycloak_adapter=AsyncMock(),
        mattermost_adapter=AsyncMock(),
        session=session,
        event_bus=AsyncMock(),
    )
    return uc, plugin_repo, n8n


@pytest.mark.asyncio
async def test_install_strict_activation_fails_and_rolls_back(tmp_path):
    wf_json = {
        "nodes": [
            {
                "name": "Webhook",
                "type": "n8n-nodes-base.webhook",
                "parameters": {"path": "custom-items-create"},
            }
        ],
        "connections": {},
    }
    uc, plugin_repo, n8n = _build_install_uc(
        tmp_path,
        [
            {
                "id": "wf_custom_create",
                "file": "workflows/create.json",
                "name": "Create",
                "trigger": "webhook",
            }
        ],
        {"workflows/create.json": wf_json},
    )
    n8n.activate_workflow.side_effect = N8nAdapterError("activation failed")
    ctx = TenantContext(
        tenant_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        roles=["superadmin"],
    )

    with patch("app.core.use_cases.plugin_install.RoleRepository") as rr_cls:
        rr_cls.return_value.list_by_tenant = AsyncMock(return_value=[])
        with pytest.raises(PluginInstallError, match="Không thể kích hoạt workflow"):
            await uc.execute(ctx, "custom-module")

    n8n.delete_workflow.assert_awaited_once_with("wf-101")
    assert (
        plugin_repo.update_status.call_args.kwargs["status"]
        == PluginStatus.FAILED_DIRTY
    )


@pytest.mark.asyncio
async def test_install_webhook_collision_raises_and_rolls_back(tmp_path):
    ctx = TenantContext(
        tenant_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        roles=["superadmin"],
    )
    tenant_short = str(ctx.tenant_id).replace("-", "")[:8]
    wf_json = {
        "nodes": [
            {
                "name": "Webhook",
                "type": "n8n-nodes-base.webhook",
                "parameters": {"path": "custom-items-read"},
            }
        ],
        "connections": {},
    }
    uc, _, n8n = _build_install_uc(
        tmp_path,
        [
            {
                "id": "wf_custom_read",
                "file": "workflows/items_read.json",
                "name": "Read",
                "trigger": "webhook",
            }
        ],
        {"workflows/items_read.json": wf_json},
    )
    n8n.list_workflows.return_value = [
        {
            "id": "existing-1",
            "active": True,
            "nodes": [
                {
                    "type": "n8n-nodes-base.webhook",
                    "parameters": {"path": f"t_{tenant_short}_custom-items-read"},
                }
            ],
        }
    ]
    with patch("app.core.use_cases.plugin_install.RoleRepository") as rr_cls:
        rr_cls.return_value.list_by_tenant = AsyncMock(return_value=[])
        with pytest.raises(PluginInstallError, match="đã tồn tại trên n8n"):
            await uc.execute(ctx, "custom-module")
    n8n.import_workflow.assert_not_awaited()


@pytest.mark.asyncio
async def test_install_smoke_test_success_and_failure_diagnostic(tmp_path):
    ctx = TenantContext(
        tenant_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        roles=["superadmin"],
    )
    wf_json = {
        "nodes": [
            {
                "name": "Webhook",
                "type": "n8n-nodes-base.webhook",
                "parameters": {"path": "custom-items-read"},
            }
        ],
        "connections": {},
    }
    uc, plugin_repo, n8n = _build_install_uc(
        tmp_path,
        [
            {
                "id": "wf_custom_items_read",
                "file": "workflows/items_read.json",
                "name": "Read",
                "trigger": "webhook",
            }
        ],
        {"workflows/items_read.json": wf_json},
    )
    n8n.trigger_webhook.return_value = {"data": [], "count": 0}

    with patch("app.core.use_cases.plugin_install.RoleRepository") as rr_cls:
        rr_cls.return_value.list_by_tenant = AsyncMock(return_value=[])
        await uc.execute(ctx, "custom-module")

    n8n.trigger_webhook.assert_awaited_once()
    assert plugin_repo.update_status.call_args.kwargs["status"] == PluginStatus.ACTIVE

    # Trường hợp smoke test lỗi -> gọi diagnostic & rollback
    uc2, plugin_repo2, n8n2 = _build_install_uc(
        tmp_path,
        [
            {
                "id": "wf_custom_items_read",
                "file": "workflows/items_read.json",
                "name": "Read",
                "trigger": "webhook",
            }
        ],
        {"workflows/items_read.json": wf_json},
    )
    n8n2.trigger_webhook.side_effect = N8nAdapterError("HTTP 500")
    n8n2.get_latest_failed_execution.return_value = {
        "execution_id": "ex-1",
        "node": "Query Records",
        "message": "column foo does not exist",
    }
    with patch("app.core.use_cases.plugin_install.RoleRepository") as rr_cls:
        rr_cls.return_value.list_by_tenant = AsyncMock(return_value=[])
        with pytest.raises(PluginInstallError, match="Query Records"):
            await uc2.execute(ctx, "custom-module")

    n8n2.get_latest_failed_execution.assert_awaited_once_with("wf-101")
    n8n2.delete_workflow.assert_awaited_once_with("wf-101")
    assert (
        plugin_repo2.update_status.call_args.kwargs["status"]
        == PluginStatus.FAILED_DIRTY
    )


@pytest.mark.asyncio
async def test_plugin_action_and_dsl_validator_reject_bad_ui_schema_payload(tmp_path):
    plugindir = tmp_path / "sales-module"
    (plugindir / "workflows").mkdir(parents=True)
    (plugindir / "workflows" / "orders_create.json").write_text(
        json.dumps(
            {
                "nodes": [
                    {
                        "type": "n8n-nodes-base.webhook",
                        "parameters": {"path": "sales-orders-create"},
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    ui_schema = {
        "tabs": [
            {
                "id": "orders",
                "table": "sales_orders",
                "status_field": "status",
                "statuses": [
                    {"value": "ACTIVE", "label": "Hoạt động"},
                    {"value": "PENDING", "label": "Chờ duyệt"},
                ],
                "columns": [
                    {"key": "name", "label": "Tên đơn", "type": "text"},
                    {"key": "amount", "label": "Số tiền", "type": "number"},
                    {"key": "order_date", "label": "Ngày đặt", "type": "date"},
                    {"key": "status", "label": "Trạng thái", "type": "select"},
                ],
            }
        ]
    }
    (plugindir / "ui_schema.json").write_text(json.dumps(ui_schema), encoding="utf-8")

    # Direct helper checks
    assert (
        validate_action_payload_against_ui_schema(
            "wf_sales_orders_create",
            {
                "name": "Đơn A",
                "amount": 1500,
                "order_date": "2026-12-09",
                "status": "ACTIVE",
            },
            ui_schema,
        )
        == []
    )
    errs = validate_action_payload_against_ui_schema(
        "wf_sales_orders_create",
        {"amount": "abc", "order_date": "2026-02-31", "status": "BOGUS"},
        ui_schema,
    )
    assert len(errs) == 3

    manifest = PluginManifest(
        name="sales-module",
        display_name="Sales",
        version="1.0.0",
        description="Test",
        author="Test",
        license="AGPL-3.0-or-later",
        compatibility={"proteus_os_min_version": "1.0.0"},
        workflows=[
            {
                "id": "wf_sales_orders_create",
                "file": "workflows/orders_create.json",
                "name": "Create Order",
                "trigger": "webhook",
            }
        ],
    )
    parser = MagicMock()
    parser.plugins_dir = tmp_path
    parser.resolve_plugin_dir.return_value = plugindir
    parser.parse.return_value = manifest
    parser.list_plugins.return_value = ["sales-module"]

    repo = AsyncMock()
    repo.get_by_code_name.return_value = SimpleNamespace(id=uuid.uuid4())
    repo.get_installation_status.return_value = PluginStatus.ACTIVE
    repo.get_tenant_plugin_status_by_code.return_value = PluginStatus.ACTIVE

    role_repo = AsyncMock()
    role_repo.get_user_permissions.return_value = ["sales:orders:write"]
    n8n = AsyncMock()
    n8n.trigger_webhook.return_value = {"ok": True}

    ctx = TenantContext(
        tenant_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        roles=["sales_user"],
    )
    action_uc = PluginActionUseCase(
        plugin_repo=repo,
        manifest_parser=parser,
        n8n_adapter=n8n,
        role_repo=role_repo,
    )
    with pytest.raises(DSLInvalidParametersError, match="Số tiền"):
        await action_uc.execute(
            ctx,
            "sales-module",
            "wf_sales_orders_create",
            {"name": "Đơn A", "amount": "not-a-num"},
        )
    n8n.trigger_webhook.assert_not_awaited()

    await action_uc.execute(
        ctx,
        "sales-module",
        "wf_sales_orders_create",
        {
            "name": "Đơn A",
            "amount": 100,
            "order_date": "2026-12-09",
            "status": "ACTIVE",
        },
    )
    n8n.trigger_webhook.assert_awaited_once()

    dsl_val = DSLValidator(
        plugin_repo=repo,
        role_repo=role_repo,
        tenant_id=str(ctx.tenant_id),
        user_id=str(ctx.user_id),
        manifest_parser=parser,
        roles=["sales_user"],
    )
    with pytest.raises(ValidatorDSLInvalidParametersError, match="YYYY-MM-DD"):
        await dsl_val.validate(
            {
                "version": "1.0",
                "action": "sales.wf_sales_orders_create",
                "parameters": {"name": "Đơn B", "order_date": "invalid-date"},
            }
        )


@pytest.mark.asyncio
async def test_n8n_adapter_get_latest_failed_execution():
    client = AsyncMock(spec=httpx.AsyncClient)
    ok_resp = MagicMock()
    ok_resp.status_code = 200
    ok_resp.json.return_value = {
        "data": [
            {
                "id": "exec-77",
                "data": {
                    "resultData": {
                        "lastNodeExecuted": "Insert Record",
                        "error": {
                            "message": "null value in column name",
                            "node": {"name": "Insert Record"},
                        },
                    }
                },
            }
        ]
    }
    client.get.return_value = ok_resp
    adapter = N8nAdapter(client=client)

    diag = await adapter.get_latest_failed_execution("wf-1")
    assert diag == {
        "execution_id": "exec-77",
        "node": "Insert Record",
        "message": "null value in column name",
    }

    client.get.side_effect = httpx.ConnectError("down")
    assert await adapter.get_latest_failed_execution("wf-1") is None


@pytest.mark.asyncio
async def test_install_smoke_test_retries_transient_404_then_succeeds_or_fails(
    tmp_path,
):
    ctx = TenantContext(
        tenant_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        roles=["superadmin"],
    )
    wf_json = {
        "nodes": [
            {
                "name": "Webhook",
                "type": "n8n-nodes-base.webhook",
                "parameters": {"path": "custom-items-read"},
            }
        ],
        "connections": {},
    }
    uc, plugin_repo, n8n = _build_install_uc(
        tmp_path,
        [
            {
                "id": "wf_custom_items_read",
                "file": "workflows/items_read.json",
                "name": "Read",
                "trigger": "webhook",
            }
        ],
        {"workflows/items_read.json": wf_json},
    )
    n8n.trigger_webhook.side_effect = [
        N8nAdapterError("n8n trigger_webhook failed: HTTP 404 — not registered"),
        {"data": [], "count": 0},
    ]

    with (
        patch("app.core.use_cases.plugin_install.RoleRepository") as rr_cls,
        patch(
            "app.core.use_cases.plugin_install.asyncio.sleep", new=AsyncMock()
        ) as mock_sleep,
    ):
        rr_cls.return_value.list_by_tenant = AsyncMock(return_value=[])
        await uc.execute(ctx, "custom-module")

    assert n8n.trigger_webhook.await_count == 2
    mock_sleep.assert_awaited_once_with(1.0)
    assert plugin_repo.update_status.call_args.kwargs["status"] == PluginStatus.ACTIVE

    # Hết 3 lần vẫn 404 -> phải fail & rollback
    uc2, plugin_repo2, n8n2 = _build_install_uc(
        tmp_path,
        [
            {
                "id": "wf_custom_items_read",
                "file": "workflows/items_read.json",
                "name": "Read",
                "trigger": "webhook",
            }
        ],
        {"workflows/items_read.json": wf_json},
    )
    n8n2.trigger_webhook.side_effect = N8nAdapterError(
        "n8n trigger_webhook failed: HTTP 404 — The requested webhook is not registered"
    )
    n8n2.get_latest_failed_execution.return_value = None
    with (
        patch("app.core.use_cases.plugin_install.RoleRepository") as rr_cls,
        patch(
            "app.core.use_cases.plugin_install.asyncio.sleep", new=AsyncMock()
        ) as mock_sleep2,
    ):
        rr_cls.return_value.list_by_tenant = AsyncMock(return_value=[])
        with pytest.raises(PluginInstallError, match="404"):
            await uc2.execute(ctx, "custom-module")

    assert n8n2.trigger_webhook.await_count == 3
    assert mock_sleep2.await_count == 2
    n8n2.delete_workflow.assert_awaited_once_with("wf-101")
    assert (
        plugin_repo2.update_status.call_args.kwargs["status"]
        == PluginStatus.FAILED_DIRTY
    )


def test_studio_sql_literal_normalizes_dates():
    from app.ai.studio_blueprint import _sql_literal

    assert _sql_literal("2026-12-08", "date") == "'2026-12-08'"
    assert _sql_literal("2026-12-08T10:30:00Z", "date") == "'2026-12-08'"
    assert _sql_literal("08/12/2026", "date") == "'2026-12-08'"
    assert _sql_literal("8-12-2026", "date") == "'2026-12-08'"
    assert _sql_literal("2026-02-31", "date") == "NULL"
    assert _sql_literal("Chưa xác định", "date") == "NULL"
