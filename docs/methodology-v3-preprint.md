# MedBench Audit v3.0: A Static Clinical AI Evaluation Data Warehouse, Scale-Invariant Psychometric Engine, and Multi-Criteria Decision Framework

> **Historical Snapshot Errata (Updated for v4.1.0):** This preprint records the frozen `v3.0.0` snapshot (`2026-12-20`, `112` models, `528` scores, `min_vertex_cut = 2`). Its `8` `fact_claims_vs_replications` entries (including `2` severe divergences) were quarantined in `v4.1.0` after forensic self-audit revealed mislabeled cross-board/single-run comparisons (`disp-2026-004`, `disp-2026-005`). `v4.1.0` supersedes these figures with `114` models, `684` scores (`137` `OPEN_CC_BY` / `547` `ATTRIBUTED_INDEX_ONLY`), `min_vertex_cut = 3`, and `1` verified vendor-vs-independent claim (`gpt-6-3-astra` × `healthbench-professional`, `0` severe divergences). See [`METHODOLOGY.md`](../METHODOLOGY.md) and [`CHANGELOG.md`](../CHANGELOG.md).

**Version:** `v3.0.0` (`2026-12-20`) · Previous Zenodo Archives: `v2.1.0` (`10.5281/zenodo.25146446`, `34 / 66 / 373`), `v2.0.1` (`10.5281/zenodo.25037361`, `26 / 39 / 200`)  
**Data Snapshot As Of:** `2026-12-20` (`registry_tree_sha256: 7a4cfacab2440839c6271353966e4bd7c97f822d6246a1f85dcaf82c27cf093e`)  
**Archive DOIs:** `v3.0.0` Version DOI https://doi.org/10.5281/zenodo.25448287 · Concept DOI https://doi.org/10.5281/zenodo.25037360  
**Repository & Live Observatory:** https://github.com/MedBenchAudit/medbench-audit | https://medbenchaudit.org  
**Author:** Chetanya Malhotra  

---

## Abstract

Clinical AI evaluation suffers from four compounding failure modes: benchmark contamination on static medical licensing exams, incommensurable metric aggregation across heterogeneous grading paradigms, sparse evaluation matrices that induce rank reversals, and opaque vendor launch claims lacking independent replication. **MedBench Audit v3.0.0** addresses these gaps through a deterministic, zero-backend (`$0/mo`) static evaluation data warehouse comprising **112 models** (including **24 System One decision classifiers**), **38 active clinical benchmarks** (**35 scored suites**; **3 unscored**: `med-halt`, `medcalc-bench`, `shanghai-medbench-v5`; plus **26 backlog candidates**, **22 Clean Pool**, and **9 Graveyard** suites), **528 verified score records** (**514 canonical `(model_id, benchmark_slug)` pairs**, `0` exact duplicates), **8 claim-vs-replication discrepancy pairs**, and **12 structured failure-mode profiles**. Building on the frozen `v1` and `v2` JSON/Parquet contracts, `v3.0.0` introduces an **8-axis integrity rubric** adding execution fidelity and replication integrity, **Evidence Tiers A–D**, **metric-family quarantine** separating binomial proportions, clinician rubrics, pairwise win rates, and composites, **density-gated psychometrics** (suppressing full-matrix PCA at `82.36%` missingness while computing `dense_core_pca` on a `29 × 7` submatrix at `25.62%` missingness), **clinical forensics** (judge self-preference bias, version-upgrade regressions, and equity/language coverage gaps), a **Fixed-Ideal TOPSIS + TCO + Two-Tier Cascade decision engine**, and a lazy-loaded **DuckDB-Wasm `/workbench/` SQL Lab** paired with hash-pinned Python and R reproducibility scripts.

---

## 1. Introduction & Static `$0/mo` Star-Schema Architecture

Most public AI leaderboards either collapse heterogeneous evaluations into uncalibrated averages or depend on mutable server backends that hinder independent auditability. MedBench Audit enforces a **static-first reproducible architecture**: all statistical estimation, psychometric diagnostics, forensics audits, Parquet/CSV star-schema exports, and cryptographic snapshot manifests are compiled deterministically in CI (`engine.cli build`) and served as immutable static assets on Cloudflare Pages.

The `/api/v3/warehouse/` layer organizes all primary-source records into five relational Parquet and CSV tables:

| Table | Rows | Primary Grain & Role |
|---|---:|---|
| `dim_models` | 112 | Model specs, open-weight flags, VRAM/RAM, pricing, HIPAA BAA posture, System One paradigm |
| `dim_benchmarks` | 38 | 8-axis rubric scores, `metric_family`, `sample_size_n`, `clean_pool`, clinical specialties & CHAI pillars |
| `fact_scores` | 528 | Verified model × benchmark evaluations (`514` canonical pairs) with `run_id`, `source_id`, `is_canonical_run`, `evidence_tier`, `eval_protocol`, latency, cost, and calibration |
| `fact_claims_vs_replications` | 8 | Vendor-claimed vs. independent replication deltas tagged with a 6-class `variance_class` taxonomy |
| `fact_failure_modes` | 12 | Structured omission, hallucination, sycophancy, demographic equity, and over-treatment rates |

Frozen `/api/v1/` and `/api/v2/` endpoints remain bit-for-bit backward-compatible, while `/workbench/` loads `@duckdb/duckdb-wasm` lazily from jsDelivr only when visited, keeping non-workbench pages at `0 KB` of DuckDB overhead and every static asset well under Cloudflare Pages' 25 MiB single-file limit.

---

## 2. 8-Axis Clinical Integrity Rubric & Evidence-Tier Taxonomy

### 2.1 Eight-Axis Integrity Rubric

Axes 1–6 preserve the `v2` integrity rubric (Privacy, Originality, Grading, Freshness, Safety, Scope), with Clean Pool eligibility requiring an effective rubric score $\ge 7.0$ and passing hard veto caps. `v3.0.0` adds two operational axes:

- **Axis 7 — Execution Fidelity (`0–10`):** Distinguishes static multiple-choice QA (`0–3`) and rubric-based simulation (`4–6`) from live FHIR/EHR/SQL tool execution with multi-run `Pass^k` consistency (`7–10`).
- **Axis 8 — Replication Integrity (`0–10`):** Penalizes benchmarks dominated by unverified vendor self-reports, large `replication_gap_pp` discrepancies (`> 10 pp`), or unspecified `eval_protocol` hyperparameters (reasoning effort, temperature, quantization, scaffold).

### 2.2 Evidence Tiers (A–D) & Contamination Split

Every record in `fact_scores` (`N = 528`, `514` canonical `(model_id, benchmark_slug)` pairs) is assigned a strict evidence tier:

- **Tier A (`108` records, `20.45%`):** Independent multi-run replication with receipts or `Pass^k` reliability.
- **Tier B (`390` records, `73.86%`):** Independent single-run replication with documented harness and protocol.
- **Tier C (`28` records, `5.30%`):** Peer-reviewed or model-card self-report with full protocol disclosure.
- **Tier D (`2` records, `0.38%`):** Vendor launch chart with missing baseline, harness, or weights.

Across the registry, **Third-Party / Non-Vendor Sourced (Tier A+B): `498 / 528` (`94.32%`)** (*aggregated from peer-reviewed papers, preprints, and third-party leaderboards such as Vals AI, Stanford ARISE, Fireworks, and Artificial Analysis rather than vendor launch blogs; MedBench Audit does not run model inference in-house*). By source channel, `399` records originate from third-party leaderboards, `127` from peer-reviewed papers or preprints, and `2` from vendor self-reports. By temporal release provenance, **`242` (`45.83%`)** evaluations are **prospective** (post-cutoff or dynamic) and **`286` (`54.17%`)** are **retrospective**, with **`0` (`0.0%`)** unclassified (`unknown`).

---

## 3. Statistical Hardening: Metric Quarantine, Density-Gated Psychometrics & Bridge Topology

### 3.1 Metric-Family Quarantine & Variance Taxonomy

A core scientific safeguard in `v3.0.0` is **metric-family quarantine**. Each benchmark in `dim_benchmarks` declares exactly one `metric_family` from `{binomial_proportion, rubric_score, pairwise_win_rate, composite_or_f1}`:

1. **Wilson 95% Confidence Intervals & Two-Proportion MDE:** Computed strictly on `binomial_proportion` suites with known `sample_size_n`. Non-binomial suites are excluded from binomial power rankings to prevent invalid variance assumptions.
2. **Exam-Maxxing Gap Quarantine:** Pairwise win rates (e.g., `MedHELM`, centered around `50%` against peer pools) are never subtracted from bounded `0–100%` MCQ accuracy (`MedQA`).
3. **Six-Class `variance_class` Taxonomy:** Every entry in `fact_claims_vs_replications` (`8` records, `2` severe, `0` unverified `vendor_audit`) is classified into one of six controlled mechanisms: `metric_verbosity_adjustment`, `cohort_pool_shift`, `harness_prompt_delta`, `test_time_compute_delta`, `third_party_cross_paper_delta`, or `vendor_vs_independent_audit`.

### 3.2 Scale-Invariant Bradley-Terry Index & Bipartite Bridge Topology

`Clinical True Index v2` models latent model ability $\theta_i$ via regularized pairwise Bradley-Terry Minorization-Maximization ($\epsilon = 0.5$ pseudo-count prior, fixed `seed = 42` for 200-iteration bootstrap CIs and Dirichlet rubric perturbations). Over the Clean Pool bipartite evaluation graph (**59 ranked models × 22 Clean Pool benchmarks, 359 edges**):

- **Minimum Vertex Cut:** `min_vertex_cut = 2` (both full and independent-only Clean Pools; no single-model or single-benchmark articulation point can disconnect the ranking graph).
- **Algebraic Connectivity (Fiedler Value):** `0.305132` (`0.3051`), confirming robust cross-suite bridge density.

### 3.3 Density-Gated Principal Component Analysis

To avoid factor-analysis artifacts on sparse leaderboard matrices, PCA is strictly gated by `imputed_cell_fraction <= 0.30`:

- **Full Matrix (`latent_factor_pca`):** `90` models × `32` benchmarks has **`82.36%` (`0.8236`)** missingness (`pca_status = "insufficient_density"`). Factor loadings on this matrix are **suppressed** in all exports and UI plots.
- **Dense Core (`dense_core_pca`):** Evaluated on a dense `29` models × `7` benchmarks submatrix (`chi-bench`, `healthbench-professional`, `medagentbench-v2`, `medcode`, `medqa-usmle`, `medscribe`, `physicianbench`) with **`25.62%` (`0.2562`)** missingness (`pca_status = "ok"`). The first two principal components explain **`38.53%`** (`0.3853`) and **`24.93%`** (`0.2493`) of variance (`63.46%` cumulative), with eigenvector signs canonicalized deterministically.

---

## 4. Empirical Findings Across 112 Models & 38 Clinical Suites

### 4.1 Frontier Rankings & Wave 3 Growth

Relative to the frozen `v2.0.1` baseline (`registry/baselines/v2.0.1-summary.json`), `v3.0.0` (`snapshot_diff.json`) expands coverage by **+12 benchmarks** (`26 → 38`), **+73 models** (`39 → 112`), **+328 verified scores** (`200 → 528`), and **+10 ranked open-weight models** (`7 → 17`). On `Clinical True Index v2`, the current top three models are:

1. **`gemini-4-neon`**: `77.64` (95% bootstrap CI `[56.08, 88.07]`)
2. **`claude-fable-5-2`**: `76.46` (95% bootstrap CI `[51.75, 83.84]`)
3. **`claude-fable-5-1`**: `76.36` (95% bootstrap CI `[71.40, 82.12]`)

### 4.2 Clinical Forensics Findings

1. **Judge Self-Preference Bias (`judge_bias_audit.json`):** Out of `66` LLM-judged evaluations, `23` (`34.85%` exposure) share a provider family between judge and evaluated model (`43` cross-provider).
2. **Version-Upgrade Regressions (`upgrade_regressions.json`):** Across `82` same-family version transitions, `24` exhibit accuracy regressions $\le -1.0\text{ pp}$ and `3` exhibit reasoning-token bloat $\ge 2.0\times$.
3. **Equity & Coverage White-Space (`coverage_gaps.json`):** Across `38` active benchmarks, only `4` include demographic subgroup stratification, `5` test adversarial sycophancy, `4` include pediatric cases, and `3` include non-English clinical text (`35` are English-only), leaving `23` cross-dimensional white-space gaps.

---

## 5. Clinical Decision Engine, Governance & Reproducibility Protocol

To bridge benchmark scores and hospital procurement, `engine/decision.py` implements:

1. **Fixed-Ideal TOPSIS Selector:** Rank-reversal-free multi-criteria ranking against fixed `[0, 100]` / `[0, 1]` ideal bounds with hard feasibility gates (HIPAA BAA posture, vision, FHIR tool calling, Tier A+B evidence, VRAM/RAM limits, and `model_paradigm`).
2. **Expected Clinical Net Benefit (TCO):** Combines per-task API cost (strictly separating `input_cost_per_1m_usd` / `output_cost_per_1m_usd` per 1M tokens from `cost_per_1m_tasks_usd` for System One classifiers), physician review overhead, and error-cost weighting.
3. **Two-Tier Cascade Router:** Pairs a calibrated System One classifier (`24` tracked classifiers) with a frontier generative fallback, parameterized by confidence threshold $\tau$.

Analysts can reproduce every figure in this report using the browser SQL Lab (`/workbench/`) or the hash-pinned scripts in `/api/v3/reproducibility/` (`medbench_audit_v3_reproduce.ipynb` and `medbench_audit_v3_reproduce.R`), both pinned to `v3.0.0`, Concept DOI `10.5281/zenodo.25037360`, and the live `registry_tree_sha256` (`7a4cfacab2440839c6271353966e4bd7c97f822d6246a1f85dcaf82c27cf093e`), filtering `WHERE s.is_canonical_run = TRUE`.

---

## 6. Limitations, Single-Rater Disclosure & Citation

### Single-Rater Audit Disclosure & Dual-Coding Protocol

All rubric scores (Axes 1–8) and evidence classifications in this release were coded by a **single primary auditor** (`Chetanya Malhotra`). No inter-rater reliability ($\kappa$ / ICC) dataset has been finalized yet in the active registry. A formal 10-benchmark stratified dual-coding protocol is specified in [`docs/dual-coding-protocol.md`](dual-coding-protocol.md) and implemented in `engine/irr.py` (`weighted_cohens_kappa`, `icc_two_way_agreement`, target $\kappa \ge 0.75$) for external clinical reviewers.

### OSF vs. Zenodo Provenance Separation

OSF registration `10.17605/OSF.IO/JZDVN` pertains strictly to the underlying clinical study/archive referenced in the registry metadata; MedBench Audit's rubric weights, inclusion thresholds, and `v3.0.0` warehouse schema were **not** preregistered on OSF. All software, statistical outputs, and warehouse snapshots are archived exclusively via the evergreen **Zenodo Concept DOI** `10.5281/zenodo.25037360`.

### Citation

```bibtex
@software{malhotra2026medbenchaudit,
  author       = {Malhotra, Chetanya},
  title        = {MedBench Audit: Independent Integrity Auditing \& Scale-Invariant Evaluation of Clinical AI Benchmarks},
  year         = {2026},
  version      = {v3.0.0},
  publisher    = {Zenodo},
  doi          = {10.5281/zenodo.25448287},
  url          = {https://medbenchaudit.org},
  note         = {Evergreen Concept DOI: 10.5281/zenodo.25037360}
}
```
