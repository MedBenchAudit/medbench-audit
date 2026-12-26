import { useEffect, useMemo, useState } from 'react';
import { Activity, AlertTriangle, ArrowRight, Compass, Cpu, Layers } from 'lucide-react';
import { solveParetoLabelLayout } from '../lib/paretoLabelLayout';
import type {
  ClaimsVsReplicationsV3,
  DecisionClassifiersV3,
  MetricFamily,
  VarianceClass,
} from '../lib/types';

interface AtlasV3LabsProps {
  benchmarkNames: Record<string, string>;
}

interface PsychometricsJson {
  contamination_split: {
    total_scores: number;
    counts: { prospective: number; retrospective: number; unknown: number };
    percentages: { prospective: number; retrospective: number; unknown: number };
  };
  benchmarks: Array<{
    benchmark_slug: string;
    benchmark_name: string;
    tier: string;
    clean_pool: boolean;
    metric_family: MetricFamily | null;
    sample_size_n: number | null;
    mde_80_pp: number | null;
    power_tier: string | null;
    n_scored_models: number;
    prospective_score_count: number;
    retrospective_score_count: number;
  }>;
  inter_benchmark_spearman: Record<string, Record<string, number | null>>;
  latent_factor_pca: {
    pca_status: string;
    n_models: number;
    n_benchmarks: number;
    imputed_cell_fraction: number;
    reason?: string | null;
  };
  dense_core_pca: {
    pca_status: string;
    n_models: number;
    n_benchmarks: number;
    benchmarks: string[];
    explained_variance_ratio: number[];
    loadings: Record<string, [number, number]>;
    imputed_cell_fraction: number;
  };
}

interface FailureModeCsvRow {
  model_id: string;
  benchmark_slug: string;
  failure_class: string;
  rate_pct: number;
  sample_size_n: number;
  source_url: string;
}

type LabTab = 'psychometrics' | 'classifiers' | 'failures';

const VARIANCE_LABELS: Record<VarianceClass, string> = {
  vendor_vs_independent_audit: 'vendor_vs_independent_audit',
  harness_prompt_delta: 'harness_prompt_delta',
  metric_verbosity_adjustment: 'metric_verbosity_adjustment',
  cohort_pool_shift: 'cohort_pool_shift',
  test_time_compute_delta: 'test_time_compute_delta',
  third_party_cross_paper_delta: 'third_party_cross_paper_delta',
};

function parseCsvRows(text: string): FailureModeCsvRow[] {
  const lines = text.trim().split(/\r?\n/);
  if (lines.length < 2) return [];
  const headers = lines[0].split(',');
  return lines.slice(1).map((line) => {
    const vals = line.split(',');
    const rec: Record<string, string> = {};
    headers.forEach((h, i) => {
      rec[h] = vals[i] ?? '';
    });
    return {
      model_id: rec.model_id,
      benchmark_slug: rec.benchmark_slug,
      failure_class: rec.failure_class,
      rate_pct: Number(rec.rate_pct),
      sample_size_n: Number(rec.sample_size_n),
      source_url: rec.source_url,
    };
  });
}

export default function AtlasV3Labs({ benchmarkNames }: AtlasV3LabsProps) {
  const [tab, setTab] = useState<LabTab>('psychometrics');
  const [focusSlug, setFocusSlug] = useState<string | null>(null);
  const [psy, setPsy] = useState<PsychometricsJson | null>(null);
  const [classifiers, setClassifiers] = useState<DecisionClassifiersV3 | null>(null);
  const [claims, setClaims] = useState<ClaimsVsReplicationsV3 | null>(null);
  const [failures, setFailures] = useState<FailureModeCsvRow[]>([]);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (typeof window !== 'undefined') {
      const sp = new URLSearchParams(window.location.search);
      const f = sp.get('focus');
      if (f) setFocusSlug(f);
      const t = sp.get('tab');
      if (t === 'psychometrics' || t === 'classifiers' || t === 'failures') setTab(t);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    Promise.all([
      fetch('/api/v3/psychometrics.json').then((r) => r.json() as Promise<PsychometricsJson>),
      fetch('/api/v3/decision_classifiers.json').then(
        (r) => r.json() as Promise<DecisionClassifiersV3>,
      ),
      fetch('/api/v3/claims_vs_replications.json').then(
        (r) => r.json() as Promise<ClaimsVsReplicationsV3>,
      ),
      fetch('/api/v3/warehouse/fact_failure_modes.csv').then((r) => r.text()),
    ])
      .then(([p, dc, cl, fmText]) => {
        if (cancelled) return;
        setPsy(p);
        setClassifiers(dc);
        setClaims(cl);
        setFailures(parseCsvRows(fmText));
      })
      .catch((e: unknown) => {
        if (cancelled) return;
        setErr(e instanceof Error ? e.message : 'Failed to load v3 Atlas lab data');
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const binomialPowerRows = useMemo(() => {
    if (!psy) return [];
    return psy.benchmarks
      .filter((b) => b.metric_family === 'binomial_proportion' && b.mde_80_pp !== null)
      .sort((a, b) => (a.mde_80_pp ?? 999) - (b.mde_80_pp ?? 999));
  }, [psy]);

  const nonBinomialRows = useMemo(() => {
    if (!psy) return [];
    return psy.benchmarks.filter((b) => b.metric_family !== 'binomial_proportion');
  }, [psy]);

  const redundantPairs = useMemo(() => {
    if (!psy) return [];
    const out: Array<{ a: string; b: string; rho: number }> = [];
    const slugs = Object.keys(psy.inter_benchmark_spearman).sort();
    for (let i = 0; i < slugs.length; i += 1) {
      for (let j = i + 1; j < slugs.length; j += 1) {
        const val = psy.inter_benchmark_spearman[slugs[i]]?.[slugs[j]];
        if (val !== null && val !== undefined && val >= 0.85) {
          out.push({ a: slugs[i], b: slugs[j], rho: val });
        }
      }
    }
    out.sort((x, y) => y.rho - x.rho);
    return out.slice(0, 8);
  }, [psy]);

  const mveSuite = useMemo(() => {
    if (!psy) return [];
    const core = psy.dense_core_pca.benchmarks;
    const picked: string[] = [];
    for (const slug of core) {
      if (picked.length >= 4) break;
      const isRedundant = picked.some((p) => {
        const rho = psy.inter_benchmark_spearman[p]?.[slug];
        return rho !== null && rho !== undefined && rho >= 0.85;
      });
      if (!isRedundant) picked.push(slug);
    }
    return picked;
  }, [psy]);

  if (err) {
    return (
      <div className="rounded-2xl border border-rose-300 bg-rose-50 p-4 text-xs text-rose-700 dark:border-rose-500/40 dark:bg-rose-950/40 dark:text-rose-200">
        {err}
      </div>
    );
  }

  if (!psy || !classifiers || !claims) {
    return (
      <div className="glass-card rounded-2xl p-6 text-center text-xs text-[#64748B] dark:text-slate-400">
        Loading v3.0 Psychometrics, Calibration &amp; Failure-Mode Lab…
      </div>
    );
  }

  const pc1Pct = (psy.dense_core_pca.explained_variance_ratio[0] ?? 0) * 100;
  const pc2Pct = (psy.dense_core_pca.explained_variance_ratio[1] ?? 0) * 100;

  return (
    <section data-testid="atlas-v3-labs" className="space-y-6">
      {focusSlug && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#99F6E4] bg-[#F0FDFA] px-4 py-3 text-xs dark:border-teal-500/35 dark:bg-teal-950/50">
          <div className="font-semibold text-[#0F766E] dark:text-teal-300">
            Focused Benchmark: <strong>{benchmarkNames[focusSlug] ?? focusSlug}</strong>
          </div>
          <div className="flex flex-wrap gap-3 font-semibold">
            <a href={`/benchmarks/${focusSlug}/`} className="text-[#0F766E] hover:underline dark:text-teal-300">
              Dossier →
            </a>
            <a href={`/compare/?benchmark=${focusSlug}`} className="text-[#0F766E] hover:underline dark:text-teal-300">
              Compare →
            </a>
            <a href={`/decide/?benchmark=${focusSlug}`} className="text-[#0F766E] hover:underline dark:text-teal-300">
              Simulate in /decide/ →
            </a>
          </div>
        </div>
      )}

      {/* Lab Tab Bar */}
      <div className="flex flex-wrap gap-2 border-b border-[#E2E8F0] pb-3 dark:border-slate-800">
        {[
          {
            id: 'psychometrics' as const,
            label: '1. Psychometrics, Power & Contamination Lab',
            icon: Compass,
          },
          {
            id: 'classifiers' as const,
            label: `2. System One Calibration & Stability (${classifiers.count})`,
            icon: Cpu,
          },
          {
            id: 'failures' as const,
            label: `3. Clinical Failure-Mode & Variance Ledger (${claims.count})`,
            icon: Layers,
          },
        ].map((item) => {
          const Icon = item.icon;
          const active = tab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id)}
              className={`inline-flex min-h-[36px] items-center gap-2 rounded-xl px-4 py-2 text-xs font-bold transition-colors ${
                active
                  ? 'bg-[#0F766E] text-white'
                  : 'bg-[#F1F5F9] text-[#475569] hover:bg-[#E2E8F0] dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {item.label}
            </button>
          );
        })}
      </div>

      {/* TAB 1: PSYCHOMETRICS */}
      {tab === 'psychometrics' && (
        <div className="space-y-6">
          <div className="grid gap-6 lg:grid-cols-12">
            {/* Density-Gated PCA Biplot */}
            <div className="glass-card space-y-3 rounded-2xl p-5 lg:col-span-6">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h3 className="text-sm font-bold text-[#0F172A] dark:text-white">
                    Density-Gated 2D PCA Construct Biplot (Dense Core)
                  </h3>
                  <p className="text-[11px] text-[#475569] dark:text-slate-400">
                    {psy.dense_core_pca.n_benchmarks} benchmarks × {psy.dense_core_pca.n_models}{' '}
                    models · PC1 ({pc1Pct.toFixed(1)}%) vs PC2 ({pc2Pct.toFixed(1)}%) · Missingness{' '}
                    {(psy.dense_core_pca.imputed_cell_fraction * 100).toFixed(1)}%
                  </p>
                </div>
              </div>

              {psy.dense_core_pca.pca_status === 'ok' && (() => {
                const pcaPoints = Object.entries(psy.dense_core_pca.loadings).map(([slug, [xLoad, yLoad]]) => ({
                  id: slug,
                  x: 215 + xLoad * 150,
                  y: 130 - yLoad * 95,
                  label: benchmarkNames[slug] ?? slug,
                  priority: slug === focusSlug ? 10 : Math.hypot(xLoad, yLoad),
                }));
                const pcaObstacles = [
                  { left: 325, top: 108, right: 400, bottom: 130 }, // PC1 axis label
                  { left: 215, top: 14, right: 300, bottom: 36 },   // PC2 axis label
                ];
                const placedMap = new Map(
                  solveParetoLabelLayout(
                    pcaPoints,
                    { minX: 16, maxX: 404, minY: 16, maxY: 244 },
                    pcaPoints.map((p) => ({ x: p.x, y: p.y })),
                    pcaObstacles,
                  ).map((lbl) => [lbl.id, lbl]),
                );
                return (
                  <svg viewBox="0 0 420 260" className="w-full max-w-[440px]" role="img" aria-label="Dense Core PCA Biplot">
                    <line x1="40" y1="130" x2="390" y2="130" stroke="#CBD5E1" strokeDasharray="3 3" />
                    <line x1="215" y1="20" x2="215" y2="235" stroke="#CBD5E1" strokeDasharray="3 3" />
                    <text x="392" y="124" textAnchor="end" className="fill-slate-500 text-xs">
                      PC1 ({pc1Pct.toFixed(1)}%)
                    </text>
                    <text x="220" y="28" className="fill-slate-500 text-xs">
                      PC2 ({pc2Pct.toFixed(1)}%)
                    </text>
                    {pcaPoints.map((pt) => {
                      const isFocused = focusSlug === pt.id;
                      const lbl = placedMap.get(pt.id);
                      const lx = lbl?.x ?? pt.x + 8;
                      const ly = lbl?.y ?? pt.y + 4;
                      const anchor = lbl?.textAnchor ?? 'start';
                      const drawLeader = Math.hypot(lx - pt.x, ly - pt.y) > 14;
                      return (
                        <a key={pt.id} href={`/benchmarks/${pt.id}/`}>
                          <line
                            x1="215"
                            y1="130"
                            x2={pt.x}
                            y2={pt.y}
                            stroke={isFocused ? '#DC2626' : '#0D9488'}
                            strokeWidth={isFocused ? 2.5 : 1.5}
                            opacity="0.75"
                          />
                          {drawLeader && (
                            <line
                              x1={pt.x}
                              y1={pt.y}
                              x2={anchor === 'end' ? lx + 2 : anchor === 'middle' ? lx : lx - 2}
                              y2={ly - 3}
                              stroke="#94A3B8"
                              strokeWidth="0.75"
                              opacity="0.7"
                            />
                          )}
                          <circle
                            cx={pt.x}
                            cy={pt.y}
                            r={isFocused ? 6 : 4.5}
                            fill={isFocused ? '#DC2626' : '#0F766E'}
                          />
                          <text
                            data-svg-label="true"
                            x={lx}
                            y={ly}
                            textAnchor={anchor}
                            className={`text-[11px] font-semibold ${
                              isFocused ? 'fill-rose-600' : 'fill-slate-700 dark:fill-slate-200'
                            }`}
                          >
                            {pt.label}
                          </text>
                        </a>
                      );
                    })}
                  </svg>
                );
              })()}

              <div className="rounded-xl border border-amber-300 bg-amber-50 p-3 text-[11px] text-amber-900 dark:border-amber-500/35 dark:bg-amber-950/40 dark:text-amber-200">
                <strong>
                  Full-Matrix PCA Suppressed (
                  <code className="rounded bg-amber-200/60 px-1.5 py-0.5 font-mono text-[0.9em] dark:bg-amber-900/50">
                    latent_factor_pca
                  </code>
                  ):
                </strong>{' '}
                {psy.latent_factor_pca.reason ??
                  `Status: ${psy.latent_factor_pca.pca_status} (${(psy.latent_factor_pca.imputed_cell_fraction * 100).toFixed(1)}% missingness > 30% gate).`}
              </div>
            </div>

            {/* Minimum Viable Eval Suite & Contamination Split */}
            <div className="glass-card space-y-4 rounded-2xl p-5 text-xs lg:col-span-6">
              <div>
                <h3 className="text-sm font-bold text-[#0F172A] dark:text-white">
                  Minimum Viable Eval Suite &amp; Redundant Pairs (ρ ≥ 0.85)
                </h3>
                <p className="mt-0.5 text-[11px] text-[#475569] dark:text-slate-400">
                  Compact 4-suite orthogonal subset from the dense core minimizing redundant rank correlation:
                </p>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {mveSuite.map((slug) => (
                    <a
                      key={slug}
                      href={`/benchmarks/${slug}/`}
                      className="rounded-lg border border-[#99F6E4] bg-[#F0FDFA] px-2.5 py-1 font-semibold text-[#0F766E] no-underline hover:underline dark:border-teal-500/35 dark:bg-teal-950/50 dark:text-teal-300"
                    >
                      {benchmarkNames[slug] ?? slug} →
                    </a>
                  ))}
                </div>
              </div>

              {redundantPairs.length > 0 && (
                <div className="space-y-1.5">
                  <div className="text-[11px] font-bold text-[#64748B] uppercase dark:text-slate-400">
                    High-Collinearity Pairs (Spearman ρ ≥ 0.85)
                  </div>
                  <div className="grid gap-1.5 sm:grid-cols-2">
                    {redundantPairs.map((p) => (
                      <div
                        key={`${p.a}-${p.b}`}
                        className="flex items-center justify-between rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-1.5 text-[11px] dark:border-slate-800 dark:bg-slate-900/50"
                      >
                        <span className="truncate text-[#334155] dark:text-slate-300">
                          {benchmarkNames[p.a] ?? p.a} ↔ {benchmarkNames[p.b] ?? p.b}
                        </span>
                        <span className="tnum ml-2 font-bold text-[#0F766E] dark:text-teal-300">
                          {p.rho.toFixed(2)}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <div className="border-t border-[#E2E8F0] pt-3 dark:border-slate-800">
                <div className="mb-1.5 flex items-center justify-between text-[11px]">
                  <span className="font-bold text-[#0F172A] dark:text-white">
                    Prospective vs. Retrospective Contamination Split ({psy.contamination_split.total_scores} scores)
                  </span>
                  <span className="tnum text-[#64748B] dark:text-slate-400">
                    {psy.contamination_split.percentages.prospective}% Prospective ·{' '}
                    {psy.contamination_split.percentages.retrospective}% Retrospective
                  </span>
                </div>
                <div className="flex h-3 w-full overflow-hidden rounded-full bg-[#F1F5F9] dark:bg-slate-800">
                  <div
                    className="bg-emerald-500"
                    style={{ width: `${psy.contamination_split.percentages.prospective}%` }}
                  />
                  <div
                    className="bg-amber-500"
                    style={{ width: `${psy.contamination_split.percentages.retrospective}%` }}
                  />
                </div>
              </div>
            </div>
          </div>

          {/* Binomial MDE Leaderboard vs Non-Binomial Exclusion */}
          <div className="grid gap-6 lg:grid-cols-12">
            <div className="glass-card overflow-x-auto rounded-2xl p-5 text-xs lg:col-span-7">
              <h3 className="mb-2 text-sm font-bold text-[#0F172A] dark:text-white">
                Binomial Statistical Power Leaderboard (
                <code className="rounded bg-slate-200/70 px-1.5 py-0.5 font-mono text-[0.9em] dark:bg-slate-800/80">
                  metric_family === "binomial_proportion"
                </code>
                )
              </h3>
              <table className="w-full border-collapse text-left">
                <thead>
                  <tr className="border-b border-[#E2E8F0] text-[11px] text-[#64748B] dark:border-slate-800 dark:text-slate-400">
                    <th className="py-2">Benchmark</th>
                    <th className="py-2 text-right">N</th>
                    <th className="py-2 text-right">MDE @ 80%</th>
                    <th className="py-2 text-right">Power Tier</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0]/70 dark:divide-slate-800/70">
                  {binomialPowerRows.map((b) => (
                    <tr
                      key={b.benchmark_slug}
                      className={
                        focusSlug === b.benchmark_slug
                          ? 'bg-teal-50/70 dark:bg-teal-950/40'
                          : ''
                      }
                    >
                      <td className="py-2 font-semibold">
                        <a
                          href={`/benchmarks/${b.benchmark_slug}/`}
                          className="text-[#0F766E] hover:underline dark:text-teal-300"
                        >
                          {b.benchmark_name}
                        </a>
                      </td>
                      <td className="tnum py-2 text-right">
                        {b.sample_size_n?.toLocaleString() ?? '—'}
                      </td>
                      <td className="tnum py-2 text-right font-bold">
                        ±{b.mde_80_pp?.toFixed(2)} pp
                      </td>
                      <td className="py-2 text-right capitalize">
                        {b.power_tier?.replace('_', ' ') ?? '—'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="glass-card space-y-3 rounded-2xl p-5 text-xs lg:col-span-5">
              <h3 className="text-sm font-bold text-[#0F172A] dark:text-white">
                Non-Binomial Suites (MDE Intentionally Excluded)
              </h3>
              <p className="text-[11px] text-[#475569] dark:text-slate-400">
                Two-proportion MDE and Wilson binomial CIs do not apply to weighted clinician rubrics,
                pairwise win rates, or composite AUROC/F1 benchmarks.
              </p>
              <div className="space-y-1.5">
                {nonBinomialRows.map((b) => (
                  <div
                    key={b.benchmark_slug}
                    className="flex items-center justify-between rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-1.5 dark:border-slate-800 dark:bg-slate-900/50"
                  >
                    <a
                      href={`/benchmarks/${b.benchmark_slug}/`}
                      className="font-semibold text-[#0F172A] hover:underline dark:text-white"
                    >
                      {b.benchmark_name}
                    </a>
                    <span className="rounded-full bg-slate-200 px-2 py-0.5 font-mono text-xs text-slate-700 sm:text-[11px] dark:bg-slate-800 dark:text-slate-300">
                      {b.metric_family}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: SYSTEM ONE CALIBRATION */}
      {tab === 'classifiers' && (
        <div className="space-y-6">
          <div className="glass-card flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4 text-xs">
            <div>
              <strong className="text-[#0F172A] dark:text-white">
                System One Decision Classifier Calibration &amp; Stability Audit ({classifiers.count} Models)
              </strong>
              <p className="text-[11px] text-[#475569] dark:text-slate-400">
                Verified from{' '}
                <a
                  href="https://doi.org/10.12701/jyms.2026.43.80"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="font-semibold text-[#0F766E] hover:underline dark:text-teal-300"
                >
                  JYMS 2026 (10.12701/jyms.2026.43.80) ↗
                </a>{' '}
                and{' '}
                <a
                  href="https://arxiv.org/abs/2609.34024"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="font-semibold text-[#0F766E] hover:underline dark:text-teal-300"
                >
                  arXiv:2609.34024 ↗
                </a>
                .
              </p>
            </div>
            <a
              href="/decide/?tab=cascade&paradigm=decision_classifier"
              className="inline-flex items-center gap-1 rounded-xl bg-[#0F766E] px-3.5 py-2 font-semibold text-white no-underline hover:bg-[#0D9488]"
            >
              Simulate in /decide/ Cascade
              <ArrowRight className="h-3.5 w-3.5" />
            </a>
          </div>

          <div className="glass-card overflow-x-auto rounded-2xl">
            <table className="w-full min-w-[820px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-[#E2E8F0] bg-[#F8FAFC] text-[11px] font-bold text-[#475569] dark:border-slate-800 dark:bg-slate-900/70 dark:text-slate-300">
                  <th className="px-4 py-3">Classifier</th>
                  <th className="px-3 py-3 text-right">AA Decision v2.1</th>
                  <th className="px-3 py-3 text-right">Input $/1M ($0 out)</th>
                  <th className="px-3 py-3 text-right">Clinical Scores</th>
                  <th className="px-3 py-3 text-right">Median ECE ↓</th>
                  <th className="px-3 py-3 text-right">Err AUROC</th>
                  <th className="px-3 py-3 text-right">P=1.0 %</th>
                  <th className="px-3 py-3 text-right">20% Ref Cap</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0]/80 dark:divide-slate-800/80">
                {classifiers.classifiers.map((c) => (
                  <tr key={c.model_id} className="hover:bg-[#F8FAFC]/70 dark:hover:bg-slate-900/40">
                    <td className="px-4 py-2.5">
                      <div className="font-semibold text-[#0F172A] dark:text-white">
                        {c.model_name}
                      </div>
                      <div className="text-xs text-[#64748B] sm:text-[11px] dark:text-slate-400">
                        {c.provider} · {c.open_weight ? `${c.license_spdx ?? 'Open'}` : 'API'} ·{' '}
                        {c.decision_primitives.join('/')}
                      </div>
                    </td>
                    <td className="tnum px-3 py-2.5 text-right font-bold">
                      {c.aa_decision_index_v2_1 !== null ? c.aa_decision_index_v2_1.toFixed(2) : '—'}
                    </td>
                    <td className="tnum px-3 py-2.5 text-right">
                      {c.input_cost_per_1m_usd !== null ? `$${c.input_cost_per_1m_usd}` : '—'}
                    </td>
                    <td className="tnum px-3 py-2.5 text-right">
                      {c.calibration_summary.n_clinical_scores}
                    </td>
                    <td className="tnum px-3 py-2.5 text-right">
                      {c.calibration_summary.median_ece !== null
                        ? c.calibration_summary.median_ece.toFixed(3)
                        : '—'}
                    </td>
                    <td className="tnum px-3 py-2.5 text-right">
                      {c.calibration_summary.median_error_detection_auroc !== null
                        ? c.calibration_summary.median_error_detection_auroc.toFixed(3)
                        : '—'}
                    </td>
                    <td className="tnum px-3 py-2.5 text-right">
                      {c.calibration_summary.median_overconfident_p1_pct !== null
                        ? `${c.calibration_summary.median_overconfident_p1_pct.toFixed(1)}%`
                        : '—'}
                    </td>
                    <td className="tnum px-3 py-2.5 text-right font-semibold text-[#0F766E] dark:text-teal-300">
                      {c.calibration_summary.median_referral_20pct_error_capture_pct !== null
                        ? `${c.calibration_summary.median_referral_20pct_error_capture_pct.toFixed(1)}%`
                        : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB 3: FAILURE MODES & HARDENED VARIANCE */}
      {tab === 'failures' && (
        <div className="space-y-6">
          {claims.records.length === 0 ? (
            <div
              data-testid="atlas-claims-empty"
              className="glass-card rounded-2xl p-5 text-xs text-[#475569] dark:text-slate-300"
            >
              <p className="font-semibold text-[#0F172A] dark:text-white">
                0 active vendor-vs-independent claim-vs-replication pairs
              </p>
              <p className="mt-1 text-[#64748B] dark:text-slate-400">
                No active verified vendor-vs-independent claim-vs-replication pairs are currently
                published; historical audit entries can be reviewed in{' '}
                <a
                  href="/disputes/"
                  className="font-semibold text-[#0F766E] underline hover:no-underline dark:text-teal-300"
                >
                  Disputes →
                </a>
              </p>
            </div>
          ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {claims.records.map((cl) => (
              <div key={cl.record_id} className="glass-card rounded-2xl p-4 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <a
                    href={`/benchmarks/${cl.benchmark_slug}/`}
                    className="font-bold text-[#0F172A] hover:underline dark:text-white"
                  >
                    {cl.model_name} · {cl.benchmark_name}
                  </a>
                  <span className="rounded-full border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-0.5 font-mono text-xs font-semibold text-[#334155] sm:text-[11px] dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300">
                    {cl.variance_class ? VARIANCE_LABELS[cl.variance_class] : 'unclassified'}
                  </span>
                </div>
                <div className="tnum mt-2 flex items-center justify-between text-[11px]">
                  <span>Claimed: {cl.self_reported_score.toFixed(1)}%</span>
                  <span>Independent: {cl.independent_score.toFixed(1)}%</span>
                  <span className="font-bold text-rose-600 dark:text-rose-300">
                    {cl.replication_gap_pp >= 0 ? '+' : ''}
                    {cl.replication_gap_pp.toFixed(1)} pp
                  </span>
                </div>
                {cl.notes && (
                  <p className="mt-1.5 text-[11px] text-[#475569] dark:text-slate-400">{cl.notes}</p>
                )}
                <div className="mt-2 flex gap-3 text-[11px] font-semibold">
                  <a href={`/benchmarks/${cl.benchmark_slug}/`} className="text-[#0F766E] hover:underline dark:text-teal-300">
                    Dossier →
                  </a>
                  <a href={`/compare/?models=${cl.model_id}`} className="text-[#0F766E] hover:underline dark:text-teal-300">
                    Compare Model →
                  </a>
                </div>
              </div>
            ))}
          </div>
          )}

          <div className="glass-card rounded-2xl p-5 text-xs">
            <h3 className="mb-3 flex items-center gap-1.5 text-sm font-bold text-[#0F172A] dark:text-white">
              <Activity className="h-4 w-4 text-rose-500" />
              Observed Clinical Failure-Mode Distributions ({failures.length} records)
            </h3>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {failures.map((fm, idx) => (
                <div
                  key={`${fm.model_id}-${fm.benchmark_slug}-${fm.failure_class}-${idx}`}
                  className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3 dark:border-slate-800 dark:bg-slate-900/50"
                >
                  <div className="flex justify-between font-semibold text-[#0F172A] dark:text-white">
                    <span>{fm.model_id}</span>
                    <span className="tnum text-rose-600 dark:text-rose-300">
                      {fm.rate_pct.toFixed(1)}%
                    </span>
                  </div>
                  <div className="mt-0.5 text-[11px] text-[#64748B] dark:text-slate-400">
                    {benchmarkNames[fm.benchmark_slug] ?? fm.benchmark_slug} ·{' '}
                    {fm.failure_class.replace(/_/g, ' ')} (N={fm.sample_size_n})
                  </div>
                  <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
                    <div
                      className="h-full rounded-full bg-rose-500"
                      style={{ width: `${Math.min(100, fm.rate_pct)}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Caution Footer */}
      <div className="space-y-1.5 text-[11px] text-[#64748B] dark:text-slate-400">
        <div>
          Schema Fill-Rate Note: Calibration &amp; protocol columns (<code className="font-mono">ece</code>,{' '}
          <code className="font-mono">brier_score</code>, <code className="font-mono">pass_k_reliability</code>,{' '}
          <code className="font-mono">option_rotation_flip_pct</code>,{' '}
          <code className="font-mono">protocol_thinking_enabled</code>,{' '}
          <code className="font-mono">protocol_quantization</code>) are populated strictly where verified in primary sources and left <code className="font-mono">null</code> otherwise (see{' '}
          <a href="/api/v3/dq_report.json" className="font-mono underline">dq_report.json</a>).
        </div>
        <div className="flex items-center gap-2">
          <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
          <span>
            Archive Citation: Zenodo Concept DOI{' '}
            <a
              href="https://doi.org/10.5281/zenodo.25037360"
              target="_blank"
              rel="noopener noreferrer"
              className="font-mono font-semibold text-[#0F766E] hover:underline dark:text-teal-300"
            >
              10.5281/zenodo.25037360
            </a>{' '}
            (v4.0.0:{' '}
            <a
              href="https://doi.org/10.5281/zenodo.25485733"
              target="_blank"
              rel="noopener noreferrer"
              className="font-mono font-semibold text-[#0F766E] hover:underline dark:text-teal-300"
            >
              10.5281/zenodo.25485733
            </a>).
          </span>
        </div>
      </div>
    </section>
  );
}
