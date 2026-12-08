# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

import json
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.adapters.external.local_manifest_parser import LocalManifestParser
from app.ai.plugin_synthesizer import PluginSynthesizer
from app.ai.studio_blueprint import (
    build_manifest_and_sql_from_ui_schema,
    choose_domain_blueprint,
    infer_ui_schema_from_plugin,
    publish_studio_plugin,
)
from app.core.use_cases.action_catalog import (
    build_catalog_for_tenant,
    resolve_plugin_code,
    resolve_workflow_webhook_url,
    split_plugin_action,
)
from app.core.use_cases.plugin_action import PluginActionUseCase


@pytest.mark.asyncio
async def test_synthesize_blueprint_fallback_clinic():
    synthesizer = PluginSynthesizer(llm=None)
    bp = await synthesizer.synthesize_blueprint(
        "Tên phân hệ: Quản lý Phòng Khám. Mô tả nghiệp vụ: Hồ sơ bệnh nhân và đơn thuốc"
    )
    assert bp["code_name"] == "quan-ly-phong-kham-module"
    assert bp["source_mode"] == "deterministic_fallback"
    assert bp["status"] == "pending_review"
    assert len(bp["ui_schema"]["tabs"]) == 3
    assert len(bp["workflows_preview"]) == 8
    assert "CREATE TABLE IF NOT EXISTS" in bp["seed_sql"]
    assert "workflows/status_update.json" in bp["manifest_yaml"]
    assert "workflows/pending_alert.json" in bp["manifest_yaml"]


@pytest.mark.asyncio
async def test_synthesize_blueprint_with_llm():
    llm = AsyncMock()
    llm.ainvoke.return_value = SimpleNamespace(
        content=json.dumps(
            {
                "code_name": "xe-bus-module",
                "display_name": "Quản lý Tuyến Xe Buýt",
                "description": "Theo dõi tuyến xe và lịch trình tài xế.",
                "category": "Operations",
                "ui_schema": {
                    "kpis": [
                        {
                            "label": "Tổng tuyến xe",
                            "table": "xe_bus_routes",
                            "agg": "count",
                        }
                    ],
                    "tabs": [
                        {
                            "id": "routes",
                            "label": "Tuyến xe",
                            "table": "xe_bus_routes",
                            "singular": "Tuyến",
                            "status_field": "status",
                            "statuses": [
                                {
                                    "value": "ACTIVE",
                                    "label": "Đang chạy",
                                    "tone": "success",
                                }
                            ],
                            "columns": [
                                {
                                    "key": "route_code",
                                    "label": "Mã tuyến",
                                    "type": "text",
                                    "required": True,
                                },
                                {
                                    "key": "name",
                                    "label": "Tên tuyến",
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
                    ],
                },
                "seed_rows": {
                    "xe_bus_routes": [
                        {
                            "route_code": "T01",
                            "name": "Bến xe Thái Nguyên - ICTU",
                            "status": "ACTIVE",
                        }
                    ]
                },
            }
        )
    )
    synthesizer = PluginSynthesizer(llm=llm)
    bp = await synthesizer.synthesize_blueprint("Tạo plugin quản lý tuyến xe buýt")
    assert bp["source_mode"] == "backend_ai"
    assert bp["code_name"] == "xe-bus-module"
    assert "Bến xe Thái Nguyên - ICTU" in bp["seed_sql"]


@pytest.mark.asyncio
async def test_publish_studio_plugin_writes_runtime_and_blocks_unsafe(tmp_path):
    official_dir = tmp_path / "official"
    runtime_dir = tmp_path / "runtime"
    official_dir.mkdir()
    runtime_dir.mkdir()
    (official_dir / "hr-module").mkdir()
    (official_dir / "hr-module" / "manifest.yaml").write_text(
        "name: hr-module\n", encoding="utf-8"
    )

    parser = LocalManifestParser()
    parser._plugins_dir = official_dir
    parser._runtime_plugins_dir = runtime_dir

    bp = choose_domain_blueprint(
        "Tên phân hệ: Quản lý Thư viện Số. Mô tả nghiệp vụ: Quản lý sách và bạn đọc"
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

    # 1. Thiếu Admin review -> chặn
    with pytest.raises(ValueError, match="Human Review"):
        await publish_studio_plugin(
            code_name=bp["code_name"],
            display_name=bp["display_name"],
            description=bp["description"],
            manifest_yaml=manifest_yaml,
            seed_sql=seed_sql,
            ui_schema=bp["ui_schema"],
            reviewed=False,
            plugin_repo=repo,
            parser=parser,
        )

    # 2. Chạm plugin chính thức -> chặn
    with pytest.raises(ValueError, match="chính thức"):
        await publish_studio_plugin(
            code_name="hr-module",
            display_name="HR Fake",
            description="x",
            manifest_yaml=manifest_yaml,
            seed_sql=seed_sql,
            ui_schema=bp["ui_schema"],
            reviewed=True,
            plugin_repo=repo,
            parser=parser,
        )

    # 3. Hợp lệ -> ghi file declarative vào runtime_dir và upsert DB
    result = await publish_studio_plugin(
        code_name=bp["code_name"],
        display_name=bp["display_name"],
        description=bp["description"],
        manifest_yaml=manifest_yaml,
        seed_sql=seed_sql,
        ui_schema=bp["ui_schema"],
        reviewed=True,
        plugin_repo=repo,
        parser=parser,
    )
    assert result["status"] == "published"
    assert result["workflows_count"] == 8
    target = runtime_dir / bp["code_name"]
    assert (target / "manifest.yaml").exists()
    assert (target / "db" / "seed_data.sql").exists()
    assert (target / "ui_schema.json").exists()
    assert (target / "workflows" / "books_read.json").exists()
    assert (target / "workflows" / "books_create.json").exists()
    assert (target / "workflows" / "status_update.json").exists()
    assert (target / "workflows" / "pending_alert.json").exists()
    assert not (target / "main.py").exists()
    repo.upsert_from_manifest.assert_awaited_once()

    # Kiểm tra cấu trúc đa node n8n chuẩn trong file workflow vừa xuất bản
    status_wf = json.loads(
        (target / "workflows" / "status_update.json").read_text(encoding="utf-8")
    )
    assert "_license" in status_wf
    assert "{{TENANT_SCHEMA}}" in status_wf["nodes"][1]["parameters"]["query"]
    assert any(n["type"] == "n8n-nodes-base.if" for n in status_wf["nodes"])
    mm_nodes = [
        n for n in status_wf["nodes"] if n["type"] == "n8n-nodes-base.mattermost"
    ]
    assert mm_nodes and mm_nodes[0].get("continueOnFail") is True
    assert "Webhook" in status_wf["connections"]

    # action_catalog + plugin_action tự động nhận & giải mã webhook URL cho plugin runtime
    tid = uuid.uuid4()
    plugin_repo_mock = AsyncMock()
    plugin_repo_mock.list_installed.return_value = (
        [SimpleNamespace(code_name=bp["code_name"])],
        1,
    )
    actions = await build_catalog_for_tenant(plugin_repo_mock, parser, tid)
    wf_actions = [a for a in actions if a.action.endswith("_books_read")]
    assert wf_actions
    resolved_code = resolve_plugin_code("quan", manifest_parser=parser)
    assert resolved_code == bp["code_name"]
    split = split_plugin_action(wf_actions[0].action, manifest_parser=parser)
    assert split == (bp["code_name"], "wf_quan_ly_books_read")
    wh_url = resolve_workflow_webhook_url(
        parser, bp["code_name"], "wf_quan_ly_books_read", tenant_id=tid
    )
    assert f"t_{str(tid).replace('-', '')[:8]}_{bp['code_name']}-books-read" in wh_url

    action_uc = PluginActionUseCase(
        plugin_repo=AsyncMock(),
        manifest_parser=parser,
        n8n_adapter=AsyncMock(),
        role_repo=AsyncMock(),
    )
    wf_entry, _ = action_uc._resolve_workflow(
        bp["code_name"], "wf_quan_ly_books_create"
    )
    assert action_uc._resolve_webhook_url(bp["code_name"], wf_entry, tenant_id=tid)

    # LocalManifestParser đọc lại được plugin mới từ runtime_dir
    resolved = parser.resolve_plugin_dir(bp["code_name"])
    assert resolved == target.resolve()
    parsed = parser.parse(bp["code_name"])
    assert parsed.display_name == bp["display_name"]

    # infer_ui_schema_from_plugin đọc đúng ui_schema.json
    inferred = infer_ui_schema_from_plugin(bp["code_name"], parsed, resolved)
    assert inferred["source"] == "ui_schema.json"
    assert len(inferred["tabs"]) == len(bp["ui_schema"]["tabs"])


@pytest.mark.asyncio
async def test_catalog_disambiguates_multiple_runtime_plugins_with_same_first_segment(
    tmp_path,
):
    official_dir = tmp_path / "official"
    runtime_dir = tmp_path / "runtime"
    official_dir.mkdir()
    runtime_dir.mkdir()

    parser = LocalManifestParser()
    parser._plugins_dir = official_dir
    parser._runtime_plugins_dir = runtime_dir

    repo = AsyncMock()
    repo.get_by_code_name.return_value = SimpleNamespace(id=uuid.uuid4())

    for prompt in (
        "Tên phân hệ: Quản lý Phòng Khám. Mô tả nghiệp vụ: Bệnh nhân",
        "Tên phân hệ: Quản lý Kho Vật Tư. Mô tả nghiệp vụ: Vật tư tồn kho",
    ):
        bp = choose_domain_blueprint(prompt)
        m_yaml, s_sql = build_manifest_and_sql_from_ui_schema(
            code_name=bp["code_name"],
            display_name=bp["display_name"],
            description=bp["description"],
            ui_schema=bp["ui_schema"],
            seed_rows=bp["seed_rows"],
        )
        await publish_studio_plugin(
            code_name=bp["code_name"],
            display_name=bp["display_name"],
            description=bp["description"],
            manifest_yaml=m_yaml,
            seed_sql=s_sql,
            ui_schema=bp["ui_schema"],
            reviewed=True,
            plugin_repo=repo,
            parser=parser,
        )

    tenant_repo = AsyncMock()
    tenant_repo.list_installed.return_value = (
        [
            SimpleNamespace(code_name="quan-ly-phong-kham-module"),
            SimpleNamespace(code_name="quan-ly-kho-vat-tu-module"),
        ],
        2,
    )
    catalog = await build_catalog_for_tenant(
        tenant_repo, parser, uuid.uuid4(), include_static=False
    )
    action_names = {c.action for c in catalog}
    assert any(a.startswith("quan-ly-phong-kham.") for a in action_names)
    assert any(a.startswith("quan-ly-kho-vat-tu.") for a in action_names)


@pytest.mark.asyncio
async def test_multi_segment_plugin_permission_allowed_across_ai_and_records(tmp_path):
    """Role dạng training_internal_manager (training_internal:*:write) không bị từ chối khi action là training.*."""
    from app.core.domain.entities import PluginStatus, TenantContext
    from app.core.domain.exceptions import InsufficientPermissionsError
    from app.core.use_cases.dsl_validator import DSLPermissionDeniedError, DSLValidator
    from app.core.use_cases.plugin_records import PluginRecordsUseCase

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
database:
  tables:
    - "training_internal_enrollments"
workflows:
  - id: "wf_training_internal_enrollments_create"
    file: "workflows/enrollments_create.json"
    name: "Tạo đăng ký"
    trigger: "webhook"
""".strip() + "\n",
        encoding="utf-8",
    )

    tid = uuid.uuid4()
    uid = uuid.uuid4()
    plugin_repo = AsyncMock()
    plugin_repo.get_tenant_plugin_status_by_code.return_value = PluginStatus.ACTIVE
    role_repo = AsyncMock()

    # 1. Manager có training_internal:*:write -> PASS
    role_repo.get_user_permissions.return_value = [
        "training_internal:*:read",
        "training_internal:*:write",
    ]
    validator = DSLValidator(
        plugin_repo=plugin_repo,
        role_repo=role_repo,
        tenant_id=str(tid),
        user_id=str(uid),
        manifest_parser=parser,
        roles=["user"],
    )
    await validator._validate_plugin_workflow_action(
        "training.wf_training_internal_enrollments_create", {}
    )

    # 2. Viewer chỉ có read -> REJECT write (#684)
    role_repo.get_user_permissions.return_value = ["training_internal:*:read"]
    with pytest.raises(DSLPermissionDeniedError):
        await validator._validate_plugin_workflow_action(
            "training.wf_training_internal_enrollments_create", {}
        )

    # 3. User khác plugin (hr:*) -> REJECT
    role_repo.get_user_permissions.return_value = ["hr:*:write"]
    with pytest.raises(DSLPermissionDeniedError, match="training:\\*"):
        await validator._validate_plugin_workflow_action(
            "training.wf_training_internal_enrollments_create", {}
        )

    # 4. PluginActionUseCase & PluginRecordsUseCase đều chấp nhận training_internal:*:write
    ctx = TenantContext(tenant_id=tid, user_id=uid, roles=["user"])
    role_repo.get_user_permissions.return_value = ["training_internal:*:write"]
    action_uc = PluginActionUseCase(
        plugin_repo=plugin_repo,
        manifest_parser=parser,
        n8n_adapter=AsyncMock(),
        role_repo=role_repo,
    )
    await action_uc._require_action_permission(
        ctx,
        "training-internal-module",
        "wf_training_internal_enrollments_create",
        SimpleNamespace(name="Tạo đăng ký"),
    )

    records_uc = PluginRecordsUseCase(
        plugin_repo=plugin_repo,
        manifest_parser=parser,
        role_repo=role_repo,
        session=AsyncMock(),
    )
    await records_uc._require_table_permission(
        ctx, "training-internal-module", "training_internal_enrollments", "write"
    )
    role_repo.get_user_permissions.return_value = ["hr:*:write"]
    with pytest.raises(InsufficientPermissionsError):
        await records_uc._require_table_permission(
            ctx, "training-internal-module", "training_internal_enrollments", "write"
        )


@pytest.mark.asyncio
async def test_studio_write_bridge_persists_enrollment_and_workflow_uses_array_query_replacement(
    tmp_path,
):
    """Studio AI Bridge trích xuất đúng thực thể từ tiếng Việt và lưu DB kể cả khi n8n lỗi."""
    import json
    from unittest.mock import MagicMock

    from sqlalchemy.ext.asyncio import AsyncSession

    from app.ai.studio_blueprint import build_workflows_from_ui_schema
    from app.core.use_cases.ai_command import AICommandUseCase
    from app.core.use_cases.studio_ai_bridge import execute_studio_write_action

    ui_schema = {
        "display_name": "Đào tạo Nội bộ",
        "description": "Quản lý đào tạo nội bộ",
        "kpis": [],
        "tabs": [
            {
                "id": "enrollments",
                "label": "Đăng ký học",
                "table": "training_internal_enrollments",
                "singular": "Học viên",
                "status_field": "status",
                "statuses": [
                    {"value": "ACTIVE", "label": "Đang học", "tone": "success"}
                ],
                "columns": [
                    {
                        "key": "name",
                        "label": "Học viên",
                        "type": "text",
                        "required": True,
                    },
                    {
                        "key": "course_name",
                        "label": "Khóa học",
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
        ],
    }

    # Kiểm tra workflow create dùng queryReplacement dạng mảng (không tách dấu phẩy ở slice(0, 200))
    _entries, files_map = build_workflows_from_ui_schema(
        "training-internal-module", "Đào tạo Nội bộ", ui_schema
    )
    create_wf = files_map["workflows/enrollments_create.json"]
    pg_node = next(n for n in create_wf["nodes"] if n["name"] == "Insert Record")
    qr = pg_node["parameters"]["options"]["queryReplacement"]
    assert qr.startswith("={{[") and qr.endswith("]}}")

    official_dir = tmp_path / "official"
    runtime_dir = tmp_path / "runtime"
    official_dir.mkdir()
    runtime_dir.mkdir()
    parser = LocalManifestParser()
    parser._plugins_dir = official_dir
    parser._runtime_plugins_dir = runtime_dir

    plugin_dir = runtime_dir / "training-internal-module"
    plugin_dir.mkdir()
    (plugin_dir / "ui_schema.json").write_text(
        json.dumps(ui_schema, ensure_ascii=False), encoding="utf-8"
    )
    m_yaml, _s_sql = build_manifest_and_sql_from_ui_schema(
        code_name="training-internal-module",
        display_name="Đào tạo Nội bộ",
        description="Quản lý đào tạo nội bộ",
        ui_schema=ui_schema,
    )
    (plugin_dir / "manifest.yaml").write_text(m_yaml, encoding="utf-8")
    (plugin_dir / "workflows").mkdir()
    (plugin_dir / "workflows" / "enrollments_create.json").write_text(
        json.dumps(create_wf, ensure_ascii=False), encoding="utf-8"
    )

    tid = uuid.uuid4()
    requester_id = uuid.uuid4()
    approver_id = uuid.uuid4()
    cmd_id = uuid.uuid4()
    inserted_row = {
        "id": uuid.uuid4(),
        "name": "Nguyễn Thành Trung",
        "course_name": "Đào tạo hội nhập nhân viên mới",
        "status": "ACTIVE",
    }

    executed_calls: list[tuple[str, dict]] = []

    fake_session = MagicMock(spec=AsyncSession)

    async def fake_execute(sql_stmt, params=None):
        sql_str = str(sql_stmt)
        executed_calls.append((sql_str, dict(params or {})))
        result = MagicMock()
        if "INSERT INTO" in sql_str:
            result.mappings.return_value.first.return_value = inserted_row
        else:
            result.mappings.return_value.first.return_value = None
        return result

    fake_session.execute = AsyncMock(side_effect=fake_execute)

    ai_repo = AsyncMock()
    ai_repo._session = fake_session
    ai_repo.update_command_approval.return_value = 1
    ai_repo.get_command_by_id.return_value = {
        "id": cmd_id,
        "tenant_id": tid,
        "issued_by_user_id": requester_id,
        "status": "PENDING_APPROVAL",
        "effect": "write",
        "action": "training.wf_training_internal_enrollments_create",
        "parameters": {
            "raw_input": "thêm Nguyễn Thành Trung vào Đào tạo hội nhập nhân viên mới"
        },
        "approved_by_user_id": None,
    }

    handled, res = await execute_studio_write_action(
        ai_repo,
        parser,
        "training.wf_training_internal_enrollments_create",
        tid,
        {"raw_input": "thêm Nguyễn Thành Trung vào Đào tạo hội nhập nhân viên mới"},
    )
    assert handled is True
    assert res is not None and res["ok"] is True
    assert res["record"]["name"] == "Nguyễn Thành Trung"
    assert res["record"]["course_name"] == "Đào tạo hội nhập nhân viên mới"

    # Kiểm tra end-to-end process_approval vẫn approved khi n8n webhook lỗi
    n8n_adapter = AsyncMock()
    n8n_adapter.trigger_webhook.side_effect = RuntimeError("n8n webhook 404")
    user_repo = AsyncMock()
    user_repo.get_by_keycloak_id = AsyncMock(
        return_value=SimpleNamespace(
            id=approver_id,
            tenant_id=tid,
            roles=["general_manager"],
            is_active=True,
        )
    )
    role_repo = AsyncMock()
    role_repo.get_user_permissions.return_value = ["*"]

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
    outcome = await uc.process_approval(
        str(cmd_id),
        str(approver_id),
        "approve",
        approver_roles=["general_manager"],
    )
    assert outcome == "approved"
    ai_repo.update_execution_result.assert_awaited_once()


@pytest.mark.asyncio
async def test_synthesize_returns_seed_rows_and_ui_dedups_duplicate_columns():
    from app.ai.studio_blueprint import validate_and_normalize_ui_schema

    synthesizer = PluginSynthesizer(llm=None)
    bp = await synthesizer.synthesize_blueprint(
        "Tên phân hệ: Quản lý Đào tạo Nội bộ. Mô tả nghiệp vụ: Khóa học và học viên"
    )
    assert bp["category"] == "Operations"
    assert isinstance(bp["seed_rows"], dict) and len(bp["seed_rows"]) > 0

    norm = validate_and_normalize_ui_schema(
        {
            "tabs": [
                {
                    "id": "courses",
                    "label": "Khóa học",
                    "table": "dao_tao_courses",
                    "columns": [
                        {"key": "code", "label": "Mã lớp", "type": "text"},
                        {"key": "code", "label": "Mã lớp 2", "type": "text"},
                        {"key": "name", "label": "Tên khóa học", "type": "text"},
                    ],
                }
            ]
        },
        code_name="dao-tao-module",
        display_name="Đào tạo",
        description="Mô tả",
    )
    col_keys = [c["key"] for c in norm["tabs"][0]["columns"]]
    assert "code" in col_keys
    assert "code_2" in col_keys
    assert len(col_keys) == len(set(col_keys))


@pytest.mark.asyncio
async def test_publish_reconciles_workflows_and_prunes_stale_files(tmp_path):
    official_dir = tmp_path / "official"
    runtime_dir = tmp_path / "runtime"
    official_dir.mkdir()
    runtime_dir.mkdir()

    parser = LocalManifestParser()
    parser._plugins_dir = official_dir
    parser._runtime_plugins_dir = runtime_dir

    bp = choose_domain_blueprint(
        "Tên phân hệ: Quản lý Kho Vật Tư. Mô tả nghiệp vụ: Nhập xuất kho"
    )
    manifest_yaml, seed_sql = build_manifest_and_sql_from_ui_schema(
        code_name=bp["code_name"],
        display_name=bp["display_name"],
        description=bp["description"],
        ui_schema=bp["ui_schema"],
        seed_rows=bp["seed_rows"],
    )
    # Simulate stale 1-segment workflow id & leftover file from an earlier edit
    stale_yaml = manifest_yaml.replace("wf_quan_ly_", "wf_stale_")
    wf_dir = runtime_dir / bp["code_name"] / "workflows"
    wf_dir.mkdir(parents=True)
    stale_wf_file = wf_dir / "obsolete_old.json"
    stale_wf_file.write_text("{}", encoding="utf-8")

    repo = AsyncMock()
    repo.get_by_code_name.return_value = SimpleNamespace(id=uuid.uuid4())

    result = await publish_studio_plugin(
        code_name=bp["code_name"],
        display_name=bp["display_name"],
        description=bp["description"],
        manifest_yaml=stale_yaml,
        seed_sql=seed_sql,
        ui_schema=bp["ui_schema"],
        reviewed=True,
        plugin_repo=repo,
        parser=parser,
    )
    assert result["status"] == "published"
    assert not stale_wf_file.exists()

    parsed = parser.parse(bp["code_name"])
    assert all(not wf.id.startswith("wf_stale_") for wf in parsed.workflows)
    first_wf_file = runtime_dir / bp["code_name"] / parsed.workflows[0].file
    wf_payload = json.loads(first_wf_file.read_text(encoding="utf-8"))
    assert len(wf_payload.get("nodes", [])) >= 3


@pytest.mark.asyncio
async def test_studio_draft_load_and_delete_lifecycle(tmp_path):
    from app.ai.studio_blueprint import (
        StudioPluginInUseError,
        delete_studio_plugin,
        load_studio_plugin_draft,
    )

    official_dir = tmp_path / "official"
    runtime_dir = tmp_path / "runtime"
    official_dir.mkdir()
    runtime_dir.mkdir()
    (official_dir / "hr-module").mkdir()
    (official_dir / "hr-module" / "manifest.yaml").write_text(
        "name: hr-module\n", encoding="utf-8"
    )

    parser = LocalManifestParser()
    parser._plugins_dir = official_dir
    parser._runtime_plugins_dir = runtime_dir

    bp = choose_domain_blueprint(
        "Tên phân hệ: Quản lý Hợp Đồng. Mô tả nghiệp vụ: Theo dõi hợp đồng khách hàng"
    )
    manifest_yaml, seed_sql = build_manifest_and_sql_from_ui_schema(
        code_name=bp["code_name"],
        display_name=bp["display_name"],
        description=bp["description"],
        ui_schema=bp["ui_schema"],
        seed_rows=bp["seed_rows"],
    )
    repo = AsyncMock()
    plugin_id = uuid.uuid4()
    repo.get_by_code_name.return_value = SimpleNamespace(
        id=plugin_id, is_official=False
    )

    await publish_studio_plugin(
        code_name=bp["code_name"],
        display_name=bp["display_name"],
        description=bp["description"],
        manifest_yaml=manifest_yaml,
        seed_sql=seed_sql,
        ui_schema=bp["ui_schema"],
        reviewed=True,
        plugin_repo=repo,
        parser=parser,
    )

    draft = load_studio_plugin_draft(bp["code_name"], parser=parser)
    assert draft["code_name"] == bp["code_name"]
    assert draft["display_name"] == bp["display_name"]
    assert len(draft["ui_schema"]["tabs"]) == len(bp["ui_schema"]["tabs"])

    # Cannot delete official plugin
    with pytest.raises(ValueError, match="chính thức"):
        await delete_studio_plugin(
            code_name="hr-module", plugin_repo=repo, parser=parser
        )

    # Cannot delete while actively installed
    repo.count_active_installations = AsyncMock(return_value=1)
    with pytest.raises(StudioPluginInUseError, match="đang được cài đặt"):
        await delete_studio_plugin(
            code_name=bp["code_name"], plugin_repo=repo, parser=parser
        )
    assert (runtime_dir / bp["code_name"]).exists()

    # Delete succeeds once active installations = 0
    repo.count_active_installations = AsyncMock(return_value=0)
    repo.soft_delete_by_code_name = AsyncMock(return_value=True)
    deleted = await delete_studio_plugin(
        code_name=bp["code_name"], plugin_repo=repo, parser=parser
    )
    assert deleted["status"] == "deleted"
    assert not (runtime_dir / bp["code_name"]).exists()
    repo.soft_delete_by_code_name.assert_awaited_once_with(bp["code_name"])


@pytest.mark.asyncio
async def test_synthesize_and_publish_enforce_spec_32_table_prefix(tmp_path):
    """LLM trả bảng `cm_*` cho `contract-management-module` phải tự đổi thành `contract_*` theo §3.2."""
    llm = AsyncMock()
    llm.ainvoke.return_value = SimpleNamespace(
        content=json.dumps(
            {
                "code_name": "contract-management-module",
                "display_name": "Quản lý Hợp đồng",
                "description": "Theo dõi hợp đồng, thanh toán và gia hạn.",
                "category": "CRM",
                "ui_schema": {
                    "kpis": [
                        {
                            "label": "Tổng hợp đồng",
                            "table": "cm_contracts",
                            "agg": "count",
                        },
                        {
                            "label": "Đợt thanh toán chờ",
                            "table": "cm_payment_schedules",
                            "agg": "count_status",
                            "status": "PENDING",
                        },
                    ],
                    "tabs": [
                        {
                            "id": "contracts",
                            "label": "Hợp đồng",
                            "table": "cm_contracts",
                            "singular": "Hợp đồng",
                            "columns": [
                                {"key": "name", "label": "Tên HĐ", "type": "text"},
                                {
                                    "key": "status",
                                    "label": "Trạng thái",
                                    "type": "select",
                                },
                            ],
                        },
                        {
                            "id": "schedules",
                            "label": "Lịch thanh toán",
                            "table": "cm_payment_schedules",
                            "singular": "Đợt",
                            "columns": [
                                {
                                    "key": "name",
                                    "label": "Đợt thanh toán",
                                    "type": "text",
                                },
                                {
                                    "key": "status",
                                    "label": "Trạng thái",
                                    "type": "select",
                                },
                            ],
                        },
                        {
                            "id": "renewals",
                            "label": "Gia hạn",
                            "table": "cm_renewals",
                            "singular": "Gia hạn",
                            "columns": [
                                {
                                    "key": "name",
                                    "label": "Yêu cầu gia hạn",
                                    "type": "text",
                                },
                                {
                                    "key": "status",
                                    "label": "Trạng thái",
                                    "type": "select",
                                },
                            ],
                        },
                    ],
                },
                "seed_rows": {
                    "cm_contracts": [
                        {"name": "Hợp đồng ERP ICTU 2026", "status": "ACTIVE"}
                    ],
                    "cm_payment_schedules": [
                        {"name": "Thanh toán đợt 1", "status": "PENDING"}
                    ],
                    "cm_renewals": [
                        {"name": "Gia hạn gói bảo trì năm 2", "status": "PENDING"}
                    ],
                },
            }
        )
    )
    synthesizer = PluginSynthesizer(llm=llm)
    bp = await synthesizer.synthesize_blueprint("Quản lý hợp đồng")

    tab_tables = [t["table"] for t in bp["ui_schema"]["tabs"]]
    assert tab_tables == [
        "contract_contracts",
        "contract_payment_schedules",
        "contract_renewals",
    ]
    assert [k["table"] for k in bp["ui_schema"]["kpis"]] == [
        "contract_contracts",
        "contract_payment_schedules",
    ]
    assert "Hợp đồng ERP ICTU 2026" in bp["seed_sql"]
    assert "contract_contracts" in bp["manifest_yaml"]
    assert "cm_contracts" not in bp["manifest_yaml"]

    official_dir = tmp_path / "official"
    runtime_dir = tmp_path / "runtime"
    official_dir.mkdir()
    runtime_dir.mkdir()
    parser = LocalManifestParser()
    parser._plugins_dir = official_dir
    parser._runtime_plugins_dir = runtime_dir

    repo = AsyncMock()
    repo.get_by_code_name.return_value = SimpleNamespace(id=uuid.uuid4())

    published = await publish_studio_plugin(
        code_name=bp["code_name"],
        display_name=bp["display_name"],
        description=bp["description"],
        manifest_yaml=bp["manifest_yaml"],
        seed_sql=bp["seed_sql"],
        ui_schema=bp["ui_schema"],
        reviewed=True,
        plugin_repo=repo,
        parser=parser,
    )
    assert published["status"] == "published"


def _setup_training_plugin(tmp_path):
    ui_schema = {
        "display_name": "Đào tạo Nội bộ",
        "description": "Quản lý đào tạo nội bộ",
        "kpis": [],
        "tabs": [
            {
                "id": "courses",
                "label": "Khóa học",
                "table": "training_internal_courses",
                "singular": "Khóa học",
                "status_field": "status",
                "statuses": [
                    {"value": "ACTIVE", "label": "Đang mở", "tone": "success"}
                ],
                "columns": [
                    {"key": "name", "label": "Tên khóa học", "type": "text"},
                    {"key": "status", "label": "Trạng thái", "type": "select"},
                ],
            },
            {
                "id": "enrollments",
                "label": "Đăng ký học",
                "table": "training_internal_enrollments",
                "singular": "Học viên",
                "status_field": "status",
                "statuses": [
                    {"value": "ACTIVE", "label": "Đang học", "tone": "info"},
                    {"value": "COMPLETED", "label": "Hoàn thành", "tone": "success"},
                ],
                "columns": [
                    {
                        "key": "name",
                        "label": "Học viên",
                        "type": "text",
                        "required": True,
                    },
                    {
                        "key": "course_name",
                        "label": "Khóa học",
                        "type": "text",
                        "required": True,
                    },
                    {
                        "key": "progress",
                        "label": "Tiến độ (%)",
                        "type": "number",
                        "required": False,
                    },
                    {
                        "key": "status",
                        "label": "Trạng thái",
                        "type": "select",
                        "required": True,
                    },
                ],
            },
        ],
    }

    official_dir = tmp_path / "official"
    runtime_dir = tmp_path / "runtime"
    official_dir.mkdir(exist_ok=True)
    runtime_dir.mkdir(exist_ok=True)
    parser = LocalManifestParser()
    parser._plugins_dir = official_dir
    parser._runtime_plugins_dir = runtime_dir

    plugin_dir = runtime_dir / "training-internal-module"
    plugin_dir.mkdir(parents=True, exist_ok=True)
    (plugin_dir / "ui_schema.json").write_text(
        json.dumps(ui_schema, ensure_ascii=False), encoding="utf-8"
    )
    m_yaml, _ = build_manifest_and_sql_from_ui_schema(
        code_name="training-internal-module",
        display_name="Đào tạo Nội bộ",
        description="Quản lý đào tạo nội bộ",
        ui_schema=ui_schema,
    )
    (plugin_dir / "manifest.yaml").write_text(m_yaml, encoding="utf-8")
    return parser, ui_schema


@pytest.mark.asyncio
async def test_studio_write_bridge_updates_record_even_when_misrouted_to_create(
    tmp_path,
):
    """Lệnh sửa tiến độ không bao giờ INSERT thành dòng mới ngay cả khi AI chọn *_create."""
    from unittest.mock import MagicMock

    from sqlalchemy.ext.asyncio import AsyncSession

    from app.core.use_cases.studio_ai_bridge import execute_studio_write_action

    parser, _ = _setup_training_plugin(tmp_path)
    tid = uuid.uuid4()
    row_security = {
        "id": uuid.uuid4(),
        "name": "Nguyễn Thành Trung",
        "course_name": "An toàn bảo mật thông tin",
        "progress": 20,
        "status": "ACTIVE",
        "updated_at": "2026-12-08T00:00:00",
    }
    row_onboarding = {
        "id": uuid.uuid4(),
        "name": "Nguyễn Thành Trung",
        "course_name": "Đào tạo hội nhập nhân viên mới",
        "progress": 10,
        "status": "ACTIVE",
        "updated_at": "2026-12-08T00:00:00",
    }
    course_row = {
        "id": uuid.uuid4(),
        "name": "Đào tạo hội nhập nhân viên mới",
        "status": "ACTIVE",
    }

    executed_calls: list[tuple[str, dict]] = []
    fake_session = MagicMock(spec=AsyncSession)

    async def fake_execute(sql_stmt, params=None):
        sql_str = str(sql_stmt)
        pdict = dict(params or {})
        executed_calls.append((sql_str, pdict))
        result = MagicMock()
        if "SELECT * FROM" in sql_str and "training_internal_enrollments" in sql_str:
            result.mappings.return_value.all.return_value = [
                row_security,
                row_onboarding,
            ]
        elif "SELECT * FROM" in sql_str and "training_internal_courses" in sql_str:
            result.mappings.return_value.all.return_value = [course_row]
        elif "UPDATE " in sql_str:
            result.mappings.return_value.first.return_value = {
                **row_onboarding,
                "progress": pdict.get("u_0"),
            }
        else:
            result.mappings.return_value.all.return_value = []
            result.mappings.return_value.first.return_value = None
        return result

    fake_session.execute = AsyncMock(side_effect=fake_execute)
    ai_repo = AsyncMock()
    ai_repo._session = fake_session

    prompt = "sửa tiến độ học khóa đào tạo nhân viên mới của Nguyễn Thành Trung lên 60%"
    handled, res = await execute_studio_write_action(
        ai_repo,
        parser,
        "training.wf_training_internal_enrollments_create",
        tid,
        {"raw_input": prompt},
    )
    assert handled is True
    assert res is not None and res["ok"] is True
    assert res["operation"] == "update"
    assert res["table"] == "training_internal_enrollments"
    assert res["record"]["id"] == str(row_onboarding["id"])
    assert res["record"]["progress"] == 60
    assert any("UPDATE " in sql for sql, _ in executed_calls)
    assert not any("INSERT INTO" in sql for sql, _ in executed_calls)


@pytest.mark.asyncio
async def test_virtual_record_update_catalog_validation_and_approval_skips_n8n(
    tmp_path,
):
    """Catalog expose `<prefix>.wf_record_update`, DSLValidator kiểm soát RBAC và approval không gọi n8n."""
    from unittest.mock import MagicMock

    from sqlalchemy.ext.asyncio import AsyncSession

    from app.core.domain.entities import PluginStatus
    from app.core.use_cases.ai_command import AICommandUseCase
    from app.core.use_cases.dsl_validator import DSLPermissionDeniedError, DSLValidator

    parser, _ = _setup_training_plugin(tmp_path)
    tid = uuid.uuid4()
    uid = uuid.uuid4()

    plugin_repo = AsyncMock()
    plugin_repo.list_installed.return_value = (
        [SimpleNamespace(code_name="training-internal-module")],
        1,
    )
    plugin_repo.get_tenant_plugin_status_by_code.return_value = PluginStatus.ACTIVE

    catalog = await build_catalog_for_tenant(plugin_repo, parser, tid)
    update_actions = [a for a in catalog if a.action == "training.wf_record_update"]
    assert len(update_actions) == 1
    assert update_actions[0].effect_hint == "write"
    assert "progress=Tiến độ (%)" in update_actions[0].description

    role_repo = AsyncMock()
    role_repo.get_user_permissions.return_value = ["training_internal:*:write"]
    validator = DSLValidator(
        plugin_repo=plugin_repo,
        role_repo=role_repo,
        tenant_id=str(tid),
        user_id=str(uid),
        manifest_parser=parser,
        roles=["user"],
    )
    assert await validator.validate(
        {
            "dsl_version": "1.0",
            "action": "training.wf_record_update",
            "parameters": {
                "raw_input": "cập nhật tiến độ Nguyễn Thành Trung lên 100%",
                "target_name": "Nguyễn Thành Trung",
                "updates": {"progress": 100, "status": "COMPLETED"},
            },
        }
    )

    # Read-only viewer bị chặn
    role_repo.get_user_permissions.return_value = ["training_internal:*:read"]
    with pytest.raises(DSLPermissionDeniedError):
        await validator.validate(
            {
                "dsl_version": "1.0",
                "action": "training.wf_record_update",
                "parameters": {"raw_input": "sửa tiến độ"},
            }
        )

    # Role plugin khác bị chặn
    role_repo.get_user_permissions.return_value = ["hr:*:write"]
    with pytest.raises(DSLPermissionDeniedError):
        await validator.validate(
            {
                "dsl_version": "1.0",
                "action": "training.wf_record_update",
                "parameters": {"raw_input": "sửa tiến độ"},
            }
        )

    # End-to-end approval cập nhật DB và KHÔNG gọi n8n webhook
    rec_id = uuid.uuid4()
    existing = {
        "id": rec_id,
        "name": "Nguyễn Thành Trung",
        "course_name": "Đào tạo hội nhập nhân viên mới",
        "progress": 60,
        "status": "ACTIVE",
        "updated_at": "2026-12-08T00:00:00",
    }
    fake_session = MagicMock(spec=AsyncSession)

    async def fake_execute(sql_stmt, params=None):
        sql_str = str(sql_stmt)
        pdict = dict(params or {})
        result = MagicMock()
        if "SELECT * FROM" in sql_str and "training_internal_enrollments" in sql_str:
            result.mappings.return_value.all.return_value = [existing]
        elif "UPDATE " in sql_str:
            result.mappings.return_value.first.return_value = {
                **existing,
                "progress": pdict.get("u_0"),
                "status": pdict.get("u_1"),
            }
        else:
            result.mappings.return_value.all.return_value = []
        return result

    fake_session.execute = AsyncMock(side_effect=fake_execute)
    cmd_id = uuid.uuid4()
    requester_id = uuid.uuid4()
    approver_id = uuid.uuid4()
    ai_repo = AsyncMock()
    ai_repo._session = fake_session
    ai_repo.update_command_approval.return_value = 1
    ai_repo.get_command_by_id.return_value = {
        "id": cmd_id,
        "tenant_id": tid,
        "issued_by_user_id": requester_id,
        "status": "PENDING_APPROVAL",
        "effect": "write",
        "action": "training.wf_record_update",
        "parameters": {
            "raw_input": "cập nhật tiến độ Nguyễn Thành Trung lên 100% và trạng thái Hoàn thành",
            "target_name": "Nguyễn Thành Trung",
            "updates": {"progress": 100, "status": "COMPLETED"},
        },
        "approved_by_user_id": None,
    }
    n8n_adapter = AsyncMock()
    user_repo = AsyncMock()
    user_repo.get_by_keycloak_id = AsyncMock(
        return_value=SimpleNamespace(
            id=approver_id,
            tenant_id=tid,
            roles=["training_internal_manager"],
            is_active=True,
        )
    )
    role_repo.get_user_permissions.return_value = ["training_internal:*:write"]

    uc = AICommandUseCase(
        plugin_repo=plugin_repo,
        ai_command_repo=ai_repo,
        dsl_dry_run_repo=AsyncMock(),
        role_repo=role_repo,
        mattermost_adapter=AsyncMock(),
        n8n_adapter=n8n_adapter,
        manifest_parser=parser,
        user_repo=user_repo,
    )
    outcome = await uc.process_approval(
        str(cmd_id),
        str(approver_id),
        "approve",
        approver_roles=["training_internal_manager"],
    )
    assert outcome == "approved"
    n8n_adapter.trigger_webhook.assert_not_awaited()
    saved_res = ai_repo.update_execution_result.call_args[0][1]
    assert saved_res["record"]["progress"] == 100
    assert saved_res["record"]["status"] == "COMPLETED"


@pytest.mark.asyncio
async def test_studio_write_bridge_update_intent_missing_record_never_inserts(tmp_path):
    """Nếu yêu cầu sửa không tìm thấy bản ghi khớp, trả ok=False và không bao giờ INSERT."""
    from unittest.mock import MagicMock

    from sqlalchemy.ext.asyncio import AsyncSession

    from app.core.use_cases.studio_ai_bridge import execute_studio_write_action

    parser, _ = _setup_training_plugin(tmp_path)
    executed_calls: list[str] = []
    fake_session = MagicMock(spec=AsyncSession)

    async def fake_execute(sql_stmt, params=None):
        sql_str = str(sql_stmt)
        executed_calls.append(sql_str)
        result = MagicMock()
        result.mappings.return_value.all.return_value = [
            {
                "id": uuid.uuid4(),
                "name": "Trần Văn An",
                "course_name": "Kỹ năng mềm",
                "progress": 40,
                "status": "ACTIVE",
            }
        ]
        return result

    fake_session.execute = AsyncMock(side_effect=fake_execute)
    ai_repo = AsyncMock()
    ai_repo._session = fake_session

    handled, res = await execute_studio_write_action(
        ai_repo,
        parser,
        "training.wf_training_internal_enrollments_create",
        uuid.uuid4(),
        {"raw_input": "sửa tiến độ của Bùi Văn Không Tồn Tại lên 80%"},
    )
    assert handled is True
    assert res is not None and res["ok"] is False
    assert res["operation"] == "update"
    assert not any("INSERT INTO" in s for s in executed_calls)
    assert not any("UPDATE " in s for s in executed_calls)


@pytest.mark.asyncio
async def test_official_plugin_virtual_record_update_via_information_schema(tmp_path):
    """Plugin chính thức (không có ui_schema.json) dùng information_schema cho `<prefix>.wf_record_update`."""
    from unittest.mock import MagicMock

    from sqlalchemy.ext.asyncio import AsyncSession

    from app.core.use_cases.studio_ai_bridge import execute_studio_write_action

    official_dir = tmp_path / "official"
    runtime_dir = tmp_path / "runtime"
    official_dir.mkdir()
    runtime_dir.mkdir()
    asset_dir = official_dir / "asset-module"
    asset_dir.mkdir()
    (asset_dir / "manifest.yaml").write_text(
        """
name: "asset-module"
display_name: "Quản lý Tài sản"
version: "1.0.0"
description: "Quản lý thiết bị"
author: "Proteus"
license: "AGPL-3.0-or-later"
compatibility:
  proteus_os_min_version: "1.0.0"
database:
  tables:
    - "asset_items"
""".strip() + "\n",
        encoding="utf-8",
    )

    parser = LocalManifestParser()
    parser._plugins_dir = official_dir
    parser._runtime_plugins_dir = runtime_dir

    tid = uuid.uuid4()
    item_id = uuid.uuid4()
    item_row = {
        "id": item_id,
        "tenant_id": tid,
        "name": "Máy chiếu Sony VPL",
        "quantity": 3,
        "status": "ACTIVE",
        "updated_at": "2026-12-08T00:00:00",
    }
    captured_update: dict = {}
    fake_session = MagicMock(spec=AsyncSession)

    async def fake_execute(sql_stmt, params=None):
        sql_str = str(sql_stmt)
        pdict = dict(params or {})
        result = MagicMock()
        if "information_schema.columns" in sql_str:
            result.all.return_value = [
                ("id", "uuid"),
                ("tenant_id", "uuid"),
                ("name", "character varying"),
                ("quantity", "integer"),
                ("status", "character varying"),
                ("updated_at", "timestamp with time zone"),
            ]
        elif "SELECT * FROM" in sql_str and "asset_items" in sql_str:
            result.mappings.return_value.all.return_value = [item_row]
        elif "UPDATE " in sql_str:
            captured_update["sql"] = sql_str
            captured_update["params"] = pdict
            result.mappings.return_value.first.return_value = {
                **item_row,
                "quantity": pdict.get("u_0"),
            }
        return result

    fake_session.execute = AsyncMock(side_effect=fake_execute)
    ai_repo = AsyncMock()
    ai_repo._session = fake_session

    handled, res = await execute_studio_write_action(
        ai_repo,
        parser,
        "asset.wf_record_update",
        tid,
        {
            "raw_input": "cập nhật số lượng Máy chiếu Sony VPL lên 5",
            "updates": {"quantity": 5, "tenant_id": str(uuid.uuid4())},
        },
    )
    assert handled is True
    assert res is not None and res["ok"] is True
    assert res["record"]["quantity"] == 5
    assert "tenant_id =" not in captured_update["sql"]
    assert captured_update["params"]["u_0"] == 5


@pytest.mark.asyncio
async def test_ai_permission_denied_returns_friendly_vietnamese_message(tmp_path):
    """Thông báo từ chối quyền AI trả tiếng Việt gọn đẹp, không lộ UUID hay action kỹ thuật."""
    from app.core.domain.entities import AICommandStatus, PluginStatus, TenantContext
    from app.core.use_cases.ai_chat import AIChatDTO, AIChatUseCase
    from app.core.use_cases.ai_command import AICommandDTO, AICommandUseCase

    official_dir = tmp_path / "official"
    runtime_dir = tmp_path / "runtime"
    official_dir.mkdir()
    runtime_dir.mkdir()
    contract_dir = runtime_dir / "contract-management-module"
    contract_dir.mkdir()
    (contract_dir / "manifest.yaml").write_text(
        """
name: "contract-management-module"
display_name: "Quản lý Hợp đồng"
version: "1.0.0"
description: "Quản lý hợp đồng"
author: "Proteus AI"
license: "AGPL-3.0-or-later"
compatibility:
  proteus_os_min_version: "1.0.0"
workflows:
  - id: "wf_contract_managemen_contracts_read"
    file: "workflows/contracts_read.json"
    name: "Đọc hợp đồng"
    trigger: "webhook"
  - id: "wf_contract_managemen_contracts_create"
    file: "workflows/contracts_create.json"
    name: "Tạo hợp đồng"
    trigger: "webhook"
""".strip() + "\n",
        encoding="utf-8",
    )
    parser = LocalManifestParser()
    parser._plugins_dir = official_dir
    parser._runtime_plugins_dir = runtime_dir

    tid = uuid.uuid4()
    uid = uuid.uuid4()
    plugin_repo = AsyncMock()
    plugin_repo.list_installed.return_value = ([], 0)
    plugin_repo.get_tenant_plugin_status_by_code.return_value = PluginStatus.ACTIVE
    role_repo = AsyncMock()
    role_repo.get_user_permissions.return_value = ["hr:*:read"]

    cmd_uc = AICommandUseCase(
        plugin_repo=plugin_repo,
        ai_command_repo=AsyncMock(),
        dsl_dry_run_repo=AsyncMock(),
        role_repo=role_repo,
        mattermost_adapter=AsyncMock(),
        n8n_adapter=AsyncMock(),
        manifest_parser=parser,
        user_repo=AsyncMock(),
    )
    ctx = TenantContext(
        tenant_id=tid, user_id=uid, roles=["hr_manager"], email="user@ictu.edu.vn"
    )

    # 1. Không có quyền phân hệ -> trả câu thân thiện kèm tên phân hệ
    llm_read = AsyncMock()
    llm_read.ainvoke_json = AsyncMock(
        return_value=SimpleNamespace(
            content=json.dumps(
                {
                    "action": "contract.wf_contract_managemen_contracts_read",
                    "effect": "read",
                    "parameters": {"raw_input": "cho a các danh mục hợp đồng hiện có"},
                }
            )
        )
    )
    chat_uc = AIChatUseCase(
        llm_port=llm_read,
        ai_command_use_case=cmd_uc,
        plugin_repo=plugin_repo,
        manifest_parser=parser,
    )
    st, msg, _res = await chat_uc.execute(
        AIChatDTO(
            session_id=uuid.uuid4(),
            natural_language_input="cho a các danh mục hợp đồng hiện có",
        ),
        ctx,
    )
    assert st == AICommandStatus.FAILED
    assert msg.startswith("🔒")
    assert "Quản lý Hợp đồng" in msg
    assert str(uid) not in msg
    assert "lacks permission" not in msg
    assert "wf_contract" not in msg
    assert "Dừng ở bước" not in msg

    # 2. Read-only viewer gọi thao tác write -> giải thích chỉ có quyền xem
    role_repo.get_user_permissions.return_value = ["contract:*:read"]
    st2, msg2, _ = await cmd_uc.execute(
        AICommandDTO(
            command_id=uuid.uuid4(),
            dsl_version="1.0",
            action="contract.wf_contract_managemen_contracts_create",
            effect="write",
            parameters={"raw_input": "thêm hợp đồng mới"},
        ),
        ctx,
    )
    assert st2 == AICommandStatus.FAILED
    assert "chỉ có quyền xem dữ liệu" in msg2
    assert "Quản lý Hợp đồng" in msg2
    assert str(uid) not in msg2


@pytest.mark.asyncio
async def test_studio_manifest_includes_poka_yoke_process_and_sla_from_required_columns(
    tmp_path,
):
    from app.core.use_cases.poka_yoke import enforce_transition_guard

    official_dir = tmp_path / "official"
    runtime_dir = tmp_path / "runtime"
    official_dir.mkdir()
    runtime_dir.mkdir()

    parser = LocalManifestParser()
    parser._plugins_dir = official_dir
    parser._runtime_plugins_dir = runtime_dir

    bp = choose_domain_blueprint(
        "Tên phân hệ: Quản lý Thư viện. Mô tả nghiệp vụ: Sách và bạn đọc"
    )
    manifest_yaml, seed_sql = build_manifest_and_sql_from_ui_schema(
        code_name=bp["code_name"],
        display_name=bp["display_name"],
        description=bp["description"],
        ui_schema=bp["ui_schema"],
        seed_rows=bp["seed_rows"],
    )
    assert "process:" in manifest_yaml
    assert "sla:" in manifest_yaml

    repo = AsyncMock()
    repo.get_by_code_name.return_value = SimpleNamespace(id=uuid.uuid4())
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
    )
    assert res["status"] == "published"

    parsed = parser.parse(bp["code_name"])
    assert parsed.process is not None
    assert len(parsed.process.entities) == len(bp["ui_schema"]["tabs"])
    assert parsed.sla is not None
    assert len(parsed.sla.rules) >= 1

    first_tab = bp["ui_schema"]["tabs"][0]
    first_tbl = first_tab["table"]
    first_entity = next(e for e in parsed.process.entities if e.table == first_tbl)
    required_cols = [
        c["key"]
        for c in first_tab["columns"]
        if c.get("required") and c["key"] != first_entity.status_field
    ]
    assert required_cols
    assert any(
        set(required_cols).issubset(set(tr.required_fields))
        for tr in first_entity.transitions
    )

    with pytest.raises(Exception, match="Thiếu|bắt buộc"):
        enforce_transition_guard(
            parsed,
            table=first_tbl,
            current_record={"status": "PENDING", "name": ""},
            update_payload={"status": "ACTIVE"},
            user_roles=["tenant_admin"],
        )


@pytest.mark.asyncio
async def test_legacy_studio_plugin_infers_poka_yoke_and_enforces_guard(tmp_path):
    """Plugin Studio đã cài từ trước (manifest.yaml thiếu `process:`) vẫn tự suy diễn Poka-Yoke."""
    import yaml

    from app.core.domain.exceptions import DSLInvalidParametersError
    from app.core.use_cases.poka_yoke import (
        enforce_transition_guard,
        resolve_effective_process_and_sla,
        with_effective_process,
    )

    official_dir = tmp_path / "official"
    runtime_dir = tmp_path / "runtime"
    official_dir.mkdir()
    runtime_dir.mkdir()

    parser = LocalManifestParser()
    parser._plugins_dir = official_dir
    parser._runtime_plugins_dir = runtime_dir

    bp = choose_domain_blueprint(
        "Tên phân hệ: Quản lý Đào Tạo Nội Bộ. Mô tả nghiệp vụ: Khóa học và giảng viên"
    )
    manifest_yaml, seed_sql = build_manifest_and_sql_from_ui_schema(
        code_name=bp["code_name"],
        display_name=bp["display_name"],
        description=bp["description"],
        ui_schema=bp["ui_schema"],
        seed_rows=bp["seed_rows"],
    )
    # Strip process & sla để giả lập plugin Studio cài trước bản nâng cấp
    raw_manifest = yaml.safe_load(manifest_yaml)
    raw_manifest.pop("process", None)
    raw_manifest.pop("sla", None)
    legacy_yaml = yaml.safe_dump(raw_manifest, allow_unicode=True, sort_keys=False)

    repo = AsyncMock()
    repo.get_by_code_name.return_value = SimpleNamespace(id=uuid.uuid4())
    await publish_studio_plugin(
        code_name=bp["code_name"],
        display_name=bp["display_name"],
        description=bp["description"],
        manifest_yaml=legacy_yaml,
        seed_sql=seed_sql,
        ui_schema=bp["ui_schema"],
        reviewed=True,
        plugin_repo=repo,
        parser=parser,
    )

    parsed_legacy = parser.parse(bp["code_name"])
    assert parsed_legacy.process is None
    assert parsed_legacy.sla is None

    proc, sla = resolve_effective_process_and_sla(
        parsed_legacy, manifest_parser=parser, plugin_code=bp["code_name"]
    )
    assert proc is not None and len(proc.entities) >= 1
    assert sla is not None and len(sla.rules) >= 1

    effective_manifest = with_effective_process(
        parsed_legacy, manifest_parser=parser, plugin_code=bp["code_name"]
    )
    first_tab = bp["ui_schema"]["tabs"][0]
    first_tbl = first_tab["table"]
    req_vals = {
        c["key"]: "Giá trị mẫu" if c["type"] != "number" else 5
        for c in first_tab["columns"]
        if c.get("required") and c["key"] != "status"
    }

    with pytest.raises(DSLInvalidParametersError):
        enforce_transition_guard(
            effective_manifest,
            table=first_tbl,
            current_record={"status": "PENDING"},
            update_payload={"status": "ACTIVE"},
            user_roles=["tenant_admin"],
        )

    matched = enforce_transition_guard(
        effective_manifest,
        table=first_tbl,
        current_record={"status": "PENDING", **req_vals},
        update_payload={"status": "ACTIVE"},
        user_roles=["tenant_admin"],
    )
    assert matched is not None
    assert matched.to_state == "ACTIVE"
