# MedBench Audit

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25037360.svg)](https://doi.org/10.5281/zenodo.25037360)

**[Live Observatory](https://medbenchaudit.org/observatory/)** · **[Compare & Pareto](https://medbenchaudit.org/compare/)** · **[Static JSON API](https://medbenchaudit.org/api/)** · **[API v3 Warehouse](https://medbenchaudit.org/api/v3/index.json)** · **[Methodology Preprint](docs/methodology-v2-preprint.md)** · **[v2.1.0 Release](https://github.com/MedBenchAudit/medbench-audit/releases/tag/v2.1.0)**

**MedBench Audit** is a standalone, zero-backend, open-science web observatory that audits the methodological integrity, leak resistance, clinical realism, and grading validity of medical & clinical AI benchmarks.

> **Disambiguation:** MedBench Audit is an independent open-science meta-evaluation observatory auditing clinical AI benchmarks worldwide. It is not affiliated with Shanghai AI Lab's MedBench benchmark suite, Microsoft's healthcare-ai-model-evaluator, or any AI model developer.

## Architecture

- **Registry (`registry/`):** Human-audited `schema_version: 2` YAML files (with `v3` hardware/psychometric extensions) for **38 active clinical AI benchmarks** (`35` scored suites, `22` Clean Pool, `+25` queued backlog suites), **105 tracked models** (`2025` & `2026` cohorts plus `21` System One decision classifiers), **523 verified score records** (`509` canonical `(model_id, benchmark_slug)` pairs; `493 / 523` (`94.26%`) Third-Party / Non-Vendor Sourced Tier A+B — aggregated from peer-reviewed papers, preprints, and third-party leaderboards rather than vendor launch blogs; MedBench Audit does not run model inference in-house), `6` empirical harness discrepancy records, `8` claim-vs-replication records (`registry/claims_vs_replications/`), and a machine-readable public dispute ledger (`registry/disputes/`).
- **Live Build vs. Zenodo Archive:** Live `main` runs **`3.0.0-rc.1`** (unarchived soak build); the latest frozen Zenodo archive is **`v2.1.0`** ([`10.5281/zenodo.25146446`](https://doi.org/10.5281/zenodo.25146446), Concept DOI [`10.5281/zenodo.25037360`](https://doi.org/10.5281/zenodo.25037360), `34` benchmarks / `66` models / `373` scores).
- **Engine (`engine/`):** Python 3.11+ Pydantic v2 (`schema_version: 1` & `2`) validator, deterministic 6-axis weighted scorer with veto caps, Clinical True Index v1 & Exam-Maxxing Boost calculator, SVG integrity badge generator, frozen `/api/v1/` + `/api/v2/` JSON & JSON Schema generators, Parquet/CSV bulk research exports, deterministic `audit-snapshot.lock.json` lockfile builder, and canonical provenance importers (`ingest-receipt`, `ingest-medeval`, `ingest-inspect`).
- **Frontend (`web/`):** Astro 5 (`output: "static"`) + React 19 interactive islands + Tailwind CSS v4 + Apache ECharts + Fuse.js. Deploys cleanly to Cloudflare Pages (`web/dist`) with zero runtime backend.

## Quick Start

### Python Engine

```bash
uv sync --extra dev
uv run pytest -v
uv run python -m engine.cli validate
uv run python -m engine.cli build
```

Run `uv run python -m engine.cli validate --strict` to enforce zero `needs_verification` or `TODO_VERIFY` entries before production releases.

### Static Frontend

```bash
cd web
npm install
npm run dev
```

Build for static deployment:

```bash
cd web
npm run check
npm run build
```

### SQL Workbench & Reproducibility

Explore the live star-schema Parquet warehouse (`dim_models`, `dim_benchmarks`, `fact_scores`, `fact_claims_vs_replications`, `fact_failure_modes`) directly in your browser with lazy-loaded DuckDB-Wasm at `/workbench/`, or run the hash-pinned reproducibility kits locally:

- **Interactive Browser SQL Lab:** `https://medbenchaudit.org/workbench/`
- **Python Jupyter Notebook:** [`medbench_audit_v3_reproduce.ipynb`](https://medbenchaudit.org/api/v3/reproducibility/medbench_audit_v3_reproduce.ipynb)
- **R Reproduction Script:** [`medbench_audit_v3_reproduce.R`](https://medbenchaudit.org/api/v3/reproducibility/medbench_audit_v3_reproduce.R)

### Environment Variables (Forks & Deployments)

- `PUBLIC_REPO_URL`: Set to your repository URL (defaults to `https://github.com/MedBenchAudit/medbench-audit`) so "Dispute This Audit" links target your fork.
- `PUBLIC_SITE_URL`: Set to your deployed origin (defaults to `https://medbenchaudit.org`) for canonical URLs and embeddable SVG badge Markdown.
- `PUBLIC_SHOW_DRAFT_INDICATORS`: Set to `"false"` to hide amber `Unverified Draft` pills (defaults to `"true"`).

## How to Cite

If you use MedBench Audit data, Parquet exports, or statistical diagnostics in research or institutional evaluation, please cite the latest frozen **`v2.1.0`** Zenodo archive ([`10.5281/zenodo.25146446`](https://doi.org/10.5281/zenodo.25146446)) or the evergreen Concept DOI ([`10.5281/zenodo.25037360`](https://doi.org/10.5281/zenodo.25037360)) (live `3.0.0-rc.1` is an unarchived soak build):

> Malhotra, C. (2026). *MedBench Audit: Independent Integrity Auditing & Scale-Invariant Evaluation of Clinical AI Benchmarks* (v2.1.0). Zenodo. https://doi.org/10.5281/zenodo.25146446 (Concept DOI: https://doi.org/10.5281/zenodo.25037360)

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

## Licenses

- Code (`engine/`, `web/`, `tests/`): [MIT](LICENSE-CODE)
- Registry & Compiled Data (`registry/`, `web/public/api/`, `web/public/exports/`, `web/public/badges/`): [CC-BY-4.0](LICENSE-DATA)
