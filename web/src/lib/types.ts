export type VerificationStatus = 'verified' | 'needs_verification';
export type RiskLevel = 'low' | 'moderate' | 'high';
export type Tier = 'S' | 'A' | 'B' | 'C' | 'D';
export type TaskTier = 'Document/Communicate' | 'Detect/Interpret' | 'Act/Coordinate';
export type Modality = 'Text' | 'Multimodal' | 'Agentic';
export type AccessLevel = 'Private' | 'Gated' | 'Open';
export type HealthStatus = 'ACTIVE' | 'SATURATED' | 'RETIRED';
export type AxisKey = 'privacy' | 'originality' | 'freshness' | 'grading' | 'safety' | 'scope';
export type ClinicalModality =
  | 'single_turn_mcq'
  | 'multi_turn_dialogue'
  | 'ehr_tool_agent'
  | 'multimodal_imaging'
  | 'clinical_documentation';
export type ClinicalRiskTier =
  | 'administrative'
  | 'documentation'
  | 'triage'
  | 'clinical_decision_support';

export interface ConstructTaxonomy {
  modality: ClinicalModality;
  risk_tier: ClinicalRiskTier;
  failure_modes: string[];
}

export interface EvidenceItem {
  evidence_type: string;
  source_url: string;
  observed_date: string;
  delta_pp: number | null;
  summary: string;
}

export interface AxisAssessment {
  score: number;
  risk_level: RiskLevel;
  rationale: string;
  evidence_urls: string[];
}

export interface Axes {
  privacy: AxisAssessment;
  originality: AxisAssessment;
  freshness: AxisAssessment;
  grading: AxisAssessment;
  safety: AxisAssessment;
  scope: AxisAssessment;
}

export interface TrajectoryPoint {
  date: string;
  sota: number;
  model: string;
  verification_status: VerificationStatus;
  source_url: string;
}

export interface Saturation {
  metric: string;
  noise_ceiling_low: number | null;
  noise_ceiling_high: number | null;
  human_baseline: number | null;
  human_baseline_label: string | null;
  latest_sota: number | null;
  saturated_override?: boolean;
  trajectory: TrajectoryPoint[];
  verification_status: VerificationStatus;
}

export interface TimelineEvent {
  date: string;
  type:
    | 'release'
    | 'contamination'
    | 'errata'
    | 'guideline_update'
    | 'saturation'
    | 'retirement'
    | 'version';
  title: string;
  url: string;
  verification_status: VerificationStatus;
}

export interface Citation {
  key: string;
  entry_type: 'article' | 'inproceedings' | 'misc';
  title: string;
  authors: string[];
  year: number;
  venue: string | null;
  arxiv_id: string | null;
  doi: string | null;
  url: string;
  verification_status: VerificationStatus;
}

export interface ReproduceLink {
  label: string;
  url: string;
}

export interface ComputedBenchmark {
  raw_composite: number;
  effective_score: number;
  tier: Tier;
  base_tier: Tier;
  veto_flags: string[];
  health_status: HealthStatus;
  contaminated: boolean;
  latest_sota: number | null;
  saturation_threshold: number | null;
  saturated_date: string | null;
  max_harness_discrepancy_pp: number | null;
  warning_chips: string[];
  rank: number;
  default_pool: 'clean' | 'exposed' | 'none';
  n_scored: number;
}

export type ClinicalDomain =
  | 'clinical_reasoning_diagnosis'
  | 'documentation_billing_ops'
  | 'agentic_ehr_fhir'
  | 'safety_ethics_hallucination'
  | 'multimodal_specialty'
  | 'static_exam_baseline';

export interface BenchmarkEntry {
  slug: string;
  name: string;
  full_name: string;
  aliases: string[];
  steward: string;
  release_year: number;
  version: string | null;
  license: string;
  homepage_url: string;
  paper_url: string;
  repo_url: string | null;
  parent_benchmark?: string | null;
  exclude_from_true_index_pool?: boolean;
  clinical_task_tier: TaskTier;
  modality: Modality;
  specialties: string[];
  access: AccessLevel;
  status: 'active' | 'saturated' | 'retired';
  jurisdiction: string;
  languages: string[];
  n_items: number | null;
  grading_method: string;
  harnesses: ('inspect_ai' | 'lm_eval_harness' | 'helm')[];
  v3?: {
    metric_family?: MetricFamily | null;
    sample_size_n?: number | null;
    public_release_date?: string | null;
    fhir_native?: boolean;
    sql_execution?: boolean;
    clinical_domain?: ClinicalDomain | null;
    languages?: string[] | null;
    geographic_region?: string | null;
    regulatory_risk_tier?: string | null;
    clinician_baseline_type?: string;
    has_demographic_subgroups?: boolean;
    has_adversarial_sycophancy?: boolean;
    pediatric_included?: boolean;
    rubric_v3?: {
      execution_fidelity: number;
      replication_integrity: number;
      execution_rationale: string;
      replication_rationale: string;
    } | null;
  } | null;
  reproduce: ReproduceLink[];
  axes: Axes;
  saturation: Saturation;
  timeline: TimelineEvent[];
  citation: Citation;
  graveyard_note: string | null;
  construct?: ConstructTaxonomy | null;
  clinical_rubric_profile?: ClinicalRubricProfile | null;
  evidence?: EvidenceItem[];
  saturation_history?: SaturationPointV2[];
  verification_status: VerificationStatus;
  source_url: string;
  last_audited: string;
  auditors: string[];
  computed: ComputedBenchmark;
  bibtex: string;
}

export interface ModelEntry {
  id: string;
  name: string;
  developer: string;
  open_weight: boolean;
  license: string;
  params_b: number | null;
  min_vram_gb: 4 | 8 | 16 | 24 | 48 | 80 | null;
  vram_basis: string | null;
  input_modalities: ('text' | 'image')[];
  release_date: string;
  homepage_url: string;
  cohort: '2025-baseline' | '2026-frontier';
  verification_status: VerificationStatus;
  source_url: string;
  notes: string | null;
}

export type MetricFamily =
  | 'binomial_proportion'
  | 'rubric_score'
  | 'pairwise_win_rate'
  | 'composite_or_f1';

export type VarianceClass =
  | 'vendor_vs_independent_audit'
  | 'harness_prompt_delta'
  | 'metric_verbosity_adjustment'
  | 'cohort_pool_shift'
  | 'test_time_compute_delta'
  | 'third_party_cross_paper_delta';

export interface DiscrepancyEntry {
  id: string;
  benchmark_slug: string;
  model_id: string;
  vendor_score: number;
  independent_score: number;
  independent_harness: string;
  scaffold_notes: string;
  vendor_source_url: string;
  independent_source_url: string;
  date: string;
  verification_status: VerificationStatus;
  delta_pp: number;
  variance_class?: VarianceClass | null;
}

export interface ScenarioModelRow {
  model_id: string;
  name: string;
  open_weight: boolean;
  min_vram_gb: number | null;
  k_clean: number;
  k_exposed: number;
  eligible: boolean;
  clean_benchmarks: string[];
  raw_unfiltered_mean: number | null;
  adjusted_index: number | null;
  adjusted_ci: [number, number] | null;
  raw_clean_mean: number | null;
  raw_clean_ci: [number, number] | null;
  raw_rank: number | null;
  adjusted_rank: number | null;
  raw_clean_rank: number | null;
  rank_shift_adjusted: number | null;
  rank_shift_raw_clean: number | null;
  exposed_mean: number | null;
  clean_mean: number | null;
  exam_maxxing_boost_pp: number | null;
  cohort_relative_boost_pp: number | null;
  exam_signal: 'high' | 'strong_generalization' | 'normal' | null;
  pairwise_win_rate_scores?: Record<string, number>;
  includes_unverified: boolean;
}

export interface DisconnectedComponent {
  models: string[];
  benchmarks: string[];
}

export interface PartialCoverageModel {
  model_id: string;
  name: string;
  open_weight: boolean;
  min_vram_gb: number | null;
  k_clean: number;
  clean_benchmarks: string[];
  clean_scores: Record<string, number>;
  raw_clean_mean: number | null;
  includes_unverified: boolean;
}

export interface ScenarioResult {
  key: string;
  scenario: {
    exclude_saturated: boolean;
    exclude_contaminated: boolean;
    independent_only: boolean;
    include_unverified: boolean;
    open_weight: null | 'all' | 8 | 24 | 80;
  };
  clean_pool: string[];
  exposed_pool: string[];
  pairwise_win_rate_benchmarks?: string[];
  benchmark_stats: Record<string, { mu: number; sigma: number; n: number; normalized?: boolean }>;
  mu_clean_bar: number | null;
  median_boost_pp: number | null;
  spearman_raw_vs_adjusted: number | null;
  graph_connected: boolean;
  disconnected_components: DisconnectedComponent[];
  partial_coverage_models: PartialCoverageModel[];
  models: ScenarioModelRow[];
}

export interface GraveyardItem {
  slug: string;
  name: string;
  release_year: number;
  saturated_date: string | null;
  years_to_saturation: number | null;
  years_active: number;
  health_status: HealthStatus;
  tier: Tier;
}

export interface CompiledData {
  summary_counts?: SummaryCounts;
  meta: {
    name: string;
    schema_version: string;
    data_as_of: string;
    data_status: 'draft' | 'verified';
    counts: {
      benchmarks: number;
      backlog_benchmarks: number;
      models: number;
      score_records: number;
      discrepancies: number;
    };
    verification: {
      unverified_count: number;
      benchmarks_unverified: number;
      models_unverified: number;
      scores_unverified: number;
      todo_verify_fields: number;
    };
    disambiguation: string;
    site_url: string;
  };
  config: {
    weights: Record<AxisKey, number>;
    tier_thresholds: Record<Tier, number>;
    veto_cap: number;
    veto_threshold: number;
    saturation_margin: number;
    harness_variance_pp: number;
    coverage_floor: number;
    tier_weights: Record<'S' | 'A', number>;
    bootstrap_b: number;
    sigma_floor: number;
    high_exam_signal_pp: number;
    strong_generalization_pp: number;
    min_models_for_norm?: number;
  };
  benchmarks: BenchmarkEntry[];
  backlog_benchmarks: BenchmarkEntry[];
  models: ModelEntry[];
  scores: Array<Record<string, unknown>>;
  discrepancies: DiscrepancyEntry[];
  stats: {
    n_benchmarks: number;
    n_models: number;
    n_open_weight: number;
    tier_counts: Record<Tier, number>;
    tier_sa_share: number;
    saturated_or_exposed_count: number;
    median_exam_maxxing_gap_pp: number | null;
  };
  true_index_default: ScenarioResult;
  graveyard: GraveyardItem[];
}

export interface ScenariosBundle {
  meta: CompiledData['meta'];
  default_key: string;
  scenarios: Record<string, ScenarioResult>;
}

export type PolicyPresetKey = 'balanced_default' | 'hospital_deployment' | 'frontier_research';

export interface PresetBenchmarkRow {
  slug: string;
  name: string;
  raw_composite: number;
  effective_score: number;
  tier: Tier;
  veto_capped: boolean;
  veto_flags: string[];
  health_status: HealthStatus;
  contaminated: boolean;
  in_clean_pool: boolean;
  rank: number;
}

export interface PolicyPresetResult {
  label: string;
  description: string;
  weights: Record<AxisKey, number>;
  clean_pool_count: number;
  clean_pool_slugs: string[];
  benchmarks: PresetBenchmarkRow[];
}

export interface BenchmarkStabilityRow {
  slug: string;
  name: string;
  baseline_tier: Tier;
  baseline_score: number;
  baseline_in_clean_pool: boolean;
  veto_capped: boolean;
  tier_stability_pct: number;
  clean_pool_stability_pct: number;
  tier_counts: Record<Tier, number>;
  tier_distribution: Record<Tier, number>;
  score_p05: number;
  score_p95: number;
}

export interface StabilityReportV2 {
  meta?: { schema_version: number; engine_version: string; data_as_of: string };
  schema_version: number;
  method: string;
  seed: number;
  n_draws: number;
  concentration: number;
  baseline_weights: Record<AxisKey, number>;
  presets: Record<PolicyPresetKey, PolicyPresetResult>;
  benchmarks: BenchmarkStabilityRow[];
}

export interface BridgeDiagnosticsV2 {
  n_models: number;
  n_benchmarks: number;
  n_edges: number;
  connected_components: number;
  graph_connected: boolean;
  fiedler_value: number;
  min_vertex_cut: number;
  bridge_models: string[];
  bridge_benchmarks: string[];
  weak_bridge_warning: boolean;
  diagnostic_note: string;
}

export interface RankedModelV2 {
  model_id: string;
  name: string;
  open_weight: boolean;
  min_vram_gb: number | null;
  bt_rank: number;
  bt_index: number;
  theta: number;
  ci_low: number;
  ci_high: number;
  lobo_best_rank: number;
  lobo_worst_rank: number;
  lobo_max_rank_shift: number;
  most_influential_benchmark: string | null;
  k_clean: number;
  independent_clean_count: number;
  max_harness_range_pp: number | null;
  length_penalty_observed_pp: number | null;
  clean_benchmarks: string[];
}

export interface EmergingModelV2 {
  model_id: string;
  name: string;
  open_weight: boolean;
  min_vram_gb: number | null;
  k_clean: number;
  clean_benchmarks: string[];
  raw_clean_mean: number;
}

export interface TrueIndexV2Report {
  meta?: { schema_version: number; engine_version: string; data_as_of: string };
  schema_version: number;
  method: string;
  config: {
    min_models_for_norm: number;
    min_clean_suites_for_rank: number;
    prior_epsilon: number;
    tol: number;
    bootstrap_draws: number;
    bootstrap_seed: number;
  };
  clean_pool: string[];
  convergence: { iterations: number; converged: boolean };
  bridge_diagnostics: BridgeDiagnosticsV2;
  ranked_models: RankedModelV2[];
  emerging_models: EmergingModelV2[];
  independent_only: {
    clean_pool: string[];
    ranked_models: RankedModelV2[];
    emerging_models: EmergingModelV2[];
    bridge_diagnostics: BridgeDiagnosticsV2;
  };
}

export interface V1VsV2ModelDiff {
  model_id: string;
  name: string;
  v1_rank: number;
  v2_rank: number;
  rank_delta: number;
  v1_score: number;
  v2_score: number;
  k_clean: number;
}

export interface V1VsV2DiffReport {
  meta?: { schema_version: number; engine_version: string; data_as_of: string };
  schema_version: number;
  n_overlap: number;
  spearman_rho: number | null;
  kendall_tau_b: number | null;
  max_abs_rank_shift: number;
  v1_only_models: string[];
  v2_only_models: string[];
  models: V1VsV2ModelDiff[];
}

export interface ScoreV2Entry {
  model_id: string;
  benchmark_slug: string;
  raw_score: number;
  length_adjusted_score: number | null;
  harness_range_pp: number | null;
  ci_low: number | null;
  ci_high: number | null;
  metric: string;
  run_type: string;
  verification_source: string;
  harness: string;
  evaluated_at: string;
  n_runs: number;
  stderr: number | null;
  evaluator_org: string | null;
  latency_sec_median: number | null;
  cost_per_task_usd: number | null;
  provenance_sha256: string | null;
  verification_status: VerificationStatus;
  source_url: string;
  notes: string | null;
}

export interface ClinicalRubricProfile {
  rubric_type: string;
  grader_method: string;
  physician_baseline_pct: number | null;
  inter_rater_agreement: string | null;
  specialties: string[];
  chai_assurance_pillars: string[];
}

export interface SaturationPointV2 {
  date: string;
  model_id: string;
  score_pct: number;
  source_url: string;
}

export type HipaaBaaPosture = 'enterprise_api' | 'self_host_only' | 'none' | 'unknown';
export type DeploymentTier =
  | 'api_only'
  | 'open_weights_enterprise_gpu'
  | 'open_weights_single_gpu';

export interface ModelV2Entry {
  schema_version: number;
  id: string;
  name: string;
  developer: string;
  open_weight: boolean;
  license: string;
  parameter_count_b: number | null;
  vram_gb: number | null;
  vram_basis: string | null;
  input_modalities: ('text' | 'image')[];
  release_date: string;
  homepage_url: string;
  cohort: string;
  input_cost_per_1m_usd: number | null;
  output_cost_per_1m_usd: number | null;
  hipaa_baa_posture: HipaaBaaPosture;
  deployment_tier: DeploymentTier | null;
  license_spdx: string | null;
  verification_status: VerificationStatus;
  source_url: string;
  notes: string | null;
}

export type DisputeVerdict =
  | 'accepted_updated'
  | 'partially_accepted'
  | 'rejected_with_rationale'
  | 'pending_review';

export interface DisputeRecordEntry {
  schema_version: number;
  dispute_id: string;
  target_slug: string;
  raised_by: string;
  raised_date: string;
  claim: string;
  primary_evidence_urls: string[];
  verdict: DisputeVerdict;
  resolution_summary: string;
  commit_sha: string | null;
  verification_status: VerificationStatus;
}

export interface AuditLockfileV2 {
  schema_version: number;
  engine_version: string;
  git_commit: string;
  counts: {
    benchmarks: number;
    backlog_benchmarks: number;
    models: number;
    score_records: number;
    discrepancies: number;
    disputes: number;
  };
  registry_tree_sha256: string;
  files: Record<string, string>;
}

export interface DecisionCandidateV3 {
  model_id: string;
  model_name: string;
  provider: string;
  cohort: string;
  open_weight: boolean;
  bt_rank: number | null;
  bt_index: number | null;
  ci_low: number | null;
  ci_high: number | null;
  k_clean: number;
  evidence_tier: 'A' | 'B' | 'C' | 'D' | null;
  evidence_tier_a_b_score_count: number;
  clean_tier_a_b_score_count: number;
  independent_only_clean_mean: number | null;
  safety_mean: number | null;
  input_cost_per_1m_usd: number | null;
  output_cost_per_1m_usd: number | null;
  blended_cost_per_1m_usd: number | null;
  reasoning_tokens_median: number | null;
  answer_tokens_median: number | null;
  cost_per_task_median_usd: number | null;
  latency_sec_median: number | null;
  throughput_tok_per_sec: number | null;
  hipaa_baa_posture: HipaaBaaPosture;
  vision_capable: boolean;
  tool_calling_capable: boolean;
  vram_gb: number | null;
  min_ram_gb_quantized: number | null;
  min_vram_gb_bf16: number | null;
  recommended_gpu_count: number | null;
  deployment_profile: string | null;
  deployment_tier: DeploymentTier | null;
  license_spdx: string | null;
  model_paradigm?: ModelParadigm;
  decision_primitives?: string[] | null;
  output_tokens_free?: boolean;
  aa_decision_index_v2_1?: number | null;
  aa_symmetry_score?: number | null;
  model_segment?: string;
  ranking_status?: string;
  model_family?: string | null;
  supersedes_model_id?: string | null;
  zdr_available?: boolean | null;
  snapshot_pinning?: string;
  lifecycle_status?: string;
}

export interface BootstrapWinRowV3 {
  model_id: string;
  mean_index: number;
  p_beats_baseline: number;
  minimax_regret: number;
}

export interface DecisionInputsV3 {
  schema_version: number;
  engine_version: string;
  data_as_of: string;
  baselines: {
    top_overall_model_id: string | null;
    top_open_weight_model_id: string | null;
  };
  fixed_ideal_defaults?: Array<{
    name: string;
    label: string;
    weight: number;
    ideal_best: number;
    ideal_worst: number;
    direction: 'benefit' | 'cost';
  }>;
  bootstrap_win_probabilities?: {
    vs_top_overall: Record<string, BootstrapWinRowV3>;
    vs_top_open_weight: Record<string, BootstrapWinRowV3>;
  };
  candidates: DecisionCandidateV3[];
}

export interface DecisionClassifierScoreV3 {
  benchmark_slug: string;
  benchmark_name: string;
  raw_score: number;
  wilson_ci_low: number | null;
  wilson_ci_high: number | null;
  ece: number | null;
  brier_score: number | null;
  error_detection_auroc: number | null;
  overconfident_p1_pct: number | null;
  option_rotation_flip_pct: number | null;
  referral_20pct_error_capture_pct: number | null;
  latency_sec_median: number | null;
  cost_per_task_usd: number | null;
  evaluated_at: string;
  source_url: string | null;
}

export interface DecisionClassifierProfileV3 {
  model_id: string;
  model_name: string;
  provider: string;
  release_date: string;
  open_weight: boolean;
  license_spdx: string | null;
  hipaa_baa_posture: HipaaBaaPosture;
  deployment_profile: string | null;
  input_cost_per_1m_usd: number | null;
  output_cost_per_1m_usd: number | null;
  output_tokens_free: boolean;
  params_total_b: number | null;
  params_active_b: number | null;
  min_vram_gb_bf16: number | null;
  vision_capable: boolean;
  decision_primitives: string[];
  aa_decision_index_v2_1: number | null;
  source_url: string | null;
  notes: string | null;
  calibration_summary: {
    n_clinical_scores: number;
    median_ece: number | null;
    median_brier_score: number | null;
    median_error_detection_auroc: number | null;
    median_overconfident_p1_pct: number | null;
    median_referral_20pct_error_capture_pct: number | null;
  };
  clinical_scores: DecisionClassifierScoreV3[];
}

export interface DecisionClassifiersV3 {
  schema_version: number;
  engine_version: string;
  data_as_of: string;
  count: number;
  classifiers: DecisionClassifierProfileV3[];
  verified_cascade_studies: Array<Record<string, unknown>>;
}

export interface SummaryCounts {
  active_benchmarks_total: number;
  scored_benchmarks_count: number;
  unscored_benchmark_slugs: string[];
  backlog_count: number;
  clean_pool_count: number;
  graveyard_count: number;
  models_total: number;
  scores_total: number;
  canonical_pairs_total: number;
}

export interface LatestZenodoArchive {
  version: string;
  version_doi: string;
  concept_doi: string;
  published_date: string;
  archived_counts: {
    benchmarks: number;
    models: number;
    scores: number;
  };
}

export interface ColumnCompletenessEntry {
  non_null_count: number;
  total_rows: number;
  fill_pct: number;
}

export interface DqReportV3 {
  schema_version: number;
  engine_version: string;
  generated_at: string;
  registry_tree_sha256: string;
  dq_passed: boolean;
  table_row_counts: Record<string, number>;
  summary_counts?: SummaryCounts;
  evidence_tier_distribution: Record<'A' | 'B' | 'C' | 'D', number>;
  source_channel_distribution?: {
    third_party_leaderboard: number;
    peer_reviewed_or_preprint: number;
    vendor_self_report: number;
  };
  contamination_window_distribution: {
    prospective: number;
    retrospective: number;
    unknown: number;
  };
  column_completeness?: Record<string, Record<string, ColumnCompletenessEntry>>;
}

export interface ClaimVsReplicationItemV3 {
  record_id: string;
  model_id: string;
  model_name: string;
  benchmark_slug: string;
  benchmark_name: string;
  self_reported_score: number;
  independent_score: number;
  replication_gap_pp: number;
  severe_divergence_flag: boolean;
  variance_class?: VarianceClass | null;
  self_report_url: string;
  independent_url: string;
  self_report_protocol: Record<string, unknown> | null;
  independent_protocol: Record<string, unknown> | null;
  notes: string | null;
}

export interface ClaimsVsReplicationsV3 {
  schema_version: number;
  engine_version: string;
  data_as_of: string;
  count: number;
  severe_divergence_count: number;
  records: ClaimVsReplicationItemV3[];
}

export interface BibtexBenchmarkEntryV3 {
  cite_key: string;
  benchmark_slug: string;
  benchmark_name: string;
  title: string;
  year: number;
  url: string;
  bibtex: string;
}

export interface BibtexCatalogV3 {
  schema_version: number;
  engine_version: string;
  data_as_of: string;
  zenodo_doi: string;
  registry_tree_sha256: string;
  medbench_audit: {
    cite_key: string;
    title: string;
    year: number;
    doi: string;
    concept_doi?: string;
    url: string;
    version: string;
    registry_tree_sha256: string;
    bibtex: string;
  };
  benchmarks: Record<string, BibtexBenchmarkEntryV3>;
}

export interface V3IndexManifest {
  schema_version: number;
  engine_version: string;
  live_build_version?: string;
  data_as_of: string;
  zenodo_doi: string;
  latest_zenodo_archive?: LatestZenodoArchive;
  registry_tree_sha256: string;
  counts: Record<string, number>;
  summary_counts?: SummaryCounts;
  endpoints: Record<string, string>;
  warehouse_parquet: Record<string, string>;
  warehouse_csv: Record<string, string>;
  manifests: Record<string, string>;
}

export interface PublicationModelRow {
  model_id: string;
  name: string;
  bt_rank: number | null;
  bt_index: number;
  ci_low: number;
  ci_high: number;
  k_clean: number;
  open_weight: boolean;
  input_cost_per_1m_usd: number | null;
  output_cost_per_1m_usd: number | null;
  license_spdx: string | null;
}

export type ModelParadigm = 'generative_llm' | 'decision_classifier' | 'hybrid_router';

export interface PublicationDqSummary {
  engineVersion: string;
  liveBuildVersion?: string;
  latestZenodoArchive?: LatestZenodoArchive;
  nBenchmarks: number;
  nScoredBenchmarks?: number;
  nModels: number;
  nScores: number;
  nCanonicalPairs?: number;
  tierAbCount: number;
  tierAbPct: number;
}

export interface JudgeBiasAuditV3 {
  schema_version: number;
  engine_version: string;
  data_as_of: string;
  global_summary: {
    total_scores: number;
    llm_judged_count: number;
    same_provider_count: number;
    cross_provider_count: number;
    same_provider_exposure_pct: number;
  };
  by_benchmark: Array<{
    benchmark_slug: string;
    benchmark_name: string;
    judge_providers: string[];
    llm_judged_count: number;
    same_provider_count: number;
    cross_provider_count: number;
    same_provider_exposure_pct: number;
    same_provider_mean: number | null;
    cross_provider_mean: number | null;
    mean_delta_pp: number | null;
  }>;
}

export interface UpgradeRegressionRowV3 {
  new_model_id: string;
  new_model_name: string;
  old_model_id: string;
  old_model_name: string;
  model_family: string | null;
  benchmark_slug: string;
  benchmark_name: string;
  metric_family: string | null;
  old_score: number;
  new_score: number;
  score_delta_pp: number;
  tokens_ratio: number | null;
  latency_ratio: number | null;
  cost_ratio: number | null;
  regression_flag: boolean;
  token_bloat_flag: boolean;
}

export interface UpgradeRegressionsV3 {
  schema_version: number;
  engine_version: string;
  data_as_of: string;
  pair_count: number;
  regression_count: number;
  token_bloat_count: number;
  comparisons: UpgradeRegressionRowV3[];
}

export interface WorkflowOpenClosedGapsV3 {
  schema_version: number;
  engine_version: string;
  data_as_of: string;
  domains: Array<{
    clinical_domain: ClinicalDomain | string;
    n_benchmarks: number;
    n_paired_benchmarks: number;
    median_gap_pp: number | null;
    open_weight_parity_count: number;
    benchmarks: Array<{
      benchmark_slug: string;
      benchmark_name: string;
      metric_family: string | null;
      best_proprietary: { model_id: string; model_name: string; score: number } | null;
      best_open_weight: { model_id: string; model_name: string; score: number } | null;
      gap_pp: number | null;
      mde_80_pp: number | null;
      exceeds_binomial_mde: boolean | null;
    }>;
  }>;
}

export interface CoverageGapsV3 {
  schema_version: number;
  engine_version: string;
  data_as_of: string;
  total_active_benchmarks: number;
  domain_by_region: Record<string, Record<string, number>>;
  domain_by_risk: Record<string, Record<string, number>>;
  equity_counts: {
    has_demographic_subgroups: number;
    has_adversarial_sycophancy: number;
    pediatric_included: number;
    non_english_count: number;
    english_only_count: number;
  };
  white_space_gaps: Array<{
    gap_id: string;
    category: string;
    severity: string;
    clinical_domain: string;
    dimension: string;
    active_count: number;
    summary: string;
  }>;
}

export interface FrontierVelocityV3 {
  schema_version: number;
  engine_version: string;
  data_as_of: string;
  benchmarks: Array<{
    benchmark_slug: string;
    benchmark_name: string;
    proprietary_sota_latest: number | null;
    open_weight_sota_latest: number | null;
    proprietary_velocity_pp_per_quarter: number | null;
    open_weight_velocity_pp_per_quarter: number | null;
  }>;
}

export interface SnapshotDiffV3 {
  schema_version: number;
  engine_version: string;
  data_as_of: string;
  baseline_version: string;
  benchmarks_added: string[];
  models_added: string[];
  score_delta: number;
  open_weight_ranked_delta: number;
  claims_vs_replications_added: number;
  min_vertex_cut_delta: number;
  totals: {
    baseline: Record<string, number>;
    current: Record<string, number>;
  };
}
