---
license: cc-by-4.0
task_categories:
- other
tags:
- medical-ai
- clinical-benchmarks
- meta-evaluation
- healthcare-safety
- croissant
pretty_name: MedBench Audit Open Clinical AI Benchmark Integrity Dataset
---

# MedBench Audit Open Clinical AI Benchmark Integrity Dataset

- **Live Schema Build:** `4.0.0-rc.1`
- **Snapshot Date:** `2026-12-21`
- **Registry Tree SHA-256:** `bf6ab67a73a65e177a92ae126067e681700cd842fd66ef32e775a885bd36f498`
- **Archived `v3.0.0` Zenodo Release:** `https://doi.org/10.5281/zenodo.25448287` (Concept DOI: `https://doi.org/10.5281/zenodo.25037360`)
- **License:** CC-BY-4.0 (code: MIT). Commercial/TOS-restricted rows (`ATTRIBUTED_INDEX_ONLY`) are strictly excluded.

## Redistributable CC-BY-Clean Parquet Tables (12)
- `dim_models.parquet` — `https://medbenchaudit.org/api/v3/warehouse/dim_models.parquet`
- `dim_benchmarks.parquet` — `https://medbenchaudit.org/api/v3/warehouse/dim_benchmarks.parquet`
- `dim_source.parquet` — `https://medbenchaudit.org/api/v3/warehouse/dim_source.parquet`
- `dim_aims_packages.parquet` — `https://medbenchaudit.org/api/v3/warehouse/dim_aims_packages.parquet`
- `dim_governance_crosswalk.parquet` — `https://medbenchaudit.org/api/v3/warehouse/dim_governance_crosswalk.parquet`
- `fact_scores_open.parquet` — `https://medbenchaudit.org/api/v3/warehouse/fact_scores_open.parquet`
- `fact_coverage_gap.parquet` — `https://medbenchaudit.org/api/v3/warehouse/fact_coverage_gap.parquet`
- `fact_judge_calibration.parquet` — `https://medbenchaudit.org/api/v3/warehouse/fact_judge_calibration.parquet`
- `fact_item_telemetry.parquet` — `https://medbenchaudit.org/api/v3/warehouse/fact_item_telemetry.parquet`
- `fact_risk_control.parquet` — `https://medbenchaudit.org/api/v3/warehouse/fact_risk_control.parquet`
- `fact_safety_and_process.parquet` — `https://medbenchaudit.org/api/v3/warehouse/fact_safety_and_process.parquet`
- `fact_human_ai_trials.parquet` — `https://medbenchaudit.org/api/v3/warehouse/fact_human_ai_trials.parquet`

## Scope & Safety Disclaimer
Independent research & procurement transparency dataset — not FDA clearance, clinical validation, or legal advice.
