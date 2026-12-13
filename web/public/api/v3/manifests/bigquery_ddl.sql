-- MedBench Audit v3.0 BigQuery Table / LOAD DATA DDL

CREATE OR REPLACE TABLE `medbench_audit_v3.dim_models` (
  model_id STRING,
  model_name STRING,
  provider STRING,
  cohort STRING,
  release_date STRING,
  open_weight BOOL,
  license_spdx STRING,
  hipaa_baa_posture STRING,
  deployment_tier STRING,
  input_cost_per_1m_usd FLOAT64,
  output_cost_per_1m_usd FLOAT64,
  context_window INT64,
  params_total_b FLOAT64,
  params_active_b FLOAT64,
  vision_capable BOOL,
  tool_calling_capable BOOL,
  min_ram_gb_quantized FLOAT64,
  min_vram_gb_bf16 FLOAT64,
  recommended_gpu_count INT64,
  throughput_tok_per_sec FLOAT64,
  deployment_profile STRING,
  effective_from STRING,
  effective_to STRING
);

CREATE OR REPLACE TABLE `medbench_audit_v3.dim_benchmarks` (
  benchmark_slug STRING,
  benchmark_name STRING,
  tier STRING,
  effective_score FLOAT64,
  clean_pool BOOL,
  modality STRING,
  risk_tier STRING,
  physician_baseline_pct FLOAT64,
  specialties STRING,
  chai_pillars STRING,
  sample_size_n INT64,
  public_release_date STRING,
  fhir_native BOOL,
  sql_execution BOOL,
  execution_fidelity FLOAT64,
  replication_integrity FLOAT64,
  metric_family STRING,
  ci_applicability STRING,
  mde_80_pp FLOAT64,
  power_tier STRING
);

CREATE OR REPLACE TABLE `medbench_audit_v3.fact_scores` (
  model_id STRING,
  benchmark_slug STRING,
  raw_score FLOAT64,
  length_adjusted_score FLOAT64,
  metric_family STRING,
  ci_applicability STRING,
  wilson_ci_low FLOAT64,
  wilson_ci_high FLOAT64,
  sample_size_n INT64,
  n_runs INT64,
  pass_at_1 FLOAT64,
  pass_k_reliability FLOAT64,
  pass_k_value INT64,
  harness_range_pp FLOAT64,
  evidence_tier STRING,
  verification_source STRING,
  evaluator_org STRING,
  evaluated_at STRING,
  contamination_window STRING,
  reasoning_tokens_median INT64,
  answer_tokens_median INT64,
  latency_sec_median FLOAT64,
  cost_per_task_usd FLOAT64,
  cost_per_correct_decision_usd FLOAT64,
  protocol_reasoning_effort STRING,
  protocol_temperature FLOAT64,
  protocol_thinking_enabled BOOL,
  protocol_quantization STRING,
  protocol_scaffold_type STRING,
  protocol_judge_model_id STRING
);

CREATE OR REPLACE TABLE `medbench_audit_v3.fact_claims_vs_replications` (
  record_id STRING,
  model_id STRING,
  benchmark_slug STRING,
  self_reported_score FLOAT64,
  independent_score FLOAT64,
  replication_gap_pp FLOAT64,
  severe_divergence_flag BOOL,
  variance_class STRING,
  self_report_url STRING,
  independent_url STRING,
  self_report_protocol STRING,
  independent_protocol STRING,
  notes STRING
);

CREATE OR REPLACE TABLE `medbench_audit_v3.fact_failure_modes` (
  model_id STRING,
  benchmark_slug STRING,
  failure_class STRING,
  rate_pct FLOAT64,
  sample_size_n INT64,
  source_url STRING
);
