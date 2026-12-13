export type WorkbenchPersona =
  | 'Clinical & Academic Researchers'
  | 'Healthcare Data Analysts'
  | 'Data & ML Engineers';

export interface StarterQuery {
  id: string;
  persona: WorkbenchPersona;
  title: string;
  description: string;
  sql: string;
}

export const STARTER_QUERIES: StarterQuery[] = [
  {
    id: 'researcher-binomial-power',
    persona: 'Clinical & Academic Researchers',
    title: 'Independent Evidence & Binomial Power Audit',
    description:
      'Tier A+B independent evaluations on binomial_proportion suites with exact Wilson 95% CIs, MDE, and timing.',
    sql: `SELECT
  s.model_id,
  s.benchmark_slug,
  s.raw_score,
  s.wilson_ci_low,
  s.wilson_ci_high,
  b.mde_80_pp,
  s.contamination_window
FROM fact_scores s
JOIN dim_benchmarks b USING (benchmark_slug)
WHERE s.is_canonical_run = TRUE
  AND s.evidence_tier IN ('A', 'B')
  AND b.metric_family = 'binomial_proportion'
ORDER BY s.raw_score DESC, b.mde_80_pp ASC
LIMIT 50;`,
  },
  {
    id: 'researcher-contamination-split',
    persona: 'Clinical & Academic Researchers',
    title: 'Prospective vs. Retrospective Contamination Split',
    description:
      'Counts and mean scores per benchmark/metric_family grouped by prospective vs. retrospective timing.',
    sql: `SELECT
  s.benchmark_slug,
  b.metric_family,
  s.contamination_window,
  COUNT(*) AS n_scores,
  ROUND(AVG(s.raw_score), 2) AS mean_raw_score
FROM fact_scores s
JOIN dim_benchmarks b USING (benchmark_slug)
WHERE s.is_canonical_run = TRUE
GROUP BY 1, 2, 3
ORDER BY s.benchmark_slug ASC, s.contamination_window ASC;`,
  },
  {
    id: 'researcher-system-one-calibration',
    persona: 'Clinical & Academic Researchers',
    title: 'System One Calibration & Option-Rotation Audit',
    description:
      'ECE, Brier score, error-detection AUROC, P=1.0 overconfidence, and option-rotation flip rates for decision classifiers.',
    sql: `SELECT
  m.model_name,
  s.benchmark_slug,
  s.raw_score,
  s.ece,
  s.brier_score,
  s.error_detection_auroc,
  s.overconfident_p1_pct,
  s.option_rotation_flip_pct,
  s.referral_20pct_error_capture_pct
FROM fact_scores s
JOIN dim_models m USING (model_id)
WHERE s.is_canonical_run = TRUE
  AND m.model_paradigm = 'decision_classifier'
ORDER BY s.ece ASC NULLS LAST, s.raw_score DESC;`,
  },
  {
    id: 'analyst-cost-per-correct',
    persona: 'Healthcare Data Analysts',
    title: 'Cost-per-Correct-Decision Frontier',
    description:
      'Ranks models by lowest USD cost per correct clinical decision alongside raw accuracy and reasoning tokens.',
    sql: `SELECT
  m.model_name,
  s.benchmark_slug,
  s.raw_score,
  s.cost_per_task_usd,
  s.cost_per_correct_decision_usd,
  s.reasoning_tokens_median
FROM fact_scores s
JOIN dim_models m USING (model_id)
WHERE s.is_canonical_run = TRUE
  AND s.cost_per_correct_decision_usd IS NOT NULL
ORDER BY s.cost_per_correct_decision_usd ASC, s.raw_score DESC
LIMIT 40;`,
  },
  {
    id: 'analyst-variance-ledger',
    persona: 'Healthcare Data Analysts',
    title: 'Hardened Variance & Claim-vs-Replication Ledger',
    description:
      'Vendor/primary claims vs. independent replications ordered by absolute divergence and 6-class variance_class.',
    sql: `SELECT
  variance_class,
  model_id,
  benchmark_slug,
  self_reported_score,
  independent_score,
  replication_gap_pp,
  severe_divergence_flag
FROM fact_claims_vs_replications
ORDER BY ABS(replication_gap_pp) DESC;`,
  },
  {
    id: 'analyst-open-vs-closed-parity',
    persona: 'Healthcare Data Analysts',
    title: 'Open-Weight vs. Proprietary Parity by Benchmark',
    description:
      'Within-benchmark (same metric_family) proprietary vs. open-weight ceiling and gap_pp from narrowest parity.',
    sql: `SELECT
  s.benchmark_slug,
  b.metric_family,
  MAX(CASE WHEN NOT m.open_weight THEN s.raw_score END) AS best_proprietary,
  MAX(CASE WHEN m.open_weight THEN s.raw_score END) AS best_open_weight,
  ROUND(
    MAX(CASE WHEN NOT m.open_weight THEN s.raw_score END)
    - MAX(CASE WHEN m.open_weight THEN s.raw_score END),
    2
  ) AS gap_pp
FROM fact_scores s
JOIN dim_models m USING (model_id)
JOIN dim_benchmarks b USING (benchmark_slug)
WHERE s.is_canonical_run = TRUE
GROUP BY 1, 2
HAVING MAX(CASE WHEN NOT m.open_weight THEN s.raw_score END) IS NOT NULL
   AND MAX(CASE WHEN m.open_weight THEN s.raw_score END) IS NOT NULL
ORDER BY gap_pp ASC;`,
  },
  {
    id: 'engineer-hipaa-edge-shortlist',
    persona: 'Data & ML Engineers',
    title: 'HIPAA BAA + Low-VRAM / Edge Deployment Shortlist',
    description:
      'Models supporting enterprise HIPAA BAA, edge RAM <= 16 GB, or single-GPU BF16 <= 80 GB with ZDR and pricing.',
    sql: `SELECT
  model_id,
  model_name,
  model_paradigm,
  deployment_profile,
  hipaa_baa_posture,
  zdr_available,
  min_ram_gb_quantized,
  min_vram_gb_bf16,
  vision_capable,
  tool_calling_capable,
  input_cost_per_1m_usd,
  cost_per_1m_tasks_usd
FROM dim_models
WHERE hipaa_baa_posture = 'enterprise_api'
   OR min_ram_gb_quantized <= 16
   OR min_vram_gb_bf16 <= 80
ORDER BY model_paradigm ASC, min_ram_gb_quantized ASC NULLS LAST, model_id ASC;`,
  },
  {
    id: 'engineer-failure-modes',
    persona: 'Data & ML Engineers',
    title: 'Clinical Failure-Mode Breakdown',
    description:
      'Structured failure rates across commission harm, critical omission, execution gap, hedging, and fabrication.',
    sql: `SELECT
  f.benchmark_slug,
  b.benchmark_name,
  f.model_id,
  f.failure_class,
  f.rate_pct,
  f.sample_size_n
FROM fact_failure_modes f
JOIN dim_benchmarks b USING (benchmark_slug)
ORDER BY f.rate_pct DESC, f.benchmark_slug ASC;`,
  },
  {
    id: 'engineer-execution-grounded-suites',
    persona: 'Data & ML Engineers',
    title: 'Execution-Grounded FHIR / SQL Suites (Axes 7–8)',
    description:
      'Benchmarks requiring live FHIR/SQL execution or scoring >= 7.0 on Axis 7 execution_fidelity.',
    sql: `SELECT
  benchmark_slug,
  benchmark_name,
  clinical_domain,
  fhir_native,
  sql_execution,
  execution_fidelity,
  replication_integrity,
  effective_score
FROM dim_benchmarks
WHERE fhir_native = TRUE
   OR sql_execution = TRUE
   OR execution_fidelity >= 7.0
ORDER BY execution_fidelity DESC NULLS LAST, replication_integrity DESC NULLS LAST;`,
  },
];

export const WAREHOUSE_TABLES = [
  'dim_models',
  'dim_benchmarks',
  'fact_scores',
  'fact_claims_vs_replications',
  'fact_failure_modes',
] as const;
