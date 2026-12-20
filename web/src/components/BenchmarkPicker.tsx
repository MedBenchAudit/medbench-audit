import { useEffect, useMemo, useState } from 'react';
import { Download, Sparkles } from 'lucide-react';
import { TIER_STYLES } from '../lib/config';
import type { BenchmarkEntry, Modality, TaskTier, Tier } from '../lib/types';

interface BenchmarkPickerProps {
  benchmarks?: BenchmarkEntry[];
}

const TASK_TIERS: TaskTier[] = ['Document/Communicate', 'Detect/Interpret', 'Act/Coordinate'];
const TIER_ORDER: Tier[] = ['S', 'A', 'B', 'C', 'D'];

function triggerDownload(filename: string, content: string, mime: string) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

export default function BenchmarkPicker({ benchmarks: initialBenchmarks }: BenchmarkPickerProps) {
  const [loadedBenchmarks, setLoadedBenchmarks] = useState<BenchmarkEntry[]>(initialBenchmarks ?? []);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(!initialBenchmarks || initialBenchmarks.length === 0);

  useEffect(() => {
    if (initialBenchmarks && initialBenchmarks.length > 0) return;
    let active = true;
    fetch('/api/v2/benchmarks.json')
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json() as Promise<BenchmarkEntry[]>;
      })
      .then((rows) => {
        if (active) {
          setLoadedBenchmarks(rows);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (active) {
          setLoadError(err instanceof Error ? err.message : 'Failed to load benchmarks');
          setLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, [initialBenchmarks]);

  const benchmarks = loadedBenchmarks;
  const specialties = useMemo(() => {
    const set = new Set<string>();
    for (const b of benchmarks) {
      for (const s of b.specialties) set.add(s);
    }
    return Array.from(set).sort();
  }, [benchmarks]);

  const [focus, setFocus] = useState<string>('Any');
  const [modality, setModality] = useState<'Any' | Modality>('Any');
  const [requireLowLeak, setRequireLowLeak] = useState(true);
  const [avoidUncalibratedJudge, setAvoidUncalibratedJudge] = useState(true);
  const [requireOpenHarness, setRequireOpenHarness] = useState(false);

  const { suite, relaxed } = useMemo(() => {
    const active = benchmarks.filter(
      (b) =>
        b.computed.health_status !== 'RETIRED' &&
        b.computed.health_status !== 'SATURATED' &&
        (modality === 'Any' || b.modality === modality),
    );

    const filterSet = (lowLeak: boolean, goodJudge: boolean, openHarness: boolean) =>
      active.filter((b) => {
        if (lowLeak && b.axes.privacy.score < 5) return false;
        if (goodJudge && b.axes.grading.score < 5) return false;
        if (openHarness && b.harnesses.length === 0) return false;
        return true;
      });

    let lowLeak = requireLowLeak;
    let goodJudge = avoidUncalibratedJudge;
    let openHarness = requireOpenHarness;
    const relaxedList: string[] = [];

    let pool = filterSet(lowLeak, goodJudge, openHarness);
    if (pool.length < 3 && openHarness) {
      openHarness = false;
      relaxedList.push('Require Open Harness');
      pool = filterSet(lowLeak, goodJudge, openHarness);
    }
    if (pool.length < 3 && goodJudge) {
      goodJudge = false;
      relaxedList.push('Avoid Uncalibrated LLM-Judge');
      pool = filterSet(lowLeak, goodJudge, openHarness);
    }
    if (pool.length < 3 && lowLeak) {
      lowLeak = false;
      relaxedList.push('Require Private/Low-Leak');
      pool = filterSet(lowLeak, goodJudge, openHarness);
    }

    const scored = pool
      .map((b) => {
        const matchesFocus =
          focus !== 'Any' &&
          (b.clinical_task_tier === focus || b.specialties.includes(focus));
        return {
          b,
          rankScore: b.computed.effective_score + (matchesFocus ? 0.5 : 0),
        };
      })
      .sort((a, b) => b.rankScore - a.rankScore || a.b.slug.localeCompare(b.b.slug));

    const picked: BenchmarkEntry[] = [];
    const tierCounts: Record<string, number> = {};
    const overflow: BenchmarkEntry[] = [];

    for (const { b } of scored) {
      if (picked.length >= 5) break;
      const count = tierCounts[b.clinical_task_tier] ?? 0;
      if (count < 2) {
        picked.push(b);
        tierCounts[b.clinical_task_tier] = count + 1;
      } else {
        overflow.push(b);
      }
    }
    for (const b of overflow) {
      if (picked.length >= 5) break;
      picked.push(b);
    }

    return { suite: picked, relaxed: relaxedList };
  }, [
    benchmarks,
    focus,
    modality,
    requireLowLeak,
    avoidUncalibratedJudge,
    requireOpenHarness,
  ]);

  const combinedScore =
    suite.length > 0
      ? suite.reduce((acc, b) => acc + b.computed.effective_score, 0) / suite.length
      : 0;

  const minTier: Tier | null = useMemo(() => {
    if (!suite.length) return null;
    let worstIdx = 0;
    for (const b of suite) {
      worstIdx = Math.max(worstIdx, TIER_ORDER.indexOf(b.computed.tier));
    }
    return TIER_ORDER[worstIdx];
  }, [suite]);

  const exportJson = () => {
    const payload = {
      filters: { focus, modality, requireLowLeak, avoidUncalibratedJudge, requireOpenHarness },
      relaxed,
      combined_integrity_score: Number(combinedScore.toFixed(2)),
      min_tier: minTier,
      benchmarks: suite.map((b) => ({
        slug: b.slug,
        name: b.name,
        tier: b.computed.tier,
        effective_score: b.computed.effective_score,
        clinical_task_tier: b.clinical_task_tier,
        modality: b.modality,
        access: b.access,
        harnesses: b.harnesses,
      })),
    };
    triggerDownload(
      'medbench-audit-suite.json',
      JSON.stringify(payload, null, 2) + '\n',
      'application/json',
    );
  };

  const exportCsv = () => {
    const header = 'slug,name,tier,effective_score,clinical_task_tier,modality,access';
    const rows = suite.map(
      (b) =>
        `${b.slug},"${b.name.replace(/"/g, '""')}",${b.computed.tier},${b.computed.effective_score.toFixed(1)},"${b.clinical_task_tier}",${b.modality},${b.access}`,
    );
    triggerDownload('medbench-audit-suite.csv', [header, ...rows].join('\n') + '\n', 'text/csv');
  };

  if (loading) {
    return (
      <div className="glass-card rounded-2xl p-6 text-sm text-[#475569] dark:text-slate-300">
        Loading clinical benchmark catalog…
      </div>
    );
  }

  if (loadError) {
    return (
      <div
        role="alert"
        className="rounded-2xl border border-rose-300 bg-rose-50 p-6 text-sm text-rose-700 dark:border-rose-500/40 dark:bg-rose-950/40 dark:text-rose-200"
      >
        Unable to load benchmark catalog ({loadError}).
      </div>
    );
  }

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      {/* 5-Filter Wizard */}
      <div className="glass-card space-y-4 rounded-2xl p-5 lg:col-span-1">
        <h2 className="text-base font-bold text-[#0F172A] dark:text-white">
          Evaluation Requirements
        </h2>

        <div className="space-y-1.5 text-xs">
          <label htmlFor="picker-focus" className="block font-semibold text-[#0F172A] dark:text-slate-200">
            1. Clinical Specialty or Task Tier
          </label>
          <select
            id="picker-focus"
            value={focus}
            onChange={(e) => setFocus(e.target.value)}
            className="min-h-[40px] w-full rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2 text-xs text-[#0F172A] dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
          >
            <option value="Any">Any Clinical Area</option>
            <optgroup label="Clinical Task Tiers">
              {TASK_TIERS.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </optgroup>
            <optgroup label="Specialties">
              {specialties.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </optgroup>
          </select>
        </div>

        <div className="space-y-1.5 text-xs">
          <span className="block font-semibold text-[#0F172A] dark:text-slate-200">2. Modality</span>
          <div className="grid grid-cols-2 gap-1.5">
            {(['Any', 'Text', 'Multimodal', 'Agentic'] as const).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => setModality(m)}
                className={`min-h-[40px] rounded-xl border px-2.5 py-1.5 font-medium transition-colors ${
                  modality === m
                    ? 'border-[#0D9488] bg-[#F0FDFA] text-[#0F766E] dark:border-teal-500/50 dark:bg-teal-950/60 dark:text-teal-300'
                    : 'border-[#E2E8F0] bg-white text-[#475569] hover:bg-[#F8FAFC] dark:border-slate-700/80 dark:bg-slate-900/70 dark:text-slate-300'
                }`}
              >
                {m}
              </button>
            ))}
          </div>
        </div>

        <div className="space-y-2.5 border-t border-[#F1F5F9] pt-3 text-xs dark:border-slate-800">
          <label className="flex min-h-[40px] cursor-pointer items-start gap-2.5 py-1">
            <input
              type="checkbox"
              checked={requireLowLeak}
              onChange={(e) => setRequireLowLeak(e.target.checked)}
              className="mt-0.5 h-4 w-4 shrink-0 accent-[#0D9488]"
            />
            <span>
              <strong className="block text-[#0F172A] dark:text-slate-100">
                3. Require Private / Low-Leak
              </strong>
              <span className="text-[#475569] dark:text-slate-400">
                Privacy &amp; Leak Resistance ≥ 5.0/10
              </span>
            </span>
          </label>

          <label className="flex min-h-[40px] cursor-pointer items-start gap-2.5 py-1">
            <input
              type="checkbox"
              checked={avoidUncalibratedJudge}
              onChange={(e) => setAvoidUncalibratedJudge(e.target.checked)}
              className="mt-0.5 h-4 w-4 shrink-0 accent-[#0D9488]"
            />
            <span>
              <strong className="block text-[#0F172A] dark:text-slate-100">
                4. Avoid Uncalibrated LLM-Judge
              </strong>
              <span className="text-[#475569] dark:text-slate-400">
                Grading &amp; Judge Validity ≥ 5.0/10
              </span>
            </span>
          </label>

          <label className="flex min-h-[40px] cursor-pointer items-start gap-2.5 py-1">
            <input
              type="checkbox"
              checked={requireOpenHarness}
              onChange={(e) => setRequireOpenHarness(e.target.checked)}
              className="mt-0.5 h-4 w-4 shrink-0 accent-[#0D9488]"
            />
            <span>
              <strong className="block text-[#0F172A] dark:text-slate-100">
                5. Require Open Neutral Harness
              </strong>
              <span className="text-[#475569] dark:text-slate-400">
                Supported in Inspect AI, HELM, or lm-eval
              </span>
            </span>
          </label>
        </div>
      </div>

      {/* Recommended Suite */}
      <div className="space-y-4 lg:col-span-2">
        <div className="glass-card flex flex-wrap items-center justify-between gap-3 rounded-2xl border-[#0D9488]/30 p-5 dark:border-teal-500/30">
          <div>
            <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#0F766E] dark:text-teal-300">
              <Sparkles className="h-4 w-4" />
              Recommended Evaluation Suite ({suite.length} benchmarks)
            </div>
            <div className="mt-1 flex flex-wrap items-baseline gap-3">
              <span className="tnum text-2xl font-extrabold text-[#0F172A] dark:text-white">
                {combinedScore.toFixed(1)}/10
              </span>
              <span className="text-xs text-[#475569] dark:text-slate-400">
                Combined Integrity Score · Floor Tier:{' '}
                <strong className="text-[#0F172A] dark:text-white">{minTier ?? '—'}</strong>
              </span>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {suite.length >= 2 && (
              <a
                href={`/observatory/?compare=${suite.map((b) => b.slug).join(',')}&openCompare=1`}
                data-testid="picker-compare-suite"
                className="inline-flex items-center gap-1.5 rounded-xl border border-[#99F6E4] bg-[#F0FDFA] px-3 py-1.5 text-xs font-semibold text-[#0F766E] no-underline transition-colors hover:border-[#0D9488] dark:border-teal-500/40 dark:bg-teal-950/60 dark:text-teal-300"
              >
                Compare in Observatory ↗
              </a>
            )}
            <button
              type="button"
              disabled={suite.length === 0}
              onClick={exportJson}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-1.5 text-xs font-semibold text-[#0F172A] transition-colors hover:border-[#0D9488] disabled:cursor-not-allowed disabled:opacity-40 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:hover:border-teal-400"
            >
              <Download className="h-3.5 w-3.5" />
              Export JSON
            </button>
            <button
              type="button"
              disabled={suite.length === 0}
              onClick={exportCsv}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#0D9488] px-3 py-1.5 text-xs font-semibold text-white transition-colors hover:bg-[#0F766E] disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Download className="h-3.5 w-3.5" />
              Export CSV
            </button>
          </div>
        </div>

        {relaxed.length > 0 && (
          <div className="rounded-xl border border-[#FDE68A] bg-[#FFFBEB] px-4 py-2.5 text-xs text-[#92400E] dark:border-amber-500/35 dark:bg-amber-950/50 dark:text-amber-200">
            <strong>Relaxed constraints to reach ≥3 active benchmarks:</strong> {relaxed.join(' → ')}
          </div>
        )}

        <div className="space-y-3">
          {suite.length === 0 ? (
            <div
              data-testid="picker-empty"
              className="rounded-2xl border border-dashed border-[#CBD5E1] bg-white/70 p-8 text-center text-xs text-[#475569] dark:border-slate-700 dark:bg-slate-900/50 dark:text-slate-400"
            >
              <p className="font-semibold text-[#0F172A] dark:text-white">
                No active Golden Core benchmarks match this filter.
              </p>
              <p className="mt-1">
                Try switching Modality to &ldquo;Any&rdquo; or &ldquo;Text&rdquo;. Additional
                multimodal and specialty benchmarks are currently staged in the Audit Queue backlog.
              </p>
            </div>
          ) : (
            suite.map((b, idx) => {
              const st = TIER_STYLES[b.computed.tier];
              return (
                <div
                  key={b.slug}
                  className="bento-card flex flex-col gap-3 rounded-2xl p-4 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="tnum text-xs font-bold text-[#64748B] dark:text-slate-400">
                        #{idx + 1}
                      </span>
                      <a
                        href={`/benchmarks/${b.slug}/`}
                        className="text-sm font-bold text-[#0F172A] hover:text-[#0D9488] dark:text-white dark:hover:text-teal-300"
                      >
                        {b.name}
                      </a>
                      <span
                        className={`tnum rounded-lg border px-2 py-0.5 text-[11px] font-bold ${st.bg} ${st.fg} ${st.border}`}
                      >
                        {b.computed.effective_score.toFixed(1)} · Tier {b.computed.tier}
                      </span>
                    </div>
                    <p className="text-xs text-[#475569] dark:text-slate-400">
                      {b.clinical_task_tier} · {b.modality} · Access: {b.access} ·{' '}
                      {b.specialties.slice(0, 3).join(', ')}
                    </p>
                  </div>

                  <a
                    href={`/benchmarks/${b.slug}/`}
                    className="shrink-0 text-xs font-semibold text-[#0F766E] hover:underline dark:text-teal-300"
                  >
                    Open Dossier ↗
                  </a>
                </div>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
}
