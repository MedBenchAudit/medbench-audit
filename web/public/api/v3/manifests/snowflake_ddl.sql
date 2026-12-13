-- MedBench Audit v3.0 Snowflake Table DDL (load from Parquet stage)

CREATE OR REPLACE TABLE dim_models (
  model_id VARCHAR,
  model_name VARCHAR,
  provider VARCHAR,
  cohort VARCHAR,
  release_date VARCHAR,
  open_weight BOOLEAN,
  license_spdx VARCHAR,
  hipaa_baa_posture VARCHAR,
  deployment_tier VARCHAR,
  input_cost_per_1m_usd FLOAT,
  output_cost_per_1m_usd FLOAT,
  context_window NUMBER(38,0),
  params_total_b FLOAT,
  params_active_b FLOAT,
  vision_capable BOOLEAN,
  tool_calling_capable BOOLEAN,
  min_ram_gb_quantized FLOAT,
  min_vram_gb_bf16 FLOAT,
  recommended_gpu_count NUMBER(38,0),
  throughput_tok_per_sec FLOAT,
  deployment_profile VARCHAR,
  effective_from VARCHAR,
  effective_to VARCHAR
);

CREATE OR REPLACE TABLE dim_benchmarks (
  benchmark_slug VARCHAR,
  benchmark_name VARCHAR,
  tier VARCHAR,
  effective_score FLOAT,
  clean_pool BOOLEAN,
  modality VARCHAR,
  risk_tier VARCHAR,
  physician_baseline_pct FLOAT,
  specialties VARCHAR,
  chai_pillars VARCHAR,
  sample_size_n NUMBER(38,0),
  public_release_date VARCHAR,
  fhir_native BOOLEAN,
  sql_execution BOOLEAN,
  execution_fidelity FLOAT,
  replication_integrity FLOAT,
  metric_family VARCHAR,
  ci_applicability VARCHAR,
  mde_80_pp FLOAT,
  power_tier VARCHAR
);

CREATE OR REPLACE TABLE fact_scores (
  model_id VARCHAR,
  benchmark_slug VARCHAR,
  raw_score FLOAT,
  length_adjusted_score FLOAT,
  metric_family VARCHAR,
  ci_applicability VARCHAR,
  wilson_ci_low FLOAT,
  wilson_ci_high FLOAT,
  sample_size_n NUMBER(38,0),
  n_runs NUMBER(38,0),
  pass_at_1 FLOAT,
  pass_k_reliability FLOAT,
  pass_k_value NUMBER(38,0),
  harness_range_pp FLOAT,
  evidence_tier VARCHAR,
  verification_source VARCHAR,
  evaluator_org VARCHAR,
  evaluated_at VARCHAR,
  contamination_window VARCHAR,
  reasoning_tokens_median NUMBER(38,0),
  answer_tokens_median NUMBER(38,0),
  latency_sec_median FLOAT,
  cost_per_task_usd FLOAT,
  cost_per_correct_decision_usd FLOAT,
  protocol_reasoning_effort VARCHAR,
  protocol_temperature FLOAT,
  protocol_thinking_enabled BOOLEAN,
  protocol_quantization VARCHAR,
  protocol_scaffold_type VARCHAR,
  protocol_judge_model_id VARCHAR
);

CREATE OR REPLACE TABLE fact_claims_vs_replications (
  record_id VARCHAR,
  model_id VARCHAR,
  benchmark_slug VARCHAR,
  self_reported_score FLOAT,
  independent_score FLOAT,
  replication_gap_pp FLOAT,
  severe_divergence_flag BOOLEAN,
  variance_class VARCHAR,
  self_report_url VARCHAR,
  independent_url VARCHAR,
  self_report_protocol VARCHAR,
  independent_protocol VARCHAR,
  notes VARCHAR
);

CREATE OR REPLACE TABLE fact_failure_modes (
  model_id VARCHAR,
  benchmark_slug VARCHAR,
  failure_class VARCHAR,
  rate_pct FLOAT,
  sample_size_n NUMBER(38,0),
  source_url VARCHAR
);
