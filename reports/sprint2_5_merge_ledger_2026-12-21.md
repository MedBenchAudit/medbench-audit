# Sprint 2.5 Clean Merge & Denominator Reconciliation Ledger (`v3.2.1-rc.1`)

Date: `2026-12-21`  
Baseline HEAD: `d7f5255` (`v3.2.0-rc.1`)  
Source: ClinicalBenchmarks API v1 revision `9310` (updated `2026-12-20`, compilation `CC BY 4.0`; upstream documents retain their own licenses).

## 1. Exact Merge Accounting
- **Total rows fetched (CB rev `9310`):** `558` kept non-self-reported rows + `83` vendor self-reports stripped (`0` self-reports merged).
- **Merged into existing `registry/scores/*.yaml` files:** **`+120` rows (`111` unique new `(model_id, benchmark_slug)` pairs)** across `59` existing registry models (`gemini-helium.yaml` newly initialized with verified owner-board scores; zero new unverified model YAMLs added).
  - `OPEN_CC_BY` merged: **`0`**
  - `ATTRIBUTED_INDEX_ONLY` merged: **`120`** (all tagged `same_db_family_id = "clinicalbenchmarks_shared_db"` in `dim_source.parquet`)
- **Merged rows by benchmark:**
  - `apex-1-gp`: `+40`
  - `dayjob-healthcare`: `+34`
  - `chi-bench`: `+23` (composite `harness_id` preserved across multi-harness runs)
  - `mlcr-aa`: `+9`
  - `medxpertqa-mm`: `+7`
  - `bedside-bench`: `+6`
  - `rcm-bench-1`: `+1`
- **Skipped (never overwritten / never fabricated):**
  - Existing `(model_id, benchmark_slug)` pairs preserved: `205` rows
  - Blocked social / competitor-blog secondary hosts: `ai.meta.com` (`4`), `qwen.ai` (`3`), `x.com` (`4`)
  - Deferred unmatched benchmark boards (Sprint 3+ candidates; zero stub YAMLs created):
    - `first-do-noharm`: `17` rows
    - `mast`: `8` rows
    - `healthagentbench`: `6` rows
  - Unmatched CB models skipped (zero unverified/orphan model bloat): `60` models (`>= 2` rows), `19` models (`1`-row orphans)

## 2. Matrix Denominator Reconciliation
- **Tracked Active Frame:** `112 × 35` scored (`38` active total) — **`625 / 3,920` (`15.94%` dense / `84.06%` sparse)**; active frame `625 / 4,256` (`14.69%` dense / `85.31%` sparse).
- **Scored-Models View (of `112` tracked):** `91 × 35` — **`625 / 3,185` (`19.62%` dense)**, raw `min_vertex_cut = 1`, Fiedler `λ₂ = 0.596445` (includes `1`-suite models; distinct from `>= 2`-suite psychometrics subgraph).
- **Tier S/A Frontier Clean Core (2-core pruned, zero imputation):** **`50 × 20`** — **`412 / 1,000` (`41.20%` dense)**, **`min_vertex_cut = 2`**, **Fiedler `λ₂ = 2.644893`**.

## 3. Snapshot Hash Separation
- **Archived `v3.0.0` Zenodo Snapshot** (`CITATION.cff` / `.zenodo.json` unchanged): DOI `10.5281/zenodo.25448287` (Concept DOI `10.5281/zenodo.25037360`), SHA-256 `7a4cfacab2440839c6271353966e4bd7c97f822d6246a1f85dcaf82c27cf093e`.
- **Live `main` Build (`v3.2.1-rc.1`):** `registry_tree_sha256` = `2444c7e8dc9f296431163a0cae35cd3cbf23e6cc28a44b2fd361856561803c3a`.
