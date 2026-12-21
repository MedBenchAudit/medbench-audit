# Sprint 3 Frontier Benchmarks & Telemetry Ledger (`v3.3.0-rc.1`)

Date: `2026-12-21`  
Baseline HEAD: `c15fb47` (`v3.2.1-rc.1`)  
Guardrail: Zero fabricated scores, calibration counts, or licenses. Every new benchmark and primary link was verified HTTP `200` in this session.

## 1. Onboarded / Promoted Frontier Benchmark YAMLs (`38 → 41` Active, `26 → 25` Backlog)
| Slug | Action | Primary Source | `n_items` | License / Partition | Merged Rows |
| :--- | :--- | :--- | ---: | :--- | ---: |
| `first-do-noharm` | Promoted from `registry/backlog/benchmarks/first-do-noharm-v2.yaml` (backlog duplicate removed) | `arXiv:2512.01241` · `arise-ai.org/mast/technical` | `1,100` | Research / Restricted (`ATTRIBUTED_INDEX_ONLY`) | `+10` |
| `healthagentbench` | Added | `arXiv:2606.31179` · `microsoft.github.io/HealthAgentBench/` · `github.com/microsoft/HealthAgentBench` | `75` | MIT (`ATTRIBUTED_INDEX_ONLY` conservative host classification for GitHub Pages mirror) | `+6` |
| `clinicare-bench` | Added | `arXiv:2608.07796` | `750` | MIT code / PhysioNet MIMIC-IV DUA cohort | `0` (paper-level process audit registered in `fact_safety_and_process`) |

Deferred: `mast` (preview composite; no stub YAML created), `medmisbench` (`arXiv:2606.12291`), and `sycoeval-em` (`arXiv:2601.16529`) deferred cleanly to Sprint 3.5.

## 2. 4 Deterministic, `100.00%`-Covered Statistical Engines
- `engine/irt_rasch.py` → `/api/v3/irt_rasch.json` (observed-only L2-regularized 1PL Rasch MAP-IRT with exact Laplace Hessian SEs, `UNPLACED` gate, MNAR worst-case bands, power-gated Contamination DiD)
- `engine/judge_debias.py` → `fact_judge_calibration.{parquet,csv}` (PPI++/EIF + conditional Rogan-Gladen gate `J >= 0.65`, `DAWID_SKENE_CORRELATED_JURY_REFUSED`, explicit `UNCALIBRATED_JUDGE_OBSERVED`)
- `engine/reliability.py` → `fact_item_telemetry.{parquet,csv}` (exact combinatorial unbiased `pass@k` & `pass^k`, 10-bin ECE/Brier/NLL/`zero_prob_true_dx_rate`, noise-controlled option-rotation delta)
- `engine/ltt_certify.py` → `fact_risk_control`, `fact_safety_and_process`, `fact_human_ai_trials` (Kotte closed-form deferral feasibility + exact binomial LTT certifier with Bonferroni control + quarantined clinical RCT teaming delta)

## 3. Verified Non-Scalar Telemetry & Archive Separation
- `fact_judge_calibration`: explicit `UNCALIBRATED_JUDGE_OBSERVED` rows for every LLM-judged active suite lacking clinician `(m1, m0, A, B)` confusion counts.
- `fact_safety_and_process` and `fact_human_ai_trials` are strictly quarantined from standalone model rankings (`quarantined_from_index = true`).
- `CITATION.cff` and `.zenodo.json` remain untouched and pinned to archived `v3.0.0` (`10.5281/zenodo.25448287`, Concept DOI `10.5281/zenodo.25037360`).
