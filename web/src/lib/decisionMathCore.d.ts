export interface TopsisCriterionSpec {
  name: string;
  label?: string;
  weight: number;
  ideal_best: number;
  ideal_worst: number;
  direction: 'benefit' | 'cost';
}

export interface TopsisFilterOptions {
  requireHipaaBaa?: boolean;
  requireVision?: boolean;
  requireToolCalling?: boolean;
  maxVramGb?: number | null;
  minEvidenceTier?: 'A' | 'B' | 'C' | 'D' | null;
  paradigmFilter?: 'all' | 'generative_llm' | 'decision_classifier' | 'hybrid_router';
}

export interface TopsisFeasibleRow {
  rank: number;
  model_id: string;
  closeness: number;
  d_pos: number;
  d_neg: number;
  normalized: Record<string, number>;
}

export interface TopsisExcludedRow {
  model_id: string;
  reasons: string[];
}

export interface TopsisResult {
  feasible_ranked: TopsisFeasibleRow[];
  excluded: TopsisExcludedRow[];
}

export interface TcoParams {
  monthly_tasks: number;
  accuracy_pct: number;
  flag_rate_pct: number;
  clinician_review_cost_usd: number;
  input_tokens_per_task?: number;
  answer_tokens_per_task?: number;
  reasoning_tokens_per_task?: number;
  input_cost_per_1m_usd?: number | null;
  output_cost_per_1m_usd?: number | null;
  gpu_count?: number | null;
  gpu_hourly_usd?: number | null;
  hours_per_month?: number;
}

export interface TcoResult {
  monthly_inference_cost_usd: number;
  monthly_clinician_review_cost_usd: number;
  monthly_total_cost_usd: number;
  cost_per_task_usd: number;
  cost_per_correct_decision_usd: number | null;
  reasoning_token_cost_share_pct: number;
}

export interface CascadeParams {
  tier1_accuracy_pct: number;
  tier1_cost_per_task_usd: number;
  tier2_accuracy_pct: number;
  tier2_cost_per_task_usd: number;
  escalation_rates: number[];
  router_selectivity?: number;
}

export interface CascadePoint {
  escalation_rate: number;
  blended_accuracy_pct: number;
  blended_cost_per_task_usd: number;
  cost_savings_vs_tier2_pct: number | null;
  accuracy_retention_vs_tier2_pct: number | null;
}

export function normalizeFixedCriterion(value: number, spec: TopsisCriterionSpec): number;
export function gateFailures(
  cand: Record<string, unknown>,
  options?: TopsisFilterOptions,
): string[];
export function rankModelsFixedIdealTopsis(
  candidates: Array<Record<string, unknown>>,
  criteria: TopsisCriterionSpec[],
  options?: TopsisFilterOptions,
): TopsisResult;
export function simulateClinicalTco(params: TcoParams): TcoResult;
export function simulateCascadeRouter(params: CascadeParams): CascadePoint[];
