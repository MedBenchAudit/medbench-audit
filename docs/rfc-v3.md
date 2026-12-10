# MedBench Audit v3.0 Technical & Decision Engine RFC

- **Status:** Draft Specification (`Phase 1` — Mathematical Contracts & Schemas)
- **Baseline Production Release:** `v2.0.1` (`26` audited clinical suites, `21` backlog suites, `39` tracked models, `200` primary-source scores, `6` discrepancies, `min_vertex_cut = 2`)
- **Live Observatory:** [https://medbenchaudit.org](https://medbenchaudit.org)

---

## 1. Goals & Static `$0/mo` Contract

MedBench Audit `v3.0` upgrades the observatory from an audit registry and Bradley-Terry index into a **reproducible Clinical AI Evaluation Data Warehouse and Procurement Decision Engine**, preserving `$0/mo` static infrastructure:

1. **Non-Breaking API Preservation:** All `/api/v1/` and `/api/v2/` JSON, JSON Schema, CSV, and Parquet contracts remain untouched and protected by contract tests (`tests/test_api_contracts.py`).
2. **Warehouse Star Schema (`/api/v3/warehouse/`):** Pre-compiled normalized Apache Parquet star-schema tables built deterministically during CI (`engine.cli build`) and served statically from Cloudflare Pages CDN.
3. **Browser-Native SQL Workbench (`/workbench/`) & Decision Engine (`/decide/`):** Lazy-loaded DuckDB-Wasm queries `/api/v3/warehouse/*.parquet` directly in the client browser; `/decide/` executes Fixed-Ideal TOPSIS, clinical TCO modeling, and Two-Tier Cascade simulation purely client-side using verified snapshot JSON/Parquet exports.
4. **Zero Hardcoded Model Names on `/`:** Editorial copy and hero graphics read dynamic stats and verified findings from compiled registry artifacts rather than hardcoded static model strings.

---

## 2. 8-Axis Integrity Rubric (`v3` Extension)

Axes 1–6 (`privacy`, `originality`, `freshness`, `grading`, `safety`, `scope`) remain unchanged (`WEIGHTS` and mandatory veto rules preserved for `/api/v1/` and `/api/v2/` compatibility). `schema_version: 3` introduces two orthogonal execution & replication axes (`RubricV3Axes`):

- **Axis 7 — `execution_fidelity` (`0.0–10.0`):**
  - `0.0–3.9`: Static single-turn text/image QA without multi-step clinical state, FHIR artifacts, or executable validation.
  - `4.0–6.9`: Multi-turn clinical simulation or structured rubric grading without deterministic tool execution.
  - `7.0–10.0`: Native EHR/FHIR/SQL or Python sandbox tool execution with multi-run trajectory reliability (`Pass^k` reported alongside `pass@1`).
- **Axis 8 — `replication_integrity` (`0.0–10.0`):**
  - Scores the degree of independent third-party replication, protocol completeness (`EvalProtocol`), and consistency between vendor claims and neutral harness runs.
  - Divergence penalty threshold: `abs(replication_gap_pp) >= 10.0` (`independent_score - self_reported_score`) triggers `severe_divergence_flag = True`, and omissions of `harness`, `reasoning_effort`, or `judge_model_id` cap replication confidence.

---

## 3. Evidence Tiers (`A`–`D`) & Structured `EvalProtocol`

Every `ScoreRecordV3` attaches an explicit `evidence_tier` and structured `EvalProtocol`:

| Tier | Verification & Reproducibility Bar | Minimum Artifacts Required |
|---|---|---|
| **A** | Independent multi-run replication with cryptographic receipt or `Pass^k` consistency | `n_runs >= 2`, `provenance_sha256` or `pass_k_reliability`, full `EvalProtocol` |
| **B** | Independent single-run replication under a documented neutral harness | `run_type == "independent"`, named `harness` / `evaluator_org`, `source_url` |
| **C** | Peer-reviewed paper or detailed model-card self-report with complete protocol | Full `EvalProtocol` + primary paper/card URL |
| **D** | Vendor launch chart or press blog with missing baseline, harness, weights, or parameters | Logged with explicit protocol gaps; surfaced as provisional/low-trust |

`EvalProtocol` captures inference controls that materially shift clinical accuracy and cost: `reasoning_effort`, `temperature` (`[0.0, 2.0]`), `top_p` (`(0.0, 1.0]`), `thinking_enabled`, `quantization`, `scaffold_type` (`single_turn`, `multi_turn`, `tool_loop`, `python_sandbox`, `fhir_agent`), `max_turns`, and `judge_model_id`.

---

## 4. Psychometrics & Statistical Power Specification (`engine/psychometrics.py`)

### 4.1 Exact Wilson Score 95% CI

Given observed proportion $p \in [0, 1]$ and sample size $n \ge 1$ with standard normal quantile $z$ (`1.959963984540054` for 95% coverage):

$$\text{denom} = 1 + \frac{z^2}{n}, \quad \text{center} = \frac{p + \frac{z^2}{2n}}{\text{denom}}, \quad \text{half} = \frac{z\sqrt{\frac{p(1-p)}{n} + \frac{z^2}{4n^2}}}{\text{denom}}$$

Bounds are clamped cleanly to $[0, 1]$ (or $[0, 100]$ when `is_percentage=True`).

### 4.2 Minimum Detectable Effect (`MDE`)

For two-sided two-proportion comparisons at significance $\alpha = 0.05$ and statistical power $1 - \beta = 0.80$ around baseline rate $p_0$:

$$\text{MDE} = \left(z_{1-\alpha/2} + z_{1-\beta}\right)\sqrt{\frac{2 p_0 (1 - p_0)}{n}}$$

Suites classify deterministically into `high_power` ($\le 5.0\text{ pp}$), `moderate_power` ($\le 10.0\text{ pp}$), or `low_power` ($> 10.0\text{ pp}$).

### 4.3 Contamination Window, Discrimination, Velocity & Latent Factors

- **Contamination Window (`classify_contamination_window`):** `prospective` iff `benchmark_public_release_date > model_release_date`; `retrospective` iff `benchmark_public_release_date <= model_release_date`; `unknown` otherwise.
- **Discrimination & Saturation Velocity (`benchmark_discrimination_and_velocity`):** `top_k_iqr` = IQR of up to top-10 scores (`None` if $< 4$ scores); `ceiling_headroom_pp = 100.0 - max(scores)`; `saturation_velocity_pp_per_quarter` = ordinary least squares slope scaled to `91.25` days per quarter across dated history points.
- **Sparse Pairwise Spearman (`inter_benchmark_spearman`):** Exact average-rank tie handling across shared models whenever overlap $\ge \text{min\_overlap}$ (`3`) and both slices have positive variance.
- **Centered SVD PCA (`latent_factor_pca`):** Filters benchmarks with $\ge \text{min\_models\_per\_benchmark}$ (`3`), standardizes per benchmark with `0.0` column-mean imputation on missing cells, computes thin SVD ($U \Sigma V^T$), and canonicalizes each principal component sign so its largest-magnitude loading is strictly non-negative (`platform-invariant`).

---

## 5. Decision Engine Specification (`engine/decision.py`)

### 5.1 Rank-Reversal-Free Fixed-Ideal TOPSIS & Win Probabilities

Classical TOPSIS suffers rank reversal when an irrelevant candidate alters column min/max bounds or L2 norms. `rank_models_fixed_ideal_topsis` eliminates rank reversal by normalizing every criterion $c$ strictly against fixed clinical domain bounds `[ideal_worst, ideal_best]` clipped to `[0.0, 1.0]`:

- For `direction == "benefit"`: $r = \operatorname{clip}\!\left(\frac{x - x_{\text{worst}}}{x_{\text{best}} - x_{\text{worst}}}, 0, 1\right)$
- For `direction == "cost"`: $r = \operatorname{clip}\!\left(\frac{x_{\text{worst}} - x}{x_{\text{worst}} - x_{\text{best}}}, 0, 1\right)$

Hard feasibility gates (`require_hipaa_baa`, `require_vision`, `require_tool_calling`, `max_vram_gb`, `min_evidence_tier`) partition candidates into `feasible_ranked` (`closeness = d_neg / (d_pos + d_neg)`) and `excluded` with explicit gate failure reasons. Uncertainty over ranked candidates is quantified via fixed-seed (`seed = 42`, `n_draws = 1000`) `bootstrap_win_probabilities` computing `p_beats_baseline` and 95th-percentile `minimax_regret`.

### 5.2 Clinical Total Cost of Ownership (TCO) & Two-Tier Cascade Router

- **`simulate_clinical_tco`:** Combines API inference spend (including separate `reasoning_tokens_median` burn) or dedicated self-hosted GPU OpEx (`gpu_count * gpu_hourly_usd * hours_per_month`) with downstream human review overhead (`monthly_tasks * flag_rate * clinician_review_cost_usd`), reporting `cost_per_correct_decision_usd` alongside `reasoning_token_cost_share_pct`.
- **`simulate_cascade_router`:** Evaluates escalating fraction $e \in [0, 1]$ of Tier-1 tasks to a frontier Tier-2 model across selective error-catching capabilities (`router_selectivity` $\in [0, 1]$), quantifying `blended_accuracy_pct`, `blended_cost_per_task_usd = cost1 + e * cost2`, `cost_savings_vs_tier2_pct`, and `accuracy_retention_vs_tier2_pct`.

---

## 6. Star Schema Warehouse (`/api/v3/warehouse/`) & 6-Phase Rollout Gates

| Phase | Deliverable | Gate |
|---|---|---|
| **1 (Current)** | `docs/rfc-v3.md`, `schemas_v3.py`, `psychometrics.py`, `decision.py` | 100.00% coverage across `scoring`, `psychometrics`, `decision`; 0 regressions |
| **2** | 8-axis schema migration, `EvalProtocol`, `ClaimVsReplicationRecord` population | `validate --strict --require-v3`, zero placeholder evidence |
| **3** | `/api/v3/warehouse/*.parquet` (`fact_scores`, `fact_claims_vs_replications`, `fact_failure_modes`, `dim_models`, `dim_benchmarks`) + `dq_report.json` + `snapshot_diff.json` | PyArrow round-trip & referential integrity tests |
| **4** | Lazy DuckDB-Wasm SQL Workbench (`/workbench/`) | Zero bloat on initial bundle; client queries live Parquet cleanly |
| **5** | Institutional Decision Engine UI (`/decide/`): Fixed-Ideal TOPSIS, TCO, Cascade Router | Client determinism & E2E smoke checks |
| **6** | Dynamic `/` homepage polish + preprints + `v3.0.0` release | Zero hardcoded model names on `/`, all E2E & coverage gates green |
