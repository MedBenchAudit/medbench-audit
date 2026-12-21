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
  {
    id: 'researcher-coverage-gaps',
    persona: 'Clinical & Academic Researchers',
    title: 'Sparsity Accounting & License Partition Audit',
    description:
      'Breakdown of all 3,742 unobserved (model, benchmark) matrix cells by closed missing_reason code.',
    sql: `SELECT
  missing_reason,
  SUM(CASE WHEN in_scored_panel THEN 1 ELSE 0 END) AS scored_gap_cells,
  COUNT(*) AS active_gap_cells
FROM fact_coverage_gap
GROUP BY 1
ORDER BY active_gap_cells DESC;`,
  },
  {
    id: 'kotte-ltt-feasibility',
    persona: 'Healthcare Data Analysts',
    title: 'Kotte LTT Clinical Deferral Feasibility Audit',
    description:
      'Distribution of closed-form Kotte risk-control verdicts across all canonical pairs at alpha=0.05 and alpha=0.10.',
    sql: `SELECT
  alpha,
  verdict,
  COUNT(*) AS pair_count
FROM fact_risk_control
GROUP BY 1, 2
ORDER BY 1, pair_count DESC;`,
  },
  {
    id: 'judge-calibration-human-ai',
    persona: 'Clinical & Academic Researchers',
    title: 'Judge Calibration & Multi-Axis Safety / Human-AI Teaming Summary',
    description:
      'Audit LLM-judged suites flagged UNCALIBRATED_JUDGE_OBSERVED alongside quarantined human-AI RCT teaming records.',
    sql: `SELECT
  benchmark_slug,
  grader_method,
  estimator_selected,
  dawid_skene_status
FROM fact_judge_calibration
ORDER BY benchmark_slug;`,
  },
  {
    id: 'post-hti5-governance-crosswalk',
    persona: 'Healthcare Data Analysts',
    title: 'Post-HTI-5 Governance Crosswalk by Pillar',
    description:
      'Summarize CHAI AMC v0.2, TRIPOD-LLM, HTI-1 31-attribute, and state-law clauses mapped across 7 assurance pillars.',
    sql: `SELECT
  pillar_id,
  pillar_name,
  COUNT(*) AS clause_count
FROM dim_governance_crosswalk
GROUP BY 1, 2
ORDER BY pillar_id;`,
  },
];

export const WAREHOUSE_TABLES = [
  'dim_models',
  'dim_benchmarks',
  'dim_source',
  'dim_aims_packages',
  'dim_governance_crosswalk',
  'fact_scores',
  'fact_scores_open',
  'fact_scores_index',
  'fact_coverage_gap',
  'dim_aims_packages',
  'fact_judge_calibration',
  'fact_item_telemetry',
  'fact_risk_control',
  'fact_safety_and_process',
  'fact_human_ai_trials',
  'fact_claims_vs_replications',
  'fact_failure_modes',
] as const;

export const STATIC_TABLE_SCHEMAS: Record<
  (typeof WAREHOUSE_TABLES)[number],
  Array<{ name: string; type: string }>
> = {
  dim_models: [
    { name: 'model_id', type: 'VARCHAR' },
    { name: 'model_name', type: 'VARCHAR' },
    { name: 'provider', type: 'VARCHAR' },
    { name: 'cohort', type: 'VARCHAR' },
    { name: 'release_date', type: 'VARCHAR' },
    { name: 'open_weight', type: 'BOOLEAN' },
    { name: 'license_spdx', type: 'VARCHAR' },
    { name: 'hipaa_baa_posture', type: 'VARCHAR' },
    { name: 'input_cost_per_1m_usd', type: 'DOUBLE' },
    { name: 'output_cost_per_1m_usd', type: 'DOUBLE' },
    { name: 'cost_per_1m_tasks_usd', type: 'DOUBLE' },
    { name: 'model_paradigm', type: 'VARCHAR' },
    { name: 'deployment_profile', type: 'VARCHAR' },
    { name: 'min_ram_gb_quantized', type: 'DOUBLE' },
    { name: 'min_vram_gb_bf16', type: 'DOUBLE' },
    { name: 'vision_capable', type: 'BOOLEAN' },
    { name: 'tool_calling_capable', type: 'BOOLEAN' },
    { name: 'zdr_available', type: 'BOOLEAN' },
  ],
  dim_benchmarks: [
    { name: 'benchmark_slug', type: 'VARCHAR' },
    { name: 'benchmark_name', type: 'VARCHAR' },
    { name: 'tier', type: 'VARCHAR' },
    { name: 'effective_score', type: 'DOUBLE' },
    { name: 'clean_pool', type: 'BOOLEAN' },
    { name: 'is_graveyard', type: 'BOOLEAN' },
    { name: 'metric_family', type: 'VARCHAR' },
    { name: 'clinical_domain', type: 'VARCHAR' },
    { name: 'sample_size_n', type: 'BIGINT' },
    { name: 'mde_80_pp', type: 'DOUBLE' },
    { name: 'fhir_native', type: 'BOOLEAN' },
    { name: 'sql_execution', type: 'BOOLEAN' },
    { name: 'execution_fidelity', type: 'DOUBLE' },
    { name: 'replication_integrity', type: 'DOUBLE' },
  ],
  fact_scores: [
    { name: 'run_id', type: 'VARCHAR' },
    { name: 'source_id', type: 'VARCHAR' },
    { name: 'source_channel', type: 'VARCHAR' },
    { name: 'is_canonical_run', type: 'BOOLEAN' },
    { name: 'model_id', type: 'VARCHAR' },
    { name: 'benchmark_slug', type: 'VARCHAR' },
    { name: 'raw_score', type: 'DOUBLE' },
    { name: 'length_adjusted_score', type: 'DOUBLE' },
    { name: 'metric_family', type: 'VARCHAR' },
    { name: 'wilson_ci_low', type: 'DOUBLE' },
    { name: 'wilson_ci_high', type: 'DOUBLE' },
    { name: 'evidence_tier', type: 'VARCHAR' },
    { name: 'contamination_window', type: 'VARCHAR' },
    { name: 'cost_per_task_usd', type: 'DOUBLE' },
    { name: 'cost_per_correct_decision_usd', type: 'DOUBLE' },
    { name: 'reasoning_tokens_median', type: 'BIGINT' },
    { name: 'ece', type: 'DOUBLE' },
    { name: 'brier_score', type: 'DOUBLE' },
    { name: 'error_detection_auroc', type: 'DOUBLE' },
    { name: 'overconfident_p1_pct', type: 'DOUBLE' },
    { name: 'option_rotation_flip_pct', type: 'DOUBLE' },
    { name: 'referral_20pct_error_capture_pct', type: 'DOUBLE' },
    { name: 'evaluated_at', type: 'VARCHAR' },
  ],
  fact_claims_vs_replications: [
    { name: 'record_id', type: 'VARCHAR' },
    { name: 'model_id', type: 'VARCHAR' },
    { name: 'benchmark_slug', type: 'VARCHAR' },
    { name: 'self_reported_score', type: 'DOUBLE' },
    { name: 'independent_score', type: 'DOUBLE' },
    { name: 'replication_gap_pp', type: 'DOUBLE' },
    { name: 'severe_divergence_flag', type: 'BOOLEAN' },
    { name: 'variance_class', type: 'VARCHAR' },
  ],
  fact_failure_modes: [
    { name: 'model_id', type: 'VARCHAR' },
    { name: 'benchmark_slug', type: 'VARCHAR' },
    { name: 'failure_class', type: 'VARCHAR' },
    { name: 'rate_pct', type: 'DOUBLE' },
    { name: 'sample_size_n', type: 'BIGINT' },
    { name: 'source_url', type: 'VARCHAR' },
  ],
  dim_source: [
    { name: 'source_id', type: 'VARCHAR' },
    { name: 'source_channel', type: 'VARCHAR' },
    { name: 'source_doc_type', type: 'VARCHAR' },
    { name: 'source_url', type: 'VARCHAR' },
    { name: 'host_domain', type: 'VARCHAR' },
    { name: 'redistribution_tier', type: 'VARCHAR' },
    { name: 'license_data', type: 'VARCHAR' },
    { name: 'receipt_status', type: 'VARCHAR' },
  ],
  fact_scores_open: [
    { name: 'run_id', type: 'VARCHAR' },
    { name: 'model_id', type: 'VARCHAR' },
    { name: 'benchmark_slug', type: 'VARCHAR' },
    { name: 'raw_score', type: 'DOUBLE' },
    { name: 'redistribution_tier', type: 'VARCHAR' },
  ],
  fact_scores_index: [
    { name: 'run_id', type: 'VARCHAR' },
    { name: 'model_id', type: 'VARCHAR' },
    { name: 'benchmark_slug', type: 'VARCHAR' },
    { name: 'raw_score', type: 'DOUBLE' },
    { name: 'redistribution_tier', type: 'VARCHAR' },
  ],
  fact_coverage_gap: [
    { name: 'model_id', type: 'VARCHAR' },
    { name: 'benchmark_slug', type: 'VARCHAR' },
    { name: 'in_scored_panel', type: 'BOOLEAN' },
    { name: 'in_clean_pool', type: 'BOOLEAN' },
    { name: 'missing_reason', type: 'VARCHAR' },
  ],
  dim_aims_packages: [
    { name: 'package_id', type: 'VARCHAR' },
    { name: 'hf_dataset_id', type: 'VARCHAR' },
    { name: 'hf_revision_sha', type: 'VARCHAR' },
    { name: 'is_clinical_candidate', type: 'BOOLEAN' },
    { name: 'redistribution_tier', type: 'VARCHAR' },
  ],
  fact_judge_calibration: [
    { name: 'benchmark_slug', type: 'VARCHAR' },
    { name: 'grader_method', type: 'VARCHAR' },
    { name: 'estimator_selected', type: 'VARCHAR' },
    { name: 'dawid_skene_status', type: 'VARCHAR' },
    { name: 'youden_j', type: 'DOUBLE' },
  ],
  fact_item_telemetry: [
    { name: 'model_id', type: 'VARCHAR' },
    { name: 'benchmark_slug', type: 'VARCHAR' },
    { name: 'harness_id', type: 'VARCHAR' },
    { name: 'pass_at_1', type: 'DOUBLE' },
    { name: 'pass_k_reliability', type: 'DOUBLE' },
    { name: 'ece', type: 'DOUBLE' },
  ],
  fact_risk_control: [
    { name: 'model_id', type: 'VARCHAR' },
    { name: 'benchmark_slug', type: 'VARCHAR' },
    { name: 'alpha', type: 'DOUBLE' },
    { name: 'base_risk_mu', type: 'DOUBLE' },
    { name: 'verdict', type: 'VARCHAR' },
  ],
  fact_safety_and_process: [
    { name: 'record_id', type: 'VARCHAR' },
    { name: 'benchmark_slug', type: 'VARCHAR' },
    { name: 'record_type', type: 'VARCHAR' },
    { name: 'quarantined_from_index', type: 'BOOLEAN' },
  ],
  fact_human_ai_trials: [
    { name: 'trial_id', type: 'VARCHAR' },
    { name: 'study_name', type: 'VARCHAR' },
    { name: 'year', type: 'BIGINT' },
    { name: 'design', type: 'VARCHAR' },
    { name: 'quarantined_from_index', type: 'BOOLEAN' },
  ],
  dim_governance_crosswalk: [
    { name: 'artifact_standard', type: 'VARCHAR' },
    { name: 'clause_id', type: 'VARCHAR' },
    { name: 'pillar_id', type: 'BIGINT' },
    { name: 'pillar_name', type: 'VARCHAR' },
    { name: 'mapping_status', type: 'VARCHAR' },
  ],
};
