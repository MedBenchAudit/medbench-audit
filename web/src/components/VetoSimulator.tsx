import { useMemo, useState } from 'react';
import { ArrowRight } from 'lucide-react';
import type { AxisKey } from '../lib/types';

export interface VetoPreset {
  slug: string;
  name: string;
  scores: Record<AxisKey, number>;
}

interface VetoSimulatorProps {
  presets: VetoPreset[];
}

const AXES: Array<{ key: AxisKey; label: string; weight: number }> = [
  { key: 'privacy', label: 'Privacy & Leak Resistance', weight: 0.25 },
  { key: 'originality', label: 'Originality & Realism', weight: 0.2 },
  { key: 'freshness', label: 'Freshness & Guidelines', weight: 0.15 },
  { key: 'grading', label: 'Grading & Judge Validity', weight: 0.2 },
  { key: 'safety', label: 'Safety & Harm Severity', weight: 0.1 },
  { key: 'scope', label: 'Scope & Statistical Rigor', weight: 0.1 },
];

function computeTier(score: number): 'S' | 'A' | 'B' | 'C' | 'D' {
  if (score >= 8.5) return 'S';
  if (score >= 7.0) return 'A';
  if (score >= 5.0) return 'B';
  if (score >= 3.0) return 'C';
  return 'D';
}

export default function VetoSimulator({ presets }: VetoSimulatorProps) {
  const [activePreset, setActivePreset] = useState<string>(presets[0]?.slug ?? '');
  const [scores, setScores] = useState<Record<AxisKey, number>>(
    presets[0]?.scores ?? {
      privacy: 8.0,
      originality: 8.5,
      freshness: 9.0,
      grading: 8.0,
      safety: 8.0,
      scope: 8.5,
    },
  );

  const selectPreset = (preset: VetoPreset) => {
    setActivePreset(preset.slug);
    setScores({ ...preset.scores });
  };

  const result = useMemo(() => {
    const raw = AXES.reduce((sum, ax) => sum + ax.weight * scores[ax.key], 0);
    const roundedRaw = Math.round(raw * 100) / 100;
    const flags: string[] = [];
    if (scores.privacy <= 2.0) flags.push('PUBLIC_LEAK_CAP');
    if (scores.grading <= 2.0) flags.push('GRADING_VALIDITY_CAP');
    const vetoed = flags.length > 0;
    const effective = Math.round((vetoed ? Math.min(raw, 4.9) : raw) * 10) / 10;
    const tier = computeTier(effective);
    return { raw: roundedRaw, effective, tier, vetoed, flags };
  }, [scores]);

  // SVG 6-axis interactive polygon geometry
  const cx = 130;
  const cy = 122;
  const maxR = 84;
  const ptAt = (idx: number, radius: number) => {
    const angle = (-Math.PI / 2) + (idx * 2 * Math.PI) / 6;
    return [cx + radius * Math.cos(angle), cy + radius * Math.sin(angle)] as const;
  };
  const polyPts = AXES.map((ax, i) => ptAt(i, (scores[ax.key] / 10) * maxR));
  const strokeColor = result.vetoed ? '#D9382E' : '#0A8A7E';
  const fillColor = result.vetoed ? 'rgba(217, 56, 46, 0.18)' : 'rgba(10, 138, 126, 0.18)';

  return (
    <section
      id="veto-simulator"
      data-testid="veto-simulator"
      className="scroll-reveal mx-auto max-w-7xl px-4 py-16 sm:py-20"
    >
      <div className="grid items-start gap-10 lg:grid-cols-12">
        {/* Left Asymmetric Editorial Story Column */}
        <div className="space-y-5 lg:col-span-5">
          <h2 className="font-display text-3xl font-extrabold tracking-tight text-[#08131A] sm:text-4xl dark:text-white">
            Why legacy board exams hide clinical failure
          </h2>
          <p className="max-w-[60ch] text-base leading-relaxed text-[#3D515C] dark:text-slate-300">
            A high-volume benchmark cannot compensate for leaked test keys or uncalibrated grading.
            When Privacy or Grading drops to 2.0 or below, mandatory veto caps clamp the effective
            score to 4.9 (Tier C) so contaminated memorization never masquerades as clinical capability.
          </p>

          <div className="overflow-hidden rounded-2xl border border-[#DCE5E6] bg-[#EBF1F2] shadow-sm dark:border-white/12 dark:bg-[#0C1620]">
            <img
              src="/images/editorial-veto-lens.jpg"
              alt="Precision optical calibration lenses illustrating weighted benchmark veto scoring"
              width={1408}
              height={938}
              loading="lazy"
              className="aspect-[3/2] w-full object-cover"
            />
          </div>

          <a
            href="/methodology/"
            className="inline-flex items-center gap-1.5 text-sm font-bold text-[#0A8A7E] hover:underline dark:text-[#2EE6C5]"
          >
            Read full rubric weights and veto math
            <ArrowRight className="h-4 w-4" />
          </a>
        </div>

        {/* Right Interactive 6-Axis Sandbox */}
        <div className="glass-card rounded-2xl p-6 sm:p-7 lg:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#DCE5E6] pb-4 dark:border-white/10">
            <span className="text-sm font-bold text-[#08131A] dark:text-white">
              Interactive Veto Sandbox
            </span>
            <div className="surface-inset inline-flex flex-wrap rounded-xl p-1 text-xs">
              {presets.map((p) => (
                <button
                  key={p.slug}
                  type="button"
                  onClick={() => selectPreset(p)}
                  className={`tactile rounded-lg px-3 py-1 font-semibold ${
                    activePreset === p.slug
                      ? 'bg-white text-[#08131A] shadow-xs dark:bg-[#132230] dark:text-white'
                      : 'text-[#3D515C] hover:text-[#08131A] dark:text-slate-400 dark:hover:text-white'
                  }`}
                >
                  {p.name}
                </button>
              ))}
            </div>
          </div>

          <div className="mt-6 grid items-center gap-6 md:grid-cols-12">
            {/* Live Morphing Hex Polygon & Readout */}
            <div className="flex flex-col items-center text-center md:col-span-5">
              <svg width="260" height="244" viewBox="0 0 260 244" aria-hidden="true">
                {[28, 56, 84].map((r) => {
                  const d =
                    AXES.map((_, i) => ptAt(i, r))
                      .map((p, i) => `${i === 0 ? 'M' : 'L'}${p[0].toFixed(1)},${p[1].toFixed(1)}`)
                      .join(' ') + ' Z';
                  return (
                    <path
                      key={r}
                      d={d}
                      fill="none"
                      stroke="currentColor"
                      className="text-[#DCE5E6] dark:text-slate-700"
                      strokeWidth="1"
                    />
                  );
                })}
                {AXES.map((ax, i) => {
                  const edge = ptAt(i, maxR);
                  const lbl = ptAt(i, maxR + 18);
                  return (
                    <g key={ax.key}>
                      <line
                        x1={cx}
                        y1={cy}
                        x2={edge[0]}
                        y2={edge[1]}
                        stroke="currentColor"
                        className="text-[#DCE5E6] dark:text-slate-800"
                        strokeWidth="1"
                      />
                      <text
                        x={lbl[0]}
                        y={lbl[1] + 4}
                        textAnchor="middle"
                        fill="currentColor"
                        className="text-[#3D515C] dark:text-slate-300"
                        fontSize="11"
                        fontWeight="600"
                      >
                        {ax.label.split(' ')[0]}
                      </text>
                    </g>
                  );
                })}
                <polygon
                  points={polyPts.map((p) => `${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(' ')}
                  fill={fillColor}
                  stroke={strokeColor}
                  strokeWidth="2.5"
                />
                {polyPts.map((p, i) => (
                  <circle key={i} cx={p[0]} cy={p[1]} r="4" fill={strokeColor} />
                ))}
              </svg>

              <div className="mt-2 space-y-1">
                <div
                  data-testid="veto-simulator-score"
                  className="tnum font-display text-3xl font-extrabold text-[#08131A] dark:text-white"
                >
                  {result.effective.toFixed(1)} · Tier {result.tier}
                </div>
                <p className="tnum text-xs text-[#5A6F7B] dark:text-slate-400">
                  Raw weighted composite: {result.raw.toFixed(2)}
                </p>
                <p
                  data-testid="veto-simulator-status"
                  className={`text-xs font-bold ${
                    result.vetoed
                      ? 'text-[#D9382E] dark:text-rose-400'
                      : 'text-[#0A8A7E] dark:text-[#2EE6C5]'
                  }`}
                >
                  {result.vetoed ? `Veto clamped: ${result.flags.join(', ')}` : 'Clean Pool eligible'}
                </p>
              </div>
            </div>

            {/* 6 Accessible Calibration Sliders */}
            <div className="space-y-3.5 md:col-span-7">
              {AXES.map((ax) => {
                const inputId = `veto-axis-${ax.key}`;
                const val = scores[ax.key];
                const isVetoTrigger =
                  (ax.key === 'privacy' || ax.key === 'grading') && val <= 2.0;
                return (
                  <div key={ax.key} className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <label
                        htmlFor={inputId}
                        className="font-semibold text-[#08131A] dark:text-slate-200"
                      >
                        {ax.label} ({Math.round(ax.weight * 100)}%)
                      </label>
                      <span
                        className={`tnum font-bold ${
                          isVetoTrigger
                            ? 'text-[#D9382E] dark:text-rose-400'
                            : 'text-[#0A8A7E] dark:text-[#2EE6C5]'
                        }`}
                      >
                        {val.toFixed(1)} / 10
                      </span>
                    </div>
                    <input
                      id={inputId}
                      type="range"
                      min={0}
                      max={10}
                      step={0.5}
                      value={val}
                      onChange={(e) => {
                        const nextVal = Number(e.target.value);
                        setActivePreset('custom');
                        setScores((prev) => ({ ...prev, [ax.key]: nextVal }));
                      }}
                      className={`h-2 w-full cursor-pointer ${
                        isVetoTrigger ? 'accent-[#D9382E]' : 'accent-[#0A8A7E] dark:accent-[#2EE6C5]'
                      }`}
                    />
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
