# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Unit tests cho Universal Metabase Dashboard Builder, AI Studio & HR Overview."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.adapters.external.local_manifest_parser import LocalManifestParser
from app.ai.studio_blueprint import (
    build_manifest_and_sql_from_ui_schema,
    publish_studio_plugin,
)
from app.core.use_cases.manifest_validator import (
    PROHIBITED_NGSI_COLUMNS,
    ManifestValidator,
)
from app.core.use_cases.metabase_dashboard_builder import (
    build_default_metabase_dashboard,
)
from app.infrastructure.config import settings

REPO_ROOT = Path(__file__).resolve().parents[4]


def test_build_default_metabase_dashboard_compliance_and_charts():
    dash = build_default_metabase_dashboard(
        plugin_code="hop-dong",
        display_name="Quản lý Hợp đồng",
        tenant_schema="tenant_demo",
        tabs=[
            {
                "id": "contracts",
                "label": "Hợp đồng",
                "table": "hop_contracts",
                "soft_delete": True,
                "columns": [
                    {"key": "title", "type": "text"},
                    {"key": "status", "type": "status"},
                    {"key": "category", "type": "text"},
                    {"key": "contract_value", "type": "number"},
                    {"key": "salary", "type": "number"},
                    {"key": "cccd", "type": "text"},
                    {"key": "tenant_id", "type": "text"},
                ],
            },
            {
                "id": "payroll_secret",
                "label": "Bảng lương",
                "table": "hop_payroll_secret",
                "columns": [{"key": "net_salary", "type": "number"}],
            },
        ],
    )

    assert len(dash["cards"]) >= 3
    all_sql = "\n".join(c["dataset_query"]["native"]["query"] for c in dash["cards"])
    assert "deleted_at IS NULL" in all_sql
    assert "tenant_id::text = {{tenant_id}}" in all_sql
    assert "hop_payroll_secret" not in all_sql
    for col in ("salary", "cccd", "net_salary"):
        assert col not in all_sql


@pytest.mark.asyncio
async def test_studio_plugin_auto_generates_metabase_overview_dashboard(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "MATTERMOST_SYSTEM_CHANNEL_ID", "ch-sys")
    official_dir = tmp_path / "official"
    runtime_dir = tmp_path / "runtime"
    official_dir.mkdir()
    runtime_dir.mkdir()
    parser = LocalManifestParser()
    parser._plugins_dir = official_dir
    parser._runtime_plugins_dir = runtime_dir

    ui_schema = {
        "tabs": [
            {
                "id": "orders",
                "label": "Đơn hàng",
                "table": "ql_orders",
                "soft_delete": True,
                "columns": [
                    {
                        "key": "title",
                        "label": "Tiêu đề",
                        "type": "text",
                        "required": True,
                    },
                    {
                        "key": "status",
                        "label": "Trạng thái",
                        "type": "status",
                        "required": True,
                    },
                    {"key": "total_amount", "label": "Tổng tiền", "type": "number"},
                ],
            }
        ]
    }
    m_yaml, s_sql = build_manifest_and_sql_from_ui_schema(
        code_name="ql-don-hang",
        display_name="Quản lý Đơn hàng",
        description="Studio plugin",
        ui_schema=ui_schema,
    )
    assert "dashboards/overview.json" in m_yaml

    repo = AsyncMock()
    repo.get_by_code_name.return_value = SimpleNamespace(id=uuid.uuid4())
    await publish_studio_plugin(
        code_name="ql-don-hang",
        display_name="Quản lý Đơn hàng",
        description="Studio plugin",
        manifest_yaml=m_yaml,
        seed_sql=s_sql,
        ui_schema=ui_schema,
        reviewed=True,
        plugin_repo=repo,
        parser=parser,
    )

    ov_file = runtime_dir / "ql-don-hang" / "dashboards" / "overview.json"
    assert ov_file.is_file()
    ov_json = json.loads(ov_file.read_text(encoding="utf-8"))
    assert len(ov_json["cards"]) >= 3


def test_hr_overview_dashboard_and_manifest_valid_without_prohibited_columns():
    hr_dir = REPO_ROOT / "plugins" / "hr-module"
    manifest_raw = (hr_dir / "manifest.yaml").read_text(encoding="utf-8")
    entity = ManifestValidator().validate_yaml_string(manifest_raw)
    dash_files = [d.file for d in entity.dashboards]
    assert "dashboards/hr_overview.json" in dash_files

    ov_json = json.loads(
        (hr_dir / "dashboards" / "hr_overview.json").read_text(encoding="utf-8")
    )
    assert len(ov_json["cards"]) == 4
    sql_dump = "\n".join(
        c["dataset_query"]["native"]["query"] for c in ov_json["cards"]
    ).lower()
    for prohibited in PROHIBITED_NGSI_COLUMNS:
        assert prohibited not in sql_dump


def test_build_default_metabase_dashboard_includes_secondary_table_charts():
    dash = build_default_metabase_dashboard(
        plugin_code="cong-tac-phi-tam-ung",
        display_name="Công tác phí & Tạm ứng",
        tenant_schema="tenant_demo",
        tabs=[
            {
                "id": "main_catalog",
                "label": "Danh mục chính",
                "table": "ct_main_catalog",
                "columns": [
                    {"key": "name", "type": "text"},
                    {"key": "status", "type": "status"},
                    {"key": "tenant_id", "type": "text"},
                ],
            },
            {
                "id": "requests",
                "label": "Yêu cầu & Phê duyệt",
                "table": "ct_requests",
                "soft_delete": True,
                "columns": [
                    {"key": "title", "type": "text"},
                    {"key": "status", "type": "status"},
                    {"key": "amount", "type": "number"},
                    {"key": "salary", "type": "number"},
                    {"key": "tenant_id", "type": "text"},
                ],
            },
        ],
    )

    names = [c["name"] for c in dash["cards"]]
    assert "Tổng số Danh mục chính" in names
    assert "Tổng số Yêu cầu & Phê duyệt" in names
    assert "Yêu cầu & Phê duyệt theo trạng thái" in names
    assert "Xu hướng Yêu cầu & Phê duyệt theo thời gian" in names

    sec_sql = "\n".join(
        c["dataset_query"]["native"]["query"]
        for c in dash["cards"]
        if "ct_requests" in c["dataset_query"]["native"]["query"]
    )
    assert "deleted_at IS NULL" in sec_sql
    assert "salary" not in sec_sql
