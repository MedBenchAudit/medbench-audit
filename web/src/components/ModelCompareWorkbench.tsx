import { useEffect, useMemo, useState } from 'react';
import { Award, Cpu, Layers, ShieldCheck } from 'lucide-react';
import AnalystActionBar from './AnalystActionBar';
import ParetoScatterSvg, { buildParetoPoint } from './ParetoScatterSvg';
import type {
  BenchmarkEntry,
  ModelV2Entry,
  PublicationDqSummary,
  PublicationModelRow,
  ScenarioResult,
  ScoreV2Entry,
  TrueIndexV2Report,
} from '../lib/types';

interface ModelCompareWorkbenchProps {
  trueIndexV2?: TrueIndexV2Report;
  modelsV2?: ModelV2Entry[];
  benchmarksV2?: BenchmarkEntry[];
  scoresV2?: ScoreV2Entry[];
  defaultScenario?: ScenarioResult;
  dataAsOf: string;
  treeSha256: string;
  dqSummary?: PublicationDqSummary;
}

interface SpecialtySliceDef {
  id: string;
  label: string;
  match: (b: BenchmarkEntry) => boolean;
}

const SPECIALTY_SLICES: SpecialtySliceDef[] = [
  { id: 'all', label: 'All Clean Pool Suites', match: () => true },
  {
    id: 'docs',
    label: 'Clinical Documentation',
    match: (b) =>
      b.construct?.modality === 'clinical_documentation' ||
      (b.clinical_rubric_profile?.specialties ?? []).includes('clinical_documentation'),
  },
  {
    id: 'rcm',
    label: 'Medical Coding & RCM',
    match: (b) =>
      (b.clinical_rubric_profile?.specialties ?? []).some(
        (s) => s === 'medical_coding_rcm' || s === 'hospital_admin',
      ),
  },
  {
    id: 'cds',
    label: 'Diagnostic & Decision Support',
    match: (b) => b.construct?.risk_tier === 'clinical_decision_support',
  },
  {
    id: 'imaging',
    label: 'Multimodal Imaging & Pathology',
    match: (b) =>
      b.construct?.modality === 'multimodal_imaging' ||
      (b.clinical_rubric_profile?.specialties ?? []).some(
        (s) => s === 'pathology' || s === 'dermatology' || s === 'radiology',
      ),
  },
  {
    id: 'primary',
    label: "Primary Care & Women's Health",
    match: (b) =>
      (b.clinical_rubric_profile?.specialties ?? []).some(
        (s) => s === 'primary_care' || s === 'womens_health' || s === 'general_medicine',
      ),
  },
];

function hipaaBadge(posture: ModelV2Entry['hipaa_baa_posture']) {
  if (posture === 'enterprise_api') {
    return {
      label: 'Enterprise BAA',
      cls: 'border-[#A7F3D0] bg-[#ECFDF5] text-[#059669] dark:border-emerald-500/35 dark:bg-emerald-950/60 dark:text-emerald-300',
    };
  }
  if (posture === 'self_host_only') {
    return {
      label: 'Self-Host HIPAA',
      cls: 'border-[#99F6E4] bg-[#F0FDFA] text-[#0F766E] dark:border-teal-500/35 dark:bg-teal-950/60 dark:text-teal-300',
    };
  }
  return {
    label: posture === 'none' ? 'No BAA' : 'BAA Unverified',
    cls: 'border-[#E2E8F0] bg-[#F8FAFC] text-[#64748B] dark:border-slate-700 dark:bg-slate-800 dark:text-slate-400',
  };
}

function primaryScore(s: ScoreV2Entry): number {
  if (s.length_adjusted_score !== null && s.metric.toLowerCase().includes('length-adjusted')) {
    return s.length_adjusted_score;
  }
  return s.raw_score;
}

export default function ModelCompareWorkbench(props: ModelCompareWorkbenchProps) {
  const [loaded, setLoaded] = useState<{
    trueIndexV2: TrueIndexV2Report;
    modelsV2: ModelV2Entry[];
    benchmarksV2: BenchmarkEntry[];
    scoresV2: ScoreV2Entry[];
    defaultScenario: ScenarioResult;
  } | null>(null);

  useEffect(() => {
    if (
      props.trueIndexV2 &&
      props.modelsV2 &&
      props.benchmarksV2 &&
      props.scoresV2 &&
      props.defaultScenario
    ) {
      return;
    }
    let active = true;
    Promise.all([
      fetch('/api/v2/true_index.json').then((r) => r.json()),
      fetch('/api/v2/models.json').then((r) => r.json()),
      fetch('/api/v2/benchmarks.json').then((r) => r.json()),
      fetch('/api/v2/scores.json').then((r) => r.json()),
      fetch('/api/v3/default_scenario.json').then((r) => r.json()),
    ])
      .then(([trueIndexV2, modelsV2, benchmarksV2, scoresV2, defPayload]) => {
        if (active) {
          setLoaded({
            trueIndexV2,
            modelsV2,
            benchmarksV2,
            scoresV2,
            defaultScenario: defPayload.default_scenario,
          });
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [
    props.trueIndexV2,
    props.modelsV2,
    props.benchmarksV2,
    props.scoresV2,
    props.defaultScenario,
  ]);

  const trueIndexV2 = props.trueIndexV2 ?? loaded?.trueIndexV2;
  const modelsV2 = props.modelsV2 ?? loaded?.modelsV2;
  const benchmarksV2 = props.benchmarksV2 ?? loaded?.benchmarksV2;
  const scoresV2 = props.scoresV2 ?? loaded?.scoresV2;
  const defaultScenario = props.defaultScenario ?? loaded?.defaultScenario;

  if (!trueIndexV2 || !modelsV2 || !benchmarksV2 || !scoresV2 || !defaultScenario) {
    return (
      <div className="glass-card rounded-2xl p-6 text-sm text-[#5A6F7B] dark:text-slate-400">
        Loading Enterprise Model Comparison &amp; Pareto Frontier…
      </div>
    );
  }

  return (
    <ModelCompareWorkbenchInner
      {...props}
      trueIndexV2={trueIndexV2}
      modelsV2={modelsV2}
      benchmarksV2={benchmarksV2}
      scoresV2={scoresV2}
      defaultScenario={defaultScenario}
    />
  );
}

function ModelCompareWorkbenchInner({
  trueIndexV2,
  modelsV2,
  benchmarksV2,
  scoresV2,
  defaultScenario,
  dataAsOf,
  treeSha256,
  dqSummary,
}: Required<
  Pick<
    ModelCompareWorkbenchProps,
    'trueIndexV2' | 'modelsV2' | 'benchmarksV2' | 'scoresV2' | 'defaultScenario'
  >
> &
  ModelCompareWorkbenchProps) {
  const rankedList = trueIndexV2.ranked_models;
  const fallbackA = rankedList.find((m) => m.model_id === 'claude-fable-5-1')?.model_id ?? rankedList[0]?.model_id ?? '';
  const fallbackB = rankedList.find((m) => m.model_id === 'claude-sonnet-5-5')?.model_id ?? rankedList[1]?.model_id ?? '';
  const fallbackC = rankedList.find((m) => m.model_id === 'muse-spark-open')?.model_id ?? rankedList[2]?.model_id ?? '';

  const [slotA, setSlotA] = useState<string>(fallbackA);
  const [slotB, setSlotB] = useState<string>(fallbackB);
  const [slotC, setSlotC] = useState<string>(fallbackC);

  const [hipaaOnly, setHipaaOnly] = useState(false);
  const [vram80Only, setVram80Only] = useState(false);
  const [tierABOnly, setTierABOnly] = useState(false);
  const [paradigmFilter, setParadigmFilter] = useState<'all' | 'generative_llm' | 'decision_classifier'>('all');
  const [focusBenchmark, setFocusBenchmark] = useState<string | null>(null);
  const [activeSlice, setActiveSlice] = useState<string>('all');

  useEffect(() => {
    if (typeof window === 'undefined') return;
    const sp = new URLSearchParams(window.location.search);
    const modelsParam = sp.get('models');
    if (modelsParam) {
      const ids = modelsParam
        .split(',')
        .map((s) => s.trim())
        .filter((id) => modelsV2.some((m) => m.id === id));
      if (ids[0]) setSlotA(ids[0]);
      if (ids[1]) setSlotB(ids[1]);
      if (ids[2]) setSlotC(ids[2]);
    }
    const bench = sp.get('benchmark');
    if (bench) setFocusBenchmark(bench);
    if (sp.get('tier') === 'AB') setTierABOnly(true);
    const p = sp.get('paradigm');
    if (p === 'generative_llm' || p === 'decision_classifier' || p === 'all') {
      setParadigmFilter(p);
    }
  }, [modelsV2]);

  const modelById = useMemo(() => new Map(modelsV2.map((m) => [m.id, m])), [modelsV2]);
  const rankedById = useMemo(
    () => new Map(rankedList.map((r) => [r.model_id, r])),
    [rankedList],
  );
  const v1ById = useMemo(
    () => new Map(defaultScenario.models.map((r) => [r.model_id, r])),
    [defaultScenario],
  );
  const benchBySlug = useMemo(
    () => new Map(benchmarksV2.map((b) => [b.slug, b])),
    [benchmarksV2],
  );

  // Canonical (model_id, benchmark_slug) -> ScoreV2Entry
  const cellScoreMap = useMemo(() => {
    const map = new Map<string, ScoreV2Entry>();
    for (const s of scoresV2) {
      const k = `${s.model_id}::${s.benchmark_slug}`;
      const prev = map.get(k);
      if (!prev) {
        map.set(k, s);
        continue;
      }
      const sIndep = s.run_type === 'independent' ? 1 : 0;
      const pIndep = prev.run_type === 'independent' ? 1 : 0;
      if (sIndep > pIndep || (sIndep === pIndep && s.evaluated_at > prev.evaluated_at)) {
        map.set(k, s);
      }
    }
    return map;
  }, [scoresV2]);

  const selectedSlots = useMemo(() => {
    const raw = [slotA, slotB, slotC].filter(Boolean);
    return Array.from(new Set(raw)).slice(0, 3);
  }, [slotA, slotB, slotC]);

  const sharedBenchmarks = useMemo(() => {
    const cleanPool = new Set(trueIndexV2.clean_pool);
    const items = benchmarksV2
      .filter((b) =>
        selectedSlots.some((mid) => cellScoreMap.has(`${mid}::${b.slug}`)),
      )
      .map((b) => {
        const presentCount = selectedSlots.filter((mid) =>
          cellScoreMap.has(`${mid}::${b.slug}`),
        ).length;
        return { bench: b, presentCount, isClean: cleanPool.has(b.slug) };
      });
    items.sort(
      (a, b) =>
        Number(b.bench.slug === focusBenchmark) - Number(a.bench.slug === focusBenchmark) ||
        b.presentCount - a.presentCount ||
        Number(b.isClean) - Number(a.isClean) ||
        a.bench.name.localeCompare(b.bench.name),
    );
    return items;
  }, [benchmarksV2, selectedSlots, cellScoreMap, trueIndexV2.clean_pool, focusBenchmark]);

  const paretoPoints = useMemo(() => {
    return rankedList
      .map((r) => {
        const m = modelById.get(r.model_id);
        return buildParetoPoint(r, {
          vram_gb: m?.vram_gb ?? null,
          input_cost_per_1m_usd: m?.input_cost_per_1m_usd ?? null,
          output_cost_per_1m_usd: m?.output_cost_per_1m_usd ?? null,
          hipaa_baa_posture: m?.hipaa_baa_posture ?? 'unknown',
        });
      })
      .filter((p) => {
        if (hipaaOnly && p.hipaa_baa_posture !== 'enterprise_api' && p.hipaa_baa_posture !== 'self_host_only') {
          return false;
        }
        if (vram80Only && (!p.open_weight || p.vram_gb === null || p.vram_gb > 80)) {
          return false;
        }
        return true;
      });
  }, [rankedList, modelById, hipaaOnly, vram80Only]);

  const sliceData = useMemo(() => {
    const def = SPECIALTY_SLICES.find((s) => s.id === activeSlice) ?? SPECIALTY_SLICES[0];
    const cleanSet = new Set(trueIndexV2.clean_pool);
    const matchingBenches = benchmarksV2.filter((b) => cleanSet.has(b.slug) && def.match(b));
    const sliceModels = modelsV2
      .map((m) => {
        const vals = matchingBenches
          .map((b) => cellScoreMap.get(`${m.id}::${b.slug}`))
          .filter((s): s is ScoreV2Entry => Boolean(s));
        if (vals.length === 0) return null;
        const mean = vals.reduce((acc, s) => acc + primaryScore(s), 0) / vals.length;
        return {
          model: m,
          ranked: rankedById.get(m.id) ?? null,
          n_matched: vals.length,
          mean_score: Number(mean.toFixed(2)),
        };
      })
      .filter((row): row is NonNullable<typeof row> => row !== null)
      .sort((a, b) => b.mean_score - a.mean_score || b.n_matched - a.n_matched);

    return { def, matchingBenches, sliceModels };
  }, [activeSlice, benchmarksV2, modelsV2, cellScoreMap, rankedById, trueIndexV2.clean_pool]);

  // Clean Pool coverage matrix (ranked models x Clean Pool benchmarks)
  const cleanBenchesOrdered = useMemo(() => {
    return trueIndexV2.clean_pool
      .map((slug) => benchBySlug.get(slug))
      .filter((b): b is BenchmarkEntry => Boolean(b))
      .sort((a, b) => a.computed.rank - b.computed.rank);
  }, [trueIndexV2.clean_pool, benchBySlug]);

  const heatmapStats = useMemo(() => {
    const totalCells = rankedList.length * cleanBenchesOrdered.length;
    let evaluatedCells = 0;
    for (const r of rankedList) {
      for (const b of cleanBenchesOrdered) {
        if (cellScoreMap.has(`${r.model_id}::${b.slug}`)) evaluatedCells += 1;
      }
    }
    const densityPct = totalCells > 0 ? (evaluatedCells / totalCells) * 100 : 0;
    return { totalCells, evaluatedCells, densityPct };
  }, [rankedList, cleanBenchesOrdered, cellScoreMap]);

  const modelSelectOptions = useMemo(
    () =>
      [...modelsV2]
        .filter((m) => {
          if (paradigmFilter !== 'all') {
            const mp = (m as ModelV2Entry & { v3?: { model_paradigm?: string } }).v3?.model_paradigm ?? 'generative_llm';
            if (mp !== paradigmFilter) return false;
          }
          if (tierABOnly) {
            const r = rankedById.get(m.id);
            if (!r || r.independent_clean_count === 0) return false;
          }
          return true;
        })
        .sort((a, b) => {
          const ra = rankedById.get(a.id)?.bt_rank ?? 999;
          const rb = rankedById.get(b.id)?.bt_rank ?? 999;
          return ra - rb || a.name.localeCompare(b.name);
        }),
    [modelsV2, rankedById, paradigmFilter, tierABOnly],
  );

  return (
    <div className="space-y-12">
      {/* Header */}
      <section className="space-y-3">
        <div className="flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
          <div>
            <h1 className="font-display text-3xl font-extrabold tracking-tight text-[#08131A] sm:text-4xl dark:text-white">
              Enterprise Model Comparison &amp; Procurement
            </h1>
            <p className="mt-1.5 max-w-3xl text-sm text-[#3D515C] sm:text-base dark:text-slate-400">
              Head-to-head Bradley-Terry quality, Pareto cost frontier, specialty sub-scorecards,
              and Clean Pool coverage transparency across {modelsV2.length} verified models.
            </p>
            <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
              <button
                type="button"
                aria-pressed={tierABOnly}
                onClick={() => setTierABOnly((v) => !v)}
                className={`rounded-full border px-3 py-1 font-semibold ${
                  tierABOnly
                    ? 'border-[#0F766E] bg-[#0F766E] text-white'
                    : 'border-[#CBD5E1] bg-white text-[#475569] dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300'
                }`}
              >
                Third-Party / Non-Vendor Sourced (Tier A+B Only)
              </button>
              <select
                aria-label="Filter models by paradigm"
                value={paradigmFilter}
                onChange={(e) =>
                  setParadigmFilter(
                    e.target.value as 'all' | 'generative_llm' | 'decision_classifier',
                  )
                }
                className="rounded-full border border-[#CBD5E1] bg-white px-3 py-1 font-semibold text-[#475569] dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
              >
                <option value="all">All Paradigms</option>
                <option value="generative_llm">Generative LLMs</option>
                <option value="decision_classifier">System One Classifiers</option>
              </select>
              <a
                href={`/decide/?tab=tco&models=${encodeURIComponent(selectedSlots.join(','))}${slotA ? `&baseline=${encodeURIComponent(slotA)}` : ''}`}
                className="inline-flex items-center gap-1 rounded-full bg-[#0F766E] px-3 py-1 font-semibold text-white no-underline hover:bg-[#0D9488]"
              >
                Model TCO &amp; Cascade in /decide/ →
              </a>
            </div>
          </div>
          <div className="tnum text-xs font-medium text-[#5A6F7B] dark:text-slate-400">
            {trueIndexV2.ranked_models.length} ranked Clean Pool models ·{' '}
            {heatmapStats.densityPct.toFixed(1)}% matrix density
          </div>
        </div>
      </section>

      {/* 1. Head-to-Head 2-3 Model Comparator */}
      <section className="glass-card space-y-5 rounded-2xl p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="font-display text-xl font-bold text-[#08131A] dark:text-white">
              2-to-3 Model Head-to-Head Comparator
            </h2>
            <p className="text-xs text-[#5A6F7B] dark:text-slate-400">
              Side-by-side quality, LOBO rank stability, API list pricing, HIPAA BAA posture, and shared Clean Pool scores.
            </p>
          </div>
        </div>

        {/* Selectors */}
        <div className="grid gap-3 sm:grid-cols-3">
          {[
            { label: 'Model Slot A', value: slotA, set: setSlotA, required: true },
            { label: 'Model Slot B', value: slotB, set: setSlotB, required: true },
            { label: 'Model Slot C (optional)', value: slotC, set: setSlotC, required: false },
          ].map((slot) => (
            <label key={slot.label} className="block space-y-1 text-xs">
              <span className="font-semibold text-[#3D515C] dark:text-slate-300">{slot.label}</span>
              <select
                aria-label={slot.label}
                value={slot.value}
                onChange={(e) => slot.set(e.target.value)}
                className="w-full rounded-xl border border-[#DCE5E6] bg-white px-3 py-2 text-xs font-medium text-[#08131A] focus:border-[#0A8A7E] focus:outline-none dark:border-white/15 dark:bg-[#070F16] dark:text-slate-100"
              >
                {!slot.required && <option value="">None (2-model comparison)</option>}
                {modelSelectOptions.map((m) => {
                  const r = rankedById.get(m.id);
                  return (
                    <option key={m.id} value={m.id}>
                      {r ? `#${r.bt_rank} · ` : 'Emerging · '}
                      {m.name} ({m.developer})
                    </option>
                  );
                })}
              </select>
            </label>
          ))}
        </div>

        {/* Model Summary Cards */}
        <div className={`grid gap-4 ${selectedSlots.length === 3 ? 'md:grid-cols-3' : 'md:grid-cols-2'}`}>
          {selectedSlots.map((mid) => {
            const m = modelById.get(mid);
            if (!m) return null;
            const r = rankedById.get(mid);
            const v1 = v1ById.get(mid);
            const baa = hipaaBadge(m.hipaa_baa_posture);
            return (
              <div
                key={mid}
                data-testid="compare-model-card"
                className="space-y-3 rounded-2xl border border-[#DCE5E6] bg-[#F5F8F8]/75 p-4 dark:border-white/10 dark:bg-[#070F16]/85"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="text-sm font-bold text-[#08131A] dark:text-white">{m.name}</div>
                    <div className="text-[11px] text-[#5A6F7B] dark:text-slate-400">
                      {m.developer} · {m.cohort}
                    </div>
                  </div>
                  <span className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${baa.cls}`}>
                    {baa.label}
                  </span>
                </div>

                <div className="grid grid-cols-2 gap-2 text-xs">
                  <div className="rounded-xl bg-white p-2.5 dark:bg-[#0C1620]">
                    <div className="text-[10px] text-[#5A6F7B] dark:text-slate-400">True Index v2</div>
                    <div className="tnum text-base font-extrabold text-[#076E64] dark:text-[#2EE6C5]">
                      {r ? `${r.bt_index.toFixed(2)} (#${r.bt_rank})` : 'Unranked'}
                    </div>
                    <div className="tnum text-[10px] text-[#5A6F7B] dark:text-slate-400">
                      {r ? `95% CI [${r.ci_low.toFixed(1)}, ${r.ci_high.toFixed(1)}]` : 'Need >=3 Clean'}
                    </div>
                  </div>

                  <div className="rounded-xl bg-white p-2.5 dark:bg-[#0C1620]">
                    <div className="text-[10px] text-[#5A6F7B] dark:text-slate-400">LOBO / Exam Gap</div>
                    <div className="tnum text-sm font-bold text-[#08131A] dark:text-white">
                      {r ? `[#${r.lobo_best_rank}, #${r.lobo_worst_rank}]` : '—'}
                    </div>
                    <div className="tnum text-[10px] text-[#5A6F7B] dark:text-slate-400">
                      Exam gap:{' '}
                      {v1?.exam_maxxing_boost_pp !== null && v1?.exam_maxxing_boost_pp !== undefined
                        ? `${v1.exam_maxxing_boost_pp >= 0 ? '+' : ''}${v1.exam_maxxing_boost_pp.toFixed(1)}pp`
                        : '—'}
                    </div>
                  </div>
                </div>

                <dl className="space-y-1 text-[11px]">
                  <div className="flex justify-between gap-2">
                    <dt className="text-[#5A6F7B] dark:text-slate-400">API Price (In / Out)</dt>
                    <dd className="tnum font-semibold text-[#08131A] dark:text-slate-200">
                      {m.input_cost_per_1m_usd !== null && m.output_cost_per_1m_usd !== null
                        ? `$${m.input_cost_per_1m_usd.toFixed(2)} / $${m.output_cost_per_1m_usd.toFixed(2)}`
                        : '—'}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-[#5A6F7B] dark:text-slate-400">Deployment &amp; License</dt>
                    <dd className="font-medium text-[#08131A] dark:text-slate-200">
                      {m.deployment_tier ?? '—'} · {m.license_spdx ?? m.license}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-[#5A6F7B] dark:text-slate-400">Local Footprint</dt>
                    <dd className="tnum font-medium text-[#08131A] dark:text-slate-200">
                      {m.open_weight ? (
                        <span className="inline-flex items-center gap-1">
                          {m.vram_gb !== null ? `${m.vram_gb} GB VRAM` : 'Open weights'}
                          {m.vram_gb !== null && m.vram_gb <= 80 && (
                            <span className="rounded bg-[#ECFDF5] px-1.5 py-0.5 text-xs font-bold text-[#059669] dark:bg-emerald-950/60 dark:text-emerald-300">
                              ≤ 80 GB
                            </span>
                          )}
                        </span>
                      ) : (
                        'Closed API'
                      )}
                    </dd>
                  </div>
                </dl>
              </div>
            );
          })}
        </div>

        {/* Shared Benchmark Breakdown */}
        <div className="overflow-x-auto rounded-xl border border-[#DCE5E6] dark:border-white/10">
          <table className="w-full min-w-[680px] border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-[#DCE5E6] bg-[#F5F8F8] text-[#3D515C] dark:border-white/10 dark:bg-[#070F16] dark:text-slate-300">
                <th className="px-3 py-2.5 font-semibold">Benchmark</th>
                <th className="px-3 py-2.5 font-semibold">Tier / Pool</th>
                <th className="px-3 py-2.5 font-semibold">Physician Baseline</th>
                {selectedSlots.map((mid) => (
                  <th key={mid} className="px-3 py-2.5 font-semibold">
                    {modelById.get(mid)?.name ?? mid}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[#DCE5E6]/75 dark:divide-white/8">
              {sharedBenchmarks.map(({ bench, isClean }) => {
                const phys = bench.clinical_rubric_profile?.physician_baseline_pct ?? null;
                return (
                  <tr key={bench.slug} className="hover:bg-[#F5F8F8]/70 dark:hover:bg-white/[0.02]">
                    <td className="px-3 py-2 font-medium">
                      <a
                        href={`/benchmarks/${bench.slug}/`}
                        className="text-[#08131A] hover:text-[#076E64] hover:underline dark:text-slate-100 dark:hover:text-[#2EE6C5]"
                      >
                        {bench.name}
                      </a>
                    </td>
                    <td className="tnum px-3 py-2 text-[#5A6F7B] dark:text-slate-400">
                      Tier {bench.computed.tier} · {isClean ? 'Clean' : 'Auxiliary'}
                    </td>
                    <td className="tnum px-3 py-2 text-[#5A6F7B] dark:text-slate-400">
                      {phys !== null ? `${phys.toFixed(1)}%` : '—'}
                    </td>
                    {selectedSlots.map((mid) => {
                      const rec = cellScoreMap.get(`${mid}::${bench.slug}`);
                      if (!rec) {
                        return (
                          <td key={mid} className="px-3 py-2 text-[#94A3B8] dark:text-slate-600">
                            —
                          </td>
                        );
                      }
                      const val = primaryScore(rec);
                      const delta = phys !== null ? val - phys : null;
                      return (
                        <td key={mid} className="tnum px-3 py-2">
                          <span className="font-bold text-[#08131A] dark:text-white">
                            {val.toFixed(1)}%
                          </span>
                          {delta !== null && (
                            <span
                              className={`ml-1.5 text-[10px] font-semibold ${
                                delta >= 0
                                  ? 'text-[#059669] dark:text-emerald-400'
                                  : 'text-[#D97706] dark:text-amber-400'
                              }`}
                            >
                              ({delta >= 0 ? '+' : ''}
                              {delta.toFixed(1)}pp)
                            </span>
                          )}
                          {(rec.harness_range_pp !== null || rec.length_adjusted_score !== null) && (
                            <div className="text-xs text-[#5A6F7B] sm:text-[11px] dark:text-slate-400">
                              {rec.length_adjusted_score !== null
                                ? `Len-adj: ${rec.length_adjusted_score.toFixed(1)}%`
                                : ''}
                              {rec.harness_range_pp !== null
                                ? `${rec.length_adjusted_score !== null ? ' · ' : ''}Spread: ±${rec.harness_range_pp.toFixed(1)}pp`
                                : ''}
                            </div>
                          )}
                        </td>
                      );
                    })}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* 2. Quality vs Cost Pareto Frontier + Analyst Action Bar */}
      <section id="pareto-frontier" className="glass-card scroll-mt-24 space-y-5 rounded-2xl p-5 sm:p-6">
        <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <div>
            <h2 className="font-display text-xl font-bold text-[#08131A] dark:text-white">
              Quality vs. Cost Pareto Frontier
            </h2>
            <p className="text-xs text-[#5A6F7B] dark:text-slate-400">
              Ranked Clean Pool models plotted by blended API cost (log10) alongside a separate Self-Hostable Open-Weight lane.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <button
              type="button"
              onClick={() => setHipaaOnly((v) => !v)}
              className={`tactile inline-flex min-h-[40px] items-center gap-1.5 rounded-xl border px-3 py-1.5 font-semibold sm:min-h-[34px] ${
                hipaaOnly
                  ? 'border-[#0A8A7E] bg-[#0A8A7E] text-white dark:border-[#2EE6C5] dark:bg-[#2EE6C5] dark:text-[#041214]'
                  : 'border-[#DCE5E6] bg-white text-[#3D515C] dark:border-white/15 dark:bg-[#070F16] dark:text-slate-300'
              }`}
            >
              <ShieldCheck className="h-3.5 w-3.5" />
              HIPAA BAA Available
            </button>
            <button
              type="button"
              onClick={() => setVram80Only((v) => !v)}
              className={`tactile inline-flex min-h-[40px] items-center gap-1.5 rounded-xl border px-3 py-1.5 font-semibold sm:min-h-[34px] ${
                vram80Only
                  ? 'border-[#0A8A7E] bg-[#0A8A7E] text-white dark:border-[#2EE6C5] dark:bg-[#2EE6C5] dark:text-[#041214]'
                  : 'border-[#DCE5E6] bg-white text-[#3D515C] dark:border-white/15 dark:bg-[#070F16] dark:text-slate-300'
              }`}
            >
              <Cpu className="h-3.5 w-3.5" />
              Open-Weight ≤ 80 GB VRAM
            </button>
          </div>
        </div>

        <ParetoScatterSvg
          points={paretoPoints}
          selectedIds={selectedSlots}
          onSelectModel={(mid) => setSlotA(mid)}
        />

        <AnalystActionBar
          filename="medbench-audit-compare-models.csv"
          rowLabel="filtered ranked models"
          dataAsOf={dataAsOf}
          treeSha256={treeSha256}
          activeBenchmarkSlugs={sliceData.matchingBenches.map((b) => b.slug)}
          filterSummary={`Compare Pareto${hipaaOnly ? ', HIPAA BAA' : ''}${vram80Only ? ', Open-Weight ≤ 80 GB' : ''}, Slice: ${sliceData.def.label}`}
          dqSummary={dqSummary}
          publicationModels={paretoPoints.map((p): PublicationModelRow => ({
            model_id: p.model_id,
            name: p.name,
            bt_rank: p.bt_rank,
            bt_index: p.bt_index,
            ci_low: p.ci_low,
            ci_high: p.ci_high,
            k_clean: p.k_clean,
            open_weight: p.open_weight,
            input_cost_per_1m_usd: p.input_cost_per_1m_usd,
            output_cost_per_1m_usd: p.output_cost_per_1m_usd,
            license_spdx: modelById.get(p.model_id)?.license_spdx ?? null,
          }))}
          columns={[
            { key: 'bt_rank', label: 'bt_rank' },
            { key: 'model_id', label: 'model_id' },
            { key: 'name', label: 'name' },
            { key: 'bt_index', label: 'bt_index' },
            { key: 'ci_low', label: 'ci_low' },
            { key: 'ci_high', label: 'ci_high' },
            { key: 'k_clean', label: 'k_clean' },
            { key: 'open_weight', label: 'open_weight' },
            { key: 'vram_gb', label: 'vram_gb' },
            { key: 'input_cost_per_1m_usd', label: 'input_cost_per_1m_usd' },
            { key: 'output_cost_per_1m_usd', label: 'output_cost_per_1m_usd' },
            { key: 'blended_cost', label: 'blended_cost_per_1m_usd' },
            { key: 'hipaa_baa_posture', label: 'hipaa_baa_posture' },
          ]}
          rows={paretoPoints.map((p) => ({
            bt_rank: p.bt_rank,
            model_id: p.model_id,
            name: p.name,
            bt_index: p.bt_index,
            ci_low: p.ci_low,
            ci_high: p.ci_high,
            k_clean: p.k_clean,
            open_weight: p.open_weight,
            vram_gb: p.vram_gb ?? '',
            input_cost_per_1m_usd: p.input_cost_per_1m_usd ?? '',
            output_cost_per_1m_usd: p.output_cost_per_1m_usd ?? '',
            blended_cost: p.blended_cost ?? '',
            hipaa_baa_posture: p.hipaa_baa_posture,
          }))}
        />
      </section>

      {/* 3. Workflow / Specialty Sub-Scorecards */}
      <section className="glass-card space-y-4 rounded-2xl p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="flex items-center gap-2 font-display text-xl font-bold text-[#08131A] dark:text-white">
              <Layers className="h-5 w-5 text-[#0A8A7E] dark:text-[#2EE6C5]" />
              Workflow &amp; Specialty Sub-Scorecards
            </h2>
            <p className="text-xs text-[#5A6F7B] dark:text-slate-400">
              Slice Clean Pool suites by verified clinical specialty and construct modality.
            </p>
          </div>
          <span className="tnum rounded-full bg-[#E6F7F5] px-2.5 py-1 text-xs font-semibold text-[#076E64] dark:bg-teal-950/70 dark:text-[#2EE6C5]">
            {sliceData.matchingBenches.length} Clean Pool suites matched
          </span>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {SPECIALTY_SLICES.map((slice) => (
            <button
              key={slice.id}
              type="button"
              onClick={() => setActiveSlice(slice.id)}
              className={`rounded-full border px-3 py-1 text-xs font-medium transition-colors ${
                activeSlice === slice.id
                  ? 'border-[#0A8A7E] bg-[#0A8A7E] text-white dark:border-[#2EE6C5] dark:bg-[#2EE6C5] dark:text-[#041214]'
                  : 'border-[#DCE5E6] bg-white text-[#3D515C] hover:border-[#0A8A7E]/40 dark:border-white/15 dark:bg-[#070F16] dark:text-slate-300'
              }`}
            >
              {slice.label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap gap-1.5 text-[11px]">
          {sliceData.matchingBenches.map((b) => (
            <a
              key={b.slug}
              href={`/benchmarks/${b.slug}/`}
              className="rounded-md border border-[#DCE5E6] bg-[#F5F8F8] px-2 py-0.5 font-medium text-[#08131A] no-underline hover:border-[#0A8A7E] dark:border-white/10 dark:bg-[#070F16] dark:text-slate-200"
            >
              {b.name} (Tier {b.computed.tier})
            </a>
          ))}
        </div>

        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {sliceData.sliceModels.slice(0, 8).map((row, idx) => (
            <div
              key={row.model.id}
              className="rounded-xl border border-[#DCE5E6] bg-white/85 p-3 dark:border-white/10 dark:bg-[#070F16]/85"
            >
              <div className="flex items-center justify-between text-[11px] text-[#5A6F7B] dark:text-slate-400">
                <span className="inline-flex items-center gap-1 font-semibold">
                  <Award className="h-3.5 w-3.5 text-[#0A8A7E] dark:text-[#2EE6C5]" />#{idx + 1} in slice
                </span>
                <span className="tnum">
                  {row.n_matched}/{sliceData.matchingBenches.length} suites
                </span>
              </div>
              <div className="mt-1 truncate text-sm font-bold text-[#08131A] dark:text-white">
                {row.model.name}
              </div>
              <div className="tnum mt-1 text-lg font-extrabold text-[#076E64] dark:text-[#2EE6C5]">
                {row.mean_score.toFixed(1)}%
                <span className="ml-1.5 text-[11px] font-normal text-[#5A6F7B] dark:text-slate-400">
                  mean slice score
                </span>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* 4. Clean Pool Coverage & Missingness Heatmap */}
      <section className="glass-card space-y-4 rounded-2xl p-5 sm:p-6">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h2 className="font-display text-xl font-bold text-[#08131A] dark:text-white">
              Clean Pool Coverage &amp; Missingness Heatmap
            </h2>
            <p className="text-xs text-[#5A6F7B] dark:text-slate-400">
              Shows observed primary-source scores vs. unevaluated cells across all {rankedList.length}{' '}
              ranked models and {cleanBenchesOrdered.length} Clean Pool suites.
            </p>
          </div>
          <div className="tnum rounded-xl border border-[#DCE5E6] bg-[#F5F8F8] px-3 py-1.5 text-xs font-bold text-[#08131A] dark:border-white/15 dark:bg-[#070F16] dark:text-white">
            Matrix density: {heatmapStats.densityPct.toFixed(1)}% ({heatmapStats.evaluatedCells}/
            {heatmapStats.totalCells})
          </div>
        </div>

        <div className="overflow-x-auto rounded-xl border border-[#DCE5E6] dark:border-white/10">
          <table className="w-full border-collapse text-[11px]">
            <thead>
              <tr className="border-b border-[#DCE5E6] bg-[#F5F8F8] dark:border-white/10 dark:bg-[#070F16]">
                <th className="sticky left-0 z-10 bg-[#F5F8F8] px-2.5 py-2 text-left font-semibold text-[#08131A] dark:bg-[#070F16] dark:text-slate-200">
                  Model
                </th>
                {cleanBenchesOrdered.map((b) => (
                  <th
                    key={b.slug}
                    title={b.name}
                    className="min-w-[66px] px-1.5 py-2 text-center font-medium text-[#3D515C] dark:text-slate-300"
                  >
                    <a href={`/benchmarks/${b.slug}/`} className="hover:text-[#076E64] hover:underline dark:hover:text-[#2EE6C5]">
                      {b.name.length > 10 ? b.slug.slice(0, 9) : b.name}
                    </a>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[#DCE5E6]/60 dark:divide-white/6">
              {rankedList.map((r) => (
                <tr key={r.model_id}>
                  <td className="sticky left-0 z-10 whitespace-nowrap bg-white px-2.5 py-1.5 font-semibold text-[#08131A] dark:bg-[#0C1620] dark:text-slate-200">
                    #{r.bt_rank} {r.name}
                  </td>
                  {cleanBenchesOrdered.map((b) => {
                    const rec = cellScoreMap.get(`${r.model_id}::${b.slug}`);
                    if (!rec) {
                      return (
                        <td
                          key={b.slug}
                          title={`${r.name} on ${b.name}: not evaluated`}
                          className="bg-[#F8FAFC] px-1.5 py-1.5 text-center text-[#CBD5E1] dark:bg-[#070F16]/60 dark:text-slate-700"
                        >
                          ·
                        </td>
                      );
                    }
                    const val = primaryScore(rec);
                    const tone =
                      val >= 80
                        ? 'bg-emerald-500/20 text-emerald-900 dark:bg-emerald-500/25 dark:text-emerald-200'
                        : val >= 60
                          ? 'bg-teal-500/18 text-teal-900 dark:bg-teal-500/20 dark:text-teal-200'
                          : val >= 40
                            ? 'bg-amber-500/18 text-amber-900 dark:bg-amber-500/20 dark:text-amber-200'
                            : 'bg-slate-200/70 text-slate-800 dark:bg-slate-800 dark:text-slate-300';
                    return (
                      <td
                        key={b.slug}
                        title={`${r.name} on ${b.name}: ${val.toFixed(1)}% (${rec.evaluator_org ?? rec.run_type})`}
                        className={`tnum px-1.5 py-1.5 text-center font-semibold ${tone}`}
                      >
                        {val.toFixed(0)}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
