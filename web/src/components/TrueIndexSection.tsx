import { useEffect, useMemo, useState } from 'react';
import type { EChartsCoreOption } from 'echarts/core';
import {
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Cpu,
  GitCompare,
  Info,
  ShieldCheck,
} from 'lucide-react';
import { safeCopyText } from '../lib/clipboard';
import { useTheme } from '../lib/theme';
import { readParams, writeParams } from '../lib/urlState';
import type {
  ModelEntry,
  ModelV2Entry,
  PublicationDqSummary,
  PublicationModelRow,
  RankedModelV2,
  ScenarioResult,
  TrueIndexV2Report,
  V1VsV2DiffReport,
} from '../lib/types';
import AnalystActionBar from './AnalystActionBar';
import EChart from './EChart';

interface TrueIndexSectionProps {
  defaultScenario?: ScenarioResult;
  trueIndexV2?: TrueIndexV2Report;
  v1VsV2Diff?: V1VsV2DiffReport;
  models?: ModelEntry[];
  modelsV2?: ModelV2Entry[];
  benchmarkNames: Record<string, string>;
  dataAsOf?: string;
  treeSha256?: string;
  dqSummary?: PublicationDqSummary;
}

function PillSwitch({
  testId,
  label,
  checked,
  onToggle,
  icon,
}: {
  testId: string;
  label: string;
  checked: boolean;
  onToggle: () => void;
  icon?: React.ReactNode;
}) {
  const trackCls = checked
    ? 'bg-[#0A8A7E] dark:bg-[#2EE6C5]'
    : 'bg-[#B8C8CA] dark:bg-slate-700';

  return (
    <button
      type="button"
      data-testid={testId}
      aria-pressed={checked}
      onClick={onToggle}
      className={`tactile inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-xs font-medium ${
        checked
          ? 'border-[#0A8A7E]/40 bg-[#E6F7F5] text-[#076E64] dark:border-[#2EE6C5]/40 dark:bg-teal-950/50 dark:text-[#2EE6C5]'
          : 'border-[#DCE5E6] bg-white text-[#3D515C] hover:border-[#B8C8CA] hover:text-[#08131A] dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-300 dark:hover:border-white/25 dark:hover:text-white'
      }`}
    >
      <span
        aria-hidden="true"
        className={`relative inline-flex h-4 w-7 shrink-0 items-center rounded-full transition-colors ${trackCls}`}
      >
        <span
          className={`inline-block h-3 w-3 rounded-full bg-white shadow-xs transition-transform duration-200 ease-out dark:bg-[#060C12] ${
            checked ? 'translate-x-3.5' : 'translate-x-0.5'
          }`}
        />
      </span>
      {icon}
      <span>{label}</span>
    </button>
  );
}

function CIWhisker({
  value,
  ciLow,
  ciHigh,
  isDark,
}: {
  value: number;
  ciLow: number;
  ciHigh: number;
  isDark: boolean;
}) {
  const pos = (v: number) => Math.max(4, Math.min(96, (v / 100) * 92 + 4));
  const cx = pos(value);
  const lo = pos(ciLow);
  const hi = pos(ciHigh);

  return (
    <svg
      width="112"
      height="16"
      viewBox="0 0 100 16"
      className="shrink-0"
      aria-label={`BT Index ${value.toFixed(2)}, 95% CI ${ciLow.toFixed(1)} to ${ciHigh.toFixed(1)}`}
    >
      <line
        x1="4"
        y1="8"
        x2="96"
        y2="8"
        stroke={isDark ? '#1E293B' : '#E2E8F0'}
        strokeWidth="2"
        strokeLinecap="round"
      />
      <line x1={lo} y1="8" x2={hi} y2="8" stroke={isDark ? '#2DD4BF' : '#0D9488'} strokeWidth="2.5" />
      <line x1={lo} y1="4" x2={lo} y2="12" stroke={isDark ? '#2DD4BF' : '#0D9488'} strokeWidth="1.5" />
      <line x1={hi} y1="4" x2={hi} y2="12" stroke={isDark ? '#2DD4BF' : '#0D9488'} strokeWidth="1.5" />
      <circle cx={cx} cy="8" r="3.5" fill={isDark ? '#F8FAFC' : '#0F172A'} />
    </svg>
  );
}

function RankShiftBadge({ shift }: { shift: number | null }) {
  if (shift === null || shift === 0) {
    return (
      <span className="tnum inline-flex min-w-[32px] items-center justify-center rounded-full bg-[#F1F5F9] px-1.5 py-0.5 text-[11px] font-semibold text-[#64748B] dark:bg-slate-800 dark:text-slate-400">
        —
      </span>
    );
  }
  if (shift > 0) {
    return (
      <span
        title={`+${shift} vs Clinical True Index v1`}
        className="tnum inline-flex min-w-[32px] items-center justify-center rounded-full bg-emerald-500/15 px-2 py-0.5 text-[11px] font-bold text-[#059669] ring-1 ring-emerald-500/30 dark:text-emerald-300"
      >
        +{shift}
      </span>
    );
  }
  return (
    <span
      title={`${shift} vs Clinical True Index v1`}
      className="tnum inline-flex min-w-[32px] items-center justify-center rounded-full bg-rose-500/15 px-2 py-0.5 text-[11px] font-bold text-[#DC2626] ring-1 ring-rose-500/30 dark:text-rose-300"
    >
      {shift}
    </span>
  );
}

export default function TrueIndexSection(props: TrueIndexSectionProps) {
  const [loaded, setLoaded] = useState<{
    defaultScenario: ScenarioResult;
    models: ModelEntry[];
    trueIndexV2: TrueIndexV2Report;
    v1VsV2Diff: V1VsV2DiffReport;
    modelsV2: ModelV2Entry[];
  } | null>(null);

  useEffect(() => {
    if (
      props.defaultScenario &&
      props.trueIndexV2 &&
      props.v1VsV2Diff &&
      props.models &&
      props.modelsV2
    ) {
      return;
    }
    let active = true;
    Promise.all([
      fetch('/api/v3/default_scenario.json').then((r) => r.json()),
      fetch('/api/v2/true_index.json').then((r) => r.json()),
      fetch('/api/v2/v1_vs_v2_diff.json').then((r) => r.json()),
      fetch('/api/v2/models.json').then((r) => r.json()),
    ])
      .then(([defPayload, trueIndexV2, v1VsV2Diff, modelsV2]) => {
        if (active) {
          setLoaded({
            defaultScenario: defPayload.default_scenario,
            models: defPayload.models,
            trueIndexV2,
            v1VsV2Diff,
            modelsV2,
          });
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [props.defaultScenario, props.trueIndexV2, props.v1VsV2Diff, props.models, props.modelsV2]);

  const defaultScenario = props.defaultScenario ?? loaded?.defaultScenario;
  const trueIndexV2 = props.trueIndexV2 ?? loaded?.trueIndexV2;
  const v1VsV2Diff = props.v1VsV2Diff ?? loaded?.v1VsV2Diff;
  const models = props.models ?? loaded?.models;
  const modelsV2 = props.modelsV2 ?? loaded?.modelsV2 ?? [];

  if (!defaultScenario || !trueIndexV2 || !v1VsV2Diff || !models) {
    return (
      <div className="glass-card rounded-2xl p-6 text-sm text-[#5A6F7B] dark:text-slate-400">
        Loading Clinical True Index v2 &amp; Bipartite Bridge Diagnostics…
      </div>
    );
  }

  return (
    <TrueIndexSectionInner
      {...props}
      defaultScenario={defaultScenario}
      trueIndexV2={trueIndexV2}
      v1VsV2Diff={v1VsV2Diff}
      models={models}
      modelsV2={modelsV2}
    />
  );
}

function TrueIndexSectionInner({
  defaultScenario,
  trueIndexV2,
  v1VsV2Diff,
  models,
  modelsV2 = [],
  benchmarkNames,
  dataAsOf = '2026-12-10',
  treeSha256 = '000000000000',
  dqSummary,
}: Required<
  Pick<TrueIndexSectionProps, 'defaultScenario' | 'trueIndexV2' | 'v1VsV2Diff' | 'models' | 'benchmarkNames'>
> &
  TrueIndexSectionProps) {
  const { isDark } = useTheme();
  const [independentOnly, setIndependentOnly] = useState(false);
  const [openWeightOn, setOpenWeightOn] = useState(false);
  const [vramCap, setVramCap] = useState<'all' | 8 | 24 | 80>('all');
  const [cohortFilter, setCohortFilter] = useState<'all' | '2026-frontier' | '2025-baseline'>('all');
  const [paradigmFilter, setParadigmFilter] = useState<'all' | 'generative_llm' | 'decision_classifier'>('all');
  const [segmentTab, setSegmentTab] = useState<
    'all' | 'frontier_proprietary' | 'open_weight' | 'edge_local' | 'system_one_classifier' | 'emerging'
  >('all');
  const [emergingOpen, setEmergingOpen] = useState(false);
  const [govModelId, setGovModelId] = useState<string | null>(null);
  const [govCopied, setGovCopied] = useState(false);

  useEffect(() => {
    if (!govModelId) return;
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === 'Escape') setGovModelId(null);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [govModelId]);
  const [diffDrawerOpen, setDiffDrawerOpen] = useState(false);
  const [hydrated, setHydrated] = useState(false);

  useEffect(() => {
    const p = readParams();
    if (p.get('io') === '1') setIndependentOnly(true);
    if (p.get('ow') === '1') setOpenWeightOn(true);
    const v = p.get('vram');
    if (v === '8' || v === '24' || v === '80') setVramCap(Number(v) as 8 | 24 | 80);
    const ch = p.get('cohort');
    if (ch === '2026-frontier' || ch === '2025-baseline') setCohortFilter(ch);
    setHydrated(true);
  }, []);

  useEffect(() => {
    if (!hydrated) return;
    writeParams(
      {
        io: independentOnly ? '1' : '0',
        ow: openWeightOn ? '1' : '0',
        vram: openWeightOn ? String(vramCap) : null,
        cohort: cohortFilter,
      },
      { io: '0', ow: '0', vram: 'all', cohort: 'all' },
    );
  }, [hydrated, independentOnly, openWeightOn, vramCap, cohortFilter]);

  const modelMetaById = useMemo(
    () => Object.fromEntries(models.map((m) => [m.id, m])),
    [models],
  );
  const modelV2ById = useMemo(
    () => Object.fromEntries(modelsV2.map((m) => [m.id, m])),
    [modelsV2],
  );

  const v1DiffById = useMemo(
    () => Object.fromEntries(v1VsV2Diff.models.map((d) => [d.model_id, d])),
    [v1VsV2Diff],
  );

  const activePoolView = independentOnly ? trueIndexV2.independent_only : trueIndexV2;
  const activeBridge = activePoolView.bridge_diagnostics;

  const matchesModelFilter = (modelId: string, openWeight: boolean, minVram: number | null) => {
    if (cohortFilter !== 'all' && modelMetaById[modelId]?.cohort !== cohortFilter) return false;
    if (paradigmFilter !== 'all') {
      const m2 = modelV2ById[modelId] as (ModelV2Entry & { v3?: { model_paradigm?: string } }) | undefined;
      const p = m2?.v3?.model_paradigm ?? 'generative_llm';
      if (p !== paradigmFilter) return false;
    }
    if (segmentTab === 'frontier_proprietary' && openWeight) return false;
    if (segmentTab === 'open_weight' && !openWeight) return false;
    if (segmentTab === 'edge_local' && (!openWeight || minVram === null || minVram > 16)) {
      return false;
    }
    if (segmentTab === 'system_one_classifier') {
      const m2 = modelV2ById[modelId] as (ModelV2Entry & { v3?: { model_paradigm?: string } }) | undefined;
      if ((m2?.v3?.model_paradigm ?? 'generative_llm') !== 'decision_classifier') return false;
    }
    if (!openWeightOn) return true;
    if (!openWeight) return false;
    if (vramCap === 'all') return true;
    return minVram !== null && minVram <= vramCap;
  };

  const filteredRanked: RankedModelV2[] = useMemo(
    () =>
      segmentTab === 'emerging'
        ? []
        : activePoolView.ranked_models.filter((r) =>
            matchesModelFilter(r.model_id, r.open_weight, r.min_vram_gb),
          ),
    [activePoolView, cohortFilter, paradigmFilter, segmentTab, openWeightOn, vramCap, modelMetaById, modelV2ById],
  );

  const filteredEmerging = useMemo(
    () =>
      activePoolView.emerging_models.filter((r) =>
        matchesModelFilter(r.model_id, r.open_weight, r.min_vram_gb),
      ),
    [activePoolView, cohortFilter, paradigmFilter, openWeightOn, vramCap, modelMetaById, modelV2ById],
  );

  const examCandidateRows = useMemo(
    () =>
      defaultScenario.models.filter((r) =>
        matchesModelFilter(r.model_id, r.open_weight, r.min_vram_gb),
      ),
    [defaultScenario, cohortFilter, openWeightOn, vramCap, modelMetaById],
  );

  const examRows = useMemo(
    () =>
      examCandidateRows
        .filter((r) => r.cohort_relative_boost_pp !== null)
        .sort((a, b) => (a.cohort_relative_boost_pp ?? 0) - (b.cohort_relative_boost_pp ?? 0)),
    [examCandidateRows],
  );

  const missingExamRows = useMemo(
    () => examCandidateRows.filter((r) => r.cohort_relative_boost_pp === null),
    [examCandidateRows],
  );

  const examOption = useMemo<EChartsCoreOption>(() => {
    const labels = examRows.map((r) => r.name);
    const data = examRows.map((r) => {
      const rel = r.cohort_relative_boost_pp ?? 0;
      const color =
        r.exam_signal === 'high'
          ? isDark
            ? '#FB7185'
            : '#DC2626'
          : r.exam_signal === 'strong_generalization'
            ? isDark
              ? '#34D399'
              : '#059669'
            : '#64748B';
      return {
        value: rel,
        itemStyle: { color, borderRadius: rel >= 0 ? [0, 4, 4, 0] : [4, 0, 0, 4] },
        rawBoost: r.exam_maxxing_boost_pp,
        exposedMean: r.exposed_mean,
        cleanMean: r.clean_mean,
        signal: r.exam_signal,
      };
    });

    return {
      backgroundColor: 'transparent',
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        backgroundColor: isDark ? 'rgba(12, 22, 32, 0.96)' : 'rgba(255, 255, 255, 0.96)',
        borderColor: isDark ? 'rgba(148, 180, 192, 0.22)' : '#DCE5E6',
        textStyle: { color: isDark ? '#F2F7F8' : '#08131A', fontSize: 12 },
        formatter: (params: unknown) => {
          const item = (Array.isArray(params) ? params[0] : params) as {
            name: string;
            data: {
              value: number;
              rawBoost: number | null;
              exposedMean: number | null;
              cleanMean: number | null;
              signal: string | null;
            };
          };
          const d = item.data;
          const sigLabel =
            d.signal === 'high'
              ? 'High Exam-Maxxing Signal'
              : d.signal === 'strong_generalization'
                ? 'Strong Generalization'
                : 'Typical Cohort Gap';
          return [
            `<strong>${item.name}</strong>`,
            `Cohort-Relative Boost: <strong>${d.value >= 0 ? '+' : ''}${d.value.toFixed(1)}pp</strong> (${sigLabel})`,
            `Raw Boost: ${d.rawBoost !== null ? `${d.rawBoost >= 0 ? '+' : ''}${d.rawBoost.toFixed(1)}pp` : 'N/A'}`,
            `Exposed Mean: ${d.exposedMean?.toFixed(1) ?? 'N/A'}% · Clean Mean: ${d.cleanMean?.toFixed(1) ?? 'N/A'}%`,
          ].join('<br/>');
        },
      },
      grid: { left: 132, right: 28, top: 18, bottom: 32 },
      xAxis: {
        type: 'value',
        name: 'Cohort-Relative Exam-Maxxing Boost (pp)',
        nameLocation: 'middle',
        nameGap: 22,
        nameTextStyle: { color: isDark ? '#94A3B8' : '#475569', fontSize: 11 },
        axisLabel: {
          formatter: (v: number) => `${v > 0 ? '+' : ''}${v}pp`,
          color: isDark ? '#94A3B8' : '#475569',
        },
        splitLine: { lineStyle: { color: isDark ? 'rgba(148, 163, 184, 0.14)' : '#E2E8F0' } },
      },
      yAxis: {
        type: 'category',
        data: labels,
        axisLabel: { color: isDark ? '#E2E8F0' : '#0F172A', fontSize: 11 },
        axisLine: { lineStyle: { color: isDark ? 'rgba(148, 163, 184, 0.22)' : '#CBD5E1' } },
      },
      series: [
        {
          type: 'bar',
          barMaxWidth: 18,
          data,
          markLine: {
            symbol: 'none',
            silent: true,
            lineStyle: { color: isDark ? '#94A3B8' : '#0F172A', width: 1.5, type: 'dashed' },
            data: [{ xAxis: 0 }],
          },
        },
      ],
    };
  }, [examRows, isDark]);

  return (
    <section aria-labelledby="true-index-heading" className="mb-12 space-y-5">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2
            id="true-index-heading"
            className="font-display text-2xl font-bold tracking-tight text-[#08131A] dark:text-white"
          >
            Clinical True Index v2 &amp; Bridge Diagnostics
          </h2>
          <p className="text-sm text-[#3D515C] dark:text-slate-400">
            Scale-invariant Bradley-Terry calibration across the Clean Pool ({activePoolView.clean_pool.length} suites),
            with 1,000-draw bootstrap CIs and Leave-One-Benchmark-Out (LOBO) rank bounds.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <a
            href={`/decide/?${new URLSearchParams({
              ...(independentOnly ? { tier: 'AB' } : {}),
              ...(cohortFilter !== 'all' ? { cohort: cohortFilter } : {}),
              ...(paradigmFilter !== 'all' ? { paradigm: paradigmFilter } : {}),
            }).toString()}`}
            className="tactile inline-flex items-center gap-1.5 rounded-xl bg-[#0F766E] px-3 py-1.5 text-xs font-semibold text-white no-underline hover:bg-[#0D9488]"
          >
            Simulate Cohort in /decide/ →
          </a>
          {filteredRanked.length >= 2 && (
            <a
              href={`/compare/?models=${encodeURIComponent(
                filteredRanked
                  .slice(0, 3)
                  .map((r) => r.model_id)
                  .join(','),
              )}`}
              className="tactile inline-flex items-center gap-1.5 rounded-xl border border-[#DCE5E6] bg-white px-3 py-1.5 text-xs font-semibold text-[#0F766E] no-underline hover:border-[#0A8A7E] dark:border-white/15 dark:bg-[#0C1620] dark:text-[#2EE6C5]"
            >
              Compare Top {Math.min(3, filteredRanked.length)} in /compare/ →
            </a>
          )}
          <button
            type="button"
            data-testid="toggle-v1-v2-diff"
            aria-expanded={diffDrawerOpen}
            onClick={() => setDiffDrawerOpen((prev) => !prev)}
            className={`tactile inline-flex items-center gap-1.5 self-start rounded-xl border px-3 py-1.5 text-xs font-semibold sm:self-auto ${
              diffDrawerOpen
                ? 'border-[#0A8A7E]/50 bg-[#E6F7F5] text-[#076E64] dark:border-[#2EE6C5]/40 dark:bg-teal-950/60 dark:text-[#2EE6C5]'
                : 'border-[#DCE5E6] bg-white text-[#3D515C] hover:border-[#B8C8CA] dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-200'
            }`}
          >
            <GitCompare className="h-3.5 w-3.5" />
            v1 vs. v2 Methodology Diff (ρ = {v1VsV2Diff.spearman_rho?.toFixed(4) ?? '—'})
            {diffDrawerOpen ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
          </button>
        </div>
      </div>

      {/* Filter & Pool Control Bar */}
      <div className="glass-card space-y-3 rounded-2xl p-4 sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div
            className="surface-inset inline-flex items-center rounded-xl p-1 text-xs"
            role="group"
            aria-label="Pool evidence mode"
          >
            <button
              type="button"
              data-testid="pool-all-clean"
              onClick={() => setIndependentOnly(false)}
              className={`tactile rounded-lg px-3 py-1.5 font-semibold ${
                !independentOnly
                  ? 'bg-white text-[#076E64] shadow-xs dark:bg-[#132230] dark:text-[#2EE6C5]'
                  : 'text-[#3D515C] dark:text-slate-400'
              }`}
            >
              All Clean Pool ({trueIndexV2.ranked_models.length} models)
            </button>
            <button
              type="button"
              data-testid="pool-independent-only"
              onClick={() => setIndependentOnly(true)}
              className={`tactile inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-semibold ${
                independentOnly
                  ? 'bg-white text-[#076E64] shadow-xs dark:bg-[#132230] dark:text-[#2EE6C5]'
                  : 'text-[#3D515C] dark:text-slate-400'
              }`}
            >
              <ShieldCheck className="h-3.5 w-3.5" />
              Independent Replication Only ({trueIndexV2.independent_only.ranked_models.length} models)
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <PillSwitch
              testId="toggle-ow"
              label="Open-weight only"
              checked={openWeightOn}
              onToggle={() => setOpenWeightOn((prev) => !prev)}
              icon={<Cpu className="h-3.5 w-3.5" />}
            />

            <div className="flex items-center gap-1 text-xs">
              <span className="font-semibold text-[#3D515C] dark:text-slate-400">VRAM:</span>
              {(['all', 8, 24, 80] as const).map((cap) => (
                <button
                  key={String(cap)}
                  type="button"
                  disabled={!openWeightOn}
                  onClick={() => setVramCap(cap)}
                  className={`tactile rounded-lg border px-2 py-1 text-xs font-medium disabled:cursor-not-allowed disabled:opacity-40 ${
                    openWeightOn && vramCap === cap
                      ? 'border-[#0A8A7E] bg-[#E6F7F5] text-[#076E64] dark:border-[#2EE6C5]/50 dark:bg-teal-950/60 dark:text-[#2EE6C5]'
                      : 'border-[#DCE5E6] bg-white text-[#3D515C] dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-300'
                  }`}
                >
                  {cap === 'all' ? 'All' : `≤${cap}GB`}
                </button>
              ))}
            </div>

            <select
              aria-label="Filter ranked models by paradigm"
              value={paradigmFilter}
              onChange={(e) =>
                setParadigmFilter(
                  e.target.value as 'all' | 'generative_llm' | 'decision_classifier',
                )
              }
              className="rounded-lg border border-[#DCE5E6] bg-white px-2.5 py-1 text-xs font-medium text-[#3D515C] dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-200"
            >
              <option value="all">All Paradigms</option>
              <option value="generative_llm">Generative LLMs</option>
              <option value="decision_classifier">System One Classifiers</option>
            </select>

            <div className="surface-inset inline-flex items-center rounded-xl p-0.5 text-xs">
              {(
                [
                  ['all', 'All cohorts'],
                  ['2026-frontier', '2026 Frontier'],
                  ['2025-baseline', '2025 Baseline'],
                ] as const
              ).map(([val, label]) => (
                <button
                  key={val}
                  type="button"
                  data-testid={`cohort-${val}`}
                  onClick={() => setCohortFilter(val)}
                  className={`tactile rounded-lg px-2.5 py-1 font-semibold ${
                    cohortFilter === val
                      ? 'bg-white text-[#08131A] shadow-xs dark:bg-[#132230] dark:text-white'
                      : 'text-[#3D515C] dark:text-slate-400'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>

            <div className="flex flex-wrap items-center gap-1" data-testid="model-segment-tabs">
              {(
                [
                  ['all', 'All Segments'],
                  ['frontier_proprietary', 'Frontier Proprietary'],
                  ['open_weight', 'Open-Weight'],
                  ['edge_local', 'Edge ≤16GB'],
                  ['system_one_classifier', 'System One'],
                  ['emerging', 'Emerging'],
                ] as const
              ).map(([segKey, segLabel]) => (
                <button
                  key={segKey}
                  type="button"
                  onClick={() => {
                    setSegmentTab(segKey);
                    if (segKey === 'emerging') setEmergingOpen(true);
                  }}
                  className={`tactile rounded-lg border px-2.5 py-1 text-xs font-semibold ${
                    segmentTab === segKey
                      ? 'border-[#0A8A7E] bg-[#E6F7F5] text-[#076E64] dark:border-[#2EE6C5]/50 dark:bg-teal-950/60 dark:text-[#2EE6C5]'
                      : 'border-[#DCE5E6] bg-white text-[#3D515C] dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-300'
                  }`}
                >
                  {segLabel}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Live Bipartite Bridge Warning Banner */}
      {activeBridge.weak_bridge_warning && (
        <div
          data-testid="bridge-warning-banner"
          role="alert"
          className="flex items-start gap-3 rounded-2xl border border-[#FDE68A] bg-[#FFFBEB] p-4 text-xs text-[#92400E] sm:p-5 dark:border-amber-500/35 dark:bg-amber-950/55 dark:text-amber-200"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#D97706] dark:text-amber-400" />
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <p className="text-sm font-bold">
                Structural Bridge Fragility Warning (min_vertex_cut = {activeBridge.min_vertex_cut})
              </p>
              <span className="tnum rounded-md border border-[#FCD34D] bg-white/80 px-2 py-0.5 text-[11px] font-semibold text-[#92400E] dark:border-amber-500/40 dark:bg-amber-950/80 dark:text-amber-200">
                Fiedler λ₂ = {activeBridge.fiedler_value.toFixed(4)}
              </span>
              <span className="tnum rounded-md border border-[#FCD34D] bg-white/80 px-2 py-0.5 text-[11px] font-semibold text-[#92400E] dark:border-amber-500/40 dark:bg-amber-950/80 dark:text-amber-200">
                {activeBridge.n_models} models × {activeBridge.n_benchmarks} suites ({activeBridge.n_edges} edges)
              </span>
            </div>
            <p className="leading-relaxed">
              Cross-cohort comparisons between <strong>2025 baseline</strong> and{' '}
              <strong>2026 frontier</strong> models currently depend on a single bridging benchmark
              ({activeBridge.bridge_benchmarks.map((slug, idx) => (
                <span key={slug}>
                  {idx > 0 ? ', ' : ''}
                  <a
                    href={`/benchmarks/${slug}/`}
                    className="font-bold underline decoration-amber-500/60 underline-offset-2 hover:text-[#78350F] dark:hover:text-amber-100"
                  >
                    {benchmarkNames[slug] ?? slug}
                  </a>
                </span>
              ))}
              {activeBridge.bridge_models.length > 0 && (
                <span>
                  {activeBridge.bridge_benchmarks.length > 0 ? ' and model ' : ''}
                  {activeBridge.bridge_models.join(', ')}
                </span>
              )}
              ). Removing that articulation vertex splits the Clean Pool bipartite graph.
            </p>
          </div>
        </div>
      )}

      {/* Expandable v1 vs v2 Methodology Diff Drawer */}
      {diffDrawerOpen && (
        <div
          data-testid="v1-v2-diff-drawer"
          className="glass-card space-y-3 rounded-2xl border-[#0A8A7E]/30 p-4 sm:p-5 dark:border-[#2EE6C5]/30"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-bold text-[#08131A] dark:text-white">
                Reproducibility Audit: Clinical True Index v1 vs. Bradley-Terry v2
              </h3>
              <p className="text-xs text-[#3D515C] dark:text-slate-400">
                Comparing frozen v1 difficulty-adjusted means against v2 scale-invariant pairwise calibration ({v1VsV2Diff.n_overlap} overlapping models).
              </p>
            </div>
            <div className="tnum flex flex-wrap gap-2 text-xs font-semibold">
              <span className="rounded-lg bg-[#E6F7F5] px-2.5 py-1 text-[#076E64] dark:bg-teal-950/60 dark:text-[#2EE6C5]">
                Spearman ρ = {v1VsV2Diff.spearman_rho?.toFixed(4) ?? '—'}
              </span>
              <span className="rounded-lg bg-[#E6F7F5] px-2.5 py-1 text-[#076E64] dark:bg-teal-950/60 dark:text-[#2EE6C5]">
                Kendall τ-b = {v1VsV2Diff.kendall_tau_b?.toFixed(4) ?? '—'}
              </span>
              <span className="rounded-lg bg-[#EDF3F4] px-2.5 py-1 text-[#3D515C] dark:bg-[#132230] dark:text-slate-200">
                Max |Δ rank| = {v1VsV2Diff.max_abs_rank_shift}
              </span>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-[#DCE5E6] text-[#5A6F7B] dark:border-white/10 dark:text-slate-400">
                  <th className="py-2 pr-3 font-semibold">Model</th>
                  <th className="px-3 py-2 font-semibold">v1 Rank → v2 Rank</th>
                  <th className="px-3 py-2 font-semibold">Shift</th>
                  <th className="px-3 py-2 text-right font-semibold">v1 Score</th>
                  <th className="px-3 py-2 text-right font-semibold">v2 BT Index</th>
                  <th className="py-2 pl-3 text-right font-semibold">Clean Suites</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#DCE5E6]/70 dark:divide-white/8">
                {v1VsV2Diff.models.map((row) => (
                  <tr key={row.model_id}>
                    <td className="py-2 pr-3 font-semibold text-[#08131A] dark:text-white">
                      {row.name}
                    </td>
                    <td className="tnum px-3 py-2 text-[#3D515C] dark:text-slate-300">
                      #{row.v1_rank} → <strong className="text-[#076E64] dark:text-[#2EE6C5]">#{row.v2_rank}</strong>
                    </td>
                    <td className="px-3 py-2">
                      <RankShiftBadge shift={row.rank_delta} />
                    </td>
                    <td className="tnum px-3 py-2 text-right text-[#3D515C] dark:text-slate-300">
                      {row.v1_score.toFixed(2)}
                    </td>
                    <td className="tnum px-3 py-2 text-right font-bold text-[#08131A] dark:text-white">
                      {row.v2_score.toFixed(2)}
                    </td>
                    <td className="tnum py-2 pl-3 text-right text-[#5A6F7B] dark:text-slate-400">
                      {row.k_clean}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Clinical True Index v2 Ranked Leaderboard */}
      {filteredRanked.length === 0 ? (
        <div
          data-testid="true-index-empty"
          className="glass-card rounded-2xl p-8 text-center text-sm text-[#475569] dark:text-slate-400"
        >
          No ranked models match the active hardware / cohort filter combination (minimum{' '}
          {trueIndexV2.config.min_clean_suites_for_rank} Clean Pool benchmarks required).
        </div>
      ) : (
        <div className="glass-card overflow-x-auto rounded-2xl border-[#0A8A7E]/30 dark:border-[#2EE6C5]/30">
          <table className="w-full min-w-[920px] border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-[#DCE5E6] bg-[#F5F8F8]/90 text-xs font-semibold text-[#3D515C] dark:border-white/10 dark:bg-[#070F16]/80 dark:text-slate-300">
                <th className="w-12 px-4 py-3 text-right">Rank</th>
                <th className="w-14 px-2 py-3 text-center">vs v1</th>
                <th className="px-3 py-3">Model</th>
                <th className="px-3 py-3">BT Index (0–100)</th>
                <th className="px-3 py-3">95% Bootstrap CI</th>
                <th className="px-3 py-3">LOBO Rank Range</th>
                <th className="px-3 py-3">Harness / Length Variance</th>
                <th className="px-4 py-3 text-right">Clean Coverage</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#DCE5E6]/75 dark:divide-white/8">
              {filteredRanked.map((r) => {
                const meta = modelMetaById[r.model_id];
                const diffRow = !independentOnly ? v1DiffById[r.model_id] : undefined;
                const shift = diffRow ? diffRow.rank_delta : null;
                const hasHarnessVar =
                  r.max_harness_range_pp !== null && r.max_harness_range_pp > 0;
                const hasLenPenalty =
                  r.length_penalty_observed_pp !== null && r.length_penalty_observed_pp > 0;

                return (
                  <tr
                    key={r.model_id}
                    data-testid="true-index-row"
                    data-model-id={r.model_id}
                    data-rank={r.bt_rank}
                    className="transition-colors hover:bg-[#F5F8F8] dark:hover:bg-white/[0.03]"
                  >
                    <td className="tnum px-4 py-3.5 text-right text-sm font-extrabold text-[#076E64] dark:text-[#2EE6C5]">
                      #{r.bt_rank}
                    </td>
                    <td className="px-2 py-3.5 text-center">
                      <RankShiftBadge shift={shift} />
                    </td>
                    <td className="px-3 py-3.5">
                      <div className="flex items-center gap-1.5">
                        <span className="text-sm font-semibold text-[#08131A] dark:text-white">
                          {r.name}
                        </span>
                        {r.open_weight && (
                          <span className="inline-flex items-center gap-1 rounded bg-[#EFF6FF] px-1.5 py-0.5 text-xs font-semibold text-[#2563EB] dark:bg-sky-950/70 dark:text-sky-300">
                            <Cpu className="h-2.5 w-2.5" />
                            Open
                          </span>
                        )}
                      </div>
                      <div className="mt-0.5 text-[11px] text-[#5A6F7B] dark:text-slate-400">
                        {meta?.developer ?? ''} · {meta?.cohort ?? ''}
                        {r.min_vram_gb ? ` · ≤${r.min_vram_gb}GB VRAM` : ''}
                      </div>
                    </td>
                    <td className="px-3 py-3.5">
                      <div className="tnum text-sm font-extrabold text-[#08131A] dark:text-white">
                        {r.bt_index.toFixed(2)}
                      </div>
                      <div className="tnum text-xs text-[#5A6F7B] dark:text-slate-400">
                        θ = {r.theta >= 0 ? '+' : ''}
                        {r.theta.toFixed(3)}
                      </div>
                    </td>
                    <td className="px-3 py-3.5">
                      <div className="flex items-center gap-2.5">
                        <CIWhisker
                          value={r.bt_index}
                          ciLow={r.ci_low}
                          ciHigh={r.ci_high}
                          isDark={isDark}
                        />
                        <span className="tnum text-[11px] font-medium text-[#3D515C] dark:text-slate-300">
                          [{r.ci_low.toFixed(1)}, {r.ci_high.toFixed(1)}]
                        </span>
                      </div>
                    </td>
                    <td className="px-3 py-3.5">
                      <div
                        className="tnum font-semibold text-[#08131A] dark:text-slate-200"
                        title={
                          r.most_influential_benchmark
                            ? `Most influential benchmark: ${benchmarkNames[r.most_influential_benchmark] ?? r.most_influential_benchmark} (max shift ${r.lobo_max_rank_shift})`
                            : undefined
                        }
                      >
                        Rank #{r.lobo_best_rank}–#{r.lobo_worst_rank}
                      </div>
                      {r.most_influential_benchmark && (
                        <div className="text-xs text-[#5A6F7B] dark:text-slate-400">
                          Top driver:{' '}
                          <a
                            href={`/benchmarks/${r.most_influential_benchmark}/`}
                            className="font-medium text-[#076E64] hover:underline dark:text-[#2EE6C5]"
                          >
                            {benchmarkNames[r.most_influential_benchmark] ?? r.most_influential_benchmark}
                          </a>
                        </div>
                      )}
                    </td>
                    <td className="px-3 py-3.5">
                      <div className="flex flex-wrap gap-1">
                        {hasHarnessVar && (
                          <span className="tnum rounded-full border border-[#FDE68A] bg-[#FFFBEB] px-2 py-0.5 text-xs font-semibold text-[#B45309] dark:border-amber-500/40 dark:bg-amber-950/60 dark:text-amber-300">
                            Harness Δ {r.max_harness_range_pp?.toFixed(1)}pp
                          </span>
                        )}
                        {hasLenPenalty && (
                          <span className="tnum rounded-full border border-[#FECACA] bg-[#FEF2F2] px-2 py-0.5 text-xs font-semibold text-[#DC2626] dark:border-rose-500/40 dark:bg-rose-950/60 dark:text-rose-300">
                            Verbosity −{r.length_penalty_observed_pp?.toFixed(1)}pp
                          </span>
                        )}
                        {!hasHarnessVar && !hasLenPenalty && (
                          <span className="text-[11px] text-[#94A3B8] dark:text-slate-500">—</span>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3.5 text-right">
                      <div className="tnum font-semibold text-[#08131A] dark:text-slate-200">
                        {r.k_clean} clean
                      </div>
                      <div className="tnum text-xs text-[#5A6F7B] dark:text-slate-400">
                        {r.independent_clean_count} indep.
                      </div>
                      <button
                        type="button"
                        onClick={() => {
                          setGovModelId(r.model_id);
                          setGovCopied(false);
                        }}
                        className="mt-1 inline-flex min-h-[36px] items-center rounded border border-[#DCE5E6] px-2.5 py-1 text-xs font-semibold text-[#076E64] hover:bg-[#E6F7F5] sm:min-h-[32px] dark:border-white/15 dark:text-[#2EE6C5] dark:hover:bg-teal-950/50"
                      >
                        Governance Card
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      <AnalystActionBar
        compact={true}
        filename={`medbench-audit-true-index-${independentOnly ? 'indep' : 'all'}.csv`}
        rowLabel="ranked models"
        dataAsOf={dataAsOf}
        treeSha256={treeSha256}
        activeBenchmarkSlugs={activePoolView.clean_pool}
        filterSummary={`${independentOnly ? 'Independent Replication Only' : 'All Clean Pool'}${openWeightOn ? ', Open-Weight' : ''}${cohortFilter !== 'all' ? `, ${cohortFilter}` : ''}`}
        dqSummary={dqSummary}
        publicationModels={filteredRanked.map((rm): PublicationModelRow => {
          const mv2 = modelsV2.find((m) => m.id === rm.model_id);
          return {
            model_id: rm.model_id,
            name: rm.name,
            bt_rank: rm.bt_rank,
            bt_index: rm.bt_index,
            ci_low: rm.ci_low,
            ci_high: rm.ci_high,
            k_clean: rm.k_clean,
            open_weight: rm.open_weight,
            input_cost_per_1m_usd: mv2?.input_cost_per_1m_usd ?? null,
            output_cost_per_1m_usd: mv2?.output_cost_per_1m_usd ?? null,
            license_spdx: mv2?.license_spdx ?? null,
          };
        })}
        columns={[
          { key: 'bt_rank', label: 'bt_rank' },
          { key: 'model_id', label: 'model_id' },
          { key: 'name', label: 'name' },
          { key: 'bt_index', label: 'bt_index' },
          { key: 'ci_low', label: 'ci_low' },
          { key: 'ci_high', label: 'ci_high' },
          { key: 'k_clean', label: 'k_clean' },
          { key: 'independent_clean_count', label: 'independent_clean_count' },
          { key: 'open_weight', label: 'open_weight' },
        ]}
        rows={filteredRanked.map((rm) => ({
          bt_rank: rm.bt_rank,
          model_id: rm.model_id,
          name: rm.name,
          bt_index: rm.bt_index,
          ci_low: rm.ci_low,
          ci_high: rm.ci_high,
          k_clean: rm.k_clean,
          independent_clean_count: rm.independent_clean_count,
          open_weight: rm.open_weight,
        }))}
      />

      {/* 1-Click Model Governance Audit Card Modal */}
      {govModelId && (() => {
        const rm = activePoolView.ranked_models.find((x) => x.model_id === govModelId);
        const mv2 = modelV2ById[govModelId] as (ModelV2Entry & { v3?: Record<string, unknown> }) | undefined;
        if (!rm) return null;
        const v3m = (mv2?.v3 ?? {}) as Record<string, unknown>;
        const govPayload = {
          schema: 'medbench-audit-governance-card-v1',
          version: '4.0.1',
          scope_disclaimer:
            'Independent research & procurement transparency dossier — not FDA clearance, clinical validation, or legal advice.',
          model_id: rm.model_id,
          model_name: rm.name,
          bt_rank: rm.bt_rank,
          bt_index: rm.bt_index,
          ci_95: [rm.ci_low, rm.ci_high],
          k_clean: rm.k_clean,
          independent_clean_count: rm.independent_clean_count,
          lobo_rank_range: [rm.lobo_best_rank, rm.lobo_worst_rank],
          most_influential_benchmark: rm.most_influential_benchmark ?? null,
          hipaa_baa_posture: mv2?.hipaa_baa_posture ?? 'unknown',
          zdr_available: v3m.zdr_available ?? null,
          snapshot_pinning: v3m.snapshot_pinning ?? 'unknown',
          supersedes_model_id: v3m.supersedes_model_id ?? null,
          data_as_of: dataAsOf,
          registry_tree_sha256: treeSha256,
          zenodo_concept_doi: '10.5281/zenodo.25037360',
          zenodo_v4_0_0_doi: '10.5281/zenodo.25485733',
          osf_separation_note: 'Software/dataset archive; rubric & inclusion not OSF-preregistered.',
        };
        const govMarkdown = [
          `# MedBench Audit v4.0.1 — Model Governance Card: ${rm.name} (\`${rm.model_id}\`)`,
          `- **Scope Disclaimer:** ${govPayload.scope_disclaimer}`,
          `- **Clinical True Index v2:** ${rm.bt_index.toFixed(2)} (95% CI [${rm.ci_low.toFixed(1)}, ${rm.ci_high.toFixed(1)}], rank #${rm.bt_rank})`,
          `- **Clean Pool Coverage:** ${rm.k_clean} suites (${rm.independent_clean_count} independent Tier A/B)`,
          `- **LOBO Rank Range:** #${rm.lobo_best_rank}–#${rm.lobo_worst_rank} (top driver: ${rm.most_influential_benchmark ?? 'none'})`,
          `- **HIPAA BAA Posture:** ${mv2?.hipaa_baa_posture ?? 'unknown'}`,
          `- **Zero Data Retention (ZDR):** ${v3m.zdr_available === true ? 'Available' : v3m.zdr_available === false ? 'Not verified' : 'Unknown'}`,
          `- **Snapshot Pinning:** ${String(v3m.snapshot_pinning ?? 'unknown')}`,
          `- **Lineage Supersedes:** ${String(v3m.supersedes_model_id ?? 'none')}`,
          `- **Concept DOI:** https://doi.org/10.5281/zenodo.25037360 (${govPayload.osf_separation_note})`,
          `- **Snapshot Date:** ${dataAsOf} · Registry SHA-256: \`${treeSha256.slice(0, 12)}\``,
        ].join('\n');
        const downloadText = (filename: string, content: string, mime: string) => {
          const blob = new Blob([content], { type: mime });
          const url = URL.createObjectURL(blob);
          const a = document.createElement('a');
          a.href = url;
          a.download = filename;
          document.body.appendChild(a);
          a.click();
          document.body.removeChild(a);
          URL.revokeObjectURL(url);
        };
        return (
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="governance-card-title"
            data-testid="governance-audit-card"
            onClick={(e) => {
              if (e.target === e.currentTarget) setGovModelId(null);
            }}
            onKeyDown={(e) => {
              if (e.key === 'Escape') setGovModelId(null);
            }}
            tabIndex={-1}
            className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-[#08131A]/75 p-4 backdrop-blur-xs"
          >
            <div className="glass-card max-h-[88vh] w-full max-w-2xl space-y-4 overflow-y-auto rounded-2xl border border-[#0A8A7E]/40 bg-white p-5 shadow-2xl dark:bg-[#0B121B]">
              <div className="flex flex-wrap items-start justify-between gap-2 border-b border-[#DCE5E6] pb-3 dark:border-white/10">
                <div className="min-w-0">
                  <h3 id="governance-card-title" className="text-base font-bold text-[#08131A] dark:text-white">
                    CHAI-Aligned Model Governance Card — {rm.name}
                  </h3>
                  <p className="mt-0.5 text-xs text-[#5A6F7B] dark:text-slate-400">
                    v4.0.1 · Snapshot {dataAsOf} · Concept DOI: 10.5281/zenodo.25037360 (strictly separated from OSF)
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setGovModelId(null)}
                  aria-label="Close governance card"
                  className="rounded-lg border border-[#DCE5E6] px-2.5 py-1.5 text-xs font-semibold text-[#3D515C] hover:border-[#0A8A7E] dark:border-white/15 dark:text-slate-300"
                >
                  Close
                </button>
              </div>
              <p className="rounded-lg border border-amber-500/30 bg-amber-50/70 px-3 py-2 text-[11px] text-amber-900 dark:bg-amber-950/30 dark:text-amber-200">
                {govPayload.scope_disclaimer}
              </p>
              <pre className="w-full max-w-full overflow-x-auto rounded-xl bg-[#0B1218] p-3 text-[11px] leading-relaxed text-slate-200">
                {govMarkdown}
              </pre>
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => {
                    void safeCopyText(govMarkdown).then(() => setGovCopied(true));
                  }}
                  className="rounded-lg bg-[#0A8A7E] px-3 py-1.5 text-xs font-bold text-white hover:bg-[#076E64] dark:bg-[#2EE6C5] dark:text-[#061319]"
                >
                  {govCopied ? 'Copied Markdown!' : 'Copy Markdown'}
                </button>
                <button
                  type="button"
                  onClick={() =>
                    downloadText(
                      `governance-card-${rm.model_id}.json`,
                      JSON.stringify(govPayload, null, 2) + '\n',
                      'application/json;charset=utf-8',
                    )
                  }
                  className="rounded-lg border border-[#DCE5E6] px-3 py-1.5 text-xs font-semibold text-[#08131A] hover:border-[#0A8A7E] dark:border-white/15 dark:text-slate-200"
                >
                  Download JSON
                </button>
                <button
                  type="button"
                  onClick={() =>
                    downloadText(
                      `governance-card-${rm.model_id}.md`,
                      govMarkdown + '\n',
                      'text/markdown;charset=utf-8',
                    )
                  }
                  className="rounded-lg border border-[#DCE5E6] px-3 py-1.5 text-xs font-semibold text-[#08131A] hover:border-[#0A8A7E] dark:border-white/15 dark:text-slate-200"
                >
                  Download MD
                </button>
                <a
                  href={`/decide/?model=${encodeURIComponent(rm.model_id)}`}
                  className="ml-auto rounded-lg border border-[#0A8A7E]/40 px-3 py-1.5 text-xs font-bold text-[#076E64] no-underline hover:bg-[#E6F7F5] dark:border-[#2EE6C5]/40 dark:text-[#2EE6C5] dark:hover:bg-teal-950/40"
                >
                  Open in /decide/ →
                </a>
              </div>
            </div>
          </div>
        );
      })()}

      {/* Emerging / Partial-Coverage Collapsible Drawer (1-2 Clean Suites) */}
      {filteredEmerging.length > 0 && (
        <div data-testid="emerging-coverage-shelf" className="glass-card rounded-2xl p-4 sm:p-5">
          <button
            type="button"
            aria-expanded={emergingOpen}
            onClick={() => setEmergingOpen((prev) => !prev)}
            className="flex w-full flex-wrap items-center justify-between gap-2 text-left"
          >
            <div>
              <h3 className="text-sm font-bold text-[#08131A] dark:text-white">
                Emerging &amp; Partial-Coverage Models ({filteredEmerging.length})
              </h3>
              <p className="text-xs text-[#3D515C] dark:text-slate-400">
                Separated from Clean Pool Bradley-Terry rankings until ≥3 Clean Pool suites are verified (e.g. GPT-6.3 Astra).
              </p>
            </div>
            <span className="tnum inline-flex items-center gap-1 rounded-full border border-[#DCE5E6] bg-[#F5F8F8] px-2.5 py-0.5 text-[11px] font-semibold text-[#3D515C] dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-300">
              {emergingOpen ? 'Hide' : 'Expand'}
              {emergingOpen ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
            </span>
          </button>

          {emergingOpen && (
          <div className="mt-4 grid gap-3 md:grid-cols-2 lg:grid-cols-3">
            {filteredEmerging.map((pm) => {
              const meta = modelMetaById[pm.model_id];
              return (
                <div
                  key={pm.model_id}
                  data-testid="emerging-model-card"
                  className="surface-inset flex flex-col justify-between gap-2.5 rounded-xl p-3.5 text-xs"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5">
                        <span className="truncate font-bold text-[#08131A] dark:text-white">
                          {pm.name}
                        </span>
                        {pm.open_weight && (
                          <span className="inline-flex items-center rounded bg-[#EFF6FF] px-1.5 py-0.5 text-xs font-semibold text-[#2563EB] dark:bg-sky-950/70 dark:text-sky-300">
                            Open
                          </span>
                        )}
                      </div>
                      <p className="truncate text-[11px] text-[#5A6F7B] dark:text-slate-400">
                        {meta?.developer ?? ''}
                        {pm.min_vram_gb ? ` · ≤${pm.min_vram_gb}GB VRAM` : ''}
                      </p>
                    </div>
                    <span className="tnum shrink-0 rounded-full border border-[#FDE68A] bg-[#FFFBEB] px-2 py-0.5 text-[11px] font-bold text-[#92400E] dark:border-amber-500/35 dark:bg-amber-950/60 dark:text-amber-300">
                      {pm.k_clean}/3 clean
                    </span>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-1.5">
                    <div className="flex flex-wrap gap-1.5">
                      {pm.clean_benchmarks.map((slug) => (
                        <a
                          key={slug}
                          href={`/benchmarks/${slug}/`}
                          className="inline-flex items-center rounded-md border border-[#DCE5E6] bg-white px-2 py-0.5 text-[11px] font-medium text-[#076E64] no-underline hover:border-[#0A8A7E] dark:border-white/15 dark:bg-[#0C1620] dark:text-[#2EE6C5]"
                        >
                          {benchmarkNames[slug] ?? slug}
                        </a>
                      ))}
                    </div>
                    <span className="tnum font-semibold text-[#08131A] dark:text-slate-200">
                      Mean {pm.raw_clean_mean.toFixed(1)}%
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
          )}
        </div>
      )}

      {/* Exam-Maxxing Radar (preserved from v1) */}
      {examRows.length > 0 && (
        <div className="glass-card rounded-2xl p-5 sm:p-6">
          <div className="mb-3 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h3 className="text-sm font-bold text-[#08131A] dark:text-white">
                Exam-Maxxing Radar (Cohort-Relative Boost)
              </h3>
              <p className="text-xs text-[#3D515C] dark:text-slate-400">
                Exposed Pool Mean minus Clean Pool Mean, centered on cohort median (
                <span className="tnum font-semibold text-[#08131A] dark:text-white">
                  {defaultScenario.median_boost_pp !== null
                    ? `${defaultScenario.median_boost_pp >= 0 ? '+' : ''}${defaultScenario.median_boost_pp.toFixed(1)}pp`
                    : 'N/A'}
                </span>
                ). Coral red (≥ +8.0pp) signals disproportionate board-exam memorization.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-3 text-[11px]">
              <span className="inline-flex items-center gap-1.5 text-[#DC2626] dark:text-rose-400">
                <span className="h-2.5 w-2.5 rounded-xs bg-[#DC2626] dark:bg-rose-400" />
                High Exam-Maxxing (≥+8pp)
              </span>
              <span className="inline-flex items-center gap-1.5 text-[#059669] dark:text-emerald-400">
                <span className="h-2.5 w-2.5 rounded-xs bg-[#059669] dark:bg-emerald-400" />
                Strong Generalization (≤+1pp)
              </span>
            </div>
          </div>

          <EChart
            option={examOption}
            height={Math.max(260, examRows.length * 28 + 60)}
            ariaLabel="Diverging horizontal bar chart of Cohort-Relative Exam-Maxxing Boost by model"
          />

          {missingExamRows.length > 0 && (
            <p className="mt-2 text-[11px] text-[#64748B] dark:text-slate-400">
              Excluded from Exam-Maxxing Radar (requires ≥2 bounded Clean &amp; ≥2 Exposed benchmarks; pairwise win-rate suites excluded):{' '}
              {missingExamRows.map((m) => m.name).join(', ')}.
            </p>
          )}
        </div>
      )}

      {(defaultScenario.pairwise_win_rate_benchmarks?.length ?? 0) > 0 && (
        <div
          data-testid="pairwise-quarantine-panel"
          className="glass-card space-y-3 rounded-2xl border-[#99F6E4]/60 p-5 sm:p-6 dark:border-[#2EE6C5]/25"
        >
          <div>
            <h3 className="text-sm font-bold text-[#08131A] dark:text-white">
              Quarantined Pairwise Win-Rate Anchor (
              {(defaultScenario.pairwise_win_rate_benchmarks ?? [])
                .map((slug) => benchmarkNames[slug] ?? slug)
                .join(', ')}
              )
            </h3>
            <p className="mt-1 text-xs text-[#3D515C] dark:text-slate-400">
              Pairwise win rates average ~50% against peer pools by construction and are not subtractable from MCQ accuracy. Reported separately from Exam-Maxxing subtraction above.
            </p>
          </div>
          <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
            {examCandidateRows
              .filter((r) => Object.keys(r.pairwise_win_rate_scores ?? {}).length > 0)
              .map((r) => (
                <div
                  key={`pw-${r.model_id}`}
                  className="surface-inset flex items-center justify-between rounded-xl px-3 py-2 text-xs"
                >
                  <span className="truncate font-semibold text-[#08131A] dark:text-white">
                    {r.name}
                  </span>
                  <span className="tnum font-bold text-[#076E64] dark:text-[#2EE6C5]">
                    {Object.entries(r.pairwise_win_rate_scores ?? {})
                      .map(([slug, val]) => `${benchmarkNames[slug] ?? slug}: ${val.toFixed(1)}%`)
                      .join(' · ')}
                  </span>
                </div>
              ))}
          </div>
        </div>
      )}

      {/* Expandable Methodology Details */}
      <details className="glass-card rounded-2xl p-4 text-xs">
        <summary className="inline-flex cursor-pointer items-center gap-1.5 font-semibold text-[#0F172A] dark:text-white">
          <Info className="h-3.5 w-3.5 text-[#0D9488] dark:text-teal-400" />
          Statistical Engine v2 Contract &amp; Clean Pool Diagnostics ({trueIndexV2.convergence.iterations} MM iterations, seed = {trueIndexV2.config.bootstrap_seed})
        </summary>
        <div className="mt-3 space-y-3 text-[#475569] dark:text-slate-400">
          <pre className="overflow-x-auto rounded-xl border border-slate-800 bg-[#0B0F19] p-3 font-mono text-[11px] text-[#E2E8F0]">
{`y_{ij,b}        = sigmoid((score_{i,b} - score_{j,b}) / sigma_b)   [scale-invariant]
BT_Index_m     = 100 * sigmoid(theta_m)   [MM converged, prior epsilon = 0.5, sum(theta) = 0]
BridgeGraph    = (M_elig, B_clean, E)     [Fiedler lambda_2 = ${activeBridge.fiedler_value.toFixed(4)}, min_vertex_cut = ${activeBridge.min_vertex_cut}]`}
          </pre>
          <div className="flex flex-wrap gap-1.5">
            {activePoolView.clean_pool.map((slug) => (
              <a
                key={slug}
                href={`/benchmarks/${slug}/`}
                className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-2 py-0.5 text-[11px] font-medium text-[#0F766E] hover:border-[#0D9488] hover:underline dark:border-slate-700 dark:bg-slate-800 dark:text-teal-300"
              >
                {benchmarkNames[slug] ?? slug}
              </a>
            ))}
          </div>
        </div>
      </details>
    </section>
  );
}
