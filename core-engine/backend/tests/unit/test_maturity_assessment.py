# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Unit tests for maturity-assessment HPDI plugin (#910, #911, #912, #913)."""

from __future__ import annotations

import importlib
import importlib.util
import sys
import uuid
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.domain.entities import TenantContext
from app.core.dynamic_loader import DynamicPluginLoader
from app.core.use_cases.manifest_validator import ManifestValidator
from app.entrypoints.dependencies import get_current_tenant_context

REPO_ROOT = Path(__file__).resolve().parents[4]
PLUGIN_DIR = REPO_ROOT / "plugins" / "maturity-assessment"


def _load_scoring():
    plugins_root = str((REPO_ROOT / "plugins").resolve())
    if plugins_root not in sys.path:
        sys.path.append(plugins_root)
    return importlib.import_module("maturity-assessment.scoring")


def test_hpdi_scoring_all_levels_and_validation():
    scoring = _load_scoring()
    codes = [q["code"] for q in scoring.DEFAULT_HPDI_QUESTIONS]
    assert len(codes) == 20

    # All 1s -> overall 1.0 (20.0 / 100), Level 1
    res_min = scoring.calculate_hpdi_radar({c: 1 for c in codes})
    assert res_min["overall_score_5"] == 1.0
    assert res_min["overall_score_100"] == 20.0
    assert res_min["maturity_level"] == 1

    # All 5s -> overall 5.0 (100.0 / 100), Level 5
    res_max = scoring.calculate_hpdi_radar({c: 5 for c in codes})
    assert res_max["overall_score_5"] == 5.0
    assert res_max["overall_score_100"] == 100.0
    assert res_max["maturity_level"] == 5

    # Asymmetric: H=5, P=4, D=2, I=1 -> weighted avg = 3.0 -> 60.0 / 100 (Level 3)
    asym = {}
    for c in codes:
        if c.startswith("H"):
            asym[c] = 5
        elif c.startswith("P"):
            asym[c] = 4
        elif c.startswith("D"):
            asym[c] = 2
        else:
            asym[c] = 1
    res_asym = scoring.calculate_hpdi_radar(asym)
    assert res_asym["axis_scores_5"] == {"H": 5.0, "P": 4.0, "D": 2.0, "I": 1.0}
    assert res_asym["axis_scores_100"] == {
        "H": 100.0,
        "P": 80.0,
        "D": 40.0,
        "I": 20.0,
    }
    assert res_asym["overall_score_5"] == 3.0
    assert res_asym["overall_score_100"] == 60.0
    assert res_asym["maturity_level"] == 3
    assert len(res_asym["radar"]) == 4

    with pytest.raises(ValueError, match="1..5"):
        scoring.calculate_hpdi_radar([{"question_code": "H1", "score": 6}])

    with pytest.raises(ValueError, match="4 trục"):
        scoring.calculate_hpdi_radar([{"question_code": "X9", "score": 3}])


def test_maturity_manifest_and_contract_verifier():
    manifest_raw = (PLUGIN_DIR / "manifest.yaml").read_bytes()
    assert not manifest_raw.startswith(b"\xef\xbb\xbf")
    entity = ManifestValidator().validate_yaml_string(manifest_raw.decode("utf-8"))
    assert entity.name == "maturity-assessment"
    assert set(entity.tables) == {
        "maturity_questions",
        "maturity_assessments",
        "maturity_answers",
    }

    spec = importlib.util.spec_from_file_location(
        "verify_plugin_contracts",
        REPO_ROOT / "scripts" / "verify_plugin_contracts.py",
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    errors = mod.verify_all_plugins(REPO_ROOT / "plugins")
    assert errors == []


def test_dynamic_loader_registers_maturity_routes_and_preview_endpoint():
    app = FastAPI()
    loader = DynamicPluginLoader(app)
    assert loader.load_plugin("maturity-assessment") is True

    app.dependency_overrides[get_current_tenant_context] = lambda: TenantContext(
        tenant_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        roles=["tenant_admin"],
        full_name="Tester",
    )
    client = TestClient(app)

    q_resp = client.get("/api/v1/plugins/maturity-assessment/questions")
    assert q_resp.status_code == 200
    q_data = q_resp.json()
    assert len(q_data["axes"]) == 4
    assert len(q_data["questions"]) == 20

    p_resp = client.post(
        "/api/v1/plugins/maturity-assessment/score/preview",
        json={
            "answers": [
                {"question_code": "H1", "score": 4},
                {"question_code": "P1", "score": 4},
                {"question_code": "D1", "score": 4},
                {"question_code": "I1", "score": 4},
            ]
        },
    )
    assert p_resp.status_code == 200
    payload = p_resp.json()
    assert payload["overall_score_100"] == 80.0
    assert payload["maturity_level"] == 4
