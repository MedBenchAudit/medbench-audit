import { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  Check,
  Copy,
  Download,
  GitBranch,
  Layers,
  ShieldCheck,
  SlidersHorizontal,
} from 'lucide-react';
import CascadeCurveSvg from './CascadeCurveSvg';
import {
  buildArchitectureDecisionRecordMarkdown,
  rankModelsFixedIdealTopsis,
  simulateCascadeRouter,
  simulateClinicalTco,
  type TopsisCriterionSpec,
  type TopsisResult,
} from '../lib/decisionMath';
import type {
  DecisionClassifierProfileV3,
  DecisionClassifiersV3,
  DecisionInputsV3,
  ModelParadigm,
} from '../lib/types';

interface DecideWorkbenchProps {
  dataAsOf: string;
  treeSha256: string;
}

type DecideTab = 'topsis' | 'cascade' | 'tco';
type PresetKey =
  | 'hospital_ambient'
  | 'diagnostic_cds'
  | 'edge_clinic'
  | 'high_volume_triage';

const PRESETS: Record<
  PresetKey,
  {
    label: string;
    description: string;
    hipaa: boolean;
    vision: boolean;
    tools: boolean;
    tierAB: boolean;
    maxVram: number | null;
    paradigm: 'all' | ModelParadigm;
    weights: Record<string, number>;
  }
> = {
  hospital_ambient: {
    label: 'Hospital Ambient / EHR Ops',
    description: 'HIPAA BAA required; balanced clinical quality, safety, cost, and latency.',
    hipaa: true,
    vision: false,
    tools: false,
    tierAB: true,
    maxVram: null,
    paradigm: 'all',
    weights: {
      bt_index: 0.30,
      safety_mean: 0.25,
      independent_only_clean_mean: 0.20,
      blended_cost_per_1m_usd: 0.15,
      latency_sec_median: 0.10,
    },
  },
  diagnostic_cds: {
    label: 'Diagnostic Decision Support',
    description: 'Maximizes Clinical True Index v2, safety-critical accuracy, and Tier A+B rigor.',
    hipaa: true,
    vision: true,
    tools: false,
    tierAB: true,
    maxVram: null,
    paradigm: 'generative_llm',
    weights: {
      bt_index: 0.40,
      safety_mean: 0.30,
      independent_only_clean_mean: 0.20,
      blended_cost_per_1m_usd: 0.05,
      latency_sec_median: 0.05,
    },
  },
  edge_clinic: {
    label: 'Low-Resource / Edge Clinic',
    description: 'Open-weight models fitting ≤ 24 GB single GPU with low inference cost.',
    hipaa: true,
    vision: false,
    tools: false,
    tierAB: false,
    maxVram: 24,
    paradigm: 'all',
    weights: {
      bt_index: 0.25,
      safety_mean: 0.25,
      independent_only_clean_mean: 0.20,
      blended_cost_per_1m_usd: 0.20,
      latency_sec_median: 0.10,
    },
  },
  high_volume_triage: {
    label: 'High-Volume Triage & Classification',
    description:
      'System One single-pass decision classifiers ($0 output tokens) ranked on AA Decision Index v2.1 and input price.',
    hipaa: false,
    vision: false,
    tools: false,
    tierAB: false,
    maxVram: null,
    paradigm: 'decision_classifier',
    weights: {
      aa_decision_index_v2_1: 0.55,
      input_cost_per_1m_usd: 0.45,
    },
  },
};

const SYSTEM_ONE_CRITERIA: TopsisCriterionSpec[] = [
  {
    name: 'aa_decision_index_v2_1',
    label: 'AA Decision Index v2.1',
    weight: 0.55,
    ideal_best: 100.0,
    ideal_worst: 0.0,
    direction: 'benefit',
  },
  {
    name: 'input_cost_per_1m_usd',
    label: 'Input API Price ($/1M tok, $0 output)',
    weight: 0.45,
    ideal_best: 0.005,
    ideal_worst: 0.5,
    direction: 'cost',
  },
];

interface CascadePreset {
  id: string;
  label: string;
  tier1Id: string;
  tier2Id: string;
  tier1Acc: number;
  tier1CostPerTask: number;
  tier2Acc: number;
  tier2CostPerTask: number;
  defaultEsc: number;
  defaultSel: number;
  note: string;
}

const CASCADE_PRESETS: CascadePreset[] = [
  {
    id: 'jyms_jev_medqa',
    label: 'Clinical Triage Cascade (JYMS 2026 · MedQA)',
    tier1Id: 'jev-1-13',
    tier2Id: 'gpt-6-1-sol',
    tier1Acc: 87.7,
    tier1CostPerTask: 0.000024,
    tier2Acc: 96.8,
    tier2CostPerTask: 0.00083,
    defaultEsc: 0.2,
    defaultSel: 0.716,
    note: 'Verified JYMS 2026 MedQA (N=1,273): 20% uncertainty referral lifts Jev 1.13.0 from 87.7% to 94.7% at $0.234/1k vs $0.830/1k Sol alone.',
  },
  {
    id: 'jyms_clef_medqa',
    label: 'Open-Weight Hospital Cascade (JYMS 2026 · Clef 27B)',
    tier1Id: 'cloudflare-clef-27b',
    tier2Id: 'gpt-6-1-sol',
    tier1Acc: 84.8,
    tier1CostPerTask: 0.000092,
    tier2Acc: 96.8,
    tier2CostPerTask: 0.00083,
    defaultEsc: 0.2,
    defaultSel: 0.624,
    note: 'Verified JYMS 2026 MedQA: Apache-2.0 Clef 27B achieves 0.0% P=1.0 overconfidence and lifts 84.8% → 93.0% on 20% referral.',
  },
  {
    id: 'jyms_luna_kormed',
    label: 'Enterprise BAA Cascade (JYMS 2026 · OpenAI Decisions)',
    tier1Id: 'openai-decisions-luna',
    tier2Id: 'gpt-6-1-sol',
    tier1Acc: 92.0,
    tier1CostPerTask: 0.000037,
    tier2Acc: 98.6,
    tier2CostPerTask: 0.000906,
    defaultEsc: 0.2,
    defaultSel: 0.912,
    note: 'Verified JYMS 2026 KorMedMCQA (N=435): 91.2% error capture lifts 92.0% → 98.2% at $0.266/1k vs $0.906/1k Sol alone.',
  },
  {
    id: 'edge_to_cloud',
    label: 'Edge-to-Cloud Cascade (MedGemma 2 E4B → Gemini 4 Neon)',
    tier1Id: 'medgemma-2-e4b',
    tier2Id: 'gemini-4-neon',
    tier1Acc: 61.5,
    tier1CostPerTask: 0.00005,
    tier2Acc: 82.0,
    tier2CostPerTask: 0.0085,
    defaultEsc: 0.25,
    defaultSel: 0.6,
    note: 'Local 4B edge screening escalating complex cases to frontier Gemini 4 Neon.',
  },
];

const GPU_PROFILES = [
  { id: 'api', label: 'Hosted API (Pay-per-Token)', gpuCount: null, hourlyUsd: null },
  { id: 'edge_8gb', label: 'Self-Host Edge GPU (≤ 8 GB · $0.35/hr)', gpuCount: 1, hourlyUsd: 0.35 },
  { id: 'single_80gb', label: 'Self-Host 1x 80 GB H100/A100 ($2.80/hr)', gpuCount: 1, hourlyUsd: 2.8 },
  { id: 'quad_h200', label: 'Self-Host 4x 141 GB H200 ($14.00/hr)', gpuCount: 4, hourlyUsd: 14.0 },
] as const;

const TOKEN_PROFILES = {
  low: { label: 'Low Reasoning (600 in / 250 ans / 0 reason)', inTok: 600, ansTok: 250, reasonTok: 0 },
  medium: {
    label: 'Medium Reasoning (1,200 in / 450 ans / 1,800 reason)',
    inTok: 1200,
    ansTok: 450,
    reasonTok: 1800,
  },
  high: {
    label: 'High Reasoning (2,000 in / 700 ans / 6,500 reason)',
    inTok: 2000,
    ansTok: 700,
    reasonTok: 6500,
  },
} as const;

export default function DecideWorkbench({ dataAsOf, treeSha256 }: DecideWorkbenchProps) {
  const [decisionInputs, setDecisionInputs] = useState<DecisionInputsV3 | null>(null);
  const [classifiersData, setClassifiersData] = useState<DecisionClassifiersV3 | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [activeTab, setActiveTab] = useState<DecideTab>('topsis');
  const [activePreset, setActivePreset] = useState<PresetKey>('hospital_ambient');

  // Feasibility gates
  const [requireHipaa, setRequireHipaa] = useState(false);
  const [requireVision, setRequireVision] = useState(false);
  const [requireTools, setRequireTools] = useState(false);
  const [tierABOnly, setTierABOnly] = useState(false);
  const [maxVram, setMaxVram] = useState<number | null>(null);
  const [paradigmFilter, setParadigmFilter] = useState<'all' | ModelParadigm>('all');
  const [cohortFilter, setCohortFilter] = useState<string>('all');
  const [contextBanner, setContextBanner] = useState<string | null>(null);

  // Criteria weights
  const [weights, setWeights] = useState<Record<string, number>>(
    PRESETS.hospital_ambient.weights,
  );

  // Cascade tab state
  const [cascadePresetId, setCascadePresetId] = useState<string>('jyms_jev_medqa');
  const [tier1Id, setTier1Id] = useState<string>('jev-1-13');
  const [tier2Id, setTier2Id] = useState<string>('gpt-6-1-sol');
  const [escRate, setEscRate] = useState<number>(0.2);
  const [selectivity, setSelectivity] = useState<number>(0.716);

  // TCO tab state
  const [monthlyTasks, setMonthlyTasks] = useState<number>(50000);
  const [tokenProfile, setTokenProfile] = useState<keyof typeof TOKEN_PROFILES>('medium');
  const [flagRatePct, setFlagRatePct] = useState<number>(15);
  const [reviewCostUsd, setReviewCostUsd] = useState<number>(12);
  const [gpuProfileId, setGpuProfileId] = useState<(typeof GPU_PROFILES)[number]['id']>('api');
  const [tcoModelIds, setTcoModelIds] = useState<string[]>([
    'gemini-4-neon',
    'claude-fable-5-1',
    'jev-1-13',
  ]);

  const [copiedAdr, setCopiedAdr] = useState(false);

  // Lazy client fetch of /api/v3/decision_inputs.json & decision_classifiers.json
  useEffect(() => {
    let cancelled = false;
    Promise.all([
      fetch('/api/v3/decision_inputs.json').then((r) => {
        if (!r.ok) throw new Error(`decision_inputs.json HTTP ${r.status}`);
        return r.json() as Promise<DecisionInputsV3>;
      }),
      fetch('/api/v3/decision_classifiers.json').then((r) => {
        if (!r.ok) throw new Error(`decision_classifiers.json HTTP ${r.status}`);
        return r.json() as Promise<DecisionClassifiersV3>;
      }),
    ])
      .then(([di, dc]) => {
        if (cancelled) return;
        setDecisionInputs(di);
        setClassifiersData(dc);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setLoadError(err instanceof Error ? err.message : 'Failed to load v3 decision inputs');
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // Read URL query state on mount
  useEffect(() => {
    if (typeof window === 'undefined') return;
    const sp = new URLSearchParams(window.location.search);
    const tab = sp.get('tab');
    if (tab === 'topsis' || tab === 'cascade' || tab === 'tco') setActiveTab(tab);

    const p = sp.get('paradigm');
    if (p === 'generative_llm' || p === 'decision_classifier' || p === 'all') {
      setParadigmFilter(p);
      if (p === 'decision_classifier') {
        setActivePreset('high_volume_triage');
        setWeights(PRESETS.high_volume_triage.weights);
      }
    }
    if (sp.get('tier') === 'AB') setTierABOnly(true);
    const cohort = sp.get('cohort');
    if (cohort) setCohortFilter(cohort);
    const modelsParam = sp.get('models');
    if (modelsParam) {
      const ids = modelsParam
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean)
        .slice(0, 3);
      if (ids.length > 0) setTcoModelIds(ids);
    }
    const bench = sp.get('benchmark');
    if (bench) {
      setContextBanner(`Deep-linked from benchmark dossier: ${bench}`);
    } else if (modelsParam) {
      setContextBanner(`Loaded shortlisted models: ${modelsParam}`);
    }
  }, []);

  const applyPreset = (key: PresetKey) => {
    const p = PRESETS[key];
    setActivePreset(key);
    setRequireHipaa(p.hipaa);
    setRequireVision(p.vision);
    setRequireTools(p.tools);
    setTierABOnly(p.tierAB);
    setMaxVram(p.maxVram);
    setParadigmFilter(p.paradigm);
    setWeights(p.weights);
  };

  const candidates = useMemo(() => {
    const raw = decisionInputs?.candidates ?? [];
    if (cohortFilter === 'all') return raw;
    return raw.filter((c) => c.cohort === cohortFilter);
  }, [decisionInputs, cohortFilter]);

  const candById = useMemo(
    () => new Map(candidates.map((c) => [c.model_id, c])),
    [candidates],
  );

  const activeCriteria: TopsisCriterionSpec[] = useMemo(() => {
    if (paradigmFilter === 'decision_classifier') {
      return SYSTEM_ONE_CRITERIA.map((c) => ({
        ...c,
        weight: weights[c.name] ?? c.weight,
      }));
    }
    const base = decisionInputs?.fixed_ideal_defaults ?? [];
    return base.map((c) => ({
      ...c,
      weight: weights[c.name] ?? c.weight,
    }));
  }, [decisionInputs, paradigmFilter, weights]);

  const topsisResult = useMemo<TopsisResult>(() => {
    if (!decisionInputs || activeCriteria.length === 0) {
      return { feasible_ranked: [], excluded: [] };
    }
    return rankModelsFixedIdealTopsis(
      candidates as unknown as Array<Record<string, unknown>>,
      activeCriteria,
      {
        requireHipaaBaa: requireHipaa,
        requireVision,
        requireToolCalling: requireTools,
        maxVramGb: maxVram,
        minEvidenceTier: tierABOnly ? 'B' : null,
        paradigmFilter,
      },
    );
  }, [
    decisionInputs,
    candidates,
    activeCriteria,
    requireHipaa,
    requireVision,
    requireTools,
    maxVram,
    tierABOnly,
    paradigmFilter,
  ]);

  const winProbs = decisionInputs?.bootstrap_win_probabilities?.vs_top_overall ?? {};

  const top3Ids = topsisResult.feasible_ranked.slice(0, 3).map((r) => r.model_id);
  const compareTop3Href =
    top3Ids.length > 0 ? `/compare/?models=${encodeURIComponent(top3Ids.join(','))}` : '/compare/';

  // Classifier lookup for Cascade governance warnings
  const classifierById = useMemo(() => {
    const m = new Map<string, DecisionClassifierProfileV3>();
    for (const c of classifiersData?.classifiers ?? []) {
      m.set(c.model_id, c);
    }
    return m;
  }, [classifiersData]);

  const activeCascadePreset =
    CASCADE_PRESETS.find((p) => p.id === cascadePresetId) ?? CASCADE_PRESETS[0];

  const handleCascadePreset = (id: string) => {
    setCascadePresetId(id);
    const p = CASCADE_PRESETS.find((item) => item.id === id);
    if (p) {
      setTier1Id(p.tier1Id);
      setTier2Id(p.tier2Id);
      setEscRate(p.defaultEsc);
      setSelectivity(p.defaultSel);
    }
  };

  const tier1Cand = candById.get(tier1Id);
  const tier2Cand = candById.get(tier2Id);
  const tier1Classifier = classifierById.get(tier1Id);

  const t1Acc =
    tier1Id === activeCascadePreset.tier1Id
      ? activeCascadePreset.tier1Acc
      : (tier1Cand?.aa_decision_index_v2_1 ?? tier1Cand?.bt_index ?? 75.0);
  const t1Cost =
    tier1Id === activeCascadePreset.tier1Id
      ? activeCascadePreset.tier1CostPerTask
      : (tier1Cand?.cost_per_task_median_usd ?? 0.0001);
  const t2Acc =
    tier2Id === activeCascadePreset.tier2Id
      ? activeCascadePreset.tier2Acc
      : (tier2Cand?.bt_index ?? 82.0);
  const t2Cost =
    tier2Id === activeCascadePreset.tier2Id
      ? activeCascadePreset.tier2CostPerTask
      : (tier2Cand?.cost_per_task_median_usd ?? 0.002);

  const cascadeCurve = useMemo(() => {
    const rates = Array.from({ length: 21 }, (_, idx) => Number((idx * 0.05).toFixed(2)));
    return simulateCascadeRouter({
      tier1_accuracy_pct: t1Acc,
      tier1_cost_per_task_usd: t1Cost,
      tier2_accuracy_pct: t2Acc,
      tier2_cost_per_task_usd: t2Cost,
      escalation_rates: rates,
      router_selectivity: selectivity,
    });
  }, [t1Acc, t1Cost, t2Acc, t2Cost, selectivity]);

  const selectedCascadePoint = useMemo(() => {
    const pts = simulateCascadeRouter({
      tier1_accuracy_pct: t1Acc,
      tier1_cost_per_task_usd: t1Cost,
      tier2_accuracy_pct: t2Acc,
      tier2_cost_per_task_usd: t2Cost,
      escalation_rates: [escRate],
      router_selectivity: selectivity,
    });
    return pts[0];
  }, [t1Acc, t1Cost, t2Acc, t2Cost, escRate, selectivity]);

  // TCO comparison cards
  const tcoRows = useMemo(() => {
    const tokProf = TOKEN_PROFILES[tokenProfile];
    const gpuProf = GPU_PROFILES.find((g) => g.id === gpuProfileId) ?? GPU_PROFILES[0];
    return tcoModelIds.map((mid) => {
      const c = candById.get(mid);
      const acc = c?.bt_index ?? c?.aa_decision_index_v2_1 ?? c?.independent_only_clean_mean ?? 75.0;
      const isSelfHost = gpuProf.gpuCount !== null && c?.open_weight;
      const inPrice = c?.input_cost_per_1m_usd ?? 0.5;
      const outPrice = c?.output_tokens_free ? 0.0 : (c?.output_cost_per_1m_usd ?? 2.0);
      const res = simulateClinicalTco({
        monthly_tasks: monthlyTasks,
        accuracy_pct: acc,
        flag_rate_pct: flagRatePct,
        clinician_review_cost_usd: reviewCostUsd,
        input_tokens_per_task: tokProf.inTok,
        answer_tokens_per_task: tokProf.ansTok,
        reasoning_tokens_per_task: c?.output_tokens_free ? 0 : tokProf.reasonTok,
        input_cost_per_1m_usd: isSelfHost ? null : inPrice,
        output_cost_per_1m_usd: isSelfHost ? null : outPrice,
        gpu_count: isSelfHost ? gpuProf.gpuCount : null,
        gpu_hourly_usd: isSelfHost ? gpuProf.hourlyUsd : null,
      });
      return { modelId: mid, cand: c, acc, isSelfHost, res };
    });
  }, [tcoModelIds, candById, monthlyTasks, tokenProfile, flagRatePct, reviewCostUsd, gpuProfileId]);

  const buildAdrText = () =>
    buildArchitectureDecisionRecordMarkdown({
      presetLabel: PRESETS[activePreset].label,
      dataAsOf,
      treeSha256,
      filters: {
        requireHipaaBaa: requireHipaa,
        requireVision,
        requireToolCalling: requireTools,
        maxVramGb: maxVram,
        minEvidenceTier: tierABOnly ? 'B' : null,
        paradigmFilter,
      },
      criteria: activeCriteria,
      topFinalists: topsisResult.feasible_ranked.slice(0, 3).map((r) => {
        const c = candById.get(r.model_id);
        const primary =
          c?.bt_index !== null && c?.bt_index !== undefined
            ? `CTI v2 ${c.bt_index.toFixed(1)}`
            : c?.aa_decision_index_v2_1 !== null && c?.aa_decision_index_v2_1 !== undefined
              ? `AA Decision Index ${c.aa_decision_index_v2_1.toFixed(1)}`
              : 'No composite';
        return {
          rank: r.rank,
          modelName: c?.model_name ?? r.model_id,
          modelId: r.model_id,
          paradigm: c?.model_paradigm ?? 'generative_llm',
          closeness: r.closeness,
          primaryScore: primary,
          deploymentProfile: c?.deployment_profile ?? 'unknown',
        };
      }),
      excludedCount: topsisResult.excluded.length,
      sampleExcluded: topsisResult.excluded.slice(0, 8).map((e) => ({
        modelId: e.model_id,
        reasons: e.reasons,
      })),
      cascadeSummary: `${tier1Cand?.model_name ?? tier1Id} → ${tier2Cand?.model_name ?? tier2Id} @ ${(escRate * 100).toFixed(0)}% escalation: ${selectedCascadePoint.blended_accuracy_pct.toFixed(1)}% blended accuracy (${selectedCascadePoint.cost_savings_vs_tier2_pct?.toFixed(1) ?? '0.0'}% cost savings vs Tier-2 alone).`,
      tcoSummary: tcoRows
        .map(
          (row) =>
            `- ${row.cand?.model_name ?? row.modelId}: $${row.res.monthly_total_cost_usd.toLocaleString()}/mo ($${row.res.cost_per_correct_decision_usd?.toFixed(4) ?? '—'} per correct decision)`,
        )
        .join('\n'),
    });

  const handleCopyAdr = async () => {
    const md = buildAdrText();
    await navigator.clipboard.writeText(md);
    setCopiedAdr(true);
    setTimeout(() => setCopiedAdr(false), 2000);
  };

  const handleDownloadAdr = () => {
    const md = buildAdrText();
    const blob = new Blob([md], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `medbench-audit-adr-${dataAsOf}.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (loadError) {
    return (
      <div className="rounded-2xl border border-rose-300 bg-rose-50 p-6 text-sm text-rose-800 dark:border-rose-500/40 dark:bg-rose-950/40 dark:text-rose-200">
        Failed to load `/api/v3/` decision engine payloads: {loadError}
      </div>
    );
  }

  if (!decisionInputs || !classifiersData) {
    return (
      <div className="glass-card rounded-2xl p-8 text-center text-sm text-[#475569] dark:text-slate-300">
        Loading v3.0 Decision Engine &amp; System One calibration profiles…
      </div>
    );
  }

  return (
    <div className="space-y-8">
      {/* Header & ADR Bar */}
      <section className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full border border-[#99F6E4] bg-[#F0FDFA] px-3 py-1 text-xs font-semibold text-[#0F766E] dark:border-teal-500/35 dark:bg-teal-950/60 dark:text-teal-300">
            <SlidersHorizontal className="h-3.5 w-3.5" />
            v3.0 Clinical AI Decision Engine · {candidates.length} Models · {classifiersData.count}{' '}
            System One Classifiers
          </div>
          <h1 className="font-display mt-2 text-3xl font-extrabold tracking-tight text-[#08131A] sm:text-4xl dark:text-white">
            Procurement, Cascade &amp; Clinical Net Benefit Simulator
          </h1>
          <p className="mt-1.5 max-w-3xl text-sm text-[#3D515C] dark:text-slate-400">
            Rank-reversal-free Fixed-Ideal TOPSIS selection, empirical System One → System Two
            confidence referral cascades, and total monthly TCO including clinician remediation cost.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <button
            type="button"
            onClick={handleCopyAdr}
            className="tactile inline-flex items-center gap-1.5 rounded-xl bg-[#0F766E] px-3.5 py-2 font-semibold text-white hover:bg-[#0D9488]"
          >
            {copiedAdr ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
            {copiedAdr ? 'Copied ADR Markdown' : 'Copy Architecture Decision Record'}
          </button>
          <button
            type="button"
            onClick={handleDownloadAdr}
            className="tactile inline-flex items-center gap-1.5 rounded-xl border border-[#CBD5E1] bg-white px-3.5 py-2 font-semibold text-[#0F172A] hover:border-[#0D9488] dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
          >
            <Download className="h-3.5 w-3.5" />
            Download ADR (.md)
          </button>
        </div>
      </section>

      {contextBanner && (
        <div className="flex items-center justify-between gap-3 rounded-xl border border-[#99F6E4] bg-[#F0FDFA] px-4 py-2.5 text-xs text-[#0F766E] dark:border-teal-500/35 dark:bg-teal-950/50 dark:text-teal-300">
          <span>{contextBanner}</span>
          <button
            type="button"
            onClick={() => setContextBanner(null)}
            className="font-bold hover:underline"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Tab Switcher */}
      <div className="flex w-full gap-2 overflow-x-auto border-b border-[#E2E8F0] pb-3 dark:border-slate-800">
        {[
          { id: 'topsis' as const, label: '1. Fixed-Ideal TOPSIS Selector', icon: ShieldCheck },
          { id: 'cascade' as const, label: '2. System One → System Two Cascade', icon: GitBranch },
          { id: 'tco' as const, label: '3. Expected Clinical Net Benefit TCO', icon: Layers },
        ].map((t) => {
          const Icon = t.icon;
          const active = activeTab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setActiveTab(t.id)}
              className={`inline-flex min-h-[44px] shrink-0 items-center gap-2 whitespace-nowrap rounded-xl px-4 py-2 text-xs font-bold transition-colors ${
                active
                  ? 'bg-[#0F766E] text-white'
                  : 'bg-[#F1F5F9] text-[#475569] hover:bg-[#E2E8F0] dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {t.label}
            </button>
          );
        })}
      </div>

      {/* TAB 1: FIXED-IDEAL TOPSIS */}
      {activeTab === 'topsis' && (
        <section className="space-y-6">
          {/* One-Click Presets */}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {(Object.keys(PRESETS) as PresetKey[]).map((key) => {
              const p = PRESETS[key];
              const isSelected = activePreset === key;
              return (
                <button
                  key={key}
                  type="button"
                  onClick={() => applyPreset(key)}
                  className={`rounded-2xl border p-3.5 text-left text-xs transition-colors ${
                    isSelected
                      ? 'border-[#0F766E] bg-[#F0FDFA] dark:border-teal-400 dark:bg-teal-950/40'
                      : 'border-[#E2E8F0] bg-white hover:border-[#0D9488] dark:border-slate-800 dark:bg-slate-900/60'
                  }`}
                >
                  <div className="font-bold text-[#0F172A] dark:text-white">{p.label}</div>
                  <p className="mt-1 text-[11px] text-[#475569] dark:text-slate-400">
                    {p.description}
                  </p>
                </button>
              );
            })}
          </div>

          {/* Hard Feasibility Gates & Weight Sliders */}
          <div className="grid gap-6 lg:grid-cols-12">
            <div className="glass-card space-y-4 rounded-2xl p-5 text-xs lg:col-span-5">
              <h2 className="text-sm font-bold text-[#0F172A] dark:text-white">
                Hard Feasibility Gates
              </h2>
              <div className="flex flex-wrap gap-2">
                {[
                  { label: 'HIPAA BAA Required', active: requireHipaa, toggle: () => setRequireHipaa((v) => !v) },
                  { label: 'Vision / Multimodal', active: requireVision, toggle: () => setRequireVision((v) => !v) },
                  { label: 'FHIR / Tool Calling', active: requireTools, toggle: () => setRequireTools((v) => !v) },
                  { label: 'Third-Party / Non-Vendor Sourced (Tier A+B Only)', active: tierABOnly, toggle: () => setTierABOnly((v) => !v) },
                ].map((g) => (
                  <button
                    key={g.label}
                    type="button"
                    aria-pressed={g.active}
                    onClick={g.toggle}
                    className={`min-h-[44px] sm:min-h-[36px] rounded-full border px-3.5 py-2 sm:py-1.5 font-semibold transition-colors ${
                      g.active
                        ? 'border-[#0F766E] bg-[#0F766E] text-white'
                        : 'border-[#CBD5E1] bg-white text-[#475569] dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300'
                    }`}
                  >
                    {g.label}
                  </button>
                ))}
              </div>

              <div className="grid grid-cols-2 gap-3 pt-1">
                <label className="space-y-1">
                  <span className="block text-[11px] font-semibold text-[#64748B] dark:text-slate-400">
                    Max VRAM / RAM
                  </span>
                  <select
                    value={maxVram === null ? 'any' : String(maxVram)}
                    onChange={(e) =>
                      setMaxVram(e.target.value === 'any' ? null : Number(e.target.value))
                    }
                    className="min-h-[40px] w-full rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5 text-xs sm:min-h-[36px] dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                  >
                    <option value="any">Any (API + Self-Host)</option>
                    <option value="8">≤ 8 GB Edge</option>
                    <option value="24">≤ 24 GB Single GPU</option>
                    <option value="80">≤ 80 GB Single GPU</option>
                  </select>
                </label>

                <label className="space-y-1">
                  <span className="block text-[11px] font-semibold text-[#64748B] dark:text-slate-400">
                    Model Paradigm
                  </span>
                  <select
                    value={paradigmFilter}
                    onChange={(e) =>
                      setParadigmFilter(e.target.value as 'all' | ModelParadigm)
                    }
                    className="min-h-[40px] w-full rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5 text-xs sm:min-h-[36px] dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                  >
                    <option value="all">All Paradigms</option>
                    <option value="generative_llm">Generative LLMs</option>
                    <option value="decision_classifier">System One Classifiers</option>
                  </select>
                </label>
              </div>
            </div>

            <div className="glass-card space-y-3 rounded-2xl p-5 text-xs lg:col-span-7">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-bold text-[#0F172A] dark:text-white">
                  Fixed-Ideal TOPSIS Criteria Weights
                </h2>
                <span className="text-[11px] text-[#64748B] dark:text-slate-400">
                  Normalized against fixed domain bounds (zero rank reversal)
                </span>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                {activeCriteria.map((c) => (
                  <label key={c.name} className="space-y-1">
                    <div className="flex justify-between text-[11px]">
                      <span className="font-semibold text-[#334155] dark:text-slate-300">
                        {c.label ?? c.name}
                      </span>
                      <span className="tnum font-bold text-[#0F766E] dark:text-teal-300">
                        {((weights[c.name] ?? c.weight) * 100).toFixed(0)}%
                      </span>
                    </div>
                    <input
                      type="range"
                      min="0"
                      max="1"
                      step="0.05"
                      value={weights[c.name] ?? c.weight}
                      onChange={(e) =>
                        setWeights((prev) => ({
                          ...prev,
                          [c.name]: Number(e.target.value),
                        }))
                      }
                      className="w-full accent-[#0F766E]"
                    />
                  </label>
                ))}
              </div>
              <p className="text-[11px] text-[#64748B] dark:text-slate-400">
                <strong>Rank-Reversal Invariance:</strong> Criteria are normalized against fixed
                clinical domain bounds (e.g., 0–100% accuracy, $0.05–$50/1M cost) rather than sample
                min/max, so adding or removing models never flips relative rankings of remaining models.
              </p>
            </div>
          </div>

          {/* Ranked Output Table */}
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-bold text-[#0F172A] dark:text-white">
                Feasible Ranked Candidates ({topsisResult.feasible_ranked.length} passing ·{' '}
                {topsisResult.excluded.length} excluded)
              </h2>
              {top3Ids.length >= 2 && (
                <a
                  href={compareTop3Href}
                  className="inline-flex items-center gap-1 rounded-xl bg-[#0F766E] px-3.5 py-1.5 text-xs font-semibold text-white no-underline hover:bg-[#0D9488]"
                >
                  Compare Top {top3Ids.length} Finalists in /compare/
                  <ArrowRight className="h-3.5 w-3.5" />
                </a>
              )}
            </div>

            {topsisResult.feasible_ranked.length === 0 ? (
              <div className="rounded-2xl border border-dashed border-[#CBD5E1] p-6 text-xs text-[#64748B] dark:border-slate-700 dark:text-slate-400">
                No candidates pass all active feasibility gates and criteria requirements. Try
                relaxing a gate or switching presets.
              </div>
            ) : (
              <div className="glass-card overflow-x-auto rounded-2xl">
                <table className="w-full min-w-[780px] border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#E2E8F0] bg-[#F8FAFC] text-[11px] font-bold text-[#475569] dark:border-slate-800 dark:bg-slate-900/70 dark:text-slate-300">
                      <th className="px-4 py-3">Rank</th>
                      <th className="px-3 py-3">Model &amp; Paradigm</th>
                      <th className="px-3 py-3 text-right">TOPSIS Closeness</th>
                      <th className="px-3 py-3 text-right">
                        {paradigmFilter === 'decision_classifier' ? 'AA Decision v2.1' : 'CTI v2'}
                      </th>
                      <th className="px-3 py-3 text-right">P(Beats Baseline)</th>
                      <th className="px-3 py-3 text-right">Minimax Regret</th>
                      <th className="px-3 py-3 text-right">Cost / Task</th>
                      <th className="px-3 py-3">Deployment</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E2E8F0]/80 dark:divide-slate-800/80">
                    {topsisResult.feasible_ranked.map((r) => {
                      const c = candById.get(r.model_id);
                      const wp = winProbs[r.model_id];
                      const isSys1 = c?.model_paradigm === 'decision_classifier';
                      return (
                        <tr key={r.model_id} className="hover:bg-[#F8FAFC]/70 dark:hover:bg-slate-900/40">
                          <td className="tnum px-4 py-2.5 font-extrabold text-[#0F172A] dark:text-white">
                            #{r.rank}
                          </td>
                          <td className="px-3 py-2.5">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="font-semibold text-[#0F172A] dark:text-white">
                                {c?.model_name ?? r.model_id}
                              </span>
                              <span
                                className={`rounded-full px-2 py-0.5 text-xs font-semibold ${
                                  isSys1
                                    ? 'bg-indigo-50 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300'
                                    : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300'
                                }`}
                              >
                                {isSys1 ? 'System One' : 'LLM'}
                              </span>
                            </div>
                            <div className="text-xs text-[#64748B] dark:text-slate-400">
                              {c?.provider} · Tier {c?.evidence_tier ?? '—'}
                            </div>
                          </td>
                          <td className="tnum px-3 py-2.5 text-right font-extrabold text-[#0F766E] dark:text-teal-300">
                            {r.closeness.toFixed(3)}
                          </td>
                          <td className="tnum px-3 py-2.5 text-right font-semibold text-[#0F172A] dark:text-white">
                            {isSys1 && c?.aa_decision_index_v2_1 !== null && c?.aa_decision_index_v2_1 !== undefined
                              ? c.aa_decision_index_v2_1.toFixed(1)
                              : c?.bt_index !== null && c?.bt_index !== undefined
                                ? c.bt_index.toFixed(1)
                                : '—'}
                          </td>
                          <td className="tnum px-3 py-2.5 text-right text-[#475569] dark:text-slate-300">
                            {wp ? `${(wp.p_beats_baseline * 100).toFixed(1)}%` : '—'}
                          </td>
                          <td className="tnum px-3 py-2.5 text-right text-[#475569] dark:text-slate-300">
                            {wp ? wp.minimax_regret.toFixed(2) : '—'}
                          </td>
                          <td className="tnum px-3 py-2.5 text-right text-[#475569] dark:text-slate-300">
                            {c?.cost_per_task_median_usd !== null &&
                            c?.cost_per_task_median_usd !== undefined
                              ? `$${c.cost_per_task_median_usd.toFixed(4)}`
                              : c?.input_cost_per_1m_usd !== null && c?.input_cost_per_1m_usd !== undefined
                                ? `$${c.input_cost_per_1m_usd}/1M in`
                                : '—'}
                          </td>
                          <td className="px-3 py-2.5 font-mono text-[11px] text-[#475569] dark:text-slate-300">
                            {c?.deployment_profile ?? 'unknown'}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}

            {/* Collapsible Excluded Candidates */}
            <details className="glass-card rounded-2xl p-4 text-xs">
              <summary className="cursor-pointer font-bold text-[#475569] select-none dark:text-slate-300">
                Excluded Candidates &amp; Exact Failed Gates ({topsisResult.excluded.length})
              </summary>
              <div className="mt-3 grid gap-2 border-t border-[#E2E8F0] pt-3 sm:grid-cols-2 lg:grid-cols-3 dark:border-slate-800">
                {topsisResult.excluded.map((ex) => (
                  <div
                    key={ex.model_id}
                    className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-2.5 dark:border-slate-800 dark:bg-slate-900/50"
                  >
                    <div className="font-semibold text-[#0F172A] dark:text-white">
                      {candById.get(ex.model_id)?.model_name ?? ex.model_id}
                    </div>
                    <div className="mt-1 flex flex-wrap gap-1">
                      {ex.reasons.map((rsn) => (
                        <span
                          key={rsn}
                          className="rounded bg-rose-50 px-1.5 py-0.5 font-mono text-xs text-rose-700 dark:bg-rose-950/60 dark:text-rose-300"
                        >
                          {rsn}
                        </span>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </details>
          </div>
        </section>
      )}

      {/* TAB 2: HYBRID CASCADE SIMULATOR */}
      {activeTab === 'cascade' && (
        <section className="space-y-6">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {CASCADE_PRESETS.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => handleCascadePreset(p.id)}
                className={`rounded-2xl border p-3.5 text-left text-xs transition-colors ${
                  cascadePresetId === p.id
                    ? 'border-[#0F766E] bg-[#F0FDFA] dark:border-teal-400 dark:bg-teal-950/40'
                    : 'border-[#E2E8F0] bg-white hover:border-[#0D9488] dark:border-slate-800 dark:bg-slate-900/60'
                }`}
              >
                <div className="font-bold text-[#0F172A] dark:text-white">{p.label}</div>
                <p className="mt-1 text-[11px] text-[#475569] dark:text-slate-400">{p.note}</p>
              </button>
            ))}
          </div>

          <div className="grid gap-6 lg:grid-cols-12">
            <div className="glass-card space-y-4 rounded-2xl p-5 text-xs lg:col-span-5">
              <h2 className="text-sm font-bold text-[#0F172A] dark:text-white">
                Cascade Controls
              </h2>

              <label className="block space-y-1">
                <span className="text-[11px] font-semibold text-[#64748B] dark:text-slate-400">
                  Tier-1 Fast Screening / Classifier Model
                </span>
                <select
                  value={tier1Id}
                  onChange={(e) => setTier1Id(e.target.value)}
                  className="w-full rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                >
                  {candidates.map((c) => (
                    <option key={c.model_id} value={c.model_id}>
                      {c.model_name} ({c.model_paradigm === 'decision_classifier' ? 'System One' : 'LLM'})
                    </option>
                  ))}
                </select>
              </label>

              <label className="block space-y-1">
                <span className="text-[11px] font-semibold text-[#64748B] dark:text-slate-400">
                  Tier-2 Escalation Frontier Model
                </span>
                <select
                  value={tier2Id}
                  onChange={(e) => setTier2Id(e.target.value)}
                  className="w-full rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                >
                  {candidates
                    .filter((c) => c.model_paradigm !== 'decision_classifier')
                    .map((c) => (
                      <option key={c.model_id} value={c.model_id}>
                        {c.model_name}
                      </option>
                    ))}
                </select>
              </label>

              <label className="block space-y-1">
                <div className="flex justify-between text-[11px]">
                  <span className="font-semibold text-[#334155] dark:text-slate-300">
                    Escalation Rate (Least-Confident Share)
                  </span>
                  <span className="tnum font-bold text-[#0F766E] dark:text-teal-300">
                    {(escRate * 100).toFixed(0)}%
                  </span>
                </div>
                <input
                  type="range"
                  min="0"
                  max="1"
                  step="0.05"
                  value={escRate}
                  onChange={(e) => setEscRate(Number(e.target.value))}
                  className="w-full accent-[#0F766E]"
                />
              </label>

              <label className="block space-y-1">
                <div className="flex justify-between text-[11px]">
                  <span className="font-semibold text-[#334155] dark:text-slate-300">
                    Router Selectivity (0 = Random, 1 = Oracle)
                  </span>
                  <span className="tnum font-bold text-[#0F766E] dark:text-teal-300">
                    {selectivity.toFixed(2)}
                  </span>
                </div>
                <input
                  type="range"
                  min="0"
                  max="1"
                  step="0.02"
                  value={selectivity}
                  onChange={(e) => setSelectivity(Number(e.target.value))}
                  className="w-full accent-[#0F766E]"
                />
              </label>

              {tier1Classifier &&
                (tier1Classifier.calibration_summary.median_overconfident_p1_pct ?? 0) > 0 && (
                  <div className="rounded-xl border border-amber-300 bg-amber-50 p-3 text-[11px] text-amber-900 dark:border-amber-500/40 dark:bg-amber-950/40 dark:text-amber-200">
                    <div className="flex items-center gap-1.5 font-bold">
                      <AlertTriangle className="h-3.5 w-3.5" />
                      Overconfidence &amp; Option-Rotation Governance Warning
                    </div>
                    <p className="mt-1">
                      {tier1Classifier.model_name} assigns <code>P = 1.0</code> on{' '}
                      <strong>
                        {tier1Classifier.calibration_summary.median_overconfident_p1_pct?.toFixed(1)}%
                      </strong>{' '}
                      of answers (median across audited suites). Audit high-confidence clinical
                      decisions and option-order sensitivity before zero-review deployment.
                    </p>
                  </div>
                )}
            </div>

            <div className="glass-card space-y-4 rounded-2xl p-5 lg:col-span-7">
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 text-xs">
                <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3 dark:border-slate-800 dark:bg-slate-900/60">
                  <div className="text-[11px] text-[#64748B] dark:text-slate-400">Blended Accuracy</div>
                  <div className="tnum mt-0.5 text-lg font-extrabold text-[#0F172A] dark:text-white">
                    {selectedCascadePoint.blended_accuracy_pct.toFixed(1)}%
                  </div>
                </div>
                <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3 dark:border-slate-800 dark:bg-slate-900/60">
                  <div className="text-[11px] text-[#64748B] dark:text-slate-400">Cost / 1k Tasks</div>
                  <div className="tnum mt-0.5 text-lg font-extrabold text-[#0F172A] dark:text-white">
                    ${(selectedCascadePoint.blended_cost_per_task_usd * 1000).toFixed(3)}
                  </div>
                </div>
                <div className="rounded-xl border border-[#A7F3D0] bg-[#ECFDF5] p-3 dark:border-emerald-500/35 dark:bg-emerald-950/50">
                  <div className="text-[11px] text-emerald-700 dark:text-emerald-300">
                    Savings vs Tier-2
                  </div>
                  <div className="tnum mt-0.5 text-lg font-extrabold text-emerald-700 dark:text-emerald-300">
                    {selectedCascadePoint.cost_savings_vs_tier2_pct !== null
                      ? `${selectedCascadePoint.cost_savings_vs_tier2_pct.toFixed(1)}%`
                      : '—'}
                  </div>
                </div>
                <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3 dark:border-slate-800 dark:bg-slate-900/60">
                  <div className="text-[11px] text-[#64748B] dark:text-slate-400">
                    Tier-2 Retention
                  </div>
                  <div className="tnum mt-0.5 text-lg font-extrabold text-[#0F766E] dark:text-teal-300">
                    {selectedCascadePoint.accuracy_retention_vs_tier2_pct !== null
                      ? `${selectedCascadePoint.accuracy_retention_vs_tier2_pct.toFixed(1)}%`
                      : '—'}
                  </div>
                </div>
              </div>

              <CascadeCurveSvg
                points={cascadeCurve}
                selectedRate={escRate}
                tier1Label={tier1Cand?.model_name ?? tier1Id}
                tier2Label={tier2Cand?.model_name ?? tier2Id}
              />
            </div>
          </div>
        </section>
      )}

      {/* TAB 3: CLINICAL NET BENEFIT TCO */}
      {activeTab === 'tco' && (
        <section className="space-y-6">
          <div className="glass-card grid gap-4 rounded-2xl p-5 text-xs sm:grid-cols-2 lg:grid-cols-5">
            <label className="space-y-1">
              <span className="block font-semibold text-[#475569] dark:text-slate-300">
                Monthly Clinical Tasks
              </span>
              <input
                type="number"
                min={1000}
                max={1000000}
                step={5000}
                value={monthlyTasks}
                onChange={(e) => setMonthlyTasks(Math.max(1000, Number(e.target.value)))}
                className="tnum w-full rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-900 dark:text-white"
              />
            </label>

            <label className="space-y-1">
              <span className="block font-semibold text-[#475569] dark:text-slate-300">
                Token &amp; Reasoning Profile
              </span>
              <select
                value={tokenProfile}
                onChange={(e) => setTokenProfile(e.target.value as keyof typeof TOKEN_PROFILES)}
                className="w-full rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-900 dark:text-white"
              >
                {(Object.keys(TOKEN_PROFILES) as Array<keyof typeof TOKEN_PROFILES>).map((k) => (
                  <option key={k} value={k}>
                    {TOKEN_PROFILES[k].label}
                  </option>
                ))}
              </select>
            </label>

            <label className="space-y-1">
              <span className="block font-semibold text-[#475569] dark:text-slate-300">
                Flagged Review Rate (%)
              </span>
              <input
                type="number"
                min={0}
                max={100}
                step={1}
                value={flagRatePct}
                onChange={(e) =>
                  setFlagRatePct(Math.max(0, Math.min(100, Number(e.target.value))))
                }
                className="tnum w-full rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-900 dark:text-white"
              />
            </label>

            <label className="space-y-1">
              <span className="block font-semibold text-[#475569] dark:text-slate-300">
                Clinician Review Cost ($/case)
              </span>
              <input
                type="number"
                min={0}
                max={500}
                step={1}
                value={reviewCostUsd}
                onChange={(e) => setReviewCostUsd(Math.max(0, Number(e.target.value)))}
                className="tnum w-full rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-900 dark:text-white"
              />
            </label>

            <label className="space-y-1">
              <span className="block font-semibold text-[#475569] dark:text-slate-300">
                Hosting Mode
              </span>
              <select
                value={gpuProfileId}
                onChange={(e) =>
                  setGpuProfileId(e.target.value as (typeof GPU_PROFILES)[number]['id'])
                }
                className="w-full rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-900 dark:text-white"
              >
                {GPU_PROFILES.map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.label}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="grid gap-4 lg:grid-cols-3">
            {tcoRows.map((row, idx) => {
              const total = Math.max(0.01, row.res.monthly_total_cost_usd);
              const infPct = (row.res.monthly_inference_cost_usd / total) * 100;
              const revPct = (row.res.monthly_clinician_review_cost_usd / total) * 100;
              return (
                <div key={`slot-${idx}`} className="glass-card space-y-4 rounded-2xl p-5 text-xs">
                  <select
                    value={row.modelId}
                    onChange={(e) =>
                      setTcoModelIds((prev) =>
                        prev.map((m, i) => (i === idx ? e.target.value : m)),
                      )
                    }
                    className="w-full rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5 font-semibold dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                  >
                    {candidates.map((c) => (
                      <option key={c.model_id} value={c.model_id}>
                        {c.model_name}
                      </option>
                    ))}
                  </select>

                  <div className="flex items-baseline justify-between">
                    <span className="text-[#64748B] dark:text-slate-400">Monthly Total TCO</span>
                    <span className="tnum text-xl font-extrabold text-[#0F172A] dark:text-white">
                      ${row.res.monthly_total_cost_usd.toLocaleString(undefined, {
                        maximumFractionDigits: 0,
                      })}
                    </span>
                  </div>

                  {/* Stacked Cost Bar */}
                  <div className="h-3 w-full overflow-hidden rounded-full bg-[#F1F5F9] dark:bg-slate-800">
                    <div className="flex h-full w-full">
                      <div
                        className="bg-[#0F766E]"
                        style={{ width: `${infPct}%` }}
                        title={`Inference: $${row.res.monthly_inference_cost_usd.toLocaleString()}`}
                      />
                      <div
                        className="bg-amber-500"
                        style={{ width: `${revPct}%` }}
                        title={`Clinician Review: $${row.res.monthly_clinician_review_cost_usd.toLocaleString()}`}
                      />
                    </div>
                  </div>

                  <dl className="space-y-1.5 border-t border-[#E2E8F0] pt-3 dark:border-slate-800">
                    <div className="flex justify-between">
                      <dt className="text-[#64748B] dark:text-slate-400">Inference Spend</dt>
                      <dd className="tnum font-semibold text-[#0F766E] dark:text-teal-300">
                        ${row.res.monthly_inference_cost_usd.toLocaleString(undefined, {
                          maximumFractionDigits: 2,
                        })}
                        {row.cand?.output_tokens_free ? ' ($0 output)' : ''}
                      </dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-[#64748B] dark:text-slate-400">Reasoning Token Share</dt>
                      <dd className="tnum font-semibold text-[#0F172A] dark:text-slate-200">
                        {row.res.reasoning_token_cost_share_pct.toFixed(1)}%
                      </dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-[#64748B] dark:text-slate-400">Clinician Review Cost</dt>
                      <dd className="tnum font-semibold text-amber-700 dark:text-amber-300">
                        ${row.res.monthly_clinician_review_cost_usd.toLocaleString(undefined, {
                          maximumFractionDigits: 2,
                        })}
                      </dd>
                    </div>
                    <div className="flex justify-between border-t border-[#E2E8F0] pt-1.5 dark:border-slate-800">
                      <dt className="font-bold text-[#0F172A] dark:text-white">
                        Cost / Validated Decision
                      </dt>
                      <dd className="tnum font-extrabold text-[#0F172A] dark:text-white">
                        {row.res.cost_per_correct_decision_usd !== null
                          ? `$${row.res.cost_per_correct_decision_usd.toFixed(4)}`
                          : '—'}
                      </dd>
                    </div>
                  </dl>
                </div>
              );
            })}
          </div>
        </section>
      )}
    </div>
  );
}
