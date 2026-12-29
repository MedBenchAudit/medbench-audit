# MedBench Audit

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25037360.svg)](https://doi.org/10.5281/zenodo.25037360)

**[Live Observatory](https://medbenchaudit.org/observatory/)** · **[Compare & Pareto](https://medbenchaudit.org/compare/)** · **[Decision Engine](https://medbenchaudit.org/decide/)** · **[SQL Workbench](https://medbenchaudit.org/workbench/)** · **[API v3 Warehouse](https://medbenchaudit.org/api/v3/index.json)** · **[Methodology](METHODOLOGY.md)** · **[Changelog](CHANGELOG.md)** · **[v4.1.1 Release Notes](CHANGELOG.md#411--2026-12-29)**

**MedBench Audit** is a standalone, zero-backend, open-science web observatory that audits the methodological integrity, leak resistance, clinical realism, and grading validity of medical & clinical AI benchmarks.

> **Disambiguation:** MedBench Audit is an independent open-science meta-evaluation observatory auditing clinical AI benchmarks worldwide. It is not affiliated with Shanghai AI Lab's MedBench benchmark suite, Microsoft's healthcare-ai-model-evaluator, or any AI model developer.

## Architecture

- **Registry (`registry/`):** Human-audited `schema_version: 2` YAML files (with `v3` hardware/psychometric extensions) for **41 active clinical AI benchmarks** (`37` scored suites, `4` unscored: `clinicare-bench`, `med-halt`, `medcalc-bench`, `shanghai-medbench-v5`; `24` Clean Pool, `9` Graveyard, **`25` queued backlog suites**), **114 tracked models** (`2025` & `2026` cohorts plus **`24` System One decision classifiers**), **684 verified score records** (`659` canonical `(model_id, benchmark_slug)` pairs; license-partitioned into **`136` `OPEN_CC_BY`** in `fact_scores_open.parquet` vs. **`548` `ATTRIBUTED_INDEX_ONLY`** in `fact_scores_index.parquet`; `63` `dim_source` entries: `20` open / `43` index; `524` `independent_replication`, `120` `benchmark_owner_reported`, `37` `primary_paper_author`, `3` `self_reported_blog`), **`22` LLM-judged suites** in `fact_judge_calibration` (`22/22` flagged `UNCALIBRATED_JUDGE_OBSERVED`), **`73` LLM-judged score rows** (`26` same-provider, `35.62%`), **`1` verified vendor-vs-independent claim** (`gpt-6-3-astra` × `healthbench-professional`, `0` severe divergences), **`14` quarantined historical audit records** (`0` scores, `6` discrepancies, `8` claims), and **`9` public dispute records** (`registry/disputes/disp-2026-001`–`009`). MedBench Audit does not run model inference in-house.
- **Statistical & Governance Snapshot (`v4.1.1`):** `50×20` 2-core **Frontier Clean Core** (`419/1000` = `41.9%` dense, `min_vertex_cut = 3`, Fiedler `λ₂ = 3.473916`, zero imputation); observed-only **1PL MAP-IRT** (`ρ = 0.8826` vs. Bradley-Terry v2, median θ SE `0.132773`; `12/20` Clean Core suites are non-binomial bounded `[0,1]` metrics); cluster-robust **Contamination DiD** (`+1.6366 pp`, conservative SE `1.0056`, non-significant at `α = 0.05`); finite-sample **`(1 + n/N)` PPI++** tuning weight & Rogan-Gladen debiasing; **Kotte/LTT** deferral bounds (all-`[0,1]`: `237/336` `PROVABLY_IMPOSSIBLE` at `α = 0.05`; strictly-binomial: `205/299` at `α = 0.05`); and **Post-HTI-5** (`91 FR 67916`) CHAI `mc-schema v0.2` / TRIPOD-LLM / RFP governance compiler. Note: `91 FR 67916` removes federal ONC EHR-vendor certification disclosure mandates under 45 CFR 170.315(b)(11)(iv)-(vi), leaving deploying health systems to obtain transparency documentation contractually.
- **Release & Zenodo Archive:** **`v4.1.1`** (`2026-12-29`) — cite via evergreen Concept DOI [`10.5281/zenodo.25037360`](https://doi.org/10.5281/zenodo.25037360). *(Supersedes `v4.1.0` [`10.5281/zenodo.25690437`], `v4.0.1` [`10.5281/zenodo.25492189`], and `v4.0.0` [`10.5281/zenodo.25485733`]; see [`CHANGELOG.md`](CHANGELOG.md) for license-partition remediation details. Earlier archives: `v3.0.0` = [`10.5281/zenodo.25448287`](https://doi.org/10.5281/zenodo.25448287), `v2.1.0` = [`10.5281/zenodo.25146446`](https://doi.org/10.5281/zenodo.25146446), `v2.0.1` = [`10.5281/zenodo.25037361`](https://doi.org/10.5281/zenodo.25037361).)*
- **Engine (`engine/`):** Python 3.11+ Pydantic v2 (`schema_version: 1`, `2`, `3`) validator with strict `verify_no_bare_homepages`, `verify_eval_after_release`, `verify_license_partition`, and duplicate/quarantine gates; deterministic 6+2 axis rubric scorer with veto caps; Clinical True Index v1 & Bradley-Terry v2; 1PL MAP-IRT, DiD, PPI++/Rogan-Gladen, and Kotte/LTT modules (`100.00%` line coverage across all 12 core packages); frozen `/api/v1/`, `/api/v2/`, and `/api/v3/` JSON/CSV/Parquet star-schema warehouse; Croissant 1.0 + RAI metadata (12 `OPEN_CC_BY` tables); and cross-OS LF determinism.
- **Frontend (`web/`):** Astro 5 (`output: "static"`) + React 19 interactive islands + Tailwind CSS v4 + Apache ECharts + Fuse.js + lazy-loaded DuckDB-Wasm `/workbench/`. Deploys to Cloudflare Pages (`web/dist`) strictly via CI-gated `workflow_run` on green `CI Validate & Build`.

## Quick Start

### Python Engine

```bash
uv sync --extra dev
uv run pytest -v
uv run python -m engine.cli validate --strict --require-v2 --require-v3
uv run python -m engine.cli build
```

### Static Frontend

```bash
cd web
npm install
npm run dev
```

Build and run E2E layout verification (`12` core routes × desktop/mobile + `41/41` dossiers at `390px`):

```bash
cd web
npm run check
npm run build
node tests/e2e.spec.mjs
```

### SQL Workbench & Reproducibility

Explore the live star-schema Parquet warehouse (`dim_models`, `dim_benchmarks`, `dim_source`, `fact_scores`, `fact_scores_open`, `fact_scores_index`, `fact_claims_vs_replications`, `fact_failure_modes`, `fact_risk_control`, `fact_judge_calibration`) directly in your browser with lazy-loaded DuckDB-Wasm at `/workbench/`, or run the hash-pinned reproducibility kits locally:

- **Interactive Browser SQL Lab:** `https://medbenchaudit.org/workbench/`
- **Python Jupyter Notebook:** [`medbench_audit_v3_reproduce.ipynb`](https://medbenchaudit.org/api/v3/reproducibility/medbench_audit_v3_reproduce.ipynb)
- **R Reproduction Script:** [`medbench_audit_v3_reproduce.R`](https://medbenchaudit.org/api/v3/reproducibility/medbench_audit_v3_reproduce.R)

### Environment Variables (Forks & Deployments)

- `PUBLIC_REPO_URL`: Set to your repository URL (defaults to `https://github.com/MedBenchAudit/medbench-audit`) so "Dispute This Audit" links target your fork.
- `PUBLIC_SITE_URL`: Set to your deployed origin (defaults to `https://medbenchaudit.org`) for canonical URLs and embeddable SVG badge Markdown.
- `PUBLIC_SHOW_DRAFT_INDICATORS`: Set to `"false"` to hide amber `Unverified Draft` pills (defaults to `"true"`).

## How to Cite

Please cite **`v4.1.1`** via the evergreen Zenodo Concept DOI ([`10.5281/zenodo.25037360`](https://doi.org/10.5281/zenodo.25037360)):

> Malhotra, C. (2026). *MedBench Audit: Independent Integrity Auditing & Scale-Invariant Evaluation of Clinical AI Benchmarks* (v4.1.1). Zenodo. https://doi.org/10.5281/zenodo.25037360

```bibtex
@software{malhotra2026medbenchaudit,
  author       = {Malhotra, Chetanya},
  title        = {MedBench Audit: Independent Integrity Auditing \& Scale-Invariant Evaluation of Clinical AI Benchmarks},
  year         = {2026},
  version      = {v4.1.1},
  publisher    = {Zenodo},
  doi          = {10.5281/zenodo.25037360},
  url          = {https://medbenchaudit.org},
  note         = {Evergreen Concept DOI resolving to latest release}
}
```

## Licenses

- Code (`engine/`, `web/`, `tests/`): [MIT](LICENSE-CODE)
- Data (`OPEN_CC_BY` partition — 12 tables matching `web/public/api/v3/croissant.json`, original audit rubrics, badges, docs): [CC-BY-4.0](LICENSE-DATA). Commercial/TOS-restricted rows (`ATTRIBUTED_INDEX_ONLY`, including `fact_scores_index.{parquet,csv}` and combined `fact_scores.{parquet,csv}`) are **not** licensed under CC-BY-4.0.
