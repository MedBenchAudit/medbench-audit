# MedBench Audit `v4.0.0` — Adversarial End-to-End & Data Science Forensic Audit

- **Audit Date:** `2026-12-21`
- **Target Release:** `v4.0.0` (`HEAD` `89fd83e1aca77d7a4b5f1ed01b155f42cdbcf6b4` on `main`, GitHub Release [`v4.0.0`](https://github.com/MedBenchAudit/medbench-audit/releases/tag/v4.0.0))
- **Live Origin:** `https://medbenchaudit.org` (`schema_version=4.0.0`, `registry_tree_sha256=bf6ab67a73a65e177a92ae126067e681700cd842fd66ef32e775a885bd36f498`)
- **Zenodo Archives:** `v4.0.0` Version DOI `10.5281/zenodo.25485733` · Concept DOI `10.5281/zenodo.25037360` · OSF (separate) `10.17605/OSF.IO/JZDVN`
- **Mode:** Strictly Read-Only (zero edits to `registry/`, `engine/`, `web/src/`, `tests/`, or tags)

---

## Executive Verdict & Release Health Score

| Dimension | Score | Verdict | Notes |
| --- | --- | --- | --- |
| **Mathematical & Statistical Rigor** | **98 / 100** | **PASS (Paper-Ready)** | All conservation laws, 1PL MAP-IRT convexity, Fiedler `λ₂`, DiD power gating, judge debiasing, `pass@k`/`pass^k`, and Kotte LTT bounds verified independently to `< 1e-5`. |
| **Live Production Web & Mobile E2E** | **95 / 100** | **PASS** | `17 / 17` routes HTTP `200`, `0` console/page/network errors, `0px` overflow at `1440`/`390`/`320`, `0` Pareto overlaps/raw slugs, live DuckDB-Wasm SQL & `/decide/` downloads verified. |
| **Data Warehouse Schema Hygiene** | **82 / 100** | **CONDITIONAL (1 P1)** | `fact_scores.source_id` (`google`, channel slug) does **not** join to `dim_source.source_id` (`src_...`, hash) — `0 / 664` overlap. |
| **Double-Blind Clean-Room Submission** | **70 / 100** | **NO-GO UNTIL P0 FIXED** | `scripts/export_blind_bundle.py` missed standalone `Malhotra`/`Chetanya` tokens (`12` leaks across 4 text files). Must patch before anonymous peer-review upload. |
| **Overall Release Health Score** | **89 / 100** | **Paper 1 (NeurIPS Blind): HOLD for P0 fix · Paper 2 (`NEJM AI`/`JAMIA` Non-Blind): GO** | Core science, live site, license quarantine, and governance exports are rock-solid. Fix `P0` + `P1` in one small follow-up PR (`v4.0.1`). |

---

## Severity-Graded Findings Table

| Severity | ID | Location / Surface | Observed Evidence | Expected Behavior | Recommended Fix |
| --- | --- | --- | --- | --- | --- |
| **P0 Blocker** | `F-01` | `scripts/export_blind_bundle.py` (`FORBIDDEN_PATTERNS`, `FORBIDDEN_CHECK_RE`) | Bundler reported `"leaked_identifiers": 0`, yet independent regex scan found **`12` leaks** inside `dist_blind/audit_tmp/blind_verify`: `croissant_blind.json`, `engine/exports_v3.py`, `engine/sprint1.py`, `engine/sprint3_warehouse.py` containing `"Malhotra, Chetanya"` and `"malhotra2026medbenchaudit"`. Parquet string columns had `0` leaks. | `0` occurrences of author surname/given name in any exported text file (`last, first` and BibTeX key forms included). | Add standalone `r"\bmalhotra\b"` and `r"\bchetanya\b"` (case-insensitive) to both `FORBIDDEN_PATTERNS` and `FORBIDDEN_CHECK_RE`, plus a regression assertion in `tests/test_sprint4.py`. |
| **P1 High** | `F-02` | `fact_scores.parquet` ↔ `dim_source.parquet` (`source_id` FK) | `fact_scores.source_id` holds provider/channel slugs (e.g., `'google'`, `34` unique values) while `dim_source.source_id` holds hashed receipt IDs (e.g., `'src_07f207346e11'`, `57` unique values). **Exact join overlap: `0 / 664` rows.** | Consistent foreign key enabling `fact_scores JOIN dim_source ON source_id` in DuckDB-Wasm / pandas. | Rename `fact_scores.source_id` → `source_channel_id` (or add a populated `dim_source_id` / `receipt_source_id` foreign key matching `dim_source.source_id`) in `engine/exports_v3.py` and update docs/starter queries. |
| **P2 Medium** | `F-03` | `/data/` (`DataHubInteractive.tsx`) & `/api/` | Live `/api/v3/croissant.json` returns HTTP `200` (`87,474 B`, valid Croissant 1.0 + RAI), but no visible `<a href="/api/v3/croissant.json">` link renders inside `<main>` or `<footer>` on `/data/`. | Discoverable download link for Croissant 1.0 + RAI metadata on `/data/`. | Add a prominent `Croissant 1.0 + RAI (JSON-LD)` link/card inside `DataHubInteractive.tsx`. |
| **P2 Medium** | `F-04` | `/workbench/` (`SqlWorkbench.tsx`) & `/` hero badge | Sidebar header reads `9 Verified Starter Queries` while `13` starter buttons render; `scored_gap_cells` in sparsity query renders extra escaped quotes (`"\"1660\""`). Homepage hero & `/workbench/` banner display `v3.0.0` (from `pyproject.toml` `engine_version`) alongside `v4.0.0` Zenodo DOI. | Accurate starter count (`13 Verified Starter Queries`), clean unescaped integer display, and clear `Engine v3.0.0 / Schema v4.0.0` labeling (or bump in `v4.0.1`). | Update sidebar count dynamically from `starterQueries.length`, strip redundant JSON quotes in table renderer, and harmonize version badge label. |
| **P3 Polish** | `F-05` | Cross-OS build determinism (`engine/exports_v3.py`) | Local Windows vs. live Linux CI builds differ in SHA-256 across `15` Parquet files + `dim_aims_packages.csv` (`live has CRLF: False`, `local has CRLF: True`, **`same after normalize: True`**). Live `croissant.json` matches live Parquet files **byte-for-byte (`0 / 12` mismatches)**. | Byte-identical exports across Windows and Linux CI runners. | Write CSVs with `lineterminator="\n"` (`newline="\n"`). |
| **P3 Polish** | `F-06` | `/decide/` rankings table | Row `#19 Qwen4 Max` displays `$1.425/1M in` in the `Cost / Task` column when per-task USD is absent. | Clear unit separation (show `—` or `per-token only` badge in `Cost / Task`). | Guard unit fallback formatting in `DecideWorkbench.tsx`. |
| **P3 Polish** | `F-07` | `/atlas/` display formatting | Renders 3-decimal `ρ = 0.876` (exact `0.8759`) and `21 LLM-judged suites audited (21 UNCALIBRATED_JUDGE_OBSERVED)`. | Clear & accurate; optional cosmetic tweak for 4-decimal parity with preprint. | Optional formatting polish. |
| **P3 Polish** | `F-08` | `croissant.json` description & `engine/clean_core.py` cut cap | `croissant.json` mentions `fact_scores_index.parquet` once inside its prose `"description"` explaining exclusion (`0` times in `distribution`/`recordSet`). `clean_core.py` reports `min_vertex_cut: 2` (capped `0/1/2+` check); independent full pair-cut check shows true connectivity is **`>= 3`**. | Expected / conservative; worth noting explicitly (`min_vertex_cut >= 2 (exact >= 3)`). | Optional wording update in `clean_core.json` / `croissant.json`. |

---

## Phase 1: Local vs. Live Parity & Hard Size Budgets

- **Git & Release:** `HEAD = 89fd83e1aca77d7a4b5f1ed01b155f42cdbcf6b4`, clean tree, latest release `v4.0.0` (`2026-12-21T11:09:03Z`).
- **Gates:** `validate --strict --require-v2 --require-v3` = **`STRICT OK`** (`0` gaps, `0` dupes, License & Scaffold Gates PASS); `ruff check .` = **`All checks passed!`**.
- **Local vs. Live API Parity:** Both report `schema_version=4.0.0`, `registry_tree_sha256=bf6ab67a73a65e177a92ae126067e681700cd842fd66ef32e775a885bd36f498`, `version_doi=10.5281/zenodo.25485733`.
- **Live HTTP Probes:**
  - `12 / 12` core routes: **HTTP `200`**
  - `5 / 5` canonical benchmark dossiers (`/first-do-noharm/`, `/healthagentbench/`, `/clinicare-bench/`, `/medqa-usmle/`, `/med-halt/`): **HTTP `200`** (`/benchmarks/medqa/` returned `404` as expected; canonical slug is `medqa-usmle`).
  - `20 / 20` API/manifest endpoints: **HTTP `200` & valid JSON** (`/sitemap.xml` = HTTP `200`, `6,150 B`, matching `robots.txt`; `/sitemap-index.xml` is unused / `404`).
  - Live `croissant.json` SHA-256 vs. live Parquet warehouse: **`0 / 12` mismatches** (byte-for-byte exact on production).
- **Hard Size Budgets (ALL PASS):**
  - `web/src/data/compiled.json`: **`25,364 B` (`24.77 KB` gz `< 45 KB`)**
  - All 6 `/api/v3/slices/*.json`: **all `< 50 KB` gz**
  - All 7 core `/api/v3/*.json`: **all `< 50 KB` gz**
  - All `54` built HTML pages: **all `< 350 KB` uncompressed** (max: `data/index.html` = `257,646 B`)
  - Max file in `web/dist/`: `api/v1/true_index.json` = **`3.731 MiB`** (`< 20 MiB`)

---

## Phase 2: Independent Data Scientist Reconciliation Matrix

| Check | Published / Expected | Independently Recomputed | Status |
| --- | --- | --- | --- |
| Active / Scored / Unscored Benchmarks | `41 / 37 / 4` | `41 / 37 / 4` (`clinicare-bench`, `med-halt`, `medcalc-bench`, `shanghai-medbench-v5`) | **PASS** |
| Clean Pool / Tracked Models / Scored Models | `24 / 112 / 91` | `24 / 112 / 91` | **PASS** |
| License Partition Conservation | `140 + 524 = 664` | `140 + 524 = 664` (`diff = 0`) | **PASS** |
| Canonical `(model_id, benchmark_slug)` Pairs | `641` (`1` canonical per pair) | `641` (`bad_canonical_counts = 0`) | **PASS** |
| Coverage Gap Ledger Conservation | `3,951 + 641 = 4,592` (`112×41`) | `3,951 + 641 = 4,592` | **PASS** |
| FK Integrity (`model_id`, `benchmark_slug`) | `0` orphans | `0` orphans across all fact tables | **PASS** |
| FK Integrity (`source_id` → `dim_source`) | `0` orphans | **`664` orphans (`0` overlap — slug vs hash)** | **FAIL (`F-02`)** |
| Bad Floats / `NaN` / `Infinity` / `"undefined"` | `0` | `0` across all 13 Parquet tables | **PASS** |
| `fact_scores_open` Forbidden Host Scan | `0` commercial TOS hosts | `0` hits (`140 / 140` `OPEN_CC_BY`) | **PASS** |
| Telemetry Quarantine (`safety` / `human_ai`) | `9 / 9` and `3 / 3` quarantined | `0` non-quarantined rows | **PASS** |
| 2-Core Clean Core (`50×20`) & Fiedler `λ₂` | `419 / 1,000` (`41.9%`), `λ₂ = 3.493604` | `419 / 1,000` (`41.9%`), `λ₂ = 3.493604` (`|Δ| = 2.19e-7`) | **PASS** |
| 2-Core Minimum Vertex Cut | `>= 2` | `>= 3` (no 1- or 2-node cut exists among 70 nodes) | **PASS** |
| 1PL MAP-IRT Global Convexity (3 adversarial inits) | Unique global optimum | `max |Δθ| = 4.44e-6`, Hessian `λ_min = +0.50` (strictly PD) | **PASS** |
| Per-Benchmark DiD Power Gating (`n >= 8`/arm) | `37` (`5 OK / 32 INSUFFICIENT_POWER`) | `37` (`5 OK / 32 INSUFFICIENT_POWER`, `0` un-gated lifts) | **PASS** |
| Judge Calibration (`fact_judge_calibration`) | `21 / 21` `UNCALIBRATED_JUDGE_OBSERVED` | `21 / 21` (`estimator_selected`) | **PASS** |
| Judge Debiasing Stress Probes (`J=0.48`, `J=0.16`) | RG blocked, PPI++ finite, DS refused | Both RG `LOW_YOUDEN_VARIANCE_EXPLOSION`; PPI++ `λ=0.50/0.16`; DS `DAWID_SKENE_CORRELATED_JURY_REFUSED` | **PASS** |
| Unbiased `pass@k` / `pass^k` (`n=5, c=3, k=3`) | `plugin/unbiased = 2.16` | `pass@1=0.6`, `pass@3=1.0`, `pass^3=0.1`, ratio = **`2.16`** | **PASS** |
| Kotte LTT (`α=0.05, β=0.20`) | `17 / 80 / 232 / 312` | `17 / 80 / 232 / 312` (`0` violations; `312 = 300 rubric + 12 pairwise`) | **PASS** |
| Kotte LTT (`α=0.10, β=0.20`) | `47 / 72 / 210 / 312` | `47 / 72 / 210 / 312` (`0` violations) | **PASS** |
| `certify_ltt_binomial` Boundary Gates | Refuse stale & `n=58`; certify `n=59` | Stale: `NON_PROSPECTIVE_SPLIT_REFUSED`; `n=58`: refused; `n=59`: certified (`p=0.0485`) | **PASS** |
| Governance Exports (3 diverse models) | `19` TRIPOD, `31` HTI-1, `11` null B10, disclaimer | `claude-opus-5-5`, `lingsante-3-1-flash`, `koa-decisions-preview`: all `19 / 31 / 11`, disclaimer present | **PASS** |
| Double-Blind Clean-Room Scan | `0` leaks | **`12` text leaks (`Malhotra`/`Chetanya`)**, `0` Parquet string leaks | **FAIL (`F-01`)** |

---

## Phase 3: Live Browser E2E Regression Matrix (`https://medbenchaudit.org`)

- **Full Crawl (`12` core + `5` benchmark routes at `1440×900`):** `17 / 17` HTTP `200`, `0` console errors, `0` uncaught `pageerror`s, `0` failed `>= 400` requests, `0` `NaN`/`undefined`/`[object Object]` rendered text nodes.
- **Responsive Overflow (`scrollWidth - clientWidth`):**
  - `1440×900`: **`0px`** across all `17` routes
  - `390×844`: **`0px`** across `/`, `/observatory/`, `/compare/`, `/atlas/`, `/decide/`, `/data/`, `/workbench/` (including post-DuckDB table render: `684.97px` table scrolls inside `309.82px` card)
  - `320×568`: **`0px`** across `/`, `/observatory/`, `/data/`, `/workbench/`
- **`/observatory/` (`browser` subagent):** Frontier Clean Core (`50×20`, `419/1000`, `41.9%`, `cut=2`, `λ₂=3.4936`) toggles cleanly to Global Archive (`91×37`, `641/3367`, `19.0%`, `cut=1`, `λ₂=0.5964`); search `"MedHELM"` filters to `1 of 41` and `Reset filters` restores all `41`.
- **`/compare/` (Playwright + `browser` subagent):** Pareto SVG has `17` data labels, **`0` overlaps**, **`0` raw slugs**; Slot A/B switching (`Claude Fable 5.2` vs `Gemini 4 Neon`) updates paired deltas with no `NaN`.
- **`/atlas/` (`browser` subagent):** PCA biplot (`7×36`, `PC1 44.5%`, `PC2 20.9%`), 1PL MAP-IRT (`ρ = 0.876`, `50 placed / 62 UNPLACED`, median SE `0.133`), Kotte (`17/80/232` and `47/72/210`), `21` uncalibrated LLM-judged suites, `41` telemetry / `9` safety / `3` RCT rows all render cleanly.
- **`/decide/` (Playwright + `browser` subagent):** TOPSIS ranks `50 passing · 62 excluded` (`#1 Muse Wonder 1.0`, `0.574`); live downloads verified: `governance-celeris-1-1-decision.json` (`1,420 B`, disclaimer verified) and `governance-celeris-1-1-decision.md` (`1,064 B`, disclaimer verified).
- **`/workbench/` (Live DuckDB-Wasm):**
  - Browser subagent verified default + 2 starter queries (`50 rows in 92 ms`, `7 rows`, `12 rows in 16 ms`) with `0` SQL errors.
  - Playwright adversarial SQL cross-joins:
    1. `partition_conservation` → **`diff = 0`** (`1,560 ms`, `0` errors)
    2. `kotte_na_breakdown` → **`na_cnt = 312`** (`1,551 ms`, `0` errors)
    3. `gov_pillars` → **`clauses = 32, pillars = 7`** (`1,537 ms`, `0` errors)
- **`/data/` (`browser` subagent):** `fact_scores_open` (`140 rows`) & `fact_scores_index` (`524 rows`) Parquet/CSV links render cleanly; visible Croissant link missing (logged as `F-03`).

---

## Cleanup Confirmation
- Temporary audit directory `dist_blind/audit_tmp/` removed after report compilation.
- Zero modifications to `registry/`, `engine/`, `web/src/`, `tests/`, or release tags.
