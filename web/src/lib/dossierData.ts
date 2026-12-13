import claimsVsReplicationsRaw from '../../public/api/v3/claims_vs_replications.json';
import psychometricsRaw from '../../public/api/v3/psychometrics.json';
import dimModelsCsvRaw from '../../public/api/v3/warehouse/dim_models.csv?raw';
import factFailureModesCsvRaw from '../../public/api/v3/warehouse/fact_failure_modes.csv?raw';
import factScoresCsvRaw from '../../public/api/v3/warehouse/fact_scores.csv?raw';
import type { ClaimVsReplicationItemV3, MetricFamily, ModelParadigm } from './types';

export interface PsychometricBenchDiag {
  benchmark_slug: string;
  benchmark_name: string;
  tier: string;
  clean_pool: boolean;
  metric_family: MetricFamily | null;
  ci_applicability: string;
  sample_size_n: number | null;
  mde_80_pp: number | null;
  power_tier: 'high_power' | 'moderate_power' | 'low_power' | null;
  n_scored_models: number;
  top_k_iqr: number | null;
  ceiling_headroom_pp: number | null;
  saturation_velocity_pp_per_quarter: number | null;
  prospective_score_count: number;
  retrospective_score_count: number;
  unknown_window_score_count: number;
  evidence_tier_counts: Record<'A' | 'B' | 'C' | 'D', number>;
}

export interface DossierScoreRow {
  model_id: string;
  model_name: string;
  provider: string;
  model_paradigm: ModelParadigm;
  open_weight: boolean;
  output_tokens_free: boolean;
  raw_score: number;
  length_adjusted_score: number | null;
  ci_applicability: string;
  wilson_ci_low: number | null;
  wilson_ci_high: number | null;
  sample_size_n: number | null;
  n_runs: number;
  pass_at_1: number | null;
  pass_k_reliability: number | null;
  pass_k_value: number | null;
  evidence_tier: 'A' | 'B' | 'C' | 'D' | null;
  verification_source: string;
  evaluator_org: string | null;
  evaluated_at: string;
  contamination_window: 'prospective' | 'retrospective' | 'unknown';
  latency_sec_median: number | null;
  cost_per_task_usd: number | null;
  protocol_reasoning_effort: string | null;
  protocol_thinking_enabled: boolean | null;
  protocol_scaffold_type: string | null;
  ece: number | null;
  brier_score: number | null;
  error_detection_auroc: number | null;
  overconfident_p1_pct: number | null;
  option_rotation_flip_pct: number | null;
  referral_20pct_error_capture_pct: number | null;
}

export interface DossierFailureModeRow {
  model_id: string;
  model_name: string;
  failure_class: string;
  rate_pct: number;
  sample_size_n: number;
  source_url: string;
}

export interface DossierPayload {
  psychometrics: PsychometricBenchDiag | null;
  scores: DossierScoreRow[];
  failureModes: DossierFailureModeRow[];
  claimsVsReplications: ClaimVsReplicationItemV3[];
}

function parseCsvLine(line: string): string[] {
  const out: string[] = [];
  let cur = '';
  let inQuotes = false;
  for (let i = 0; i < line.length; i += 1) {
    const ch = line[i];
    if (ch === '"') {
      if (inQuotes && line[i + 1] === '"') {
        cur += '"';
        i += 1;
      } else {
        inQuotes = !inQuotes;
      }
    } else if (ch === ',' && !inQuotes) {
      out.push(cur);
      cur = '';
    } else {
      cur += ch;
    }
  }
  out.push(cur);
  return out;
}

function parseCsv(text: string): Array<Record<string, string>> {
  const lines = text.trim().split(/\r?\n/);
  if (lines.length < 2) return [];
  const headers = parseCsvLine(lines[0]);
  const rows: Array<Record<string, string>> = [];
  for (let i = 1; i < lines.length; i += 1) {
    if (!lines[i].trim()) continue;
    const vals = parseCsvLine(lines[i]);
    const rec: Record<string, string> = {};
    for (let j = 0; j < headers.length; j += 1) {
      rec[headers[j]] = vals[j] ?? '';
    }
    rows.push(rec);
  }
  return rows;
}

const optNum = (v: string | undefined): number | null => {
  if (v === undefined || v === '') return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
};

const optBool = (v: string | undefined): boolean | null => {
  if (v === undefined || v === '') return null;
  return v.toLowerCase() === 'true';
};

interface CachedV3Store {
  psychometricsBySlug: Map<string, PsychometricBenchDiag>;
  modelsById: Map<
    string,
    {
      model_name: string;
      provider: string;
      model_paradigm: ModelParadigm;
      open_weight: boolean;
      output_tokens_free: boolean;
    }
  >;
  scoresBySlug: Map<string, DossierScoreRow[]>;
  failuresBySlug: Map<string, DossierFailureModeRow[]>;
  claimsBySlug: Map<string, ClaimVsReplicationItemV3[]>;
}

let cachedStore: CachedV3Store | null = null;

function loadStore(): CachedV3Store {
  if (cachedStore) return cachedStore;

  const psyRaw = psychometricsRaw as unknown as {
    benchmarks: PsychometricBenchDiag[];
  };
  const psychometricsBySlug = new Map<string, PsychometricBenchDiag>();
  for (const b of psyRaw.benchmarks) {
    psychometricsBySlug.set(b.benchmark_slug, b);
  }

  const modelsCsv = parseCsv(dimModelsCsvRaw);
  const modelsById = new Map<
    string,
    {
      model_name: string;
      provider: string;
      model_paradigm: ModelParadigm;
      open_weight: boolean;
      output_tokens_free: boolean;
    }
  >();
  for (const r of modelsCsv) {
    const paradigm = (r.model_paradigm || 'generative_llm') as ModelParadigm;
    modelsById.set(r.model_id, {
      model_name: r.model_name || r.model_id,
      provider: r.provider || '',
      model_paradigm: paradigm,
      open_weight: r.open_weight.toLowerCase() === 'true',
      output_tokens_free: r.output_tokens_free.toLowerCase() === 'true',
    });
  }

  const scoresCsv = parseCsv(factScoresCsvRaw);
  const scoresBySlug = new Map<string, DossierScoreRow[]>();
  for (const r of scoresCsv) {
    const slug = r.benchmark_slug;
    const mInfo = modelsById.get(r.model_id);
    const row: DossierScoreRow = {
      model_id: r.model_id,
      model_name: mInfo?.model_name ?? r.model_id,
      provider: mInfo?.provider ?? '',
      model_paradigm: mInfo?.model_paradigm ?? 'generative_llm',
      open_weight: mInfo?.open_weight ?? false,
      output_tokens_free: mInfo?.output_tokens_free ?? false,
      raw_score: Number(r.raw_score),
      length_adjusted_score: optNum(r.length_adjusted_score),
      ci_applicability: r.ci_applicability || 'non_binomial_metric_excluded',
      wilson_ci_low: optNum(r.wilson_ci_low),
      wilson_ci_high: optNum(r.wilson_ci_high),
      sample_size_n: optNum(r.sample_size_n),
      n_runs: Number(r.n_runs || 1),
      pass_at_1: optNum(r.pass_at_1),
      pass_k_reliability: optNum(r.pass_k_reliability),
      pass_k_value: optNum(r.pass_k_value),
      evidence_tier: (r.evidence_tier || null) as DossierScoreRow['evidence_tier'],
      verification_source: r.verification_source || 'independent_replication',
      evaluator_org: r.evaluator_org || null,
      evaluated_at: r.evaluated_at || '',
      contamination_window: (r.contamination_window || 'unknown') as DossierScoreRow['contamination_window'],
      latency_sec_median: optNum(r.latency_sec_median),
      cost_per_task_usd: optNum(r.cost_per_task_usd),
      protocol_reasoning_effort: r.protocol_reasoning_effort || null,
      protocol_thinking_enabled: optBool(r.protocol_thinking_enabled),
      protocol_scaffold_type: r.protocol_scaffold_type || null,
      ece: optNum(r.ece),
      brier_score: optNum(r.brier_score),
      error_detection_auroc: optNum(r.error_detection_auroc),
      overconfident_p1_pct: optNum(r.overconfident_p1_pct),
      option_rotation_flip_pct: optNum(r.option_rotation_flip_pct),
      referral_20pct_error_capture_pct: optNum(r.referral_20pct_error_capture_pct),
    };
    const arr = scoresBySlug.get(slug) ?? [];
    arr.push(row);
    scoresBySlug.set(slug, arr);
  }
  for (const [, arr] of scoresBySlug) {
    arr.sort((a, b) => b.raw_score - a.raw_score || a.model_name.localeCompare(b.model_name));
  }

  const failuresCsv = parseCsv(factFailureModesCsvRaw);
  const failuresBySlug = new Map<string, DossierFailureModeRow[]>();
  for (const r of failuresCsv) {
    const slug = r.benchmark_slug;
    const mInfo = modelsById.get(r.model_id);
    const arr = failuresBySlug.get(slug) ?? [];
    arr.push({
      model_id: r.model_id,
      model_name: mInfo?.model_name ?? r.model_id,
      failure_class: r.failure_class,
      rate_pct: Number(r.rate_pct),
      sample_size_n: Number(r.sample_size_n),
      source_url: r.source_url,
    });
    failuresBySlug.set(slug, arr);
  }

  const claimsRaw = claimsVsReplicationsRaw as unknown as {
    records: ClaimVsReplicationItemV3[];
  };
  const claimsBySlug = new Map<string, ClaimVsReplicationItemV3[]>();
  for (const c of claimsRaw.records) {
    const arr = claimsBySlug.get(c.benchmark_slug) ?? [];
    arr.push(c);
    claimsBySlug.set(c.benchmark_slug, arr);
  }

  cachedStore = {
    psychometricsBySlug,
    modelsById,
    scoresBySlug,
    failuresBySlug,
    claimsBySlug,
  };
  return cachedStore;
}

export function getDossierPayload(slug: string): DossierPayload {
  const store = loadStore();
  return {
    psychometrics: store.psychometricsBySlug.get(slug) ?? null,
    scores: store.scoresBySlug.get(slug) ?? [],
    failureModes: store.failuresBySlug.get(slug) ?? [],
    claimsVsReplications: store.claimsBySlug.get(slug) ?? [],
  };
}
