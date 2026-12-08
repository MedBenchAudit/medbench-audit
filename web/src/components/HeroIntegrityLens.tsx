import { useEffect, useMemo, useRef, useState } from 'react';
import { ArrowDownRight, ArrowRight } from 'lucide-react';
import { useTheme } from '../lib/theme';
import type { BenchmarkEntry, CompiledData, ScenarioResult } from '../lib/types';

interface HeroIntegrityLensProps {
  benchmarks: BenchmarkEntry[];
  defaultScenario: ScenarioResult;
  stats: CompiledData['stats'];
}

interface CanvasNode {
  slug: string;
  name: string;
  score: number;
  tier: string;
  x: number;
  y: number;
  r: number;
  inClean: boolean;
}

const AXIS_ORDER = [
  { key: 'privacy', label: 'Priv' },
  { key: 'scope', label: 'Scope' },
  { key: 'safety', label: 'Safe' },
  { key: 'grading', label: 'Grade' },
  { key: 'freshness', label: 'Fresh' },
  { key: 'originality', label: 'Orig' },
] as const;

function MiniHexPolygon({ bench, isDark }: { bench: BenchmarkEntry; isDark: boolean }) {
  const cx = 64;
  const cy = 62;
  const maxR = 42;
  const ringRadii = [14, 28, 42];

  const ptAt = (idx: number, radius: number) => {
    const angle = (-Math.PI / 2) + (idx * 2 * Math.PI) / 6;
    return [cx + radius * Math.cos(angle), cy + radius * Math.sin(angle)] as const;
  };

  const dataPts = AXIS_ORDER.map((ax, idx) => {
    const val = bench.axes[ax.key].score;
    return ptAt(idx, (val / 10) * maxR);
  });

  const isVetoed = bench.computed.veto_flags.some(
    (f) => f === 'PUBLIC_LEAK_CAP' || f === 'GRADING_VALIDITY_CAP',
  );
  const strokeColor = isVetoed
    ? isDark
      ? '#FB7185'
      : '#D9382E'
    : isDark
      ? '#2EE6C5'
      : '#0A8A7E';
  const fillColor = isVetoed
    ? isDark
      ? 'rgba(251, 113, 133, 0.22)'
      : 'rgba(217, 56, 46, 0.16)'
    : isDark
      ? 'rgba(46, 230, 197, 0.22)'
      : 'rgba(10, 138, 126, 0.16)';
  const ringStroke = isDark ? 'rgba(148, 180, 192, 0.22)' : 'rgba(100, 123, 135, 0.25)';
  const axisLabelFill = isDark ? '#9BB0BA' : '#3D515C';

  return (
    <svg width="128" height="124" viewBox="0 0 128 124" aria-hidden="true" className="shrink-0">
      {ringRadii.map((r) => {
        const ringPath =
          AXIS_ORDER.map((_, i) => ptAt(i, r))
            .map((p, i) => `${i === 0 ? 'M' : 'L'}${p[0].toFixed(1)},${p[1].toFixed(1)}`)
            .join(' ') + ' Z';
        return (
          <path
            key={r}
            d={ringPath}
            fill="none"
            stroke={ringStroke}
            strokeWidth="1"
          />
        );
      })}
      {AXIS_ORDER.map((ax, i) => {
        const edge = ptAt(i, maxR);
        const lbl = ptAt(i, maxR + 12);
        return (
          <g key={ax.key}>
            <line
              x1={cx}
              y1={cy}
              x2={edge[0]}
              y2={edge[1]}
              stroke={ringStroke}
              strokeWidth="1"
            />
            <text
              x={lbl[0]}
              y={lbl[1] + 3}
              textAnchor="middle"
              fill={axisLabelFill}
              fontSize="9"
              fontWeight="600"
            >
              {ax.label}
            </text>
          </g>
        );
      })}
      <polygon
        points={dataPts.map((p) => `${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(' ')}
        fill={fillColor}
        stroke={strokeColor}
        strokeWidth="2"
      />
      {dataPts.map((p, i) => (
        <circle key={i} cx={p[0]} cy={p[1]} r="2.5" fill={strokeColor} />
      ))}
    </svg>
  );
}

export default function HeroIntegrityLens({
  benchmarks,
  defaultScenario,
  stats,
}: HeroIntegrityLensProps) {
  const { isDark } = useTheme();
  const [lens, setLens] = useState<number>(100);
  const [selectedSlug, setSelectedSlug] = useState<string>(benchmarks[0]?.slug ?? 'medhelm');
  const [hoveredSlug, setHoveredSlug] = useState<string | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const nodesRef = useRef<CanvasNode[]>([]);
  const displayLensRef = useRef<number>(100);

  const cleanSet = useMemo(() => new Set(defaultScenario.clean_pool), [defaultScenario.clean_pool]);

  const sortedBenches = useMemo(
    () => [...benchmarks].sort((a, b) => a.computed.rank - b.computed.rank),
    [benchmarks],
  );

  const activeBench = useMemo(() => {
    const targetSlug = hoveredSlug ?? selectedSlug;
    return sortedBenches.find((b) => b.slug === targetSlug) ?? sortedBenches[0];
  }, [sortedBenches, hoveredSlug, selectedSlug]);

  // Extract eligible models to interpolate live rank inversion on lens scrub
  const eligibleModels = useMemo(() => {
    return defaultScenario.models
      .filter((m) => m.eligible && m.raw_unfiltered_mean !== null && m.adjusted_index !== null)
      .slice(0, 4);
  }, [defaultScenario.models]);

  const t = lens / 100;

  const interpolatedModels = useMemo(() => {
    return eligibleModels
      .map((m) => {
        const raw = m.raw_unfiltered_mean ?? 0;
        const adj = m.adjusted_index ?? raw;
        const score = raw + (adj - raw) * t;
        return {
          ...m,
          score,
          delta: adj - raw,
        };
      })
      .sort((a, b) => b.score - a.score);
  }, [eligibleModels, t]);

  // Interactive HTML5 Canvas optical constellation renderer
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    let rafId = 0;

    const cleanBenches = sortedBenches.filter((b) => cleanSet.has(b.slug));
    const exposedBenches = sortedBenches.filter((b) => !cleanSet.has(b.slug));

    const draw = () => {
      const target = lens / 100;
      if (reducedMotion) {
        displayLensRef.current = target;
      } else {
        displayLensRef.current += (target - displayLensRef.current) * 0.16;
      }
      const p = displayLensRef.current;

      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const width = canvas.clientWidth;
      const height = canvas.clientHeight;
      if (width === 0 || height === 0) return;

      if (canvas.width !== Math.round(width * dpr) || canvas.height !== Math.round(height * dpr)) {
        canvas.width = Math.round(width * dpr);
        canvas.height = Math.round(height * dpr);
      }

      ctx.save();
      ctx.scale(dpr, dpr);
      ctx.clearRect(0, 0, width, height);

      const prismX = width * 0.175;
      const prismY = height * 0.5;
      const tealRgb = isDark ? '46, 230, 197' : '10, 138, 126';
      const roseRgb = isDark ? '251, 113, 133' : '217, 56, 46';

      // Soft ambient optical aura behind hexagonal prism emitter
      const auraGrad = ctx.createRadialGradient(prismX, prismY, 4, prismX, prismY, height * 0.44);
      auraGrad.addColorStop(0, `rgba(${tealRgb}, ${isDark ? 0.18 : 0.11})`);
      auraGrad.addColorStop(0.55, `rgba(${tealRgb}, ${isDark ? 0.05 : 0.03})`);
      auraGrad.addColorStop(1, `rgba(${tealRgb}, 0)`);
      ctx.fillStyle = auraGrad;
      ctx.beginPath();
      ctx.arc(prismX, prismY, height * 0.44, 0, Math.PI * 2);
      ctx.fill();

      // Ambient calibration grid rings + concentric protractor ticks
      ctx.strokeStyle = isDark ? 'rgba(148, 180, 192, 0.11)' : 'rgba(8, 19, 26, 0.08)';
      ctx.lineWidth = 1;
      for (const rad of [height * 0.21, height * 0.34, height * 0.47]) {
        ctx.beginPath();
        ctx.arc(prismX, prismY, rad, -Math.PI * 0.44, Math.PI * 0.44);
        ctx.stroke();
      }
      const tickRad = height * 0.34;
      for (let tIdx = -4; tIdx <= 4; tIdx++) {
        const ang = (tIdx * Math.PI) / 11;
        const r1 = tickRad - 3;
        const r2 = tickRad + 3;
        ctx.beginPath();
        ctx.moveTo(prismX + r1 * Math.cos(ang), prismY + r1 * Math.sin(ang));
        ctx.lineTo(prismX + r2 * Math.cos(ang), prismY + r2 * Math.sin(ang));
        ctx.stroke();
      }

      // Vertical filter plane divider shifted smoothly by filter strength
      const planeX = width * (0.275 + 0.155 * p);
      const planeGrad = ctx.createLinearGradient(planeX, 16, planeX, height - 16);
      planeGrad.addColorStop(0, `rgba(${tealRgb}, 0)`);
      planeGrad.addColorStop(0.5, `rgba(${tealRgb}, ${0.22 + 0.46 * p})`);
      planeGrad.addColorStop(1, `rgba(${tealRgb}, 0)`);
      ctx.strokeStyle = planeGrad;
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      ctx.moveTo(planeX, 18);
      ctx.lineTo(planeX, height - 18);
      ctx.stroke();

      // Precision vertical lens reticle dot at beam center
      ctx.beginPath();
      ctx.arc(planeX, prismY, 3.5, 0, Math.PI * 2);
      ctx.fillStyle = isDark ? '#2EE6C5' : '#0A8A7E';
      ctx.fill();

      // Central Hexagonal Prism emitter with inner precision facets on left
      const hexR = 25;
      ctx.beginPath();
      for (let i = 0; i < 6; i++) {
        const ang = (-Math.PI / 2) + (i * 2 * Math.PI) / 6;
        const hx = prismX + hexR * Math.cos(ang);
        const hy = prismY + hexR * Math.sin(ang);
        if (i === 0) ctx.moveTo(hx, hy);
        else ctx.lineTo(hx, hy);
      }
      ctx.closePath();
      ctx.fillStyle = isDark ? 'rgba(10, 138, 126, 0.24)' : 'rgba(10, 138, 126, 0.13)';
      ctx.fill();
      ctx.strokeStyle = isDark ? '#2EE6C5' : '#0A8A7E';
      ctx.lineWidth = 1.7;
      ctx.stroke();

      const innerHexR = 12;
      ctx.beginPath();
      for (let i = 0; i < 6; i++) {
        const ang = (-Math.PI / 2) + (i * 2 * Math.PI) / 6;
        const hx = prismX + innerHexR * Math.cos(ang);
        const hy = prismY + innerHexR * Math.sin(ang);
        if (i === 0) ctx.moveTo(hx, hy);
        else ctx.lineTo(hx, hy);
      }
      ctx.closePath();
      ctx.strokeStyle = `rgba(${tealRgb}, 0.45)`;
      ctx.lineWidth = 1;
      ctx.stroke();

      const compact = width < 520;

      // Zone labels anchored cleanly in open left margin away from orbital nodes across desktop and 390px mobile
      ctx.font = '600 12px "Plus Jakarta Sans", sans-serif';
      ctx.fillStyle = isDark
        ? `rgba(46, 230, 197, ${0.55 + 0.45 * p})`
        : `rgba(7, 110, 100, ${0.68 + 0.32 * p})`;
      ctx.textAlign = 'left';
      ctx.fillText(compact ? 'Clean Orbit' : 'Clean Clinical Orbit', 14, compact ? 18 : 22);

      ctx.fillStyle = isDark
        ? `rgba(251, 113, 133, ${0.38 + 0.62 * p})`
        : `rgba(185, 28, 28, ${0.58 + 0.42 * p})`;
      ctx.fillText(compact ? 'Quarantined' : 'Quarantined / Vetoed', 14, height - 10);

      const nextNodes: CanvasNode[] = [];
      const focusSlug = hoveredSlug ?? selectedSlug;

      const shortLabelFor = (b: BenchmarkEntry): string => {
        const map: Record<string, string> = {
          'healthbench-professional': 'HealthBench Pro',
          'healthbench-hard': 'HB Hard',
          'shanghai-medbench-v5': 'MedBench v5',
          'shanghai-medbench-v4': 'MedBench v4',
          'dayjob-healthcare': 'DayJob',
          'healthadminbench': 'HealthAdmin',
          'mmlu-professional-medicine': 'MMLU ProMed',
          'medqa-usmle': 'MedQA',
          'medcalc-bench': 'MedCalc',
        };
        return map[b.slug] ?? b.name;
      };

      sortedBenches.forEach((b) => {
        const inClean = cleanSet.has(b.slug);
        const rawIdx = sortedBenches.findIndex((item) => item.slug === b.slug);
        const groupList = inClean ? cleanBenches : exposedBenches;
        const groupIdx = groupList.findIndex((item) => item.slug === b.slug);

        // Unfiltered position (mixed field on right)
        const rawCols = 6;
        const rawCol = rawIdx % rawCols;
        const rawRow = Math.floor(rawIdx / rawCols);
        const rawX = width * (0.39 + (rawCol / Math.max(1, rawCols - 1)) * 0.52);
        const rawY = height * (0.26 + rawRow * 0.23);

        // Filtered position: staggered 3x3 Clean Constellation vs spaced 2-row Quarantined Arc
        const cleanCol = groupIdx % 3;
        const cleanRow = Math.floor(groupIdx / 3);
        const expCol = groupIdx % 4;
        const expRow = Math.floor(groupIdx / 4);

        const filtX = inClean
          ? width * (0.41 + cleanCol * 0.225 + (cleanRow % 2) * 0.04)
          : width * (0.39 + (expCol / 3) * 0.49 + (expRow % 2) * 0.04);
        const filtY = inClean
          ? height * ((compact ? 0.25 : 0.21) + cleanRow * (compact ? 0.15 : 0.155))
          : height * (0.71 + expRow * 0.115);

        const x = rawX + (filtX - rawX) * p;
        const y = rawY + (filtY - rawY) * p;
        const radius = inClean
          ? (compact ? 6.5 : 8) + b.computed.effective_score * 0.38
          : (compact ? 5.5 : 6.5) + (10 - b.computed.effective_score) * 0.18;
        const isFocused = b.slug === focusSlug;

        // Refracted beam ray from prism through filter plane to node
        ctx.beginPath();
        ctx.moveTo(prismX + hexR * 0.85, prismY);
        ctx.bezierCurveTo(planeX, prismY, planeX, y, x, y);
        const alpha = isFocused ? 0.82 : inClean ? 0.18 + 0.22 * p : 0.15;
        ctx.strokeStyle = inClean
          ? `rgba(${tealRgb}, ${alpha})`
          : `rgba(${roseRgb}, ${alpha * (0.45 + 0.55 * p)})`;
        ctx.lineWidth = isFocused ? 2.2 : 1;
        ctx.stroke();

        // Outer halo + elevated drop shadow on focus
        if (isFocused) {
          ctx.beginPath();
          ctx.arc(x, y, radius + 7, 0, Math.PI * 2);
          ctx.fillStyle = inClean ? `rgba(${tealRgb}, 0.16)` : `rgba(${roseRgb}, 0.16)`;
          ctx.fill();
        }

        // Node disc with subtle elevation shadow
        ctx.save();
        ctx.shadowColor = isDark ? 'rgba(0, 0, 0, 0.5)' : 'rgba(8, 19, 26, 0.12)';
        ctx.shadowBlur = isFocused ? 10 : 5;
        ctx.shadowOffsetY = 2;
        ctx.beginPath();
        ctx.arc(x, y, radius, 0, Math.PI * 2);
        ctx.fillStyle = inClean
          ? isDark
            ? '#0E2D32'
            : '#FFFFFF'
          : isDark
            ? '#2C131B'
            : '#FEF2F2';
        ctx.fill();
        ctx.restore();

        ctx.beginPath();
        ctx.arc(x, y, radius, 0, Math.PI * 2);
        ctx.strokeStyle = inClean
          ? isDark
            ? '#2EE6C5'
            : '#0A8A7E'
          : isDark
            ? '#FB7185'
            : '#D9382E';
        ctx.lineWidth = isFocused ? 2.4 : 1.5;
        ctx.stroke();

        // Crisp inner specular focal dot when selected
        if (isFocused) {
          ctx.beginPath();
          ctx.arc(x, y, 3, 0, Math.PI * 2);
          ctx.fillStyle = inClean
            ? isDark
              ? '#2EE6C5'
              : '#0A8A7E'
            : isDark
              ? '#FB7185'
              : '#D9382E';
          ctx.fill();
        }

        // Clean collision-free labels: desktop labels all staggered nodes cleanly; mobile labels only focused node
        const showLabel = isFocused || (!compact && (inClean || p > 0.35));
        if (showLabel) {
          ctx.font = `${isFocused ? '700' : '500'} ${compact ? 11 : 12}px "Plus Jakarta Sans", sans-serif`;
          ctx.fillStyle = isDark
            ? isFocused
              ? '#FFFFFF'
              : inClean
                ? 'rgba(242, 247, 248, 0.90)'
                : 'rgba(182, 202, 211, 0.78)'
            : isFocused
              ? '#08131A'
              : inClean
                ? 'rgba(8, 19, 26, 0.88)'
                : 'rgba(61, 81, 92, 0.86)';
          ctx.textAlign = 'center';
          const labelY = inClean ? y - radius - 6 : expRow === 0 ? y - radius - 6 : y + radius + 13;
          ctx.fillText(shortLabelFor(b), x, labelY);
        }

        nextNodes.push({
          slug: b.slug,
          name: b.name,
          score: b.computed.effective_score,
          tier: b.computed.tier,
          x,
          y,
          r: radius,
          inClean,
        });
      });

      nodesRef.current = nextNodes;
      ctx.restore();

      if (!reducedMotion && Math.abs(target - displayLensRef.current) > 0.002) {
        rafId = window.requestAnimationFrame(draw);
      }
    };

    rafId = window.requestAnimationFrame(draw);
    const onResize = () => {
      rafId = window.requestAnimationFrame(draw);
    };
    window.addEventListener('resize', onResize);
    return () => {
      window.cancelAnimationFrame(rafId);
      window.removeEventListener('resize', onResize);
    };
  }, [lens, sortedBenches, cleanSet, selectedSlug, hoveredSlug, isDark]);

  const hitNodeAt = (clientX: number, clientY: number): CanvasNode | null => {
    const canvas = canvasRef.current;
    if (!canvas) return null;
    const rect = canvas.getBoundingClientRect();
    const x = clientX - rect.left;
    const y = clientY - rect.top;
    let closest: CanvasNode | null = null;
    let bestDist = 26;
    for (const node of nodesRef.current) {
      const dist = Math.hypot(node.x - x, node.y - y);
      if (dist <= Math.max(node.r + 10, 18) && dist < bestDist) {
        bestDist = dist;
        closest = node;
      }
    }
    return closest;
  };

  return (
    <section
      data-testid="hero-frontpage"
      className="relative isolate overflow-hidden bg-[#F5F8F8] text-[#08131A] dark:bg-[#060C12] dark:text-[#F2F7F8]"
    >
      {/* Bespoke studio macro artwork synced strictly with Light vs Dark theme */}
      <img
        src="/images/hero-prism-light.jpg"
        alt=""
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 block h-full w-full object-cover opacity-55 dark:hidden"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 block bg-gradient-to-b from-[#F5F8F8]/55 via-[#F5F8F8]/60 to-[#F5F8F8] dark:hidden"
      />

      <img
        src="/images/hero-prism-bg.jpg"
        alt=""
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 hidden h-full w-full object-cover opacity-38 dark:block"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 hidden bg-gradient-to-b from-[#060C12]/80 via-[#060C12]/65 to-[#060C12] dark:block"
      />

      <div className="relative z-10 mx-auto max-w-7xl px-4 pt-7 pb-10 sm:pt-9 sm:pb-12">
        {/* Centered monumental headline composition */}
        <div className="mx-auto max-w-4xl text-center">
          <h1 className="font-display text-[clamp(2.4rem,5.2vw,4.35rem)] font-extrabold leading-[0.97] tracking-[-0.04em] text-[#08131A] dark:text-white">
            Expose clinical AI illusions.
          </h1>
          <p className="mx-auto mt-3 max-w-2xl text-[15px] leading-relaxed text-[#3D515C] sm:text-base dark:text-[#B6CAD3]">
            Independent six-axis integrity audits separating genuine clinical reasoning from leaked,
            saturated medical board exams.
          </p>
          <div className="mt-4 flex flex-wrap items-center justify-center gap-4">
            <a
              href="#observatory"
              className="tactile inline-flex items-center gap-2 rounded-full bg-[#0A8A7E] px-5 py-2.5 text-sm font-bold text-white shadow-md hover:bg-[#076E64] dark:bg-[#2EE6C5] dark:text-[#05181C] dark:hover:bg-[#5CF0D6]"
            >
              Inspect live observatory
              <ArrowDownRight className="h-4 w-4" />
            </a>
            <a
              href="#veto-simulator"
              className="tactile inline-flex items-center gap-1.5 rounded-full border border-[#DCE5E6] bg-white px-4 py-2 text-sm font-semibold text-[#08131A] hover:border-[#B8C8CA] dark:border-white/15 dark:bg-white/6 dark:text-slate-100 dark:hover:border-[#2EE6C5]/40"
            >
              Simulate veto math
            </a>
          </div>
        </div>

        {/* Wide Interactive Optical Diagnostic Stage */}
        <div className="glass-card mx-auto mt-6 max-w-6xl rounded-2xl p-4 sm:p-5">
          {/* Controls bar: connected mode switch + interactive filter lens slider */}
          <div className="flex flex-col gap-4 border-b border-[#DCE5E6] pb-4 md:flex-row md:items-center md:justify-between dark:border-white/10">
            <div className="surface-inset inline-flex self-start rounded-xl p-1 text-[13px]">
              <button
                type="button"
                onClick={() => setLens(0)}
                className={`tactile rounded-lg px-3.5 py-1.5 font-semibold ${
                  lens < 50
                    ? 'bg-[#D9382E] text-white dark:bg-[#FB7185] dark:text-[#1A0509]'
                    : 'text-[#3D515C] hover:text-[#08131A] dark:text-slate-300 dark:hover:text-white'
                }`}
              >
                Raw Exams ({stats.n_benchmarks} mixed)
              </button>
              <button
                type="button"
                onClick={() => setLens(100)}
                className={`tactile rounded-lg px-3.5 py-1.5 font-semibold ${
                  lens >= 50
                    ? 'bg-[#0A8A7E] text-white dark:bg-[#2EE6C5] dark:text-[#05181C]'
                    : 'text-[#3D515C] hover:text-[#08131A] dark:text-slate-300 dark:hover:text-white'
                }`}
              >
                True Index ({defaultScenario.clean_pool.length} clean)
              </button>
            </div>

            <div className="flex flex-1 items-center gap-3 md:max-w-md">
              <label
                htmlFor="hero-lens-range"
                className="shrink-0 text-[13px] font-medium text-[#3D515C] dark:text-slate-300"
              >
                Optical filter lens
              </label>
              <input
                id="hero-lens-range"
                data-testid="hero-lens-slider"
                type="range"
                min={0}
                max={100}
                value={lens}
                onChange={(e) => setLens(Number(e.target.value))}
                className="h-2 w-full cursor-pointer accent-[#0A8A7E] dark:accent-[#2EE6C5]"
              />
              <span className="tnum w-11 text-right text-[13px] font-bold text-[#0A8A7E] dark:text-[#2EE6C5]">
                {lens}%
              </span>
            </div>
          </div>

          {/* Interactive Constellation Canvas + Balanced 3-Module Diagnostic Column */}
          <div className="mt-4 grid items-stretch gap-5 lg:grid-cols-12">
            <div className="relative flex min-w-0 flex-col justify-between overflow-hidden rounded-xl border border-[#DCE5E6] bg-[#F4F8F9] lg:col-span-7 dark:border-white/10 dark:bg-[#050B10]/90">
              <canvas
                ref={canvasRef}
                aria-label={`Interactive optical integrity constellation of all ${benchmarks.length} active medical AI benchmarks`}
                onPointerMove={(e) => {
                  const hit = hitNodeAt(e.clientX, e.clientY);
                  setHoveredSlug(hit ? hit.slug : null);
                }}
                onPointerLeave={() => setHoveredSlug(null)}
                onClick={(e) => {
                  const hit = hitNodeAt(e.clientX, e.clientY);
                  if (hit) setSelectedSlug(hit.slug);
                }}
                className={`block h-[290px] w-full flex-1 sm:h-[330px] ${
                  hoveredSlug ? 'cursor-pointer' : 'cursor-default'
                }`}
              />
              <div className="flex items-center justify-between gap-2.5 border-t border-[#DCE5E6] bg-white/80 px-3 py-2.5 text-[13px] text-[#3D515C] sm:px-3.5 dark:border-white/10 dark:bg-[#08121B]/80 dark:text-slate-300">
                <label htmlFor="hero-bench-select" className="shrink-0 text-[#5A6F7B] dark:text-slate-400">
                  Focus benchmark
                </label>
                <select
                  id="hero-bench-select"
                  value={activeBench.slug}
                  onChange={(e) => {
                    setHoveredSlug(null);
                    setSelectedSlug(e.target.value);
                  }}
                  className="min-w-0 flex-1 rounded-lg border border-[#DCE5E6] bg-white px-2.5 py-1 text-[13px] font-medium text-[#08131A] sm:max-w-[240px] sm:flex-none dark:border-white/15 dark:bg-[#0C1620] dark:text-white"
                >
                  {sortedBenches.map((b) => (
                    <option key={b.slug} value={b.slug}>
                      {b.name} ({b.computed.effective_score.toFixed(1)} · Tier {b.computed.tier})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="flex min-w-0 flex-col justify-between gap-3.5 lg:col-span-5">
              {/* Module 1: Live Rank Inversion Readout */}
              <div className="surface-inset rounded-xl p-4">
                <div className="flex items-baseline justify-between gap-2">
                  <p className="text-[13px] font-semibold text-[#08131A] dark:text-white">
                    {lens >= 50 ? 'Clinical True Index ranking' : 'Unfiltered board-exam ranking'}
                  </p>
                  {stats.median_exam_maxxing_gap_pp !== null && (
                    <span className="tnum text-[13px] font-bold text-[#076E64] dark:text-[#2EE6C5]">
                      +{stats.median_exam_maxxing_gap_pp.toFixed(1)}pp median gap
                    </span>
                  )}
                </div>

                <div className="mt-3 space-y-2.5">
                  {interpolatedModels.map((m, idx) => (
                    <div key={m.model_id} className="space-y-1">
                      <div className="flex items-center justify-between text-[13px]">
                        <span className="font-semibold text-[#08131A] dark:text-slate-100">
                          #{idx + 1} {m.name}
                        </span>
                        <span className="tnum font-bold text-[#08131A] dark:text-white">
                          {m.score.toFixed(1)}%{' '}
                          <span
                            className={`ml-1 text-[12px] ${
                              m.delta >= 0
                                ? 'text-[#0A8A7E] dark:text-[#2EE6C5]'
                                : 'text-[#D9382E] dark:text-[#FB7185]'
                            }`}
                          >
                            ({m.delta >= 0 ? '+' : ''}
                            {m.delta.toFixed(1)}pp)
                          </span>
                        </span>
                      </div>
                      <div className="h-2 overflow-hidden rounded-full bg-[#DCE5E6] dark:bg-white/10">
                        <div
                          className={`h-full rounded-full transition-[width] duration-150 ${
                            m.rank_shift_adjusted && m.rank_shift_adjusted > 0
                              ? 'bg-gradient-to-r from-[#0A8A7E] to-[#14B8A6] dark:from-[#0D9488] dark:to-[#2EE6C5]'
                              : 'bg-gradient-to-r from-[#D9382E] to-[#EF4444] dark:from-[#E11D48] dark:to-[#FB7185]'
                          }`}
                          style={{ width: `${Math.min(100, Math.max(8, m.score))}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Module 2: Clean vs Quarantined Pool Split Meter */}
              <div className="surface-inset rounded-xl px-4 py-3">
                <div className="flex items-center justify-between text-[13px]">
                  <span className="font-semibold text-[#076E64] dark:text-[#2EE6C5]">
                    {defaultScenario.clean_pool.length} Clean Clinical
                  </span>
                  <span className="tnum text-[#5A6F7B] dark:text-slate-400">
                    Filter weight {lens}%
                  </span>
                  <span className="font-semibold text-[#B91C1C] dark:text-[#FB7185]">
                    {Math.max(0, stats.n_benchmarks - defaultScenario.clean_pool.length)} Quarantined
                  </span>
                </div>
                <div className="mt-2 flex h-2 overflow-hidden rounded-full bg-[#DCE5E6] dark:bg-white/10">
                  <div
                    className="bg-[#0A8A7E] transition-[width] duration-150 dark:bg-[#2EE6C5]"
                    style={{
                      width: `${Math.round(
                        (defaultScenario.clean_pool.length / Math.max(1, stats.n_benchmarks)) * 100,
                      )}%`,
                      opacity: 0.45 + 0.55 * t,
                    }}
                  />
                  <div
                    className="flex-1 bg-[#D9382E] transition-opacity duration-150 dark:bg-[#FB7185]"
                    style={{ opacity: 0.25 + 0.75 * (1 - t * 0.4) }}
                  />
                </div>
              </div>

              {/* Module 3: Selected Benchmark Optical Fingerprint */}
              <div className="surface-inset flex items-center justify-between gap-3 rounded-xl p-4">
                <div className="min-w-0 space-y-1">
                  <p className="truncate font-display text-lg font-bold text-[#08131A] dark:text-white">
                    {activeBench.name}
                  </p>
                  <p className="tnum text-[13px] font-semibold text-[#076E64] dark:text-[#2EE6C5]">
                    {activeBench.computed.effective_score.toFixed(1)} · Tier {activeBench.computed.tier} ·{' '}
                    {activeBench.modality}
                  </p>
                  <p className="text-[13px] text-[#5A6F7B] dark:text-slate-400">
                    {cleanSet.has(activeBench.slug)
                      ? 'Included in Clean Pool'
                      : 'Excluded from Clean Pool'}
                  </p>
                  <a
                    href={`/benchmarks/${activeBench.slug}/`}
                    className="inline-flex items-center gap-1 pt-1 text-[13px] font-semibold text-[#08131A] hover:text-[#0A8A7E] dark:text-white dark:hover:text-[#2EE6C5]"
                  >
                    Open full dossier
                    <ArrowRight className="h-3.5 w-3.5" />
                  </a>
                </div>
                <MiniHexPolygon bench={activeBench} isDark={isDark} />
              </div>
            </div>
          </div>
        </div>
      </div>
      <div aria-hidden="true" className="section-hairline" />
    </section>
  );
}
