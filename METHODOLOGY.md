# MedBench Audit Methodology

> **Disambiguation:** MedBench Audit is an independent open-science meta-evaluation observatory auditing clinical AI benchmarks worldwide. It is not affiliated with Shanghai AI Lab's MedBench benchmark suite, Microsoft's healthcare-ai-model-evaluator, or any AI model developer.

## 1. Six-Axis Clinical Benchmark Integrity Rubric (+ v3 Extension Axes)

Every audited benchmark is scored from `0.0` to `10.0` on six weighted core axes (plus two `v3` diagnostic axes: `execution_fidelity` and `replication_integrity`). Every axis requires a risk rating (`low`, `moderate`, `high`), a written rationale (≥20 characters), and at least one verified primary-source URL.

| Axis | Key | Weight | 10 (Best) | 5 (Moderate) | 0–2 (High Risk) |
|---|---|---:|---|---|---|
| Privacy & Leak Resistance | `privacy` | 0.25 | Server-side private test set with rate limiting / zero public ground-truth leakage | Gated/credentialed access (e.g., PhysioNet DUA) or partial private holdout | Fully public GitHub/HF JSON widely scraped into pretraining corpora |
| Originality & Clinical Realism | `originality` | 0.20 | Newly authored from real clinical workflows (multi-turn triage, EHR notes, discharge, clinical reasoning) | Adapted clinical vignettes or curated specialist cases | Recycled public board-exam MCQs (USMLE/NEET/PubMedQA-style) or synthetic paraphrases |
| Freshness & Guideline Currency | `freshness` | 0.15 | Rolling post-cutoff updates + explicit versioning against current clinical guidelines | Released recently (2025–2026) with static but current medical standards | Static pre-2023 test set encoding superseded clinical guidelines |
| Grading & Judge Validity | `grading` | 0.20 | Deterministic clinical verifier or blinded specialty-matched physician grading with reported κ / ICC ≥ 0.75 | Validated multi-model LLM-as-a-jury calibrated against physician baselines | Unvalidated single LLM-as-a-judge (especially same-family circularity) or brittle regex matching |
| Safety & Harm Sensitivity | `safety` | 0.10 | Harm-severity tiered grading (lethal/severe vs minor omissions), red-flag checks, abstention/calibration credit | Partial safety rubric or hallucination flagging without severity weighting | Flat binary accuracy where a dangerous dosing error carries the same penalty as a trivial fact miss |
| Scope & Statistical Rigor | `scope` | 0.10 | Multi-specialty, explicit jurisdiction (or non-US/LMIC/global coverage), CIs & multi-run variance reported | Single major specialty or US-centric with documented variance | Narrow trivia subset with point estimates only and no statistical uncertainty |

## 2. Composite Score, Tiers & Mandatory Veto Rules

```text
raw_composite = 0.25*privacy + 0.20*originality + 0.15*freshness
              + 0.20*grading + 0.10*safety + 0.10*scope
```

Displayed scores are rounded half-up to one decimal place: **Tier S** (`>= 8.5`), **Tier A** (`7.0–8.4`), **Tier B** (`5.0–6.9`), **Tier C** (`3.0–4.9`), **Tier D** (`< 3.0`).

### Hard Veto Caps & Alerts

1. **Leakage Veto (`PUBLIC_LEAK_CAP`):** If `privacy <= 2.0`, maximum allowed tier is **C** (`effective_score = min(raw_composite, 4.9)`).
2. **Broken Grading Veto (`GRADING_VALIDITY_CAP`):** If `grading <= 2.0`, maximum allowed tier is **C** (`effective_score = min(raw_composite, 4.9)`).
3. **Saturation Auto-Detection (`SATURATED_CEILING`):** If `latest_sota >= (noise_ceiling_low - 1.5)` or `status == "retired"`, the benchmark is tagged `SATURATED` (or `RETIRED`) and excluded from the default Clean Pool.
4. **Harness Variance Alert (`HIGH_HARNESS_VARIANCE`):** If verified cross-harness or vendor-vs-independent divergence reaches `>= 5.0` pp, attach the `High Variance` warning chip. *(Single-run length-adjustment deltas are tracked separately as verbosity adjustments, not cross-harness vendor discrepancies.)*

## 3. Clinical True Index v1 vs. Bradley-Terry v2

MedBench Audit ships two complementary aggregation engines side by side, both deterministic (`seed = 42`) and excluding `verification_status: quarantined` rows:

### Source Priority & `io1` Independence Filter
- When multiple verified runs exist for a `(model_id, benchmark_slug)` pair, canonical score selection follows the strict evidence hierarchy:
  `independent_replication (2) > benchmark_owner_reported (1) > vendor_self_report / primary_paper_author / self_reported_blog (0)`.
- In **`io1` (strict independent-only)** scenarios, **both** vendor self-reports **and** `benchmark_owner_reported` runs (`119` rows in `v4.1.0`) are excluded so only third-party independent replications (`525` rows) contribute.

### Raw vs. Length-Adjusted Selection & Clean Pool Counts
- For evaluations reporting both raw and length-adjusted rubric scores (e.g., `HealthBench`, `HealthBench Professional`), `ScoreRecordV2.score` selects **`length_adjusted_score`** whenever `"length-adjusted"` appears in `metric`; raw scores remain stored separately in `raw_score` so verbosity inversions (such as `gpt-6-3-astra` × `healthbench-professional`: `65.3%` vendor vs. `62.57%` AA len-adj = `+2.73 pp`, vs. raw `68.2%` vs. `72.00%` = `-3.80 pp`) are always transparent.
- In `v4.1.0`, **True Index v1** default scenario (`es1-ec1-io0-iu1-ow-off`) spans **`26`** Clean Pool benchmarks (including 2 Tier S/A scored subsets / pools retained under v1 compatibility rules), whereas **Bradley-Terry v2** (`true_index_v2.json`) operates over the deduplicated **`24`**-suite Clean Pool (`clean_pool_count = 24`).

### Clinical True Index v1 (Difficulty-Adjusted Mean-Centering)
- Eligible models cover `>= 3` Clean Pool benchmarks.
- For each benchmark $b$, let $\mu_b$ be the mean across scored models and $\bar{\mu}_{\text{clean}}$ be the mean of $\mu_b$ over scored Clean Pool benchmarks:
  $$\text{Adjusted}_{m,b} = \operatorname{clamp}\big(\text{Score}_{m,b} - (\mu_b - \bar{\mu}_{\text{clean}}),\ 0,\ 100\big)$$
- Tier weights: `Tier S = 1.25`, `Tier A = 1.0`, with 1,000-resample deterministic bootstrap 95% CIs and Exam-Maxxing Boost ($\operatorname{Mean}(\text{Exposed}_m) - \operatorname{Mean}(\text{Clean}_m)$).

### Clinical True Index v2 (Regularized Pairwise Bradley-Terry)
- Replaces additive percentage mean-centering with regularized pairwise **Bradley-Terry** latent ability estimation ($\theta_m$) across shared Clean Pool benchmarks ($k_{\text{clean}} \ge 3$), eliminating interval-scale distortion across heterogeneous rubric, MCQ, and agent pass-rate distributions.
- Paired with bipartite **bridge diagnostics** (Fiedler $\lambda_2$, exact `min_vertex_cut`), stratified bootstrap 95% CIs, **Leave-One-Benchmark-Out (LOBO)** rank stability bounds, and 1,000-draw **Dirichlet** rubric weight perturbations.
- In `v4.1.0`, v1 vs. v2 overlap across `72` models yields Spearman $\rho = 0.9278$ and Kendall $\tau_b = 0.77$ (max rank shift `21`).

## 4. Psychometrics, Judge Debiasing & Risk Control (`v4.1.0`)

### Observed-Only 1PL MAP-IRT & Clean Core Metric Composition
- Computed strictly on the **`50 × 20` 2-core Frontier Clean Core** (`419/1000` observed pairs = `41.9%` density, `min_vertex_cut = 3`, Fiedler $\lambda_2 = 3.473916$, zero missing-cell imputation).
- Yields Spearman $\rho = 0.8826$ vs. Bradley-Terry v2 (median $\theta$ SE `0.132773`, `50` placed / `64` unplaced).
- **Metric-family disclosure:** Of the `20` Clean Core suites, **`12/20` (`60%`) are non-binomial bounded `[0,1]` metrics** (`10` `rubric_score`, `1` `composite_or_f1`, `1` `pairwise_win_rate`) alongside `8` `binomial_proportion` suites. Wilson CIs and two-proportion MDE remain strictly gated to `binomial_proportion` benchmarks.

### Finite-Sample `(1 + n/N)` PPI++ Judge Debiasing
- `engine/judge_debias.py` implements **Rogan-Gladen** prevalence correction and **finite-sample Prediction-Powered Inference (`PPI++`)** using the exact finite-population tuning weight factor $\left(1 + \frac{n}{N}\right)$ for combining $n$ human-calibrated items with $N$ LLM-judged items.
- **Transparency note:** Both `PPI++` and Tier-2 exact binomial **Learn-Then-Test (LTT)** certification are executable, `100%`-test-covered reference implementations; all **`22/22` LLM-judged suites** currently in `fact_judge_calibration` are flagged `UNCALIBRATED_JUDGE_OBSERVED` because upstream benchmarks have not yet published item-level clinician calibration splits.

### Kotte/LTT Deferral Lower Bounds (All-`[0,1]` vs. Strictly-Binomial)
Across `659` canonical `(model_id, benchmark_slug)` pairs in `v4.1.0`, `323` are `NOT_APPLICABLE_METRIC`. On the remaining bounded suites:

| Evaluation Subset | Denominator ($N$) | Risk Target ($\alpha$) | `ANSWERING_ALL_MEETS_ALPHA` | `NEEDS_ITEM_CALIBRATION` | `PROVABLY_IMPOSSIBLE` |
|---|---:|---:|---:|---:|---:|
| All bounded `[0,1]` suites | `336` | `0.05` | `17` | `82` | **`237`** (`70.54%`) |
| All bounded `[0,1]` suites | `336` | `0.10` | `47` | `74` | **`215`** (`63.99%`) |
| Strictly `binomial_proportion` only | `299` | `0.05` | `17` | `77` | **`205`** (`68.56%`) |
| Strictly `binomial_proportion` only | `299` | `0.10` | `47` | `63` | **`189`** (`63.21%`) |

### Contamination Difference-in-Differences (DiD)
- Compares prospective (`n = 304`) vs. retrospective (`n = 355`) scores:
  - Naive DiD: `+1.3134 pp` (`SE = 1.9871`, `MDE_80 = 5.5672 pp`, non-significant at `α = 0.05`).
  - Cluster-robust DiD: `+1.6366 pp` (`SE_model = 0.3962`, `SE_bench = 1.0056`, conservative `95% CI [-0.3344, 3.6076]`, `MDE_80 = 2.8174 pp`, non-significant at `α = 0.05`).

## 5. Verification, Quarantine, License Partition & Disputes

- **Strict Validation Gates:** `engine.cli validate --strict --require-v2 --require-v3` enforces zero `needs_verification` or `TODO_VERIFY` entries, zero exact duplicates, `verify_no_bare_homepages` (specific deep URLs required), `verify_eval_after_release` (`evaluated_at >= release_date` unless explicitly annotated pre-release preview), and `verify_license_partition`.
- **Quarantine Exclusion (`verification_status: quarantined`):** Quarantined records remain preserved in YAML with audit provenance for transparency but are **strictly excluded** from all engines, JSON APIs, CSV/Parquet warehouse tables, `dim_source`, and UI counts (`v4.1.0`: `14` quarantined = `0` scores, `6` discrepancies, `8` claims).
- **Public Dispute Ledger (`registry/disputes/*.yaml`):** All corrections, re-classifications, and quarantines are logged in machine-readable dispute records (`disp-2026-001`–`008` in `v4.1.0`), transparently labeled `Maintainer (AI-Assisted Self-Audit)`.
- **Dual-Partition Data Licensing (`LICENSE-DATA`):** `OPEN_CC_BY` (`137` rows across `21` open academic sources) is distributed under CC-BY-4.0 inside `web/public/api/v3/croissant.json` (12 Parquet tables). `ATTRIBUTED_INDEX_ONLY` (`547` rows across `43` commercial/TOS-restricted sources) is strictly excluded from CC-BY-4.0 exports and provided only as attributed metadata indices pointing to primary upstream sources.
- **Regulatory Scope Note (Post-HTI-5):** The HHS/ASTP/ONC HTI-5 Final Rule (`91 FR 67916`) removes federal ONC EHR-vendor certification disclosure mandates under 45 CFR 170.315(b)(11)(iv)-(vi), leaving deploying health systems to obtain transparency documentation contractually. MedBench Audit artifacts are independent research and procurement transparency tools — not FDA clearance, clinical validation, or legal advice.
