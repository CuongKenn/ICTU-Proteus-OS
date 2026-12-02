# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Unit tests for DX-Lite compose profile & plugin allowlist (#916)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import yaml

from app.infrastructure.config import Settings

REPO_ROOT = Path(__file__).resolve().parents[4]


def test_dx_lite_compose_file_minimal_pinned_and_safe():
    lite_path = REPO_ROOT / "deploy" / "docker-compose.dx-lite.yml"
    assert lite_path.exists(), "deploy/docker-compose.dx-lite.yml must exist"

    compose = yaml.safe_load(lite_path.read_text(encoding="utf-8"))
    services = compose.get("services", {})

    expected_services = {
        "traefik",
        "postgres",
        "redis",
        "keycloak",
        "backend",
        "frontend",
        "plugins-mfe",
    }
    assert set(services.keys()) == expected_services

    heavy_excluded = {
        "ollama",
        "vllm",
        "orion-ld",
        "hasura",
        "grafana",
        "loki",
        "metabase",
    }
    assert heavy_excluded.isdisjoint(services.keys())

    # No floating :latest tags allowed in CI license/security checks
    for svc_name, svc in services.items():
        image = svc.get("image")
        if image:
            assert not str(image).endswith(
                ":latest"
            ), f"Service '{svc_name}' must not use :latest tag ({image})"

    backend_env = services["backend"]["environment"]
    assert str(backend_env["DX_LITE_MODE"]).lower() == "true"
    assert "crm-module" in backend_env["DX_LITE_PLUGINS"]
    assert "it-helpdesk-module" in backend_env["DX_LITE_PLUGINS"]


def test_dx_lite_settings_defaults_and_plugin_filter():
    s = Settings()
    assert s.DX_LITE_MODE is False
    assert s.DX_LITE_PLUGINS == "crm-module,it-helpdesk-module"
    assert s.dx_lite_allowed_plugins == {"crm-module", "it-helpdesk-module"}

    # Check helper function directly without invoking app lifespan
    main_path = REPO_ROOT / "core-engine" / "backend" / "main.py"
    source = main_path.read_text(encoding="utf-8")
    assert "def filter_dx_lite_plugins" in source

    spec = importlib.util.spec_from_file_location("backend_main_mod", main_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    all_plugins = [
        "_template",
        "crm-module",
        "it-helpdesk-module",
        "finance-module",
        "hr-module",
    ]
    assert mod.filter_dx_lite_plugins(all_plugins, False, "crm-module") == [
        "crm-module",
        "it-helpdesk-module",
        "finance-module",
        "hr-module",
    ]
    assert mod.filter_dx_lite_plugins(
        all_plugins, True, "crm-module,it-helpdesk-module"
    ) == ["crm-module", "it-helpdesk-module"]
