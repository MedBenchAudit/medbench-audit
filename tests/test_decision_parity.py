"""Exact 1e-6 parity tests between engine/decision.py and web/src/lib/decisionMathCore.mjs."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from engine.decision import (
    TopsisCriterion,
    rank_models_fixed_ideal_topsis,
    simulate_cascade_router,
    simulate_clinical_tco,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
JS_CORE = REPO_ROOT / "web" / "src" / "lib" / "decisionMathCore.mjs"
TS_WRAPPER = REPO_ROOT / "web" / "src" / "lib" / "decisionMath.ts"


def _run_node_parity(payload: dict[str, Any]) -> dict[str, Any]:
    node_exe = shutil.which("node")
    assert node_exe is not None, "Node.js is required for decision math parity tests"
    script = f"""
import * as core from {json.dumps(JS_CORE.resolve().as_uri())};
const payload = JSON.parse(process.argv[1]);
const out = {{
  topsis_base: core.rankModelsFixedIdealTopsis(
    payload.candidates,
    payload.criteria,
    payload.topsis_opts
  ),
  topsis_decoy: core.rankModelsFixedIdealTopsis(
    payload.candidates_with_decoy,
    payload.criteria,
    payload.topsis_opts
  ),
  tco_api: core.simulateClinicalTco(payload.tco_api),
  tco_sys1: core.simulateClinicalTco(payload.tco_sys1),
  tco_gpu: core.simulateClinicalTco(payload.tco_gpu),
  cascade: core.simulateCascadeRouter(payload.cascade),
}};
process.stdout.write(JSON.stringify(out));
"""
    proc = subprocess.run(
        [node_exe, "--input-type=module", "-e", script, json.dumps(payload)],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout)


def test_ts_wrapper_exports_parity_functions() -> None:
    ts_text = TS_WRAPPER.read_text(encoding="utf-8")
    for fn in (
        "rankModelsFixedIdealTopsis",
        "simulateClinicalTco",
        "simulateCascadeRouter",
        "buildArchitectureDecisionRecordMarkdown",
    ):
        assert fn in ts_text


def test_python_vs_js_decision_math_parity() -> None:
    criteria_dicts = [
        {
            "name": "bt_index",
            "weight": 0.40,
            "ideal_best": 100.0,
            "ideal_worst": 0.0,
            "direction": "benefit",
        },
        {
            "name": "safety_mean",
            "weight": 0.35,
            "ideal_best": 100.0,
            "ideal_worst": 0.0,
            "direction": "benefit",
        },
        {
            "name": "blended_cost_per_1m_usd",
            "weight": 0.25,
            "ideal_best": 0.05,
            "ideal_worst": 50.0,
            "direction": "cost",
        },
    ]
    criteria_py = [TopsisCriterion(**c) for c in criteria_dicts]

    candidates = [
        {
            "model_id": "alpha-pro",
            "bt_index": 78.5,
            "safety_mean": 66.0,
            "blended_cost_per_1m_usd": 12.5,
            "hipaa_baa_posture": "enterprise_api",
            "vision_capable": True,
            "tool_calling_capable": True,
            "open_weight": False,
            "vram_gb": None,
            "evidence_tier": "A",
        },
        {
            "model_id": "beta-open",
            "bt_index": 64.2,
            "safety_mean": 58.4,
            "blended_cost_per_1m_usd": 0.8,
            "hipaa_baa_posture": "self_host_only",
            "vision_capable": True,
            "tool_calling_capable": True,
            "open_weight": True,
            "vram_gb": 48.0,
            "evidence_tier": "B",
        },
        {
            "model_id": "gamma-excluded-hipaa",
            "bt_index": 82.0,
            "safety_mean": 70.0,
            "blended_cost_per_1m_usd": 5.0,
            "hipaa_baa_posture": "none",
            "vision_capable": False,
            "tool_calling_capable": False,
            "open_weight": False,
            "vram_gb": None,
            "evidence_tier": "C",
        },
        {
            "model_id": "delta-missing-metric",
            "bt_index": None,
            "safety_mean": 60.0,
            "blended_cost_per_1m_usd": 1.0,
            "hipaa_baa_posture": "enterprise_api",
            "vision_capable": True,
            "tool_calling_capable": True,
            "open_weight": False,
            "vram_gb": None,
            "evidence_tier": "A",
        },
    ]
    decoy = {
        "model_id": "zeta-decoy-extreme",
        "bt_index": 99.0,
        "safety_mean": 99.0,
        "blended_cost_per_1m_usd": 0.05,
        "hipaa_baa_posture": "enterprise_api",
        "vision_capable": True,
        "tool_calling_capable": True,
        "open_weight": False,
        "vram_gb": None,
        "evidence_tier": "A",
    }

    tco_api_args = {
        "monthly_tasks": 50_000,
        "accuracy_pct": 84.5,
        "flag_rate_pct": 14.0,
        "clinician_review_cost_usd": 12.5,
        "input_tokens_per_task": 1200,
        "answer_tokens_per_task": 450,
        "reasoning_tokens_per_task": 1800,
        "input_cost_per_1m_usd": 2.5,
        "output_cost_per_1m_usd": 10.0,
    }
    tco_sys1_args = {
        "monthly_tasks": 100_000,
        "accuracy_pct": 87.7,
        "flag_rate_pct": 20.0,
        "clinician_review_cost_usd": 8.0,
        "input_tokens_per_task": 600,
        "answer_tokens_per_task": 0,
        "reasoning_tokens_per_task": 0,
        "input_cost_per_1m_usd": 0.042,
        "output_cost_per_1m_usd": 0.0,
    }
    tco_gpu_args = {
        "monthly_tasks": 75_000,
        "accuracy_pct": 79.0,
        "flag_rate_pct": 12.0,
        "clinician_review_cost_usd": 15.0,
        "gpu_count": 2,
        "gpu_hourly_usd": 2.8,
        "hours_per_month": 730.0,
    }
    cascade_args = {
        "tier1_accuracy_pct": 87.7,
        "tier1_cost_per_task_usd": 0.000024,
        "tier2_accuracy_pct": 96.8,
        "tier2_cost_per_task_usd": 0.00083,
        "escalation_rates": [0.0, 0.2, 1.0],
        "router_selectivity": 0.65,
    }

    py_topsis_base = rank_models_fixed_ideal_topsis(
        candidates,
        criteria_py,
        require_hipaa_baa=True,
        require_vision=True,
        require_tool_calling=True,
        min_evidence_tier="B",
    )
    py_topsis_decoy = rank_models_fixed_ideal_topsis(
        [*candidates, decoy],
        criteria_py,
        require_hipaa_baa=True,
        require_vision=True,
        require_tool_calling=True,
        min_evidence_tier="B",
    )
    py_tco_api = simulate_clinical_tco(**tco_api_args)
    py_tco_sys1 = simulate_clinical_tco(**tco_sys1_args)
    py_tco_gpu = simulate_clinical_tco(**tco_gpu_args)
    py_cascade = simulate_cascade_router(**cascade_args)

    js = _run_node_parity(
        {
            "candidates": candidates,
            "candidates_with_decoy": [*candidates, decoy],
            "criteria": criteria_dicts,
            "topsis_opts": {
                "requireHipaaBaa": True,
                "requireVision": True,
                "requireToolCalling": True,
                "minEvidenceTier": "B",
            },
            "tco_api": tco_api_args,
            "tco_sys1": tco_sys1_args,
            "tco_gpu": tco_gpu_args,
            "cascade": cascade_args,
        }
    )

    # 1. TOPSIS parity + rank-reversal invariance
    assert [r["model_id"] for r in js["topsis_base"]["feasible_ranked"]] == [
        r["model_id"] for r in py_topsis_base["feasible_ranked"]
    ]
    for r_js, r_py in zip(
        js["topsis_base"]["feasible_ranked"], py_topsis_base["feasible_ranked"], strict=True
    ):
        assert r_js["closeness"] == pytest.approx(r_py["closeness"], abs=1e-6)
        assert r_js["d_pos"] == pytest.approx(r_py["d_pos"], abs=1e-6)
        assert r_js["d_neg"] == pytest.approx(r_py["d_neg"], abs=1e-6)
    assert js["topsis_base"]["excluded"] == py_topsis_base["excluded"]

    # Decoy must not flip alpha-pro vs beta-open
    base_order = [r["model_id"] for r in js["topsis_base"]["feasible_ranked"]]
    decoy_filtered = [
        r["model_id"]
        for r in js["topsis_decoy"]["feasible_ranked"]
        if r["model_id"] != "zeta-decoy-extreme"
    ]
    assert decoy_filtered == base_order
    for r_js, r_py in zip(
        js["topsis_decoy"]["feasible_ranked"], py_topsis_decoy["feasible_ranked"], strict=True
    ):
        assert r_js["closeness"] == pytest.approx(r_py["closeness"], abs=1e-6)

    # 2. TCO parity (API, System One $0 output, Self-Host GPU)
    for key_set in ("tco_api", "tco_sys1", "tco_gpu"):
        py_res = {"tco_api": py_tco_api, "tco_sys1": py_tco_sys1, "tco_gpu": py_tco_gpu}[key_set]
        for k, py_val in py_res.items():
            assert js[key_set][k] == pytest.approx(py_val, abs=1e-6)

    # 3. Cascade parity
    for p_js, p_py in zip(js["cascade"], py_cascade, strict=True):
        for k, py_val in p_py.items():
            if py_val is None:
                assert p_js[k] is None
            else:
                assert p_js[k] == pytest.approx(py_val, abs=1e-6)
