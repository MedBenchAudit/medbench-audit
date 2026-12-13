-- MedBench Audit v3.0 DuckDB Remote Parquet Views + Starter Queries

CREATE OR REPLACE VIEW dim_models AS SELECT * FROM read_parquet('https://medbenchaudit.org/api/v3/warehouse/dim_models.parquet');
CREATE OR REPLACE VIEW dim_benchmarks AS SELECT * FROM read_parquet('https://medbenchaudit.org/api/v3/warehouse/dim_benchmarks.parquet');
CREATE OR REPLACE VIEW fact_scores AS SELECT * FROM read_parquet('https://medbenchaudit.org/api/v3/warehouse/fact_scores.parquet');
CREATE OR REPLACE VIEW fact_claims_vs_replications AS SELECT * FROM read_parquet('https://medbenchaudit.org/api/v3/warehouse/fact_claims_vs_replications.parquet');
CREATE OR REPLACE VIEW fact_failure_modes AS SELECT * FROM read_parquet('https://medbenchaudit.org/api/v3/warehouse/fact_failure_modes.parquet');

-- Query 1: Evidence Tier A+B vs All Tiers Mean Clean Pool Score
SELECT m.model_id, m.open_weight,
  ROUND(AVG(CASE WHEN s.evidence_tier IN ('A','B')
    THEN s.raw_score END), 2) AS tier_ab_mean,
  ROUND(AVG(s.raw_score), 2) AS all_tiers_mean, COUNT(*) AS n_clean
FROM fact_scores s
JOIN dim_models m USING (model_id)
JOIN dim_benchmarks b USING (benchmark_slug)
WHERE s.is_canonical_run = TRUE AND b.clean_pool = TRUE GROUP BY 1, 2 ORDER BY tier_ab_mean DESC NULLS LAST;

-- Query 2: Claim vs Replication Divergences
SELECT model_id, benchmark_slug, self_reported_score, independent_score,
  replication_gap_pp, severe_divergence_flag
FROM fact_claims_vs_replications ORDER BY ABS(replication_gap_pp) DESC;

-- Query 3: Cost-per-Correct-Decision Pareto Frontier
SELECT s.model_id, b.benchmark_name, s.raw_score, s.cost_per_task_usd,
  s.cost_per_correct_decision_usd, s.reasoning_tokens_median
FROM fact_scores s JOIN dim_benchmarks b USING (benchmark_slug)
WHERE s.cost_per_correct_decision_usd IS NOT NULL
ORDER BY s.cost_per_correct_decision_usd ASC, s.raw_score DESC LIMIT 25;
