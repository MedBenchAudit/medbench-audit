# MedBench Audit v2.0: A Zero-Backend, Scale-Invariant Framework for Clinical AI Benchmark Auditing, Bridge Diagnostics, and Enterprise Governance

> **Historical Snapshot Errata (Updated for v4.1.0):** This preprint records the frozen `v2.0/v2.1.0` snapshot (`2026-12-13`). References below to the `-11.5 pp` `claude-opus-5-5` `HealthBench Professional` discrepancy were quarantined in `v4.1.0` as a single-run verbosity adjustment rather than a vendor-vs-independent discrepancy (`disp-2026-004`, `disp-2026-006`). For current verified counts (`114` models, `684` scores: `137` open / `547` index, `min_vertex_cut = 3`, `1` verified claim with `0` severe divergences), see [`METHODOLOGY.md`](../METHODOLOGY.md) and [`CHANGELOG.md`](../CHANGELOG.md).

**Release:** `v2.1.0` (`schema_version: 2/3`, Snapshot Date `2026-12-13`)  
**Concept DOI (All Versions):** [https://doi.org/10.5281/zenodo.25037360](https://doi.org/10.5281/zenodo.25037360) · **Prior `v2.0.1` Archive:** [https://doi.org/10.5281/zenodo.25037361](https://doi.org/10.5281/zenodo.25037361)  
**Repository:** [https://github.com/MedBenchAudit/medbench-audit](https://github.com/MedBenchAudit/medbench-audit)  
**Live Observatory & Static API:** [https://medbenchaudit.org](https://medbenchaudit.org) · [`/api/v2/index.json`](https://medbenchaudit.org/api/v2/index.json)

---

## Abstract

Clinical artificial intelligence evaluations increasingly rely on public aggregate leaderboards that conflate saturated medical board exams, verbose LLM-judge artifacts, and uncalibrated evaluation harnesses. At the same time, continuous auditing infrastructure often fails institutional adoption when it depends on proprietary SaaS backends, opaque scoring heuristics, or unverifiable proprietary baselines. **MedBench Audit v2.0** introduces a strictly static (`$0/mo`), reproducible, schema-enforced meta-evaluation engine and open observatory auditing medical AI benchmarks across integrity, clinical realism, statistical connectivity, and enterprise deployment readiness.

In the `v2.0.0` production snapshot, the human-audited YAML registry encompasses **26 active Golden Core clinical benchmarks** (plus **21 queued backlog suites**), **39 tracked frontier and open-weight models**, **200 primary-source score records**, and **6 cross-harness empirical discrepancy records**, with **0 unverified or `TODO_VERIFY` entries** (`validate --strict --require-v2`). To overcome interval-scale distortions when aggregating accuracy, pass-rate, and weighted rubric evaluations, `Clinical True Index v2` replaces additive percentage mean-centering with regularized pairwise **Bradley-Terry estimation** across a deduplicated Clean Pool ($k_{\text{clean}} \ge 3$), paired with **bipartite bridge diagnostics** ($\lambda_2$ Fiedler connectivity and exact `min_vertex_cut`), **stratified bootstrap confidence intervals**, **Leave-One-Benchmark-Out (LOBO)** rank stability bounds, and **1,000-draw Dirichlet rubric perturbations** across three Institutional Policy Presets. Comparing `v1` and `v2` rankings over all `24` eligible models yields strong rank concordance (Spearman $\rho = 0.8304$, Kendall $\tau_b = 0.6522$) while resolving scale-induced shifts up to `10` rank positions and surfacing **7 open-weight ranked models** on the Clean Pool. All JSON payloads, JSON Schemas, pre-joined Apache Parquet exports, full-text search indexes (`Pagefind`), and SHA-256 lockfiles build deterministically in CI and serve statically from edge CDN.

---

## 1. Introduction & Design Motivation

Three structural failure modes undermine clinical AI benchmark comparisons:

1. **Contamination & Legacy Exam Saturation:** Classic medical multiple-choice question (MCQ) benchmarks—including `MedQA-USMLE`, `MedMCQA`, `PubMedQA`, and `MMLU Professional Medicine`—have exceeded saturation ceilings (`>= 80–90%+`) and suffer from documented public corpus exposure. Models trained heavily on medical exam banks exhibit substantial "exam-maxxing" inflation on exposed MCQs while trailing on private, held-out multi-turn consultations or EHR tool-use workflows.
2. **Evaluation Harness & Length Sensitivity:** Identical model weights yield divergent scores across grading templates, response-length penalties, and observation scaffolds. In real clinical rubrics (`HealthBench Professional`), verbosity control alone shifts `claude-opus-5-5` by `-11.5` percentage points (`71.4%` raw vs. `59.9%` length-adjusted), while expanding from subset evaluations to full cohorts shifts `DeepSeek R1` by `-9.5` pp on `MedHELM` (`66.0%` vs. `56.5%`).
3. **Incompatible Metric Scales & Sparse Evaluation Matrices:** Because frontier clinical benchmarks span binary `pass@1` agent workflows (`MLCR-AA`: `20.60%–43.90%`; `DayJob Healthcare`: `21.60%–25.20%`; `HealthAdminBench`: `6.67%–54.60%`), physician-authored weighted rubrics (`HealthBench Professional`: `38.91%–68.10%`), clinical documentation (`MedScribe`: `71.75%–91.43%`), and medical coding (`MedCode`: `28.70%–63.57%`), additive mean-centering implicitly treats 1 percentage point across distinct distributions as linearly interchangeable.

To address these gaps without recurring infrastructure cost or server-side opacity, MedBench Audit operates under a strict **`$0/mo` static build contract**: every YAML audit file, mathematical calculation, SVG badge, Parquet table, and search artifact is validated and compiled at build time into immutable edge assets.

---

## 2. Six-Axis Integrity Rubric & Clinical Governance Schema

### 2.1 Weighted Rubric & Hard Integrity Veto Rules

Every active benchmark under `registry/benchmarks/*.yaml` is audited across six ordinal-to-continuous axes scored on `[0.0, 10.0]`, each backed by primary-source citations and distinct written rationales (`156` unique axis rationales across `26` suites):

| Axis Key | Canonical Name | Default Weight (`balanced_default`) | Primary Methodological Construct |
|---|---|---:|---|
| `privacy` | Privacy & Leak Resistance | `0.25` | Contamination resistance, gated/private split hygiene, verbatim overlap audits |
| `originality` | Originality & Clinical Realism | `0.20` | Synthetic/exam derivation vs. authentic de-identified or clinician-authored workflows |
| `grading` | Grading & Judge Validity | `0.20` | Deterministic EHR verification or validated physician rubric calibration |
| `freshness` | Freshness & Guideline Currency | `0.15` | Post-cutoff clinical guideline alignment and active maintenance |
| `safety` | Safety & Harm Sensitivity | `0.10` | Critical omission detection, unsafe recommendation penalties, red-flag escalation |
| `scope` | Scope & Statistical Rigor | `0.10` | Multi-specialty breadth, confidence interval reporting, sample power |

Let $s_{b,a} \in [0, 10]$ denote benchmark $b$'s score on axis $a$ and $w_a$ denote policy weight ($\sum_a w_a = 1$). The raw composite score is:

$$C_{\text{raw}}(b) = \sum_{a} w_a \, s_{b,a}$$

To prevent high topical breadth from masking catastrophic leakage or broken automated judging, two hard veto gates cap the **effective score** (`VETO_THRESHOLD = 2.0`, `VETO_CAP = 4.9`):

1. **`PUBLIC_LEAK_CAP` / `GRADING_VALIDITY_CAP`:** If $s_{b,\text{privacy}} \le 2.0$ or $s_{b,\text{grading}} \le 2.0$, then $C_{\text{eff}}(b) = \min(C_{\text{raw}}(b), 4.9)$, forcing effective Tier at most `C`.
2. **`SATURATED_CEILING`:** Benchmarks marked saturated or exceeding saturation margin criteria (`latest_sota` reaching noise-ceiling threshold) are labeled `SATURATED`, flagged with `SATURATED_CEILING`, assigned Tier `D`, and excluded from Clean Pool capability estimation.

Audit tiers map effective scores monotonically: **Tier S** (`>= 8.5`), **Tier A** (`7.0–8.4`), **Tier B** (`5.0–6.9`), **Tier C** (`3.0–4.9`), and **Tier D** (`< 3.0` or saturated override).

### 2.2 `schema_version: 2` Construct Taxonomy, Rubric Profiles & Procurement Metadata

Version 2 upgrades all Pydantic models in `engine/schemas_v2.py` with `ConfigDict(extra="forbid")`:

- **Clinical Construct Taxonomy (`ConstructTaxonomy`):** Standardizes every suite by controlled `modality` (`single_turn_mcq`, `multi_turn_dialogue`, `ehr_tool_agent`, `multimodal_imaging`, `clinical_documentation`), `risk_tier` (`administrative`, `documentation`, `triage`, `clinical_decision_support`), and multi-label `failure_modes` (`omission`, `hallucination`, `sycophancy`, `demographic_equity`, `over_treatment`).
- **Clinical Rubric & CHAI Governance (`ClinicalRubricProfile`):** Captures `rubric_type` (e.g., `physician_authored_criteria`, `certified_coder_key`, `deterministic_ehr_state`, `board_exam_mcq`, `clinical_simulation`), `grader_method`, published `physician_baseline_pct` and `inter_rater_agreement`, controlled `specialties`, and aligned **CHAI T&E Assurance Pillars** (`clinical_validity`, `safety_critical_failures`, `bias_and_equity`, `usability_and_latency`, `post_deployment_drift`). All `26 / 26` active suites carry full `clinical_rubric_profile` annotations.
- **Enterprise Economics & Deployment (`ModelV2` & `ScoreRecordV2`):** Models encode unified `parameter_count_b`, `vram_gb` (restricted to `open_weight: true`), API list pricing (`input_cost_per_1m_usd`, `output_cost_per_1m_usd` — verified for `21 / 39` models), `hipaa_baa_posture` (`18` `enterprise_api`, `17` `self_host_only`, `4` `unknown`), `deployment_tier`, and `license_spdx`. Score records separate `raw_score` from `length_adjusted_score`, `harness_range_pp`, `evaluator_org`, `latency_sec_median`, `cost_per_task_usd`, and optional `provenance_sha256`.

---

## 3. Statistical Methodology (`Clinical True Index v2`)

### 3.1 Clean Pool Eligibility & Subset Deduplication

A benchmark $b$ enters the Clean Pool if and only if it is `ACTIVE`, untainted by contamination events, achieves effective Tier `S` or `A`, is not marked `exclude_from_true_index_pool`, and is not a duplicate parent/subset pair (`parent_benchmark`). For example, `healthbench-hard` is excluded from Clean Pool double-counting alongside its parent `healthbench`, preventing shared item clusters from inflating effective weight. Only Clean Pool suites with $n_{\text{scored}}(b) \ge \text{MIN\_MODELS\_FOR\_NORM} = 2$ contribute pairwise evidence, and only models evaluated on $k_{\text{clean}}(m) \ge \text{MIN\_CLEAN\_SUITES\_FOR\_RANK} = 3$ Clean Pool suites enter the ranked Bradley-Terry cohort (remaining models with $1 \le k_{\text{clean}} \le 2$ appear in the unranked **Emerging Coverage** tier).

### 3.2 Scale-Invariant Pairwise Bradley-Terry Estimation

To place incompatible percentages and rubric points onto a shared latent logit capability scale $\theta_m \in \mathbb{R}$, every ordered pair of distinct eligible models $(i, j)$ co-evaluated on Clean Pool benchmark $b$ generates a scale-normalized soft win probability using the within-benchmark empirical spread $\sigma_b = \max(\operatorname{std}_b, 5.0)$:

$$y_{ij,b} = \frac{1}{1 + \exp\!\left(-\dfrac{\text{Score}_{i,b} - \text{Score}_{j,b}}{\sigma_b}\right)}$$

Suite importance is weighted by audit tier ($w_b = 1.25$ for Tier `S`, $w_b = 1.00$ for Tier `A`). Pairwise Minorization-Maximization (MM) iterations incorporate symmetric Jeffreys-style regularization ($\epsilon = 0.5$ pseudo-wins and pseudo-losses against a baseline reference anchor $\theta_0 = 0$) with mean-zero identifiability centering ($\sum_m \theta_m = 0$) until $\|\theta^{(t+1)} - \theta^{(t)}\|_\infty < 10^{-9}$. In `v2.0.0`, MM optimization converges cleanly in **`66` iterations**. Latent capabilities are mapped onto an intuitive `(0, 100)` index centered at `50.0` ($\theta = 0$):

$$\text{TrueIndexV2}_m = 100 \cdot \sigma(\theta_m) = \frac{100}{1 + e^{-\theta_m}}$$

### 3.3 Bipartite Bridge Diagnostics ($\lambda_2$, Tarjan Cut Vertices & `min_vertex_cut`)

Connectedness alone is insufficient for reliable multi-cohort calibration: two dense subgraphs joined through a single shared model or benchmark are mathematically connected ($\text{components} = 1$) yet fragile to one record's removal. Over the Clean Pool bipartite graph $G = (M_{\text{elig}}, B_{\text{clean}}, E)$, `engine/scoring/v2.py` computes:

1. **Algebraic Connectivity ($\lambda_2$, Fiedler Value):** Second-smallest eigenvalue of the symmetric normalized Laplacian $L_{\text{sym}} = I - D^{-1/2} A D^{-1/2}$ over the projected graph, measuring global spectral mixing across model-benchmark bridges.
2. **Exact Vertex Connectivity (`min_vertex_cut`) & Articulation Points:** Tarjan DFS identification of critical `bridge_models` and `bridge_benchmarks` plus exact minimum vertex cut size. Whenever `min_vertex_cut <= 1`, the pipeline emits `weak_bridge_warning: true`.

During `v2.0-beta` (`21` suites, `23` models, `84` scores), bridge diagnostics revealed a structural single-point vulnerability (`min_vertex_cut = 1`, `weak_bridge_warning: true`). Prompt `v2.0-data` specifically targeted cross-cohort overlap across `MedScribe`, `MedCode`, `WHBench`, `Disease Odyssey`, and `RCM-Bench-1`, increasing Clean Pool bipartite density to `24` ranked models × `16` Clean Pool suites (`150` edges), raising $\lambda_2$ to **`0.299026`**, achieving **`min_vertex_cut = 2`**, reducing `bridge_models` and `bridge_benchmarks` to **`[]`**, and clearing `weak_bridge_warning` to **`false`**. Even under the strict `independent_only` filter (`23` models × `16` suites, `146` edges), the bipartite graph remains **2-vertex-connected** ($\lambda_2 = 0.293825$, `min_vertex_cut = 2`).

### 3.4 Uncertainty, LOBO Rank Stability & Dirichlet Policy Perturbations

- **Stratified Bootstrap CIs (`B = 1,000`, `seed = 42`):** Resamples benchmark-level evidence pairs deterministically to produce 95% confidence bounds `[ci_low, ci_high]` for every ranked model.
- **Leave-One-Benchmark-Out (LOBO) Jackknife:** Re-fits Bradley-Terry parameters omitting each Clean Pool suite individually to measure worst-case and best-case rank swings (`lobo_best_rank`, `lobo_worst_rank`, `most_influential_benchmark`).
- **Dirichlet Tier Stability % & Institutional Policy Presets:** Evaluates sensitivity to rubric weighting by sampling `1,000` fixed-seed (`seed = 42`) weight vectors from $\operatorname{Dirichlet}(\alpha = 20.0 \cdot w_{\text{v1}})$ and recording `tier_stability_pct` (fraction of draws keeping a suite's baseline tier) alongside `score_p05`–`score_p95` bands. In addition, `/observatory/` compares three preset policies dynamically:
  - *Balanced Default* (`0.25 / 0.20 / 0.15 / 0.20 / 0.10 / 0.10`, `18` Clean Pool suites)
  - *Hospital Deployment* (`0.30 / 0.20 / 0.15 / 0.15 / 0.15 / 0.05`, prioritizing privacy & clinical safety; `17` Clean Pool suites)
  - *Frontier Research* (`0.20 / 0.25 / 0.20 / 0.20 / 0.05 / 0.10`, prioritizing clinical originality & post-cutoff currency; `18` Clean Pool suites)

### 3.5 Backward Reproducibility & Open Data Pipeline

The `v1` scorer remains frozen in `engine/scoring/v1.py`, feeding `/api/v1/*.json` guarded by automated contract tests (`tests/test_api_contracts.py`). Every build emits `/api/v2/v1_vs_v2_diff.json` quantifying `v1` vs. `v2` rank agreement (`n_overlap = 24`, **Spearman $\rho = 0.8304$**, **Kendall $\tau_b = 0.6522$**, `max_abs_rank_shift = 10`), JSON Schemas generated from Pydantic v2 models, four Apache Parquet & CSV analyst tables (`benchmarks`, `scores`, pre-joined `analytical`, wide-pivot `matrix`), a `data-dictionary.json` catalog, and a canonical `audit-snapshot.lock.json` (`registry_tree_sha256: f7967a920bf58016...`).

---

## 4. Empirical Findings (`v2.0.0` Snapshot)

### 4.1 Integrity Tier Distribution & Veto Flags

Across the `26` audited Golden Core benchmarks:
- **Tier S (`11` suites):** Led by high-privacy, physician- or workflow-grounded suites including `Shanghai MedBench v5`, `Disease Odyssey`, `PhysicianBench`, `Shanghai MedBench v4`, `MedCode`, `RCM-Bench-1`, `WHBench`, `APEX-1 GP`, `DayJob Healthcare`, `REALM-Pathology`, and `Bedside Bench`.
- **Tier A (`8` suites):** Includes `MedScribe`, `Protégé Dermatology`, `MLCR-AA`, `HealthAdminBench`, `MedHELM` (`7.6`, flagged `HIGH_HARNESS_VARIANCE`), `HealthBench Professional` (`7.4`, flagged `HIGH_HARNESS_VARIANCE`), `HealthBench` (`7.2`), and `HealthBench Hard` (`7.1`).
- **Tier C (`3` suites) & Tier D (`4` suites):** All `7` suites are constrained by mandatory veto gates: `MedCalc-Bench` (`4.9`), `AgentClinic` (`4.7`), and `Med-HALT` (`3.3`) trigger `PUBLIC_LEAK_CAP`, while `MedQA-USMLE` (`2.5`), `MedMCQA` (`2.3`), `PubMedQA` (`2.2`), and `MMLU Professional Medicine` (`1.9`) trigger both `PUBLIC_LEAK_CAP` and `SATURATED_CEILING`.
- **Dirichlet Tier Stability:** `4 / 26` benchmarks achieve `>= 99.9%` tier stability (`8 / 26` at `>= 95%`), whereas boundary suites near tier cutoffs (`8.5` for S/A and `7.0` for A/B) exhibit expected policy sensitivity—most notably `Bedside Bench` (`49.4%` Tier S stability; `score_p05–p95` `8.2–8.7`), `MedScribe` (`57.2%` Tier A stability; `8.1–8.7`), `Protégé Dermatology` (`57.8%`; `8.1–8.7`), `DayJob Healthcare` (`60.0%`; `8.2–8.8`), and `HealthBench Hard` (`60.2%`; `6.2–7.8`).

### 4.2 `Clinical True Index v2` Rankings & Open-Weight Milestone

Of `39` tracked models, `24` meet the $k_{\text{clean}} \ge 3$ floor (`11` emerging, `4` auxiliary/single-suite) and **`7` open-weight models achieve ranked Clean Pool coverage**: `kimi-k3-1-pro` (#11, `51.19`), `muse-spark-open` (#12, `50.44`), `kimi-k3`, `glm-5-3`, `inkling-2-small`, `deepseek-v4-1-flash`, and `deepseek-v4-pro`.

| BT Rank | Model ID | `bt_index` | 95% Bootstrap CI | LOBO `[best, worst]` | Open-Weight | API Input / Output (\$/1M) |
|---:|---|---:|---|---|---:|---|
| 1 | `gemini-4-neon` | `74.89` | `[43.72, 85.59]` | `[1, 5]` | `false` | `null` / `null` |
| 2 | `claude-fable-5-1` | `72.07` | `[63.25, 80.02]` | `[1, 3]` | `false` | `$10.00` / `$50.00` |
| 3 | `claude-fable-5-2` | `69.33` | `[45.29, 78.93]` | `[2, 5]` | `false` | `null` / `null` |
| 4 | `claude-sonnet-5-5` | `69.17` | `[65.08, 76.30]` | `[2, 5]` | `false` | `$2.00` / `$10.00` |
| 5 | `claude-opus-5` | `68.57` | `[56.00, 81.99]` | `[1, 7]` | `false` | `$5.00` / `$25.00` |
| 6 | `muse-wonder-1-0` | `65.09` | `[48.64, 73.20]` | `[3, 8]` | `false` | `$4.00` / `$20.00` |
| 7 | `claude-opus-5-5` | `64.70` | `[55.56, 73.93]` | `[5, 7]` | `false` | `$4.00` / `$20.00` |
| 8 | `gemini-4-argon` | `56.54` | `[42.21, 71.81]` | `[7, 11]` | `false` | `$4.00` / `$20.00` |
| 9 | `gemini-4-carbon` | `55.68` | `[33.01, 69.85]` | `[8, 10]` | `false` | `$4.00` / `$20.00` |
| 10 | `claude-haiku-5-5` | `54.49` | `[46.44, 60.31]` | `[8, 11]` | `false` | `$0.10` / `$0.50` |

Top value and procurement efficiency contrasts illustrate why dual Pareto and LOBO reporting matters: `claude-haiku-5-5` (#10, `bt_index 54.49`) operates at `$0.10 / $0.50` per 1M tokens (`100x` cheaper than `#2 claude-fable-5-1` at `$10.00 / $50.00`), while open-weight `kimi-k3-1-pro` (#11, `51.19`) and `muse-spark-open` (#12, `50.44`) cluster tightly within bootstrap uncertainty of mid-tier proprietary APIs. Conversely, models evaluated on fewer suites display wide CIs (`gemini-4-neon`: `[43.72, 85.59]`, LOBO `[1, 5]`), warning procurement teams against over-interpreting sparse top-line point estimates.

### 4.3 Harness, Verbosity & Task-Difficulty Divergences

- **Verbosity Penalties (`20` length-adjusted records):** On `HealthBench Professional`, length-penalized scoring shifts rankings across `15` models (`38.91%–68.10%` length-adjusted mean `57.19%`), reaching an `11.5 pp` penalty for `claude-opus-5-5` (`71.4%` raw vs. `59.9%` length-adjusted).
- **Harness Variance (`6` tracked discrepancy records):** Beyond `HealthBench Professional` (`11.5 pp`), expanding subsets on `MedHELM` lowers `DeepSeek R1` by `9.5 pp` (`66.0%` vs. `56.5%`), while even public MCQs show `1.7–3.4 pp` scaffold shifts (`MedQA-USMLE`: `91.8%` vs. `90.1%` for `DeepSeek R1`, `89.8%` vs. `87.7%` for `MedGemma 27B`; `MedMCQA`: `82.2%` vs. `78.8%` for `DeepSeek R1`).
- **Clinical Documentation vs. Structured Coding / Administrative Agents:** Models routinely clear `85%` on clinical note generation (`MedScribe`: `n = 24`, range `71.75%–91.43%`, mean `85.42%`) and rule-grounded claims checks (`RCM-Bench-1`: `n = 14`, mean `88.95%`), yet drop sharply on certified medical coding (`MedCode`: `n = 23`, mean `47.18%`, range `28.70%–63.57%`) and end-to-end administrative/EHR workflows (`HealthAdminBench`: `n = 10`, mean `36.57%`; `MLCR-AA`: `n = 8`, mean `33.76%`; `DayJob Healthcare`: `n = 2`, mean `23.40%`).

---

## 5. Governance, Provenance Importers & Limitations

### 5.1 Public Dispute Ledger & Automated Weekly Integrity Patrol

Any benchmark score, veto cap, or discrepancy flag is publicly contestable via GitHub's `dispute_audit` template. Verified disputes serialize as YAML records under `registry/disputes/*.yaml` (`DisputeRecord`) with primary evidence URLs, explicit verdicts (`accepted_updated`, `partially_accepted`, `rejected_with_rationale`, `pending_review`), commit hashes, and static publication at `/disputes/` (`0` open or historical disputes at `v2.0.0` launch). To guard against silent drift post-release, `.github/workflows/weekly-sync.yml` executes an automated **Integrity Patrol** (`scripts/integrity_patrol.py`) checking external citation HTTP health (with HEAD->GET fallback and bot-block allowlisting) and a `180`-day audit staleness window, upserting a single deduplicated `integrity-patrol` GitHub issue without breaking unrelated builds.

### 5.2 Reproducible Provenance Importers

Researchers can import verifiable external evaluations into `registry/scores/` via three atomic CLI adapters (`engine/ingest.py`):
- `ingest-receipt` for `evaluation-studio` Portable Eval Receipts (`receipt.json` / `manifest.json`, validating SHA-256 receipt digests),
- `ingest-medeval` for `medeval-lab` statistical JSON reports (`ci_low`, `ci_high`, `n_runs`), and
- `ingest-inspect` for UK AISI `Inspect AI` logs (`harness: "inspect_ai"`, `run_type: "independent"`).

### 5.3 Explicit Non-Goals & Limitations

1. **Static Snapshots Over Live Inference:** MedBench Audit runs zero live GPU inference and hosts no API proxies; evaluation latency reflects point-in-time primary benchmarks.
2. **Sparsity Outside the Core Overlap:** While the `24 × 16` Clean Pool matrix is `2`-vertex-connected (`150` edges), individual models and niche specialties vary in evaluation density, motivating our explicit missingness heatmap on `/compare/` and bootstrap CIs.
3. **Vendor vs. Independent Attribution:** Where third-party evaluations are unavailable for a newly added frontier checkpoint, self-reported scores are tagged explicitly (`verification_source` / `run_type`) and cross-checked cleanly via `independent_only` Bradley-Terry estimation (`min_vertex_cut = 2`).
4. **Evaluator Heterogeneity Across Private Suites:** Private held-out suites (`Vals AI`, `Fireworks SII`, `Stanford CRFM`) maintain differing prompt scaffolding and grading judges; `Clinical True Index v2` calibrates within-benchmark relative comparisons rather than harmonizing judge prompts across organizations.
5. **Single-Rater Audit Status & Dual-Coding Protocol:** All 6-axis and v3 rubric scores in the current release are single-author audited against primary-source evidence URLs; no multi-rater kappa/ICC is claimed for the current dataset. A blinded 10-benchmark stratified dual-coding protocol (`docs/dual-coding-protocol.md`) paired with `engine/irr.py` (`weighted_cohens_kappa`, `icc_two_way_agreement`) is prepared for independent collaborator verification prior to peer-reviewed submission. Zenodo DOI [`10.5281/zenodo.25037361`](https://doi.org/10.5281/zenodo.25037361) (Concept DOI [`10.5281/zenodo.25037360`](https://doi.org/10.5281/zenodo.25037360)) serves strictly as the versioned software and dataset archive.

---

## Citation

**Concept DOI (All Versions):** [https://doi.org/10.5281/zenodo.25037360](https://doi.org/10.5281/zenodo.25037360) · **Prior `v2.0.1` Archive:** [https://doi.org/10.5281/zenodo.25037361](https://doi.org/10.5281/zenodo.25037361)

> Malhotra, C. (2026). *MedBench Audit: Independent Integrity Auditing & Scale-Invariant Evaluation of Clinical AI Benchmarks* (v2.1.0). Zenodo. https://doi.org/10.5281/zenodo.25037360

```bibtex
@software{malhotra2026medbenchaudit,
  author       = {Malhotra, Chetanya},
  title        = {MedBench Audit: Independent Integrity Auditing \& Scale-Invariant Evaluation of Clinical AI Benchmarks},
  year         = {2026},
  version      = {v2.1.0},
  publisher    = {Zenodo},
  doi          = {10.5281/zenodo.25037360},
  url          = {https://medbenchaudit.org}
}
```
