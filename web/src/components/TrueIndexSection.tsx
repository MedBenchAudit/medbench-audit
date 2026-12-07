import { useEffect, useMemo, useRef, useState } from 'react';
import type { EChartsCoreOption } from 'echarts/core';
import { AlertTriangle, Cpu, Info } from 'lucide-react';
import { buildScenarioKey, type OpenWeightOption } from '../lib/scenario';
import { useTheme } from '../lib/theme';
import { readParams, writeParams } from '../lib/urlState';
import type {
  DisconnectedComponent,
  ModelEntry,
  PartialCoverageModel,
  ScenarioModelRow,
  ScenarioResult,
  ScenariosBundle,
} from '../lib/types';
import EChart from './EChart';

function checkBipartiteConnectivity(
  rows: ScenarioModelRow[],
): { connected: boolean; components: DisconnectedComponent[] } {
  if (rows.length <= 1) return { connected: true, components: [] };
  const byMid = new Map(rows.map((r) => [r.model_id, r]));
  const benchToModels = new Map<string, string[]>();
  for (const r of rows) {
    for (const b of r.clean_benchmarks) {
      const list = benchToModels.get(b) ?? [];
      list.push(r.model_id);
      benchToModels.set(b, list);
    }
  }
  const visited = new Set<string>();
  const components: DisconnectedComponent[] = [];
  for (const start of [...byMid.keys()].sort()) {
    if (visited.has(start)) continue;
    const queue = [start];
    visited.add(start);
    const compModels: string[] = [];
    const compBenches = new Set<string>();
    while (queue.length > 0) {
      const cur = queue.shift() as string;
      compModels.push(cur);
      const row = byMid.get(cur);
      if (!row) continue;
      for (const b of row.clean_benchmarks) {
        compBenches.add(b);
        for (const nxt of benchToModels.get(b) ?? []) {
          if (!visited.has(nxt)) {
            visited.add(nxt);
            queue.push(nxt);
          }
        }
      }
    }
    components.push({
      models: compModels.sort(),
      benchmarks: [...compBenches].sort(),
    });
  }
  if (components.length <= 1) return { connected: true, components: [] };
  components.sort((a, b) => b.models.length - a.models.length || a.models[0].localeCompare(b.models[0]));
  return { connected: false, components };
}

interface TrueIndexSectionProps {
  defaultScenario: ScenarioResult;
  models: ModelEntry[];
  benchmarkNames: Record<string, string>;
}

const ROW_HEIGHT = 56;

function PillSwitch({
  testId,
  label,
  checked,
  onToggle,
  amber = false,
  icon,
}: {
  testId: string;
  label: string;
  checked: boolean;
  onToggle: () => void;
  amber?: boolean;
  icon?: React.ReactNode;
}) {
  const trackCls = checked
    ? amber
      ? 'bg-[#D97706] dark:bg-amber-500'
      : 'bg-[#0A8A7E] dark:bg-[#2EE6C5]'
    : 'bg-[#B8C8CA] dark:bg-slate-700';

  return (
    <button
      type="button"
      data-testid={testId}
      aria-pressed={checked}
      onClick={onToggle}
      className={`tactile inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-xs font-medium ${
        checked
          ? amber
            ? 'border-[#FDE68A] bg-[#FFFBEB] text-[#92400E] dark:border-amber-500/40 dark:bg-amber-950/50 dark:text-amber-200'
            : 'border-[#0A8A7E]/40 bg-[#E6F7F5] text-[#076E64] dark:border-[#2EE6C5]/40 dark:bg-teal-950/50 dark:text-[#2EE6C5]'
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
  ci,
  minVal,
  maxVal,
  isDark,
}: {
  value: number;
  ci: [number, number] | null;
  minVal: number;
  maxVal: number;
  isDark: boolean;
}) {
  const span = Math.max(10, maxVal - minVal);
  const pos = (v: number) => Math.max(4, Math.min(96, ((v - minVal) / span) * 92 + 4));
  const cx = pos(value);
  const lo = ci ? pos(ci[0]) : cx;
  const hi = ci ? pos(ci[1]) : cx;

  return (
    <svg
      width="96"
      height="16"
      viewBox="0 0 100 16"
      className="shrink-0"
      aria-label={ci ? `Score ${value.toFixed(1)}, 95% CI ${ci[0]} to ${ci[1]}` : `Score ${value.toFixed(1)}`}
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
      {ci && (
        <>
          <line x1={lo} y1="8" x2={hi} y2="8" stroke={isDark ? '#2DD4BF' : '#0D9488'} strokeWidth="2.5" />
          <line x1={lo} y1="4" x2={lo} y2="12" stroke={isDark ? '#2DD4BF' : '#0D9488'} strokeWidth="1.5" />
          <line x1={hi} y1="4" x2={hi} y2="12" stroke={isDark ? '#2DD4BF' : '#0D9488'} strokeWidth="1.5" />
        </>
      )}
      <circle cx={cx} cy="8" r="3.5" fill={isDark ? '#F8FAFC' : '#0F172A'} />
    </svg>
  );
}

function RankShiftBadge({ shift }: { shift: number | null }) {
  if (shift === null || shift === 0) {
    return (
      <span className="tnum inline-flex min-w-[34px] items-center justify-center rounded-full bg-[#F1F5F9] px-1.5 py-0.5 text-[11px] font-semibold text-[#64748B] dark:bg-slate-800 dark:text-slate-400">
        —
      </span>
    );
  }
  if (shift > 0) {
    return (
      <span className="tnum rank-glow-pos inline-flex min-w-[34px] items-center justify-center rounded-full bg-emerald-500/15 px-2 py-0.5 text-[11px] font-bold text-[#059669] ring-1 ring-emerald-500/30 dark:text-emerald-300">
        +{shift}
      </span>
    );
  }
  return (
    <span className="tnum rank-glow-neg inline-flex min-w-[34px] items-center justify-center rounded-full bg-rose-500/15 px-2 py-0.5 text-[11px] font-bold text-[#DC2626] ring-1 ring-rose-500/30 dark:text-rose-300">
      {shift}
    </span>
  );
}

export default function TrueIndexSection({
  defaultScenario,
  models,
  benchmarkNames,
}: TrueIndexSectionProps) {
  const { isDark } = useTheme();
  const [excludeSaturated, setExcludeSaturated] = useState(true);
  const [excludeContaminated, setExcludeContaminated] = useState(true);
  const [independentOnly, setIndependentOnly] = useState(false);
  const [includeUnverified, setIncludeUnverified] = useState(true);
  const [openWeightOn, setOpenWeightOn] = useState(false);
  const [vramCap, setVramCap] = useState<'all' | 8 | 24 | 80>('all');
  const [cohortFilter, setCohortFilter] = useState<'all' | '2026-frontier' | '2025-baseline'>('all');
  const [mode, setMode] = useState<'adjusted' | 'raw'>('adjusted');
  const [hydrated, setHydrated] = useState(false);

  const [bundle, setBundle] = useState<ScenariosBundle | null>(null);
  const [loadingBundle, setLoadingBundle] = useState(false);
  const fetchedRef = useRef(false);

  const ensureBundle = () => {
    if (fetchedRef.current) return;
    fetchedRef.current = true;
    setLoadingBundle(true);
    fetch('/api/v1/true_index.json')
      .then((res) => res.json())
      .then((data: ScenariosBundle) => {
        setBundle(data);
      })
      .catch(() => {
        fetchedRef.current = false;
      })
      .finally(() => setLoadingBundle(false));
  };

  useEffect(() => {
    const p = readParams();
    let changedFromDefault = false;
    if (p.get('es') === '0') {
      setExcludeSaturated(false);
      changedFromDefault = true;
    }
    if (p.get('ec') === '0') {
      setExcludeContaminated(false);
      changedFromDefault = true;
    }
    if (p.get('io') === '1') {
      setIndependentOnly(true);
      changedFromDefault = true;
    }
    if (p.get('iu') === '0') {
      setIncludeUnverified(false);
      changedFromDefault = true;
    }
    if (p.get('ow') === '1') {
      setOpenWeightOn(true);
      changedFromDefault = true;
    }
    const v = p.get('vram');
    if (v === '8' || v === '24' || v === '80') {
      setVramCap(Number(v) as 8 | 24 | 80);
      changedFromDefault = true;
    }
    if (p.get('mode') === 'raw') {
      setMode('raw');
    }
    const ch = p.get('cohort');
    if (ch === '2026-frontier' || ch === '2025-baseline') {
      setCohortFilter(ch);
    }
    if (changedFromDefault) {
      ensureBundle();
    }
    setHydrated(true);
  }, []);

  useEffect(() => {
    if (!hydrated) return;
    writeParams(
      {
        es: excludeSaturated ? '1' : '0',
        ec: excludeContaminated ? '1' : '0',
        io: independentOnly ? '1' : '0',
        iu: includeUnverified ? '1' : '0',
        ow: openWeightOn ? '1' : '0',
        vram: openWeightOn ? String(vramCap) : null,
        cohort: cohortFilter,
        mode,
      },
      { es: '1', ec: '1', io: '0', iu: '1', ow: '0', vram: 'all', cohort: 'all', mode: 'adjusted' },
    );
  }, [
    hydrated,
    excludeSaturated,
    excludeContaminated,
    independentOnly,
    includeUnverified,
    openWeightOn,
    vramCap,
    cohortFilter,
    mode,
  ]);

  const openWeightOpt: OpenWeightOption = openWeightOn ? vramCap : null;
  const scenarioKey = buildScenarioKey({
    excludeSaturated,
    excludeContaminated,
    independentOnly,
    includeUnverified,
    openWeight: openWeightOpt,
  });

  const activeScenario: ScenarioResult = useMemo(() => {
    if (scenarioKey === defaultScenario.key) return defaultScenario;
    if (bundle && bundle.scenarios[scenarioKey]) return bundle.scenarios[scenarioKey];
    return defaultScenario;
  }, [scenarioKey, defaultScenario, bundle]);

  const modelMetaById = useMemo(
    () => Object.fromEntries(models.map((m) => [m.id, m])),
    [models],
  );

  const cohortModels = useMemo(
    () =>
      activeScenario.models.filter(
        (r) => cohortFilter === 'all' || modelMetaById[r.model_id]?.cohort === cohortFilter,
      ),
    [activeScenario, cohortFilter, modelMetaById],
  );

  const eligibleRows = useMemo(
    () => cohortModels.filter((r) => r.eligible),
    [cohortModels],
  );
  const ineligibleRows = useMemo(
    () => cohortModels.filter((r) => !r.eligible),
    [cohortModels],
  );

  const connectivity = useMemo(() => {
    if (cohortFilter === 'all') {
      return {
        connected: activeScenario.graph_connected,
        components: activeScenario.disconnected_components,
      };
    }
    return checkBipartiteConnectivity(eligibleRows);
  }, [activeScenario, cohortFilter, eligibleRows]);

  const partialRows: PartialCoverageModel[] = useMemo(
    () =>
      (activeScenario.partial_coverage_models ?? []).filter(
        (p) => cohortFilter === 'all' || modelMetaById[p.model_id]?.cohort === cohortFilter,
      ),
    [activeScenario, cohortFilter, modelMetaById],
  );

  const rawOrdered = useMemo(
    () => [...eligibleRows].sort((a, b) => (a.raw_rank ?? 999) - (b.raw_rank ?? 999)),
    [eligibleRows],
  );

  const trueOrdered = useMemo(() => {
    const rankKey = mode === 'adjusted' ? 'adjusted_rank' : 'raw_clean_rank';
    return [...eligibleRows].sort((a, b) => (a[rankKey] ?? 999) - (b[rankKey] ?? 999));
  }, [eligibleRows, mode]);

  const { minTrack, maxTrack } = useMemo(() => {
    const vals: number[] = [];
    for (const r of eligibleRows) {
      const v = mode === 'adjusted' ? r.adjusted_index : r.raw_clean_mean;
      const ci = mode === 'adjusted' ? r.adjusted_ci : r.raw_clean_ci;
      if (v !== null) vals.push(v);
      if (ci) {
        vals.push(ci[0], ci[1]);
      }
    }
    if (!vals.length) return { minTrack: 0, maxTrack: 100 };
    return {
      minTrack: Math.max(0, Math.floor(Math.min(...vals) - 3)),
      maxTrack: Math.min(100, Math.ceil(Math.max(...vals) + 3)),
    };
  }, [eligibleRows, mode]);

  const examRows = useMemo(
    () =>
      cohortModels
        .filter((r) => r.cohort_relative_boost_pp !== null)
        .sort((a, b) => (a.cohort_relative_boost_pp ?? 0) - (b.cohort_relative_boost_pp ?? 0)),
    [cohortModels],
  );

  const missingExamRows = useMemo(
    () => cohortModels.filter((r) => r.cohort_relative_boost_pp === null),
    [cohortModels],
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
            : isDark
              ? '#64748B'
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

  const anyUnverified = activeScenario.models.some((m) => m.includes_unverified);

  const toggle = (setter: React.Dispatch<React.SetStateAction<boolean>>) => {
    ensureBundle();
    setter((prev) => !prev);
  };

  return (
    <section aria-labelledby="true-index-heading" className="mb-12 space-y-5">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2
            id="true-index-heading"
            className="font-display text-2xl font-bold tracking-tight text-[#08131A] dark:text-white"
          >
            Clinical True Index v1 &amp; Exam-Maxxing Radar
          </h2>
          <p className="text-sm text-[#3D515C] dark:text-slate-400">
            Watch model rankings shift when saturated and leaked board-exam benchmarks are filtered out.
          </p>
        </div>
        {loadingBundle && (
          <span className="text-xs font-medium text-[#0A8A7E] dark:text-[#2EE6C5]">
            Loading scenario matrix…
          </span>
        )}
      </div>

      {/* Integrity Toggle Bar */}
      <div className="glass-card space-y-3 rounded-2xl p-4 sm:p-5">
        <div className="flex flex-wrap items-center gap-2">
          <PillSwitch
            testId="toggle-es"
            label="Exclude saturated"
            checked={excludeSaturated}
            onToggle={() => toggle(setExcludeSaturated)}
          />
          <PillSwitch
            testId="toggle-ec"
            label="Exclude contaminated"
            checked={excludeContaminated}
            onToggle={() => toggle(setExcludeContaminated)}
          />
          <PillSwitch
            testId="toggle-io"
            label="Independent runs only"
            checked={independentOnly}
            onToggle={() => toggle(setIndependentOnly)}
          />
          <PillSwitch
            testId="toggle-ow"
            label="Open-weight only"
            checked={openWeightOn}
            onToggle={() => toggle(setOpenWeightOn)}
            icon={<Cpu className="h-3.5 w-3.5" />}
          />
          <PillSwitch
            testId="toggle-iu"
            label="Include unverified drafts"
            checked={includeUnverified}
            onToggle={() => toggle(setIncludeUnverified)}
            amber
          />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#DCE5E6]/80 pt-3 dark:border-white/10">
          <div className="flex flex-wrap items-center gap-1.5 text-xs">
            <span className="font-semibold text-[#3D515C] dark:text-slate-400">VRAM cap:</span>
            {(['all', 8, 24, 80] as const).map((cap) => (
              <button
                key={String(cap)}
                type="button"
                disabled={!openWeightOn}
                onClick={() => {
                  ensureBundle();
                  setVramCap(cap);
                }}
                className={`tactile rounded-lg border px-2.5 py-1 text-xs font-medium disabled:cursor-not-allowed disabled:opacity-40 ${
                  openWeightOn && vramCap === cap
                    ? 'border-[#0A8A7E] bg-[#E6F7F5] text-[#076E64] dark:border-[#2EE6C5]/50 dark:bg-teal-950/60 dark:text-[#2EE6C5]'
                    : 'border-[#DCE5E6] bg-white text-[#3D515C] dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-300'
                }`}
              >
                {cap === 'all' ? 'All' : `≤${cap}GB`}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <div className="surface-inset inline-flex items-center rounded-xl p-0.5 text-xs">
              <span className="px-2 font-semibold text-[#3D515C] dark:text-slate-400">Cohort:</span>
              {(
                [
                  ['all', 'All'],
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

            <div className="surface-inset inline-flex rounded-xl p-0.5 text-xs">
              <button
                type="button"
                onClick={() => setMode('adjusted')}
                className={`tactile rounded-lg px-3 py-1 font-semibold ${
                  mode === 'adjusted'
                    ? 'bg-white text-[#08131A] shadow-xs dark:bg-[#132230] dark:text-white'
                    : 'text-[#3D515C] dark:text-slate-400'
                }`}
              >
                Difficulty-adjusted
              </button>
              <button
                type="button"
                data-testid="mode-raw"
                onClick={() => setMode('raw')}
                className={`tactile rounded-lg px-3 py-1 font-semibold ${
                  mode === 'raw'
                    ? 'bg-white text-[#08131A] shadow-xs dark:bg-[#132230] dark:text-white'
                    : 'text-[#3D515C] dark:text-slate-400'
                }`}
              >
                Raw mean
              </button>
            </div>
          </div>
        </div>
      </div>

      {anyUnverified && (
        <div className="flex items-start gap-2.5 rounded-xl border border-[#FDE68A] bg-[#FFFBEB] px-4 py-3 text-xs text-[#92400E] dark:border-amber-500/30 dark:bg-amber-950/50 dark:text-amber-200">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#D97706] dark:text-amber-400" />
          <p>
            <strong>Illustrative draft data:</strong> model scores are placeholder seed values pending
            verification and must not be cited.
          </p>
        </div>
      )}

      {!connectivity.connected && (
        <div
          data-testid="disconnected-graph-banner"
          role="alert"
          className="flex items-start gap-3 rounded-xl border border-[#FDE68A] bg-[#FFFBEB] px-4 py-3 text-xs text-[#92400E] dark:border-amber-500/35 dark:bg-amber-950/55 dark:text-amber-200"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#D97706] dark:text-amber-400" />
          <div className="space-y-1">
            <p className="font-bold">
              Disconnected Clean Pool Bipartite Graph ({connectivity.components.length} disjoint subgraphs)
            </p>
            <p className="leading-relaxed">
              Cross-cohort ranks are <strong>non-transitive</strong> because zero Clean Pool benchmarks bridge these model subsets. Compare models strictly within connected components:
            </p>
            <ul className="list-disc space-y-0.5 pl-4">
              {connectivity.components.map((comp, idx) => (
                <li key={idx}>
                  <strong>Component {idx + 1}:</strong>{' '}
                  {comp.models.map((mid) => modelMetaById[mid]?.name ?? mid).join(', ')} (
                  {comp.benchmarks.map((slug) => benchmarkNames[slug] ?? slug).join(', ')})
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}

      {eligibleRows.length === 0 ? (
        <div
          data-testid="true-index-empty"
          className="glass-card rounded-2xl p-8 text-center text-sm text-[#475569] dark:text-slate-400"
        >
          {!includeUnverified ? (
            <p>
              No verified score records yet. Toggle &ldquo;Include unverified drafts&rdquo; ON or
              populate verified measurements in <code className="font-mono text-xs">registry/scores/*.yaml</code>.
            </p>
          ) : activeScenario.models.every((m) => m.raw_unfiltered_mean === null) ? (
            <div className="mx-auto max-w-2xl space-y-2.5">
              <p className="font-semibold text-[#0F172A] dark:text-white">
                Awaiting Verified Model Evaluations (0 Score Records Loaded)
              </p>
              <p className="text-xs text-[#475569] dark:text-slate-400">
                All seeded RNG placeholder scores have been quarantined to{' '}
                <code className="font-mono">registry/backlog/draft_seed_archive/</code>. Populate
                verified model runs in <code className="font-mono">registry/scores/*.yaml</code>{' '}
                (≥3 Clean Pool benchmarks per model) to activate Clinical True Index v1 rankings.
              </p>
              <div className="flex flex-wrap items-center justify-center gap-2 pt-1 text-xs">
                {activeScenario.clean_pool.map((slug) => (
                  <a
                    key={slug}
                    href={`/benchmarks/${slug}/`}
                    className="rounded-full border border-[#99F6E4] bg-[#F0FDFA] px-2.5 py-1 font-semibold text-[#0F766E] transition-colors hover:border-[#0D9488] dark:border-teal-500/40 dark:bg-teal-950/50 dark:text-teal-300"
                  >
                    Clean Pool: {benchmarkNames[slug] ?? slug} ↗
                  </a>
                ))}
                <a
                  href="/methodology/#true-index-math"
                  className="rounded-full border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-1 font-medium text-[#475569] transition-colors hover:border-[#0D9488] hover:text-[#0F172A] dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300 dark:hover:text-white"
                >
                  True Index Math →
                </a>
                <a
                  href="/api/"
                  className="rounded-full border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-1 font-medium text-[#475569] transition-colors hover:border-[#0D9488] hover:text-[#0F172A] dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300 dark:hover:text-white"
                >
                  Inspect API →
                </a>
              </div>
            </div>
          ) : (
            <div className="mx-auto max-w-2xl space-y-2.5">
              <p className="font-semibold text-[#0F172A] dark:text-white">
                No models meet the minimum 3-benchmark Clean Pool coverage floor for this filter
                combination.
              </p>
              <p className="text-xs text-[#475569] dark:text-slate-400">
                Toggle &ldquo;Exclude contaminated&rdquo; OFF above to include HealthBench in the
                Clean Pool and view live ranked models, or inspect individual Clean Pool dossiers:
              </p>
              <div className="flex flex-wrap items-center justify-center gap-2 pt-1 text-xs">
                {activeScenario.clean_pool.map((slug) => (
                  <a
                    key={slug}
                    href={`/benchmarks/${slug}/`}
                    className="rounded-full border border-[#99F6E4] bg-[#F0FDFA] px-2.5 py-1 font-semibold text-[#0F766E] transition-colors hover:border-[#0D9488] dark:border-teal-500/40 dark:bg-teal-950/50 dark:text-teal-300"
                  >
                    Clean Pool: {benchmarkNames[slug] ?? slug} ↗
                  </a>
                ))}
              </div>
            </div>
          )}
        </div>
      ) : (
        <div className="grid gap-5 lg:grid-cols-2">
          {/* Before: Raw Unfiltered Leaderboard */}
          <div className="glass-card rounded-2xl p-4 sm:p-5">
            <div className="mb-3 flex items-center justify-between">
              <div>
                <h3 className="text-sm font-bold text-[#08131A] dark:text-white">
                  Before: Raw Unfiltered Leaderboard
                </h3>
                <p className="text-[11px] text-[#3D515C] dark:text-slate-400">
                  Unweighted mean across all covered benchmarks (including saturated &amp; exposed)
                </p>
              </div>
              <span className="tnum rounded-md bg-[#EBF1F2] px-2 py-0.5 text-[11px] font-semibold text-[#3D515C] dark:bg-[#132230] dark:text-slate-300">
                n = {rawOrdered.length}
              </span>
            </div>

            <div className="divide-y divide-[#DCE5E6]/75 dark:divide-white/8">
              {rawOrdered.map((r) => (
                <div
                  key={r.model_id}
                  className="flex h-[56px] items-center justify-between gap-2 px-2 text-xs"
                >
                  <div className="flex min-w-0 items-center gap-2.5">
                    <span className="tnum w-5 text-right font-bold text-[#5A6F7B] dark:text-slate-400">
                      {r.raw_rank}
                    </span>
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5">
                        <span className="truncate font-semibold text-[#08131A] dark:text-white">
                          {r.name}
                        </span>
                        {r.open_weight && (
                          <span
                            title={`Open-weight (${modelMetaById[r.model_id]?.license ?? 'Open'})`}
                            className="inline-flex items-center rounded bg-[#EFF6FF] px-1.5 py-0.5 text-[10px] font-semibold text-[#2563EB] dark:bg-sky-950/70 dark:text-sky-300"
                          >
                            Open
                          </span>
                        )}
                      </div>
                      <span className="text-[10px] text-[#5A6F7B] dark:text-slate-400">
                        {modelMetaById[r.model_id]?.developer ?? ''}
                      </span>
                    </div>
                  </div>
                  <span className="tnum text-sm font-bold text-[#08131A] dark:text-white">
                    {r.raw_unfiltered_mean?.toFixed(1) ?? '—'}%
                  </span>
                </div>
              ))}
            </div>
          </div>

          {/* After: Clinical True Index v1 (Animated Reorder) */}
          <div className="glass-card rounded-2xl border-[#0A8A7E]/30 p-4 sm:p-5 dark:border-[#2EE6C5]/30">
            <div className="mb-3 flex items-center justify-between">
              <div>
                <h3 className="text-sm font-bold text-[#076E64] dark:text-[#2EE6C5]">
                  After: Clinical True Index v1 ({mode === 'adjusted' ? 'Difficulty-Adjusted' : 'Raw Mean'})
                </h3>
                <p className="text-[11px] text-[#3D515C] dark:text-slate-400">
                  Clean Pool ({activeScenario.clean_pool.length} benchmarks) · 95% bootstrap CI
                </p>
              </div>
              {activeScenario.spearman_raw_vs_adjusted !== null && (
                <span className="tnum rounded-md bg-[#E6F7F5] px-2 py-0.5 text-[11px] font-semibold text-[#076E64] dark:bg-teal-950/60 dark:text-[#2EE6C5]">
                  Spearman ρ = {activeScenario.spearman_raw_vs_adjusted.toFixed(2)}
                </span>
              )}
            </div>

            <div className="relative" style={{ height: `${trueOrdered.length * ROW_HEIGHT}px` }}>
              {trueOrdered.map((r: ScenarioModelRow, idx: number) => {
                const rank = mode === 'adjusted' ? r.adjusted_rank : r.raw_clean_rank;
                const val = mode === 'adjusted' ? r.adjusted_index : r.raw_clean_mean;
                const ci = mode === 'adjusted' ? r.adjusted_ci : r.raw_clean_ci;
                const shift =
                  mode === 'adjusted' ? r.rank_shift_adjusted : r.rank_shift_raw_clean;

                return (
                  <div
                    key={r.model_id}
                    data-testid="true-index-row"
                    data-model-id={r.model_id}
                    data-rank={rank ?? idx + 1}
                    style={{
                      top: `${idx * ROW_HEIGHT}px`,
                      height: `${ROW_HEIGHT}px`,
                      transition: 'top 380ms cubic-bezier(0.22, 1, 0.36, 1)',
                    }}
                    className="absolute inset-x-0 flex items-center justify-between gap-2 border-b border-[#DCE5E6]/75 px-2 text-xs last:border-b-0 dark:border-white/8"
                  >
                    <div className="flex min-w-0 items-center gap-2">
                      <span className="tnum w-5 text-right font-bold text-[#076E64] dark:text-[#2EE6C5]">
                        {rank}
                      </span>
                      <RankShiftBadge shift={shift} />
                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5">
                          <span className="truncate font-semibold text-[#08131A] dark:text-white">
                            {r.name}
                          </span>
                          {r.open_weight && (
                            <Cpu
                              className="h-3 w-3 shrink-0 text-[#2563EB] dark:text-sky-400"
                              aria-label="Open-weight model"
                            />
                          )}
                        </div>
                        <span className="tnum text-[10px] text-[#5A6F7B] dark:text-slate-400">
                          {r.k_clean} clean · {ci ? `95% CI [${ci[0].toFixed(1)}, ${ci[1].toFixed(1)}]` : ''}
                        </span>
                      </div>
                    </div>

                    <div className="flex items-center gap-2.5">
                      <div className="hidden sm:block">
                        {val !== null && (
                          <CIWhisker
                            value={val}
                            ci={ci}
                            minVal={minTrack}
                            maxVal={maxTrack}
                            isDark={isDark}
                          />
                        )}
                      </div>
                      <span className="tnum w-12 text-right text-sm font-bold text-[#08131A] dark:text-white">
                        {val !== null ? `${val.toFixed(1)}%` : '—'}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      )}

      {/* Emerging / Partial-Coverage Shelf (1-2 Clean Suites) */}
      {partialRows.length > 0 && (
        <div data-testid="emerging-coverage-shelf" className="glass-card rounded-2xl p-4 sm:p-5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-bold text-[#08131A] dark:text-white">
                Emerging Coverage (1–2 Clean Suites)
              </h3>
              <p className="text-xs text-[#3D515C] dark:text-slate-400">
                Open-weight and newly released models with 1–2 verified Clean Pool scores awaiting a 3rd benchmark to enter ranked Clinical True Index standings.
              </p>
            </div>
            <span className="tnum rounded-full border border-[#DCE5E6] bg-[#F5F8F8] px-2.5 py-0.5 text-[11px] font-semibold text-[#3D515C] dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-300">
              {partialRows.length} partial model{partialRows.length === 1 ? '' : 's'}
            </span>
          </div>

          <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
            {partialRows.map((pm) => {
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
                          <span className="inline-flex items-center rounded bg-[#EFF6FF] px-1.5 py-0.5 text-[10px] font-semibold text-[#2563EB] dark:bg-sky-950/70 dark:text-sky-300">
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

                  <div className="flex flex-wrap gap-1.5">
                    {pm.clean_benchmarks.map((slug) => (
                      <a
                        key={slug}
                        href={`/benchmarks/${slug}/`}
                        className="tnum inline-flex items-center gap-1 rounded-md border border-[#DCE5E6] bg-white px-2 py-0.5 text-[11px] font-medium text-[#076E64] no-underline hover:border-[#0A8A7E] dark:border-white/15 dark:bg-[#0C1620] dark:text-[#2EE6C5] dark:hover:border-[#2EE6C5]"
                      >
                        <span>{benchmarkNames[slug] ?? slug}:</span>
                        <strong>{pm.clean_scores[slug]?.toFixed(1)}%</strong>
                      </a>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Exam-Maxxing Radar */}
      {examRows.length > 0 ? (
        <div className="glass-card rounded-2xl p-5 sm:p-6">
          <div className="mb-3 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h3 className="text-sm font-bold text-[#08131A] dark:text-white">
                Exam-Maxxing Radar (Cohort-Relative Boost)
              </h3>
              <p className="text-xs text-[#3D515C] dark:text-slate-400">
                Exposed Pool Mean minus Clean Pool Mean, centered on cohort median (
                <span className="tnum font-semibold text-[#08131A] dark:text-white">
                  {activeScenario.median_boost_pp !== null
                    ? `${activeScenario.median_boost_pp >= 0 ? '+' : ''}${activeScenario.median_boost_pp.toFixed(1)}pp`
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
              Excluded from Exam-Maxxing Radar (requires ≥2 Clean &amp; ≥2 Exposed benchmarks):{' '}
              {missingExamRows.map((m) => m.name).join(', ')}.
            </p>
          )}
        </div>
      ) : (
        <div
          data-testid="exam-radar-empty"
          className="rounded-2xl border border-dashed border-[#CBD5E1] bg-white/70 p-6 text-center text-xs text-[#475569] dark:border-slate-700 dark:bg-slate-900/50 dark:text-slate-400"
        >
          <p className="font-semibold text-[#0F172A] dark:text-white">
            Exam-Maxxing Radar: Awaiting Verified Scores
          </p>
          <p className="mt-1">
            Cohort-relative Exam-Maxxing bars render automatically once models have ≥2 verified Clean
            Pool benchmarks and ≥2 verified Exposed Pool benchmarks.
          </p>
        </div>
      )}

      {/* Expandable Drawers */}
      <div className="grid gap-4 md:grid-cols-2">
        <details className="glass-card rounded-2xl p-4 text-xs">
          <summary className="cursor-pointer font-semibold text-[#0F172A] dark:text-white">
            Insufficient Coverage ({ineligibleRows.length} model{ineligibleRows.length === 1 ? '' : 's'} below 3-benchmark floor)
          </summary>
          <div className="mt-3 space-y-2">
            {ineligibleRows.length === 0 ? (
              <p className="text-[#475569] dark:text-slate-400">
                All models in this scenario meet the 3-benchmark coverage floor.
              </p>
            ) : (
              ineligibleRows.map((m) => {
                const meta = modelMetaById[m.model_id];
                const url = meta?.homepage_url && meta.homepage_url !== 'TODO_VERIFY' ? meta.homepage_url : null;
                return (
                  <div
                    key={m.model_id}
                    className="flex items-center justify-between rounded-lg bg-[#F8FAFC] px-3 py-2 dark:bg-slate-800/60"
                  >
                    <div className="min-w-0">
                      {url ? (
                        <a
                          href={url}
                          target="_blank"
                          rel="noreferrer"
                          className="font-medium text-[#0F172A] hover:text-[#0D9488] hover:underline dark:text-slate-100 dark:hover:text-teal-300"
                        >
                          {m.name} ↗
                        </a>
                      ) : (
                        <span className="font-medium text-[#0F172A] dark:text-slate-100">{m.name}</span>
                      )}
                      {meta && (
                        <span className="ml-2 text-[10px] text-[#64748B] dark:text-slate-400">
                          {meta.developer}
                        </span>
                      )}
                    </div>
                    <span className="tnum rounded-full bg-[#FFFBEB] px-2 py-0.5 font-semibold text-[#D97706] dark:bg-amber-950/60 dark:text-amber-300">
                      {m.k_clean}/3 benchmarks
                    </span>
                  </div>
                );
              })
            )}
          </div>
        </details>

        <details className="glass-card rounded-2xl p-4 text-xs">
          <summary className="inline-flex cursor-pointer items-center gap-1.5 font-semibold text-[#0F172A] dark:text-white">
            <Info className="h-3.5 w-3.5 text-[#0D9488] dark:text-teal-400" />
            Formula &amp; Pool Diagnostics (μ̄_clean = {activeScenario.mu_clean_bar?.toFixed(2) ?? 'N/A'})
          </summary>
          <div className="mt-3 space-y-3 text-[#475569] dark:text-slate-400">
            <pre className="overflow-x-auto rounded-xl border border-slate-800 bg-[#0B0F19] p-3 font-mono text-[11px] text-[#E2E8F0]">
{`Adjusted_{m,b} = clamp(Score_{m,b} - (mu_b - mu_clean_bar), 0, 100)
TrueIndex_m    = sum(w_tier * Adjusted_{m,b}) / sum(w_tier)   [S=1.25, A=1.0]
ExamBoost_m    = Mean(ExposedPool_m) - Mean(CleanPool_m)`}
            </pre>
            <div>
              <p className="font-semibold text-[#0F172A] dark:text-white">
                Clean Pool ({activeScenario.clean_pool.length}):
              </p>
              <div className="mt-1 flex flex-wrap gap-1.5">
                {activeScenario.clean_pool.length === 0 ? (
                  <span>None</span>
                ) : (
                  activeScenario.clean_pool.map((slug) => (
                    <a
                      key={slug}
                      href={`/benchmarks/${slug}/`}
                      className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-2 py-0.5 text-[11px] font-medium text-[#0F766E] hover:border-[#0D9488] hover:underline dark:border-slate-700 dark:bg-slate-800 dark:text-teal-300"
                    >
                      {benchmarkNames[slug] ?? slug}
                    </a>
                  ))
                )}
              </div>
            </div>
            <div>
              <p className="font-semibold text-[#0F172A] dark:text-white">
                Exposed Pool ({activeScenario.exposed_pool.length}):
              </p>
              <div className="mt-1 flex flex-wrap gap-1.5">
                {activeScenario.exposed_pool.length === 0 ? (
                  <span>None</span>
                ) : (
                  activeScenario.exposed_pool.map((slug) => (
                    <a
                      key={slug}
                      href={`/benchmarks/${slug}/`}
                      className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-2 py-0.5 text-[11px] font-medium text-[#475569] hover:border-[#0D9488] hover:text-[#0F766E] hover:underline dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300 dark:hover:text-teal-300"
                    >
                      {benchmarkNames[slug] ?? slug}
                    </a>
                  ))
                )}
              </div>
            </div>
            {activeScenario.clean_pool.length > 0 && (
              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-[11px]">
                  <thead>
                    <tr className="border-b border-[#E2E8F0] dark:border-slate-800">
                      <th className="py-1 font-semibold text-[#0F172A] dark:text-slate-200">Clean benchmark</th>
                      <th className="py-1 font-semibold text-[#0F172A] dark:text-slate-200">μ_b</th>
                      <th className="py-1 font-semibold text-[#0F172A] dark:text-slate-200">σ_b</th>
                      <th className="py-1 font-semibold text-[#0F172A] dark:text-slate-200">n</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#F1F5F9] dark:divide-slate-800/80">
                    {activeScenario.clean_pool.map((slug) => {
                      const st = activeScenario.benchmark_stats[slug];
                      return (
                        <tr key={slug}>
                          <td className="py-1">
                            <a
                              href={`/benchmarks/${slug}/`}
                              className="font-medium text-[#0F766E] hover:underline dark:text-teal-300"
                            >
                              {benchmarkNames[slug] ?? slug}
                            </a>
                          </td>
                          <td className="tnum py-1">{st ? st.mu.toFixed(1) : '—'}</td>
                          <td className="tnum py-1">{st ? st.sigma.toFixed(1) : '—'}</td>
                          <td className="tnum py-1">
                            {st ? (
                              <span className="inline-flex items-center gap-1">
                                <span>{st.n}</span>
                                {st.normalized === false && (
                                  <span
                                    title="Excluded from μ_b normalization (n < 2 models)"
                                    className="rounded bg-[#FFFBEB] px-1 text-[10px] font-semibold text-[#92400E] dark:bg-amber-950/60 dark:text-amber-300"
                                  >
                                    unnorm
                                  </span>
                                )}
                              </span>
                            ) : (
                              0
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </details>
      </div>
    </section>
  );
}
