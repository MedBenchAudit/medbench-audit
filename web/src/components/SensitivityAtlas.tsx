import { useEffect, useMemo, useState } from 'react';
import {
  ArrowRight,
  ExternalLink,
  GitPullRequest,
  Layers,
  MessageSquareWarning,
  Ruler,
  ScanEye,
  Scale,
} from 'lucide-react';
import AtlasV3Labs from './AtlasV3Labs';
import { REPO_URL } from '../lib/config';
import type {
  BenchmarkEntry,
  DiscrepancyEntry,
  ModelEntry,
  ScoreV2Entry,
} from '../lib/types';

type SensitivityAxis =
  | 'observation_mode'
  | 'verbosity_length'
  | 'judge_calibration'
  | 'prompting_harness';

interface AtlasRecord {
  id: string;
  axis: SensitivityAxis;
  benchmarkSlug: string;
  benchmarkName: string;
  modelLabel: string;
  baselineLabel: string;
  baselineScore: number;
  alternateLabel: string;
  alternateScore: number;
  deltaPp: number;
  absDeltaPp: number;
  date: string;
  summary: string;
  sources: Array<{ label: string; url: string }>;
}

interface SensitivityAtlasProps {
  discrepancies?: DiscrepancyEntry[];
  benchmarks?: BenchmarkEntry[];
  scores?: ScoreV2Entry[];
  models?: ModelEntry[];
}

const AXIS_META: Array<{
  key: SensitivityAxis;
  label: string;
  badgeCls: string;
}> = [
  {
    key: 'observation_mode',
    label: 'Observation Mode',
    badgeCls:
      'border-[#A7F3D0] bg-[#ECFDF5] text-[#059669] dark:border-emerald-500/35 dark:bg-emerald-950/60 dark:text-emerald-300',
  },
  {
    key: 'verbosity_length',
    label: 'Verbosity & Length Penalty',
    badgeCls:
      'border-[#FECACA] bg-[#FEF2F2] text-[#DC2626] dark:border-rose-500/35 dark:bg-rose-950/60 dark:text-rose-300',
  },
  {
    key: 'judge_calibration',
    label: 'Judge Calibration',
    badgeCls:
      'border-[#FDE68A] bg-[#FFFBEB] text-[#B45309] dark:border-amber-500/35 dark:bg-amber-950/60 dark:text-amber-300',
  },
  {
    key: 'prompting_harness',
    label: 'Prompting & Harness Scaffold',
    badgeCls:
      'border-[#BFDBFE] bg-[#EFF6FF] text-[#2563EB] dark:border-sky-500/35 dark:bg-sky-950/60 dark:text-sky-300',
  },
];

const AXIS_ICON: Record<SensitivityAxis, React.ReactNode> = {
  observation_mode: <ScanEye className="h-3.5 w-3.5" />,
  verbosity_length: <Ruler className="h-3.5 w-3.5" />,
  judge_calibration: <Scale className="h-3.5 w-3.5" />,
  prompting_harness: <Layers className="h-3.5 w-3.5" />,
};

function parsePercentPair(text: string): [number, number] | null {
  const matches = [...text.matchAll(/(\d+(?:\.\d+)?)\s*%/g)].map((m) => Number(m[1]));
  if (matches.length >= 2) return [matches[0], matches[1]];
  return null;
}

export default function SensitivityAtlas(props: SensitivityAtlasProps) {
  const [loaded, setLoaded] = useState<{
    discrepancies: DiscrepancyEntry[];
    benchmarks: BenchmarkEntry[];
    scores: ScoreV2Entry[];
    models: ModelEntry[];
  } | null>(null);

  useEffect(() => {
    if (props.discrepancies && props.benchmarks && props.scores && props.models) return;
    let active = true;
    Promise.all([
      fetch('/api/v2/discrepancies.json').then((r) => r.json()),
      fetch('/api/v2/benchmarks.json').then((r) => r.json()),
      fetch('/api/v2/scores.json').then((r) => r.json()),
      fetch('/api/v3/default_scenario.json').then((r) => r.json()),
    ])
      .then(([discrepancies, benchmarks, scores, defPayload]) => {
        if (active) {
          setLoaded({ discrepancies, benchmarks, scores, models: defPayload.models });
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [props.discrepancies, props.benchmarks, props.scores, props.models]);

  const discrepancies = props.discrepancies ?? loaded?.discrepancies;
  const benchmarks = props.benchmarks ?? loaded?.benchmarks;
  const scores = props.scores ?? loaded?.scores;
  const models = props.models ?? loaded?.models;

  if (!discrepancies || !benchmarks || !scores || !models) {
    return (
      <div className="glass-card rounded-2xl p-6 text-sm text-[#5A6F7B] dark:text-slate-400">
        Loading Harness &amp; Grading Sensitivity Atlas…
      </div>
    );
  }

  return (
    <SensitivityAtlasInner
      discrepancies={discrepancies}
      benchmarks={benchmarks}
      scores={scores}
      models={models}
    />
  );
}

function SensitivityAtlasInner({
  discrepancies,
  benchmarks,
  scores,
  models,
}: Required<SensitivityAtlasProps>) {
  const [selectedAxis, setSelectedAxis] = useState<'all' | SensitivityAxis>('all');

  const benchmarkNames = useMemo(
    () => Object.fromEntries(benchmarks.map((b) => [b.slug, b.name])),
    [benchmarks],
  );
  const benchBySlug = useMemo(
    () => Object.fromEntries(benchmarks.map((b) => [b.slug, b])),
    [benchmarks],
  );
  const modelById = useMemo(() => Object.fromEntries(models.map((m) => [m.id, m])), [models]);

  const records = useMemo<AtlasRecord[]>(() => {
    const out: AtlasRecord[] = [];
    const seenLengthPairs = new Set<string>();

    // 1. Typed benchmark evidence records (Observation Mode & Judge Calibration)
    for (const b of benchmarks) {
      for (let idx = 0; idx < (b.evidence ?? []).length; idx++) {
        const ev = b.evidence![idx];
        const pair = parsePercentPair(ev.summary);
        if (!pair) continue;

        if (ev.evidence_type === 'harness_variant' && /screenshot|accessibility/i.test(ev.summary)) {
          const delta = Number((pair[1] - pair[0]).toFixed(1));
          out.push({
            id: `ev-${b.slug}-${idx}`,
            axis: 'observation_mode',
            benchmarkSlug: b.slug,
            benchmarkName: b.name,
            modelLabel: /Claude Opus 4\.6/i.test(ev.summary) ? 'Claude Opus 4.6' : b.steward,
            baselineLabel: 'Screenshot-only',
            baselineScore: pair[0],
            alternateLabel: 'Accessibility tree',
            alternateScore: pair[1],
            deltaPp: ev.delta_pp !== null ? Math.abs(ev.delta_pp) : delta,
            absDeltaPp: ev.delta_pp !== null ? Math.abs(ev.delta_pp) : Math.abs(delta),
            date: ev.observed_date,
            summary: ev.summary,
            sources: [{ label: 'Primary source', url: ev.source_url }],
          });
        } else if (ev.evidence_type === 'judge_drift') {
          const spread = ev.delta_pp !== null ? Math.abs(ev.delta_pp) : Math.abs(pair[0] - pair[1]);
          out.push({
            id: `ev-${b.slug}-${idx}`,
            axis: 'judge_calibration',
            benchmarkSlug: b.slug,
            benchmarkName: b.name,
            modelLabel: 'Multi-judge panel (Opus / GPT / Gemini)',
            baselineLabel: 'Opus-to-GPT agreement',
            baselineScore: pair[0],
            alternateLabel: 'Gemini-to-GPT agreement',
            alternateScore: pair[1],
            deltaPp: -Number(spread.toFixed(1)),
            absDeltaPp: Number(spread.toFixed(1)),
            date: ev.observed_date,
            summary: ev.summary,
            sources: [{ label: 'Calibration study', url: ev.source_url }],
          });
        }
      }
    }

    // 2. Verbosity & Length-Adjustment swings from scores.json
    const discByPair = new Map<string, DiscrepancyEntry>();
    for (const d of discrepancies) {
      discByPair.set(`${d.benchmark_slug}__${d.model_id}`, d);
    }

    for (const s of scores) {
      if (s.length_adjusted_score === null || s.length_adjusted_score === undefined) continue;
      const diff = Number((s.length_adjusted_score - s.raw_score).toFixed(1));
      if (Math.abs(diff) < 0.5) continue;
      const key = `${s.benchmark_slug}__${s.model_id}`;
      seenLengthPairs.add(key);
      const disc = discByPair.get(key);
      const b = benchBySlug[s.benchmark_slug];
      const m = modelById[s.model_id];
      out.push({
        id: `len-${key}`,
        axis: 'verbosity_length',
        benchmarkSlug: s.benchmark_slug,
        benchmarkName: b?.name ?? s.benchmark_slug,
        modelLabel: m?.name ?? s.model_id,
        baselineLabel: 'Raw rubric score',
        baselineScore: s.raw_score,
        alternateLabel: 'Length-adjusted score',
        alternateScore: s.length_adjusted_score,
        deltaPp: diff,
        absDeltaPp: Math.abs(diff),
        date: s.evaluated_at,
        summary:
          disc?.scaffold_notes ??
          s.notes ??
          `Length-normalized evaluation shifts ${m?.name ?? s.model_id} from ${s.raw_score.toFixed(1)}% raw to ${s.length_adjusted_score.toFixed(1)}%.`,
        sources: [{ label: 'Primary evaluation', url: s.source_url }],
      });
    }

    // 3. Prompting & Harness Scaffold discrepancies from discrepancies.json
    for (const d of discrepancies) {
      const key = `${d.benchmark_slug}__${d.model_id}`;
      if (seenLengthPairs.has(key) && /length|verbosity/i.test(d.scaffold_notes)) {
        continue;
      }
      const b = benchBySlug[d.benchmark_slug];
      const m = modelById[d.model_id];
      const diff = Number((d.independent_score - d.vendor_score).toFixed(1));
      const sources = [{ label: 'Reported baseline', url: d.vendor_source_url }];
      if (d.independent_source_url !== d.vendor_source_url) {
        sources.push({ label: 'Alternate harness / cohort', url: d.independent_source_url });
      }
      out.push({
        id: `disc-${d.id}`,
        axis: 'prompting_harness',
        benchmarkSlug: d.benchmark_slug,
        benchmarkName: b?.name ?? d.benchmark_slug,
        modelLabel: m?.name ?? d.model_id,
        baselineLabel: 'Baseline / reported',
        baselineScore: d.vendor_score,
        alternateLabel: `Alternate (${d.independent_harness})`,
        alternateScore: d.independent_score,
        deltaPp: diff,
        absDeltaPp: Math.abs(diff),
        date: d.date,
        summary: d.scaffold_notes,
        sources,
      });
    }

    out.sort((a, b) => b.absDeltaPp - a.absDeltaPp || a.benchmarkSlug.localeCompare(b.benchmarkSlug));
    return out;
  }, [benchmarks, discrepancies, scores, benchBySlug, modelById]);

  const axisCounts = useMemo(() => {
    const counts: Record<SensitivityAxis, number> = {
      observation_mode: 0,
      verbosity_length: 0,
      judge_calibration: 0,
      prompting_harness: 0,
    };
    for (const r of records) counts[r.axis] += 1;
    return counts;
  }, [records]);

  const topObs = records.find((r) => r.axis === 'observation_mode');
  const topLen = [...records]
    .filter((r) => r.axis === 'verbosity_length')
    .sort((a, b) => a.deltaPp - b.deltaPp)[0];
  const topJudge = records.find((r) => r.axis === 'judge_calibration');

  const visibleRecords =
    selectedAxis === 'all' ? records : records.filter((r) => r.axis === selectedAxis);

  const axisMetaMap = Object.fromEntries(AXIS_META.map((a) => [a.key, a])) as Record<
    SensitivityAxis,
    (typeof AXIS_META)[number]
  >;

  return (
    <div className="space-y-8">
      {/* Header & Hero Strip */}
      <section className="space-y-5">
        <div>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-[#99F6E4] bg-[#E6F7F5] px-3 py-1 text-xs font-semibold text-[#076E64] dark:border-[#2EE6C5]/35 dark:bg-teal-950/60 dark:text-[#2EE6C5]">
            Open Data v2 · Primary-Source Verified Deltas
          </span>
          <h1 className="mt-3 font-display text-3xl font-extrabold tracking-tight text-[#08131A] sm:text-4xl dark:text-white">
            Harness &amp; Grading Sensitivity Atlas
          </h1>
          <p className="mt-2 max-w-3xl text-sm text-[#3D515C] sm:text-base dark:text-slate-400">
            Empirical score swings caused by GUI observation scaffolding, response-length penalties, LLM-as-a-judge disagreement, and prompting harness variance—even when model weights stay identical.
          </p>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="bento-card rounded-2xl p-4 sm:p-5">
            <p className="text-xs font-medium text-[#3D515C] dark:text-slate-400">
              Max Observation-Mode Swing
            </p>
            <p className="tnum mt-2 font-display text-3xl font-extrabold text-[#059669] dark:text-emerald-400">
              {topObs ? `+${topObs.absDeltaPp.toFixed(1)} pp` : '—'}
            </p>
            <p className="mt-1 text-xs text-[#5A6F7B] dark:text-slate-400">
              {topObs
                ? `${topObs.benchmarkName} (${topObs.baselineScore}% vs ${topObs.alternateScore}%)`
                : 'No record loaded'}
            </p>
          </div>

          <div className="bento-card rounded-2xl p-4 sm:p-5">
            <p className="text-xs font-medium text-[#3D515C] dark:text-slate-400">
              Max Length-Adjustment Penalty
            </p>
            <p className="tnum mt-2 font-display text-3xl font-extrabold text-[#DC2626] dark:text-rose-400">
              {topLen ? `${topLen.deltaPp.toFixed(1)} pp` : '—'}
            </p>
            <p className="mt-1 text-xs text-[#5A6F7B] dark:text-slate-400">
              {topLen ? `${topLen.benchmarkName} · ${topLen.modelLabel}` : 'No record loaded'}
            </p>
          </div>

          <div className="bento-card rounded-2xl p-4 sm:p-5">
            <p className="text-xs font-medium text-[#3D515C] dark:text-slate-400">
              Cross-Judge Calibration Spread
            </p>
            <p className="tnum mt-2 font-display text-3xl font-extrabold text-[#D97706] dark:text-amber-400">
              {topJudge ? `${topJudge.absDeltaPp.toFixed(1)} pp` : '—'}
            </p>
            <p className="mt-1 text-xs text-[#5A6F7B] dark:text-slate-400">
              {topJudge
                ? `${topJudge.benchmarkName} (${topJudge.baselineScore}% vs ${topJudge.alternateScore}%)`
                : 'No record loaded'}
            </p>
          </div>

          <div className="bento-card rounded-2xl p-4 sm:p-5">
            <p className="text-xs font-medium text-[#3D515C] dark:text-slate-400">
              Documented Sensitivity Pairs
            </p>
            <p className="tnum mt-2 font-display text-3xl font-extrabold text-[#076E64] dark:text-[#2EE6C5]">
              {records.length}
            </p>
            <p className="mt-1 text-xs text-[#5A6F7B] dark:text-slate-400">
              Across 4 methodological axes
            </p>
          </div>
        </div>
      </section>

      {/* 4-Axis Filter Bar */}
      <div className="glass-card flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4">
        <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Sensitivity axes">
          <button
            type="button"
            data-testid="axis-filter-all"
            onClick={() => setSelectedAxis('all')}
            className={`tactile min-h-[36px] rounded-full border px-3 py-1.5 text-xs font-semibold transition-colors ${
              selectedAxis === 'all'
                ? 'border-[#0A8A7E] bg-[#E6F7F5] text-[#076E64] dark:border-[#2EE6C5]/50 dark:bg-teal-950/60 dark:text-[#2EE6C5]'
                : 'border-[#DCE5E6] bg-white text-[#3D515C] hover:border-[#B8C8CA] dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-300'
            }`}
          >
            All Axes ({records.length})
          </button>
          {AXIS_META.map((ax) => {
            const active = selectedAxis === ax.key;
            return (
              <button
                key={ax.key}
                type="button"
                data-testid={`axis-filter-${ax.key}`}
                onClick={() => setSelectedAxis(ax.key)}
                className={`tactile inline-flex min-h-[36px] items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-semibold transition-colors ${
                  active
                    ? 'border-[#0A8A7E] bg-[#E6F7F5] text-[#076E64] dark:border-[#2EE6C5]/50 dark:bg-teal-950/60 dark:text-[#2EE6C5]'
                    : 'border-[#DCE5E6] bg-white text-[#3D515C] hover:border-[#B8C8CA] dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-300'
                }`}
              >
                {AXIS_ICON[ax.key]}
                {ax.label} ({axisCounts[ax.key]})
              </button>
            );
          })}
        </div>
      </div>

      {/* Visual Swing Cards */}
      {visibleRecords.length === 0 ? (
        <div
          data-testid="atlas-empty-axis"
          className="glass-card rounded-2xl p-6 text-center text-sm text-[#475569] dark:text-slate-300"
        >
          <p className="font-semibold text-[#0F172A] dark:text-white">
            0 active verified records in this axis
          </p>
          <p className="mt-1 text-xs text-[#64748B] dark:text-slate-400">
            No active verified discrepancy records currently match this axis. Review audit history
            and quarantined entries in the{' '}
            <a
              href="/disputes/"
              className="font-semibold text-[#0F766E] underline hover:no-underline dark:text-teal-300"
            >
              public Dispute Ledger →
            </a>
          </p>
        </div>
      ) : (
      <div className="grid gap-4 md:grid-cols-2">
        {visibleRecords.map((rec) => {
          const meta = axisMetaMap[rec.axis];
          const lo = Math.max(0, Math.min(rec.baselineScore, rec.alternateScore));
          const hi = Math.min(100, Math.max(rec.baselineScore, rec.alternateScore));
          const deltaSign = rec.deltaPp > 0 ? '+' : '';
          const barColor =
            rec.deltaPp > 0
              ? 'bg-emerald-500 dark:bg-emerald-400'
              : rec.absDeltaPp >= 5
                ? 'bg-rose-500 dark:bg-rose-400'
                : 'bg-sky-500 dark:bg-sky-400';

          return (
            <article
              key={rec.id}
              data-testid="atlas-swing-card"
              data-axis={rec.axis}
              className="glass-card flex min-w-0 flex-col justify-between gap-4 rounded-2xl p-5"
            >
              <div className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span
                    className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${meta.badgeCls}`}
                  >
                    {AXIS_ICON[rec.axis]}
                    {meta.label}
                  </span>
                  <span
                    className={`tnum rounded-lg px-2.5 py-1 text-xs font-extrabold ${
                      rec.deltaPp > 0
                        ? 'bg-[#ECFDF5] text-[#059669] dark:bg-emerald-950/70 dark:text-emerald-300'
                        : 'bg-[#FEF2F2] text-[#DC2626] dark:bg-rose-950/70 dark:text-rose-300'
                    }`}
                  >
                    {deltaSign}
                    {rec.deltaPp.toFixed(1)} pp
                  </span>
                </div>

                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <a
                    href={`/benchmarks/${rec.benchmarkSlug}/`}
                    className="font-display text-lg font-bold text-[#08131A] hover:text-[#076E64] hover:underline dark:text-white dark:hover:text-[#2EE6C5]"
                  >
                    {rec.benchmarkName}
                  </a>
                  <span className="rounded-md bg-[#EDF3F4] px-2 py-0.5 text-xs font-semibold text-[#3D515C] dark:bg-[#132230] dark:text-slate-200">
                    {rec.modelLabel}
                  </span>
                </div>

                {/* Horizontal Baseline vs Alternate Delta Bar */}
                <div className="surface-inset space-y-2 rounded-xl p-3 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                    <span className="text-[#5A6F7B] dark:text-slate-400">
                      {rec.baselineLabel}:{' '}
                      <strong className="tnum text-[#08131A] dark:text-white">
                        {rec.baselineScore.toFixed(1)}%
                      </strong>
                    </span>
                    <ArrowRight className="h-3 w-3 text-[#94A3B8]" />
                    <span className="text-[#5A6F7B] dark:text-slate-400">
                      {rec.alternateLabel}:{' '}
                      <strong className="tnum text-[#08131A] dark:text-white">
                        {rec.alternateScore.toFixed(1)}%
                      </strong>
                    </span>
                  </div>
                  <div className="relative h-2.5 w-full overflow-hidden rounded-full bg-[#DCE5E6] dark:bg-slate-800">
                    <div
                      className={`absolute top-0 h-full rounded-full ${barColor}`}
                      style={{
                        left: `${lo}%`,
                        width: `${Math.max(2, hi - lo)}%`,
                      }}
                    />
                    <div
                      title={`${rec.baselineLabel}: ${rec.baselineScore}%`}
                      className="absolute top-0 h-full w-1 bg-[#08131A] dark:bg-white"
                      style={{ left: `${Math.min(99, rec.baselineScore)}%` }}
                    />
                  </div>
                </div>

                <p className="break-words [overflow-wrap:anywhere] text-xs leading-relaxed text-[#3D515C] dark:text-slate-300">
                  {rec.summary}
                </p>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#DCE5E6]/80 pt-3 text-[11px] dark:border-white/10">
                <span className="tnum text-[#5A6F7B] dark:text-slate-400">
                  Observed {rec.date}
                </span>
                <div className="flex flex-wrap items-center gap-3">
                  {rec.sources.map((src) => (
                    <a
                      key={src.url}
                      href={src.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 font-semibold text-[#076E64] hover:underline dark:text-[#2EE6C5]"
                    >
                      {src.label}
                      <ExternalLink className="h-3 w-3" />
                    </a>
                  ))}
                  <a
                    href={`/benchmarks/${rec.benchmarkSlug}/`}
                    className="font-semibold text-[#3D515C] hover:text-[#08131A] hover:underline dark:text-slate-300 dark:hover:text-white"
                  >
                    Dossier →
                  </a>
                </div>
              </div>
            </article>
          );
        })}
      </div>
      )}

      {/* v3.0 Psychometrics, System One Calibration & Failure/Variance Labs */}
      <AtlasV3Labs benchmarkNames={benchmarkNames} />

      {/* Methodology & Submission Callout */}
      <section className="glass-card rounded-2xl p-5 sm:p-6">
        <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
          <div className="max-w-3xl space-y-1.5">
            <h2 className="inline-flex items-center gap-2 text-sm font-bold text-[#08131A] dark:text-white">
              <MessageSquareWarning className="h-4 w-4 text-[#076E64] dark:text-[#2EE6C5]" />
              Why Headline Scores Without Harness Specification Are Non-Comparable
            </h2>
            <p className="text-xs leading-relaxed text-[#3D515C] dark:text-slate-400">
              In clinical benchmarks, a 10–37 percentage-point gap routinely separates screenshot vs. accessibility-tree GUI observation, raw vs. length-penalized rubrics, or single-pass vs. test-time-scaled decoding. Every delta above links to its primary evaluation report or reproducible ledger record.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <a
              href="/methodology/"
              className="tactile inline-flex items-center gap-1.5 rounded-xl border border-[#DCE5E6] bg-white px-3.5 py-2 text-xs font-semibold text-[#08131A] no-underline hover:border-[#0A8A7E] dark:border-white/15 dark:bg-[#0C1620] dark:text-white"
            >
              Read Scoring Methodology
            </a>
            <a
              href={`${REPO_URL}/issues/new/choose`}
              target="_blank"
              rel="noopener noreferrer"
              className="tactile inline-flex items-center gap-1.5 rounded-xl bg-[#076E64] px-3.5 py-2 text-xs font-semibold text-white no-underline hover:bg-[#055850] dark:bg-[#2EE6C5] dark:text-[#060C12]"
            >
              <GitPullRequest className="h-3.5 w-3.5" />
              Submit Harness Discrepancy
            </a>
          </div>
        </div>
      </section>
    </div>
  );
}
