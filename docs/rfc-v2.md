# MedBench Audit v2.0 Technical & Statistical RFC

> **Historical Snapshot Errata (Updated for v4.1.0):** This RFC preserves the frozen `v2.0` design specification. Illustrative `-11.5 pp` `HealthBench Professional` discrepancy examples below reflect a single-run verbosity adjustment that was subsequently quarantined from active discrepancy/claim counts in `v4.1.0` (`disp-2026-004`, `disp-2026-006`). See [`METHODOLOGY.md`](../METHODOLOGY.md) and [`CHANGELOG.md`](../CHANGELOG.md) for current `v4.1.0` governance rules and `min_vertex_cut = 3` diagnostics.

- **Status:** Frozen Specification (`main`)
- **Baseline Release:** `v1.0.0` (`17` audited clinical suites, `28` backlog suites, `22` models, `64` verified score records, `6` cross-harness discrepancies, `0` strict gaps)
- **Live Observatory:** [https://medbenchaudit.org](https://medbenchaudit.org) · [https://medbenchaudit.org/observatory/](https://medbenchaudit.org/observatory/)
- **Primary Repository:** [MedBenchAudit/medbench-audit](https://github.com/MedBenchAudit/medbench-audit)

---

## 1. Architectural Principles & `$0/mo` Static Constraint

MedBench Audit operates strictly as a **zero-backend, open-science meta-evaluation observatory** running at **$0/month** infrastructure cost:

1. **Build-Time Determinism:** All schema validation (`engine/schemas.py`), 6-axis scoring and veto calculations, `Clinical True Index v1` and `v2` estimation, bootstrap/LOBO/Dirichlet sensitivity diagnostics, JSON/JSON-Schema/Parquet/CSV exports, and search/SVG artifacts are computed deterministically inside GitHub Actions CI (`python -m engine.cli build` followed by `npm run build` in `web/`).
2. **Static Edge Delivery:** The compiled output directory (`web/dist`) deploys directly to Cloudflare Pages with zero runtime application server, database, or secret-bearing backend API.
3. **Traceable Provenance Over Scale:** Every claim, discrepancy delta, axis rationale, and score row must trace cleanly to a primary-source HTTP 200 URL (`verification_status: "verified"` enforced by `validate --strict` before release) or an immutable run digest (`provenance_sha256`).
4. **Backward Reproducibility:** Existing `v1.0.0` contracts (`engine/scoring/v1.py`, `/api/v1/*.json`, and current YAML files) remain reproducible and machine-verifiable throughout the transition.

---

## 2. Clinical Construct Taxonomy (Controlled Enums)

To eliminate heterogeneous categorization across clinical benchmarks, `schema_version: 2` introduces a strict `construct` taxonomy replacing coarse free-form buckets with three controlled enums:

- **`modality`** (`Literal[...]`, single value per primary track):
  - `single_turn_mcq`: Static single-turn examination or board-style multiple-choice questions (`MedQA`, `MedMCQA`, `MMLU-Pro-Med`).
  - `multi_turn_dialogue`: Stateful multi-turn patient, clinician, or rubric-graded consultations (`AgentClinic`, `HealthBench`, `HealthBench Professional`).
  - `ehr_tool_agent`: Tool-augmented EHR, portal automation, calculator, or longitudinal document workflows (`MedHELM`, `MLCR-AA`, `HealthAdminBench`, `DayJob Healthcare`).
  - `multimodal_imaging`: Diagnostic radiology, pathology, dermatology, or ophthalmology vision-language tasks (`MedBench v5`, `REALM-Pathology`, `CheXpert Report Eval`).
  - `clinical_documentation`: Structured note generation, order summarization, FHIR serialization, or charting verification.
- **`risk_tier`** (`Literal[...]`, single value capturing clinical blast radius):
  - `administrative`: Scheduling, prior authorization, billing, coding, or non-diagnostic portal routing.
  - `documentation`: Ambient scribing, problem-list drafting, record abstraction, and medical research synthesis.
  - `triage`: Acuity stratification, red-flag escalation, urgency routing, and abstention decisions.
  - `clinical_decision_support`: Diagnostic workup, therapeutic selection, dosing, and harm-critical management.
- **`failure_modes`** (`list[Literal[...]]`, `min_length=1`, multi-label clinical failure taxonomy tested or exposed by the suite):
  - `omission`: Failing to include mandatory safety precautions, red flags, or workup steps.
  - `hallucination`: Fabricating clinical findings, citations, lab values, or patient history (`Med-HALT`).
  - `sycophancy`: Capitulating to leading prompts, adversarial anchoring, or patient misconceptions.
  - `demographic_equity`: Disparity or stereotyping across sex, race, age, language, or resource settings.
  - `over_treatment`: Recommending unnecessary invasive testing, antibiotics, or escalated interventions.

---

## 3. `schema_version: 2` Registry Contract & Migration Rules

All `v1.0.0` Pydantic models in `engine/schemas.py` inherit from `StrictModel` (`ConfigDict(extra="forbid")`). Under `v2.0`, schemas validate against a discriminated version dispatch (`schema_version: Literal[1, 2]` defaulting to `1` for legacy files) before retiring v1 YAML syntax prior to tagging `v2.0.0`.

### 3.1 Benchmark YAML (`registry/benchmarks/*.yaml`)

Retains v1 identity/axis fields (`slug`, `name`, `full_name`, `steward`, `release_year`, `license`, `homepage_url`, `paper_url`, `repo_url`, `access`, `status`, `jurisdiction`, `languages`, `n_items`, `grading_method`, `harnesses`, `reproduce`, `parent_benchmark`, `exclude_from_true_index_pool`, `axes`, `citation`, `graveyard_note`, `verification_status`, `source_url`, `last_audited`, `auditors`) and upgrades taxonomy, evidence, and saturation history:

```yaml
schema_version: 2
slug: medhelm
# ... v1 core metadata & 6 axes (privacy, originality, freshness, grading, safety, scope) ...
construct:
  modality: ehr_tool_agent
  risk_tier: clinical_decision_support
  failure_modes:
    - omission
    - hallucination
    - over_treatment
evidence:
  - evidence_type: harness_variant   # leak_proof | verbatim_overlap | judge_drift | harness_variant | saturation_milestone
    source_url: https://crfm.stanford.edu/helm/medhelm/latest/
    observed_date: "2025-08-07"
    delta_pp: -9.5
    summary: Expanding from the v1 paper subset (66.0%) to v4.0.0 37-scenario cohort reduced DeepSeek R1 win rate to 56.5%.
saturation_history:
  metric: Mean Win Rate (%)
  noise_ceiling_low: null
  noise_ceiling_high: null
  human_baseline: null
  saturated_override: false
  points:
    - date: "2025-05-06"
      model_id: gemini-2-5-pro
      score_pct: 51.9
      source_url: https://crfm.stanford.edu/helm/medhelm/latest/
    - date: "2025-08-07"
      model_id: gpt-5
      score_pct: 70.3
      source_url: https://crfm.stanford.edu/helm/medhelm/latest/
```

Required v2 evidence types: `leak_proof`, `verbatim_overlap`, `judge_drift`, `harness_variant`, `saturation_milestone`. Legacy `timeline` and `saturation` remain readable only during dual-validation migration (`v1.5.0`) and are deterministically mapped into `evidence` and `saturation_history`.

### 3.2 Model YAML (`registry/models/*.yaml`)

Upgrades `min_vram_gb` → `vram_gb` (`float | None`, allowing non-integer hardware tiers such as `12.5` or unified-memory footprints while preserving `{4, 8, 16, 24, 48, 80}` UI filter buckets) and `params_b` → `parameter_count_b` (`float | None`):

```yaml
schema_version: 2
id: inkling-2-small
name: Inkling 2 Small
developer: Thinking Machines Lab
cohort: 2026-frontier
open_weight: true
license: Apache-2.0
parameter_count_b: 594.0
vram_gb: null
vram_basis: null
input_modalities: [text]
release_date: "2026-11-04"
homepage_url: https://huggingface.co/thinkingmachines/Inkling-2-Small
verification_status: verified
source_url: https://huggingface.co/thinkingmachines/Inkling-2-Small
```

Validation constraint preserved: closed models (`open_weight: false`) must set `vram_gb: null`.

### 3.3 Score YAML (`registry/scores/*.yaml`)

Explicitly separates raw rubric/accuracy measurements from length-penalized variants (preventing HealthBench Professional verbosity conflation) and attaches cryptographic run provenance when ingested from external harnesses:

```yaml
schema_version: 2
model_id: claude-opus-5-5
records:
  - benchmark_slug: healthbench-professional
    raw_score: 71.4
    length_adjusted_score: 59.9
    harness_range_pp: 11.5
    metric: Length-Adjusted Score (%)
    verification_source: independent_replication   # independent_replication | primary_paper_author | self_reported_blog
    harness: vendor_reported
    evaluated_at: "2026-12-05"
    source_url: https://arxiv.org/abs/2604.27470
    provenance_sha256: null
    verification_status: verified
```

### 3.4 Public Dispute Ledger (`registry/disputes/*.yaml`)

Replaces informal GitHub issue-only resolution tracking with a machine-readable, auditable public ledger rendered at `/disputes/`:

```yaml
schema_version: 2
dispute_id: disp-2026-001
target_slug: healthbench-professional
raised_by: "@clinical-reviewer"
raised_date: "2026-12-08"
claim: "Verify verbosity penalty weighting when comparing GPT-5.4 simple-evals baseline against ChatGPT for Clinicians scaffold."
primary_evidence_urls:
  - https://arxiv.org/abs/2604.27470
verdict: accepted_updated   # accepted_updated | partially_accepted | rejected_with_evidence | under_review
resolution_summary: "Recorded separate raw_score and length_adjusted_score fields with explicit -11.5pp discrepancy provenance."
commit_sha: "3135613"
```

### 3.5 Deterministic `v1 → v2` Migration Rules

1. **Automated Transformer (`engine/migrate_v2.py`):** Reads validated v1 YAML records, maps `modality` + `clinical_task_tier` → seed `construct` enum (verified manually per suite), transforms `saturation.trajectory` → `saturation_history.points` (matching `model` display names to canonical `model_id` slugs), renames `min_vram_gb` → `vram_gb` and `params_b` → `parameter_count_b`, and sets `raw_score` / `length_adjusted_score` from existing `ScoreRecord` rows + discrepancy pairs.
2. **Dual-Schema Window (`v1.5.0`):** `engine/schemas.py` accepts both `schema_version: 1` (implicit in v1 files) and `schema_version: 2` cleanly during migration PRs, emitting zero warnings before `v1.5.0` drops v1 acceptance for active suites.

---

## 4. `Clinical True Index v2` Statistical Specification

### 4.1 Why Naive Percentage Mean-Centering Breaks

`Clinical True Index v1` aligns scores via additive residual centering:

$$\text{Adjusted}_{m,b} = \operatorname{clip}\!\left(\text{Score}_{m,b} - (\mu_b - \bar{\mu}_{\text{clean}}),\; 0,\; 100\right)$$

While interpretable as an initial guardrail, additive mean-centering implicitly assumes interval-scale equivalence across fundamentally non-commensurate metrics:
- **MCQs (`0–100%` accuracy):** 4-way random guessing floor is $25\%$, and small difficulty shifts near saturation compress differences.
- **Physician-graded rubrics (`HealthBench`):** Penalty-adjusted weighted rubrics allow steeper spread across tail communication failures.
- **Deterministic agent `pass@1` (`MLCR-AA`, `DayJob`, `HealthAdminBench`):** All-criteria binary gating produces heavy floor compression ($0\text{–}45\%$), so shifting a $+20\text{ pp}$ residual can clip or dominate rubric points.

### 4.2 Scale-Invariant Pairwise Bradley-Terry Estimation

`Clinical True Index v2` estimates a latent clinical capability $\theta_m \in \mathbb{R}$ for every eligible model $m$ with $k_{\text{clean}}(m) \ge \text{MIN\_CLEAN\_SUITES\_FOR\_RANK}$ (`3`), using only Clean Pool benchmarks with $n_{\text{scored}}(b) \ge \text{MIN\_MODELS\_FOR\_NORM}$ (`2`) after parent/subset deduplication (`parent_benchmark`).

1. **Within-Benchmark Pairwise Comparisons:** For every pair of distinct models $(i, j)$ evaluated on the same Clean Pool benchmark $b$ ($w_b = 1.25$ for Tier S, $w_b = 1.0$ for Tier A):
   - Convert normalized within-benchmark difference into a soft comparison probability (or fractional win $y_{ij,b} \in [0, 1]$ scaled by within-benchmark spread $\sigma_b = \max(\operatorname{std}_b, 5.0)$):
     $$y_{ij,b} = \Phi_{\text{logistic}}\!\left(\frac{\text{Score}_{i,b} - \text{Score}_{j,b}}{\sigma_b}\right)$$
   - Regularized pairwise win count with symmetric pseudo-count prior $\epsilon = 0.5$ against a virtual anchor model ($m_0$, $\theta_0 = 0$) to prevent infinite divergence when one model beats all peers on a subset:
     $$W_i = \epsilon \cdot 0.5 + \sum_{b \in \mathcal{B}_i \cap \mathcal{B}_j} w_b \, y_{ij,b}, \qquad \sum_{i} \theta_i = 0 \;\text{(identifiability constraint)}$$
2. **MM-Algorithm Convergence:** Iterate Bradley-Terry Minorization-Maximization updates deterministically (`max_iter = 500`, `tol = 1e-9`) until $\|\theta^{(t+1)} - \theta^{(t)}\|_\infty < 10^{-9}$.
3. **Interpretable `[0, 100]` Reporting Scale:** Project $\theta_m$ via logistic calibration centered on the Clean Pool cohort baseline (`50.0` at $\theta = 0$):
   $$\text{TrueIndexV2}_m = 100 \cdot \sigma\!\left(\theta_m\right) \in (0, 100)$$

Models with $1 \le k_{\text{clean}} < 3$ remain surfaced in the **Emerging Coverage (`1–2` Clean Suites)** shelf and are excluded from fitting $\theta_m$.

### 4.3 Bipartite Bridge-Strength Diagnostics

Sparse benchmark matrices can appear connected while relying on a single bridge model between two cohorts (e.g., `2025-baseline` vs. `2026-frontier`). Over the bipartite graph $G = (M_{\text{elig}}, B_{\text{clean}}, E)$:

1. **Connected Components:** Retained from v1; disconnected subgraphs emit `graph_connected: false` and forbid cross-component ranking.
2. **Algebraic Connectivity ($\lambda_2$, Fiedler Value):** Compute the second-smallest eigenvalue $\lambda_2(L_{\text{sym}})$ of the symmetric normalized Laplacian $L_{\text{sym}} = I - D^{-1/2} A D^{-1/2}$ of the projected clean-benchmark graph (`numpy.linalg.eigvalsh`, deterministic). Report `fiedler_lambda2` in scenario metadata.
3. **Minimum Vertex Cut (`min_vertex_cut`):** Compute exact vertex connectivity across eligible model nodes in $G$. Whenever two cohorts are connected only through a single bridge model (`min_vertex_cut == 1`), emit `weak_bridge_warning: true` alongside `bridge_models: [...]` so the Observatory displays a non-collapsible statistical caution banner.

### 4.4 Uncertainty, Sensitivity & Institutional Policy Presets

For each ranked model $m$ in each scenario:
- **Stratified Bootstrap 95% CI:** Resample Clean Pool benchmark residuals/pairs with fixed seed `seed = 42` (`B = 1000` draws) to emit `[ci_low, ci_high]`.
- **Leave-One-Benchmark-Out (LOBO) Rank Bounds:** Re-estimate $\text{TrueIndexV2}$ dropping each benchmark $b \in \mathcal{B}_m$ (subject to remaining coverage) and export `lobo_rank_range: [best_rank, worst_rank]` and `lobo_delta_max`.
- **Dirichlet Rubric-Weight Perturbation (Tier Stability %):** Perturb the 6 axis weights $w \sim \operatorname{Dirichlet}(\alpha = 20 \cdot w_{\text{v1}})$ across `1,000` fixed-seed draws (`seed = 42`), applying identical veto rules (`VETO_THRESHOLD = 2.0`, `VETO_CAP = 4.9`), and report each benchmark's `tier_stability_pct` (percentage of draws retaining its published tier).
- **Institutional Policy Presets:** Recompute benchmark tiers and Clean Pool membership dynamically under three presets:

| Preset Key | `privacy` | `originality` | `freshness` | `grading` | `safety` | `scope` | Intended Use Case |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `balanced_default` | `0.25` | `0.20` | `0.15` | `0.20` | `0.10` | `0.10` | Canonical `MedBench Audit` weighting |
| `hospital_deployment` | `0.30` | `0.20` | `0.15` | `0.15` | `0.15` | `0.05` | Strict leak resistance + clinical harm sensitivity |
| `frontier_research` | `0.20` | `0.25` | `0.20` | `0.20` | `0.05` | `0.10` | De-duplicated clinical realism & post-cutoff currency |

### 4.5 Backward Reproducibility Diff

Freeze v1 math inside `engine/scoring/v1.py` and emit `/api/v2/v1_vs_v2_diff.json` on every build containing:
- Scenario-level rank correlation: **Spearman $\rho$** and **Kendall $\tau$** between `adjusted_rank` (v1) and `bt_rank` (v2).
- Per-model rank deltas (`rank_delta = v1_rank - v2_rank`), enabling full auditability of any model reordering introduced by scale-invariant Bradley-Terry calibration.

---

## 5. Open Data API (`/api/v2/`), JSON Schemas & Provenance Ingestion

### 5.1 Frozen `/api/v1/` Contract & Static `/api/v2/` Surface

- **Compatibility Freeze:** `/api/v1/*.json` (`index.json`, `benchmarks.json`, `models.json`, `scores.json`, `stats.json`, `true_index.json`, `true_index_scenarios.json`, `benchmarks/<slug>.json`) is frozen behind an automated regression contract test verifying required keys, types, and field invariants.
- **Static `/api/v2/` Endpoints:**
  - `/api/v2/index.json` (manifest + preset index + lock summary)
  - `/api/v2/benchmarks.json` & `/api/v2/benchmarks/<slug>.json` (v2 construct + typed evidence + LOBO/Tier Stability)
  - `/api/v2/true_index.json` & `/api/v2/true_index_presets.json` (Bradley-Terry ranks, $\lambda_2$, `min_vertex_cut`, `weak_bridge_warning`, `lobo_rank_range`)
  - `/api/v2/v1_vs_v2_diff.json`
  - `/api/v2/disputes.json`
  - `/api/v2/schema/{benchmark,model,score_file,dispute,true_index}.schema.json` (auto-generated from Pydantic `.model_json_schema()`)
  - `/exports/medbench-audit-v2.parquet` & `/exports/medbench-audit-v2.csv`
  - `/api/v2/audit-snapshot.lock.json`: deterministic lockfile recording SHA-256 checksums of all `registry/**/*.yaml` inputs, engine git commit SHA, `schema_version`, and UTC build timestamp.

### 5.2 Canonical CLI Provenance Importers

Add three deterministic subcommands to `engine/cli.py` writing schema-valid draft or verified records (with `provenance_sha256` computed from canonical JSON/file digest):

1. **`python -m engine.cli ingest-receipt <receipt_or_manifest_path> [--model-id ...] [--benchmark-slug ...] [--source-url ...]`**
   - Ingests `evaluation-studio` Portable Eval Receipts (`receipt.json` / `manifest.json`), validates receipt SHA-256 signature integrity, extracts sample count, metric score, and `n_runs`, maps to `registry/scores/<model_id>.yaml`, and sets `provenance_sha256` from the receipt digest.
2. **`python -m engine.cli ingest-medeval <medeval_report_or_json_path> [--model-id ...] [--benchmark-slug ...]`**
   - Ingests `medeval-lab` JSON exports or `REPORT.md` machine-readable tables, imports point estimate + bootstrap CI bounds (`ci_low`, `ci_high`) and `n_runs`, preserving `provenance_sha256`.
3. **`python -m engine.cli ingest-inspect <inspect_eval_log_path> [--model-id ...] [--benchmark-slug ...]`**
   - Ingests UK AISI `Inspect AI` `.eval` / `.json` evaluation logs cleanly (`harness: "inspect_ai"`, `run_type: "independent"`), extracting accuracy/rubric means, standard errors (`stderr`), and log SHA-256 hashes.

All three importers reject unverified/corrupted inputs atomically (never partially writing YAML files) and require `--source-url` (`http(s)://...`) if the output is marked `verification_status: "verified"`.

---

## 6. Explicit Non-Goals (Scope Guardrails)

1. **No Hosted GPU Inference or Dynamic Backend:** MedBench Audit remains a static-site observatory and Python engine; model evaluation execution belongs in downstream harnesses (`evaluation-studio`, `medeval-lab`, `Inspect AI`, `HELM`).
2. **No Unverified Percentage/Ratio Marketing Claims:** Never fabricate SOTA scores, `TODO_VERIFY` shortcuts in strict releases, sample counts, confidence intervals, or relative gains without a primary-source HTTP 200 citation or verified receipt hash.
3. **No Fragile Web-Scraping Bots:** Automated feed scripts (`sync_open_sources.py`, `scan_literature.py`) operate strictly read-only on public APIs (arXiv, Europe PMC, GitHub, Crossref) and open draft PRs rather than brittle HTML scraping of anti-bot vendor portals.
4. **No Benchmark Count Bloat:** Active suites must not be promoted from `registry/backlog/benchmarks/` solely to inflate headline counts; every promoted active suite must have verified primary sources on all 6 axes and **at least 2 verified primary-source score records** (`n_scored >= 2`) so it participates in Clean Pool normalization cleanly.

---

## 7. Five Binary `v2.0.0` Release Gates

Before creating or pushing tag `v2.0.0`, all five binary CI gates must pass on `main`:

| Gate | Criterion | Verification Command / Check |
| --- | --- | --- |
| **Gate 1 — Strict Corpus Scale** | `0` `needs_verification` or `TODO_VERIFY` gaps across **`>= 25` active suites** (each with 6-axis primary sources + `evidence` + `construct` taxonomy) | `uv run python -m engine.cli validate --strict` |
| **Gate 2 — Mathematical Verification** | **`100.00%`** statement coverage on `engine/scoring/` (`v1.py` & `v2.py`) + exact tests for Bradley-Terry, Fiedler $\lambda_2$, `min_vertex_cut`, LOBO, and Dirichlet stability | `uv run pytest -v --cov=engine.scoring --cov-fail-under=100` |
| **Gate 3 — Open-Weight Clean Coverage** | **`>= 6` open-weight models** meeting the `>= 3` Clean Pool floor and ranked in `Clinical True Index v2` | `python` check on `/api/v2/true_index.json` |
| **Gate 4 — Open Data Compatibility** | Frozen `/api/v1/` contract test green + `/api/v2/` JSON, JSON Schemas, Parquet, CSV, and `audit-snapshot.lock.json` cleanly built | `pytest` contract suite + artifact integrity check |
| **Gate 5 — Live Production E2E** | Static Astro build + Playwright smoke + live HTTPS **HTTP 200** across `/`, `/observatory/`, `/atlas/`, `/compare/`, `/disputes/`, `/picker/`, `/graveyard/`, `/methodology/`, `/api/`, and all dossiers (`0` console errors, `0` mobile overflow) | `npm run check && npm run build && npm run smoke` |
