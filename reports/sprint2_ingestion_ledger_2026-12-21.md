# Sprint 2 Ingestion & Verification Ledger (`2026-12-21`)

Status: **LIVE PRIMARY-SOURCE FETCH VERIFIED (`schema_version: 3.2.0-rc.1`)**  
Guardrail: Zero fabricated scores, quotes, or licenses. Every row is classified by its **upstream primary source URL**, not by any compilation wrapper license.

## 1. ClinicalBenchmarks API v1 (`https://clinicalbenchmarks.ai/api/v1/`)
- **Fetched:** `2026-12-21T07:21:25Z`
- **Upstream Revision:** `9310` (updated `2026-12-20`)
- **Compilation License:** `CC BY 4.0` (source documents retain their own terms)
- **Shared DB Family Tag:** `clinicalbenchmarks_shared_db`
- **Boards Scanned:** `14`
- **Kept Non-Self-Reported Rows:** `558`
- **Stripped Vendor Self-Reports (Hollow Squares):** `83`
  - `healthbench-professional`: `8` kept, `53` stripped
  - `medxpertqa-mm`: `20` kept, `13` stripped
  - `physicianbench`: `13` kept, `17` stripped
- **Upstream Primary-Source License Partition (of 558 kept rows):**
  - `OPEN_CC_BY`: `12`
  - `ATTRIBUTED_INDEX_ONLY`: `546`

| Board ID | Category | Scale | Kept | Stripped |
| --- | --- | --- | ---: | ---: |
| `healthbench-professional` | rubric | fraction | 8 | 53 |
| `medscribe` | documentation | percent | 113 | 0 |
| `medcode` | documentation | percent | 110 | 0 |
| `medxpertqa-mm` | knowledge | percent | 20 | 13 |
| `mast` | composite | percent | 8 | 0 |
| `first-do-noharm` | safety | percent | 17 | 0 |
| `physicianbench` | agentic | percent | 13 | 17 |
| `healthagentbench` | agentic | percent | 6 | 0 |
| `chi-bench` | agentic | percent | 43 | 0 |
| `bedside-bench` | rubric | percent | 18 | 0 |
| `rcm-bench-1` | agentic | percent | 28 | 0 |
| `dayjob-healthcare` | agentic | percent | 53 | 0 |
| `apex-1-gp` | rubric | percent | 76 | 0 |
| `mlcr-aa` | documentation | percent | 45 | 0 |

## 2. Stanford AIMS Measurement DB (`https://aimslab.stanford.edu/measurement-db`)
- **Hugging Face Dataset:** `measurement-db/measurement-db` (redirected from `aims-foundations/measurement-db`)
- **Revision SHA:** `2129b56400c08cff167262d5b653ffc6665a0f56`
- **Fetched:** `2026-12-21T07:21:22Z`
- **Total Packages:** `281`
- **Clinical/Biomedical Candidate Packages:** `24`
- **Output Artifact:** `web/public/api/v3/warehouse/dim_aims_packages.{parquet,csv}` (compact metadata manifest; zero multi-MB raw Parquet committed into `web/dist/`)
- **Redistribution Tier:** `DUA_GATED_AGGREGATE` (gated HF repository)

## 3. Unscored Active Suite Resolution Status
| Benchmark Slug | Status | Blocker / Notes |
| --- | --- | --- |
| `medcalc-bench` | `BLOCKED_DUA_GATED` | Present in gated Stanford AIMS `measurement-db/measurement-db` as `medhelm_medcalc_bench`; not copied into public registry scores until DUA/open-table verification completes. |
| `med-halt` | `BLOCKED_UNVERIFIED_TABLE` | No verified primary-source normalized table ingested in this pass. |
| `shanghai-medbench-v5` | `BLOCKED_UNVERIFIED_TABLE` | Remains `default_pool: "clean"` in registry metadata with `0` scores; properly excluded from Clean Pool scoring & objective ablation (`full_clean_pool_count = 22`). |
