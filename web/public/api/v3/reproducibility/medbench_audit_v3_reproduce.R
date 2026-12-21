# MedBench Audit v4.0.1 — Hash-Pinned R Reproducibility Script
# Snapshot Date: 2026-12-21
# v4.0.0 Version DOI: https://doi.org/10.5281/zenodo.25485733
# Evergreen Zenodo Concept DOI: https://doi.org/10.5281/zenodo.25037360
# Pinned Registry Tree SHA-256: bf6ab67a73a65e177a92ae126067e681700cd842fd66ef32e775a885bd36f498
# Licenses: MIT (code) / CC-BY-4.0 (data)

library(DBI)
library(duckdb)
library(jsonlite)

pinned_sha <- "bf6ab67a73a65e177a92ae126067e681700cd842fd66ef32e775a885bd36f498"
idx <- fromJSON("https://medbenchaudit.org/api/v3/index.json")
stopifnot(identical(idx$registry_tree_sha256, pinned_sha))
cat(sprintf("Verified MedBench Audit v%s (%s) tree=%s\n", idx$engine_version, idx$data_as_of, pinned_sha))

con <- dbConnect(duckdb::duckdb())
dbExecute(con, "INSTALL httpfs; LOAD httpfs;")

tables <- c(
  "dim_models",
  "dim_benchmarks",
  "dim_source",
  "fact_scores",
  "fact_scores_open",
  "fact_scores_index",
  "fact_coverage_gap",
  "dim_aims_packages",
  "dim_governance_crosswalk",
  "fact_judge_calibration",
  "fact_item_telemetry",
  "fact_risk_control",
  "fact_safety_and_process",
  "fact_human_ai_trials",
  "fact_claims_vs_replications",
  "fact_failure_modes"
)
for (t in tables) {
  url <- sprintf("https://medbenchaudit.org/api/v3/warehouse/%s.parquet", t)
  dbExecute(con, sprintf("CREATE OR REPLACE VIEW %s AS SELECT * FROM read_parquet('%s');", t, url))
}

summary_df <- dbGetQuery(con, "
  SELECT b.metric_family, s.contamination_window, COUNT(*) AS n_scores,
         ROUND(AVG(s.raw_score), 2) AS mean_raw_score
  FROM fact_scores s
  JOIN dim_benchmarks b USING (benchmark_slug)
  WHERE s.is_canonical_run = TRUE AND s.evidence_tier IN ('A', 'B')
  GROUP BY 1, 2
  ORDER BY 1, 2
")
print(summary_df)
dbDisconnect(con, shutdown = TRUE)
