import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Check,
  Compass,
  Copy,
  Database,
  ExternalLink,
  Flame,
  Scale,
  ShieldAlert,
  ShieldCheck,
  SlidersHorizontal,
} from 'lucide-react';
import { AXIS_META, TIER_STYLES } from '../lib/config';
import { useTheme } from '../lib/theme';
import type { AxisKey, CompiledData, HealthStatus, Tier, VarianceClass } from '../lib/types';

export interface RubricSpecimenBench {
  slug: string;
  name: string;
  computed: {
    effective_score: number;
    tier: Tier;
    health_status: HealthStatus;
  };
  axes: Record<AxisKey, { score: number; rationale: string }>;
}

export interface IllusionBarItem {
  slug: string;
  label: string;
  score: number;
  pool: 'exposed' | 'clean';
  detail: string;
}

export interface SpotlightItem {
  slug: string;
  benchmarkName: string;
  modelName: string;
  badge: string;
  headline: string;
  summary: string;
  vendorScore: number;
  independentScore: number;
  deltaLabel: string;
  tone: 'amber' | 'rose' | 'teal';
}

export interface FrontierCardItem {
  key: string;
  roleLabel: string;
  modelId: string;
  modelName: string;
  provider: string;
  primaryMetric: string;
  metricSub: string;
  metaLine: string;
  href: string;
  tone: 'teal' | 'emerald' | 'sky' | 'amber';
}

export interface ClaimReplicationAlertItem {
  recordId: string;
  modelId: string;
  modelName: string;
  benchmarkSlug: string;
  benchmarkName: string;
  selfReportedScore: number;
  independentScore: number;
  replicationGapPp: number;
  severeDivergence: boolean;
  varianceClass: VarianceClass;
  selfReportUrl: string;
  independentUrl: string;
  notes: string | null;
}

export interface RigorMetricsSummary {
  engineVersion: string;
  dataAsOf: string;
  zenodoDoi: string;
  conceptDoi: string;
  nBenchmarks: number;
  nScoredBenchmarks?: number;
  nModels: number;
  nScores: number;
  tierAbCount: number;
  tierAbPct: number;
  prospectiveCount: number;
  retrospectiveCount: number;
  minVertexCut: number;
}

export interface ForensicsHomeSummary {
  judgeExposurePct: number;
  judgeSameCount: number;
  judgeTotalCount: number;
  regressionCount: number;
  regressionPairCount: number;
  topRegressionLabel: string | null;
  topWorkflowDomain: string | null;
  whiteSpaceGapCount: number;
  topWhiteSpaceLabel: string | null;
}

interface LandingGatewayProps {
  stats: CompiledData['stats'];
  backlogCount: number;
  scoreRecordsCount: number;
  graveyardCount: number;
  rigorMetrics: RigorMetricsSummary;
  frontierCards: FrontierCardItem[];
  claimAlerts: ClaimReplicationAlertItem[];
  medhelm: RubricSpecimenBench;
  medqa: RubricSpecimenBench;
  illusionBars: IllusionBarItem[];
  spotlights: SpotlightItem[];
  trueIndexSample: { name: string; rawMean: number; trueIndex: number; gapPp: number };
  citationBibtex: string;
  forensicsSummary: ForensicsHomeSummary;
}

const AXIS_KEYS: AxisKey[] = ['privacy', 'originality', 'grading', 'freshness', 'safety', 'scope'];

const AXIS_INFO: Record<
  AxisKey,
  { key: AxisKey; label: string; short: string; weight: number; vetoEligible: boolean }
> = Object.fromEntries(
  AXIS_META.map((item) => [
    item.key,
    { ...item, vetoEligible: item.key === 'privacy' || item.key === 'grading' },
  ]),
) as Record<
  AxisKey,
  { key: AxisKey; label: string; short: string; weight: number; vetoEligible: boolean }
>;

const VARIANCE_CLAIM_META: Record<
  VarianceClass,
  { badge: string; baseline: string; comparator: string }
> = {
  vendor_vs_independent_audit: {
    badge: 'Vendor Claim vs. Independent Audit',
    baseline: 'Vendor Claim',
    comparator: 'Independent Audit',
  },
  metric_verbosity_adjustment: {
    badge: 'Metric / Verbosity Adjustment',
    baseline: 'Raw Unadjusted',
    comparator: 'Length-Adjusted',
  },
  cohort_pool_shift: {
    badge: 'Cohort / Pool Expansion Shift',
    baseline: 'Initial Cohort',
    comparator: 'Expanded Pool',
  },
  harness_prompt_delta: {
    badge: 'Harness / Prompt Delta',
    baseline: 'Baseline Harness',
    comparator: 'Comparator Harness',
  },
  test_time_compute_delta: {
    badge: 'Test-Time Compute Delta',
    baseline: 'Best-of-N',
    comparator: 'Zero-Shot',
  },
  third_party_cross_paper_delta: {
    badge: 'Third-Party Cross-Paper Delta',
    baseline: 'Paper A',
    comparator: 'Paper B',
  },
};

const FRONTIER_ACCENT: Record<FrontierCardItem['tone'], string> = {
  teal: 'text-[#076E64] dark:text-[#2EE6C5]',
  emerald: 'text-[#059669] dark:text-emerald-400',
  sky: 'text-[#2563EB] dark:text-sky-400',
  amber: 'text-[#D97706] dark:text-amber-400',
};

function useReducedMotion(): boolean {
  const [reduced, setReduced] = useState(false);
  useEffect(() => {
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    const update = () => setReduced(mq.matches);
    update();
    mq.addEventListener('change', update);
    return () => mq.removeEventListener('change', update);
  }, []);
  return reduced;
}

function HexRubricComparison({
  medhelm,
  medqa,
  activeAxis,
  onSelectAxis,
  isDark,
}: {
  medhelm: RubricSpecimenBench;
  medqa: RubricSpecimenBench;
  activeAxis: AxisKey;
  onSelectAxis: (k: AxisKey) => void;
  isDark: boolean;
}) {
  const cx = 160;
  const cy = 148;
  const maxR = 96;
  const rings = [0.25, 0.5, 0.75, 1];

  const pt = (idx: number, frac: number) => {
    const angle = -Math.PI / 2 + (idx * 2 * Math.PI) / 6;
    return [cx + maxR * frac * Math.cos(angle), cy + maxR * frac * Math.sin(angle)] as const;
  };

  const toPath = (bench: RubricSpecimenBench) =>
    AXIS_KEYS.map((k, idx) => pt(idx, bench.axes[k].score / 10))
      .map((p, idx) => `${idx === 0 ? 'M' : 'L'}${p[0].toFixed(1)},${p[1].toFixed(1)}`)
      .join(' ') + ' Z';

  const ringStroke = isDark ? 'rgba(148, 180, 192, 0.18)' : 'rgba(61, 81, 92, 0.16)';
  const labelMuted = isDark ? '#9BB0BA' : '#3D515C';
  const accent = isDark ? '#2EE6C5' : '#0A8A7E';
  const danger = isDark ? '#FB7185' : '#DC2626';

  return (
    <svg
      viewBox="0 0 320 296"
      className="mx-auto w-full max-w-[330px]"
      role="img"
      aria-label={`6-axis integrity profile comparing ${medhelm.name} versus ${medqa.name}`}
    >
      {rings.map((r) => {
        const d =
          AXIS_KEYS.map((_, i) => pt(i, r))
            .map((p, i) => `${i === 0 ? 'M' : 'L'}${p[0].toFixed(1)},${p[1].toFixed(1)}`)
            .join(' ') + ' Z';
        return <path key={r} d={d} fill="none" stroke={ringStroke} strokeWidth="1" />;
      })}

      {AXIS_KEYS.map((k, i) => {
        const [x2, y2] = pt(i, 1);
        const [lx, ly] = pt(i, 1.24);
        const isSel = k === activeAxis;
        return (
          <g key={k} className="cursor-pointer" onClick={() => onSelectAxis(k)}>
            <line
              x1={cx}
              y1={cy}
              x2={x2}
              y2={y2}
              stroke={isSel ? accent : ringStroke}
              strokeWidth={isSel ? '2' : '1'}
            />
            <text
              x={lx}
              y={ly}
              textAnchor="middle"
              dominantBaseline="middle"
              fill={isSel ? accent : labelMuted}
              fontSize={isSel ? '10.5' : '9.5'}
              fontWeight={isSel ? '700' : '600'}
            >
              {AXIS_INFO[k].short} ({Math.round(AXIS_INFO[k].weight * 100)}%)
            </text>
          </g>
        );
      })}

      <path
        d={toPath(medqa)}
        fill={isDark ? 'rgba(251, 113, 133, 0.16)' : 'rgba(220, 38, 38, 0.12)'}
        stroke={danger}
        strokeWidth="2"
        strokeDasharray="4 3"
        className="transition-all duration-300"
      />
      <path
        d={toPath(medhelm)}
        fill={isDark ? 'rgba(46, 230, 197, 0.2)' : 'rgba(10, 138, 126, 0.16)'}
        stroke={accent}
        strokeWidth="2.4"
        className="transition-all duration-300"
      />

      {AXIS_KEYS.map((k, idx) => {
        const [hx, hy] = pt(idx, medhelm.axes[k].score / 10);
        const [qx, qy] = pt(idx, medqa.axes[k].score / 10);
        const active = k === activeAxis;
        return (
          <g key={`dots-${k}`}>
            <circle
              cx={hx}
              cy={hy}
              r={active ? 5 : 3.2}
              fill={accent}
              className="transition-all duration-200"
            />
            <circle
              cx={qx}
              cy={qy}
              r={active ? 4.5 : 2.8}
              fill={danger}
              className="transition-all duration-200"
            />
          </g>
        );
      })}
    </svg>
  );
}

export default function LandingGateway({
  stats,
  backlogCount,
  scoreRecordsCount,
  graveyardCount,
  rigorMetrics,
  frontierCards,
  claimAlerts,
  medhelm,
  medqa,
  illusionBars,
  spotlights,
  trueIndexSample,
  citationBibtex,
  forensicsSummary,
}: LandingGatewayProps) {
  const { isDark } = useTheme();
  const reducedMotion = useReducedMotion();

  const ctaRef = useRef<HTMLAnchorElement | null>(null);
  const [ctaGlow, setCtaGlow] = useState({ x: 50, y: 50, active: false });
  const [realityBlend, setRealityBlend] = useState<number>(15);
  const [activeAxis, setActiveAxis] = useState<AxisKey>('privacy');
  const [copiedBib, setCopiedBib] = useState(false);

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || reducedMotion) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    let rafId = 0;
    let width = 0;
    let height = 0;
    const nodes = Array.from({ length: 18 }, (_, i) => ({
      xFrac: ((i * 37) % 100) / 100,
      yFrac: ((i * 53 + 11) % 100) / 100,
      vx: ((i % 2 === 0 ? 1 : -1) * (0.12 + (i % 4) * 0.04)) / 1000,
      vy: (((i % 3) - 1) * 0.09) / 1000,
      r: 1.4 + (i % 3) * 0.7,
    }));

    const resize = () => {
      const parent = canvas.parentElement;
      if (!parent) return;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = parent.clientWidth;
      height = parent.clientHeight;
      canvas.width = Math.max(1, Math.floor(width * dpr));
      canvas.height = Math.max(1, Math.floor(height * dpr));
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    resize();
    window.addEventListener('resize', resize);

    const draw = () => {
      ctx.clearRect(0, 0, width, height);
      const nodeColor = isDark ? 'rgba(46, 230, 197, 0.28)' : 'rgba(10, 138, 126, 0.2)';
      const lineColor = isDark ? 'rgba(46, 230, 197, 0.08)' : 'rgba(10, 138, 126, 0.07)';
      for (const n of nodes) {
        n.xFrac = (n.xFrac + n.vx + 1) % 1;
        n.yFrac = (n.yFrac + n.vy + 1) % 1;
      }
      ctx.strokeStyle = lineColor;
      ctx.lineWidth = 1;
      for (let i = 0; i < nodes.length; i += 1) {
        const ax = nodes[i].xFrac * width;
        const ay = nodes[i].yFrac * height;
        for (let j = i + 1; j < nodes.length; j += 1) {
          const bx = nodes[j].xFrac * width;
          const by = nodes[j].yFrac * height;
          const dist = Math.hypot(ax - bx, ay - by);
          if (dist < 175) {
            ctx.beginPath();
            ctx.moveTo(ax, ay);
            ctx.lineTo(bx, by);
            ctx.stroke();
          }
        }
      }
      ctx.fillStyle = nodeColor;
      for (const n of nodes) {
        ctx.beginPath();
        ctx.arc(n.xFrac * width, n.yFrac * height, n.r, 0, Math.PI * 2);
        ctx.fill();
      }
      rafId = requestAnimationFrame(draw);
    };
    rafId = requestAnimationFrame(draw);
    return () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener('resize', resize);
    };
  }, [isDark, reducedMotion]);

  const illusionSummary = useMemo(() => {
    const t = realityBlend / 100;
    const blendedHeadline = trueIndexSample.rawMean * (1 - t) + trueIndexSample.trueIndex * t;
    const modeLabel =
      t < 0.35
        ? 'Vendor Hype View (Exposed Exams Weighted Heavily)'
        : t > 0.65
          ? 'Clinical Reality View (Clean Pool Difficulty-Adjusted)'
          : 'Blended Transition (Removing Saturated Anchors)';
    return { t, blendedHeadline, modeLabel };
  }, [realityBlend, trueIndexSample]);

  const handleCtaMove = (ev: React.MouseEvent<HTMLAnchorElement>) => {
    const rect = ctaRef.current?.getBoundingClientRect();
    if (!rect) return;
    setCtaGlow({
      x: ((ev.clientX - rect.left) / rect.width) * 100,
      y: ((ev.clientY - rect.top) / rect.height) * 100,
      active: true,
    });
  };

  const handleCopyBib = () => {
    if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
      navigator.clipboard.writeText(citationBibtex).then(() => {
        setCopiedBib(true);
        window.setTimeout(() => setCopiedBib(false), 2000);
      });
    }
  };

  return (
    <div className="w-full overflow-x-hidden">
      {/* 1. Animated Spatial Telemetry Hero */}
      <section className="relative overflow-hidden border-b border-[#DCE5E6] bg-gradient-to-b from-[#FFFFFF] via-[#F5F8F8] to-[#ECF4F4] dark:border-white/10 dark:from-[#0B0F19] dark:via-[#060C12] dark:to-[#07111A]">
        <canvas
          ref={canvasRef}
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 h-full w-full"
        />

        <svg
          aria-hidden="true"
          viewBox="0 0 1200 420"
          className="pointer-events-none absolute inset-x-0 bottom-0 h-56 w-full opacity-55 sm:h-72 dark:opacity-75"
          preserveAspectRatio="none"
        >
          <path
            d="M0,290 L190,290 L215,290 L232,262 L248,318 L266,188 L286,348 L302,265 L322,290 L610,290 L632,290 L648,266 L662,312 L680,204 L698,334 L714,268 L732,290 L1200,290"
            fill="none"
            stroke={isDark ? '#2EE6C5' : '#0A8A7E'}
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
            className="anim-ecg-trace"
          />
        </svg>

        <div className="relative z-10 mx-auto grid max-w-7xl items-center gap-10 px-4 py-12 lg:grid-cols-12 lg:py-20">
          <div className="min-w-0 space-y-6 lg:col-span-7">
            <div className="hero-stagger-1 inline-flex flex-wrap items-center gap-2 rounded-full border border-[#99F6E4] bg-[#E6F7F5]/90 px-3.5 py-1.5 text-xs font-semibold text-[#076E64] dark:border-[#2EE6C5]/30 dark:bg-teal-950/60 dark:text-[#2EE6C5]">
              <span className="relative inline-flex h-2 w-2">
                <span className="anim-pulse-ring absolute inline-flex h-full w-full rounded-full bg-[#0A8A7E] dark:bg-[#2EE6C5]" />
                <span className="relative inline-flex h-2 w-2 rounded-full bg-[#0A8A7E] dark:bg-[#2EE6C5]" />
              </span>
              VERIFIED v{rigorMetrics.engineVersion} · {rigorMetrics.nBenchmarks} Audited Suites ·{' '}
              {rigorMetrics.nScores} Primary-Source Scores
            </div>

            <h1 className="hero-stagger-2 font-display text-4xl leading-[1.06] font-extrabold tracking-tight text-[#08131A] sm:text-5xl lg:text-[3.4rem] dark:text-white">
              96% on Medical Board Exams.{' '}
              <span className="bg-gradient-to-r from-[#0A8A7E] to-[#2563EB] bg-clip-text text-transparent dark:from-[#2EE6C5] dark:to-[#38BDF8]">
                &lt;55% in Real Clinical Workflows.
              </span>
            </h1>

            <p className="hero-stagger-3 max-w-2xl text-base leading-relaxed text-[#3D515C] sm:text-lg dark:text-slate-300">
              MedBench Audit is an open-science meta-evaluation observatory separating{' '}
              <strong className="text-[#08131A] dark:text-white">contaminated memorization</strong>{' '}
              from genuine bedside generalization across held-out EHR, agentic, and clinician-rubric evaluations.
            </p>

            <div className="hero-stagger-3 flex flex-wrap items-center gap-3 pt-1">
              <a
                ref={ctaRef}
                href="/observatory/"
                data-testid="enter-observatory-cta"
                onMouseMove={handleCtaMove}
                onMouseLeave={() => setCtaGlow((p) => ({ ...p, active: false }))}
                style={{
                  backgroundImage: ctaGlow.active
                    ? `radial-gradient(circle 120px at ${ctaGlow.x}% ${ctaGlow.y}%, rgba(255,255,255,0.28), transparent 70%)`
                    : undefined,
                }}
                className="tactile inline-flex items-center gap-2 rounded-xl bg-[#0A8A7E] px-5 py-3 text-sm font-bold text-white no-underline shadow-lg shadow-[#0A8A7E]/25 hover:bg-[#076E64] dark:bg-[#2EE6C5] dark:text-[#061319] dark:shadow-[#2EE6C5]/20 dark:hover:bg-[#67F3DA]"
              >
                <span>Enter the Observatory</span>
                <ArrowRight className="h-4 w-4" />
              </a>

              <a
                href="/compare/"
                className="tactile inline-flex items-center gap-1.5 rounded-xl border border-[#DCE5E6] bg-white/90 px-4 py-3 text-xs font-semibold text-[#08131A] no-underline hover:border-[#0A8A7E] hover:text-[#076E64] dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-200 dark:hover:border-[#2EE6C5] dark:hover:text-[#2EE6C5]"
              >
                <Scale className="h-3.5 w-3.5" />
                Compare &amp; Pareto
              </a>
              <a
                href="/picker/"
                className="tactile inline-flex items-center gap-1.5 rounded-xl border border-[#DCE5E6] bg-white/90 px-4 py-3 text-xs font-semibold text-[#08131A] no-underline hover:border-[#0A8A7E] hover:text-[#076E64] dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-200 dark:hover:border-[#2EE6C5] dark:hover:text-[#2EE6C5]"
              >
                <Compass className="h-3.5 w-3.5" />
                Suite Picker
              </a>
              <a
                href="/graveyard/"
                className="tactile inline-flex items-center gap-1.5 rounded-xl border border-[#DCE5E6] bg-white/90 px-4 py-3 text-xs font-semibold text-[#08131A] no-underline hover:border-[#D97706] hover:text-[#D97706] dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-200 dark:hover:border-amber-400 dark:hover:text-amber-300"
              >
                <Flame className="h-3.5 w-3.5" />
                Graveyard ({graveyardCount})
              </a>
              <a
                href="/data/"
                className="tactile inline-flex items-center gap-1.5 rounded-xl border border-[#DCE5E6] bg-white/90 px-4 py-3 text-xs font-semibold text-[#08131A] no-underline hover:border-[#2563EB] hover:text-[#2563EB] dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-200 dark:hover:border-sky-400 dark:hover:text-sky-300"
              >
                <Database className="h-3.5 w-3.5" />
                Open JSON &amp; Parquet API
              </a>
            </div>
          </div>

          {/* Right Spatial Concentric Radar Specimen */}
          <div className="min-w-0 lg:col-span-5">
            <div className="glass-card relative overflow-hidden rounded-3xl p-5 sm:p-6">
              <div className="mb-3 flex items-center justify-between gap-2 text-xs">
                <span className="font-bold tracking-wider text-[#076E64] uppercase dark:text-[#2EE6C5]">
                  6-Axis Clinical Integrity Lens
                </span>
                <span className="tnum rounded-full border border-[#DCE5E6] bg-[#F5F8F8] px-2.5 py-0.5 text-[11px] font-semibold text-[#3D515C] dark:border-white/15 dark:bg-[#060C12] dark:text-slate-300">
                  Live Telemetry Specimen
                </span>
              </div>

              <div className="relative mx-auto flex h-64 w-64 items-center justify-center sm:h-72 sm:w-72">
                <svg
                  viewBox="0 0 260 260"
                  className="absolute inset-0 h-full w-full"
                  aria-hidden="true"
                >
                  <g className="anim-radar-spin">
                    <circle
                      cx="130"
                      cy="130"
                      r="112"
                      fill="none"
                      stroke={isDark ? 'rgba(46,230,197,0.22)' : 'rgba(10,138,126,0.2)'}
                      strokeWidth="1.2"
                      strokeDasharray="6 6"
                    />
                    <circle
                      cx="130"
                      cy="130"
                      r="84"
                      fill="none"
                      stroke={isDark ? 'rgba(148,180,192,0.16)' : 'rgba(61,81,92,0.14)'}
                      strokeWidth="1"
                    />
                  </g>
                  <g className="anim-radar-spin-rev">
                    <polygon
                      points="130,30 216,80 216,180 130,230 44,180 44,80"
                      fill="none"
                      stroke={isDark ? 'rgba(56,189,248,0.24)' : 'rgba(37,99,235,0.18)'}
                      strokeWidth="1.2"
                      strokeDasharray="4 4"
                    />
                  </g>
                  <polygon
                    points="130,52 198,94 192,168 130,202 68,166 64,96"
                    fill={isDark ? 'rgba(46,230,197,0.18)' : 'rgba(10,138,126,0.15)'}
                    stroke={isDark ? '#2EE6C5' : '#0A8A7E'}
                    strokeWidth="2.4"
                  />
                  <polygon
                    points="130,114 166,112 152,158 130,180 96,154 98,118"
                    fill={isDark ? 'rgba(251,113,133,0.18)' : 'rgba(220,38,38,0.14)'}
                    stroke={isDark ? '#FB7185' : '#DC2626'}
                    strokeWidth="2"
                    strokeDasharray="4 3"
                  />
                </svg>
                <div className="glass-card relative z-10 rounded-2xl px-4 py-3 text-center">
                  <div className="text-[10px] font-bold tracking-wider text-[#5A6F7B] uppercase dark:text-slate-400">
                    Clean vs Exposed Delta
                  </div>
                  <div className="tnum font-display text-2xl font-extrabold text-[#076E64] dark:text-[#2EE6C5]">
                    {stats.median_exam_maxxing_gap_pp !== null
                      ? `+${stats.median_exam_maxxing_gap_pp.toFixed(1)}pp`
                      : 'Pending'}
                  </div>
                  <div className="text-[11px] font-medium text-[#3D515C] dark:text-slate-300">
                    Cohort-median inflation
                  </div>
                </div>
              </div>

              <div className="mt-2 grid grid-cols-2 gap-2.5 text-xs">
                <a
                  href={`/benchmarks/${medhelm.slug}/`}
                  className="surface-inset rounded-xl p-2.5 no-underline hover:border-[#0A8A7E] dark:hover:border-[#2EE6C5]"
                >
                  <div className="flex items-center justify-between">
                    <span className="truncate font-bold text-[#076E64] dark:text-[#2EE6C5]">
                      {medhelm.name}
                    </span>
                    <span className="tnum rounded bg-[#E6F7F5] px-1.5 py-0.5 text-[10px] font-bold text-[#076E64] dark:bg-teal-950/70 dark:text-[#2EE6C5]">
                      {medhelm.computed.effective_score.toFixed(1)} · Tier {medhelm.computed.tier}
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] text-[#5A6F7B] dark:text-slate-400">
                    Clean Pool Clinical Anchor
                  </p>
                </a>
                <a
                  href={`/benchmarks/${medqa.slug}/`}
                  className="surface-inset rounded-xl p-2.5 no-underline hover:border-[#DC2626] dark:hover:border-rose-400"
                >
                  <div className="flex items-center justify-between">
                    <span className="truncate font-bold text-[#DC2626] dark:text-rose-400">
                      {medqa.name}
                    </span>
                    <span className="tnum rounded bg-[#FEF2F2] px-1.5 py-0.5 text-[10px] font-bold text-[#DC2626] dark:bg-rose-950/70 dark:text-rose-300">
                      {medqa.computed.effective_score.toFixed(1)} · Tier {medqa.computed.tier}
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] text-[#5A6F7B] dark:text-slate-400">
                    Public Leak Cap · {medqa.computed.health_status}
                  </p>
                </a>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 2. Live Rigor & Warehouse Strip */}
      <section
        data-testid="telemetry-strip"
        aria-label="Observatory verified inventory and data quality metrics"
        className="border-b border-[#DCE5E6] bg-white/85 backdrop-blur-md dark:border-white/10 dark:bg-[#091018]/90"
      >
        <div className="mx-auto max-w-7xl space-y-3 px-4 py-6">
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <div className="rounded-2xl border border-[#DCE5E6]/80 bg-[#F5F8F8]/70 p-4 dark:border-white/10 dark:bg-[#0C1620]/70">
              <div className="text-xs font-medium text-[#5A6F7B] dark:text-slate-400">
                Audited Clinical Suites
              </div>
              <div className="mt-1 font-display text-3xl font-extrabold text-[#08131A] dark:text-white">
                <span data-testid="hero-kpi-benchmarks" className="tnum">
                  {rigorMetrics.nBenchmarks}
                </span>
              </div>
              <div className="tnum text-[11px] text-[#076E64] dark:text-[#2EE6C5]">
                +{backlogCount} queued backlog · min_vertex_cut={rigorMetrics.minVertexCut}
              </div>
            </div>

            <div className="rounded-2xl border border-[#DCE5E6]/80 bg-[#F5F8F8]/70 p-4 dark:border-white/10 dark:bg-[#0C1620]/70">
              <div className="text-xs font-medium text-[#5A6F7B] dark:text-slate-400">
                Tracked Models
              </div>
              <div className="mt-1 font-display text-3xl font-extrabold text-[#08131A] dark:text-white">
                <span data-testid="hero-kpi-models" className="tnum">
                  {rigorMetrics.nModels}
                </span>
              </div>
              <div className="tnum text-[11px] text-[#3D515C] dark:text-slate-400">
                {stats.n_open_weight} open-weight · 2025 &amp; 2026 cohorts
              </div>
            </div>

            <div className="rounded-2xl border border-[#DCE5E6]/80 bg-[#F5F8F8]/70 p-4 dark:border-white/10 dark:bg-[#0C1620]/70">
              <div className="text-xs font-medium text-[#5A6F7B] dark:text-slate-400">
                Primary-Source Scores
              </div>
              <div className="mt-1 font-display text-3xl font-extrabold text-[#0A8A7E] dark:text-[#2EE6C5]">
                <span data-testid="hero-kpi-scores" className="tnum">
                  {scoreRecordsCount}
                </span>
              </div>
              <div className="tnum text-[11px] text-[#3D515C] dark:text-slate-400">
                Third-Party / Non-Vendor Sourced (Tier A+B): {rigorMetrics.tierAbCount} / {rigorMetrics.nScores} (
                {rigorMetrics.tierAbPct.toFixed(1)}%) across {rigorMetrics.nScoredBenchmarks ?? rigorMetrics.nBenchmarks} scored suites ({rigorMetrics.nBenchmarks} audited total)
              </div>
            </div>

            <div className="rounded-2xl border border-[#DCE5E6]/80 bg-[#F5F8F8]/70 p-4 dark:border-white/10 dark:bg-[#0C1620]/70">
              <div className="text-xs font-medium text-[#5A6F7B] dark:text-slate-400">
                Contamination Timing Split
              </div>
              <div className="tnum mt-1 font-display text-2xl font-extrabold text-[#08131A] sm:text-3xl dark:text-white">
                {rigorMetrics.prospectiveCount} / {rigorMetrics.retrospectiveCount}
              </div>
              <div className="tnum text-[11px] text-[#3D515C] dark:text-slate-400">
                Prospective vs. retrospective · {graveyardCount} graveyard suites
              </div>
            </div>
          </div>

          <p className="text-[11px] text-[#5A6F7B] dark:text-slate-400">
            Aggregated from peer-reviewed papers, preprints, and third-party leaderboards (Vals AI, Stanford ARISE, Fireworks, Artificial Analysis) rather than vendor launch blogs; MedBench Audit does not run model inference in-house.
          </p>

          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[#5A6F7B] dark:text-slate-400">
            <span className="tnum">
              Zero unverified placeholders (<code className="font-mono">--strict</code>) · Bipartite Clean Pool{' '}
              <code className="font-mono">min_vertex_cut = {rigorMetrics.minVertexCut}</code> · Snapshot{' '}
              {rigorMetrics.dataAsOf}
            </span>
            <div className="flex flex-wrap items-center gap-2">
              <a
                href={`https://doi.org/${rigorMetrics.zenodoDoi}`}
                target="_blank"
                rel="noopener noreferrer"
                data-testid="landing-zenodo-doi-badge"
                className="tnum inline-flex items-center gap-1.5 rounded-full border border-[#99F6E4] bg-[#E6F7F5] px-3 py-1 font-semibold text-[#076E64] no-underline hover:bg-[#D1F2ED] dark:border-[#2EE6C5]/35 dark:bg-teal-950/60 dark:text-[#2EE6C5] dark:hover:bg-teal-950"
              >
                DOI: {rigorMetrics.zenodoDoi}
                <ExternalLink className="h-3 w-3" />
              </a>
              {rigorMetrics.conceptDoi !== rigorMetrics.zenodoDoi && (
                <a
                  href={`https://doi.org/${rigorMetrics.conceptDoi}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="tnum inline-flex items-center gap-1.5 rounded-full border border-[#DCE5E6] bg-[#F5F8F8] px-3 py-1 font-medium text-[#3D515C] no-underline hover:border-[#0A8A7E] dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-300"
                >
                  Concept: {rigorMetrics.conceptDoi}
                  <ExternalLink className="h-3 w-3" />
                </a>
              )}
            </div>
          </div>
        </div>
      </section>

      <div className="mx-auto max-w-7xl space-y-16 px-4 py-14">
        {/* 2A. 3-Persona Analytical Entry Router + Live Forensics Strip */}
        <section data-testid="persona-router" className="space-y-5">
          <div className="flex flex-col gap-2 md:flex-row md:items-end md:justify-between">
            <div>
              <div className="inline-flex items-center gap-1.5 text-xs font-bold tracking-wider text-[#0A8A7E] uppercase dark:text-[#2EE6C5]">
                <Compass className="h-3.5 w-3.5" />
                Choose Your Analytical Lens
              </div>
              <h2 className="mt-1 font-display text-2xl font-extrabold tracking-tight text-[#08131A] sm:text-3xl dark:text-white">
                Built for Clinical Researchers, Data Analysts &amp; ML Engineers
              </h2>
            </div>
            <a
              href="/data/"
              className="text-xs font-bold text-[#076E64] hover:underline dark:text-[#2EE6C5]"
            >
              Open Star-Schema Data &amp; Forensics Hub →
            </a>
          </div>

          <div className="grid gap-4 lg:grid-cols-3">
            <div className="bento-card flex flex-col justify-between gap-4 rounded-2xl p-5">
              <div className="space-y-2">
                <span className="inline-flex rounded-full border border-[#99F6E4] bg-[#E6F7F5] px-2.5 py-0.5 text-[11px] font-bold text-[#076E64] dark:border-[#2EE6C5]/35 dark:bg-teal-950/60 dark:text-[#2EE6C5]">
                  Clinical &amp; Academic Researchers
                </span>
                <h3 className="font-display text-lg font-extrabold text-[#08131A] dark:text-white">
                  Methodological Integrity &amp; Psychometrics
                </h3>
                <p className="text-xs leading-relaxed text-[#3D515C] dark:text-slate-400">
                  Audit 8-axis rubric dossiers, Third-Party / Non-Vendor Sourced (Tier A+B) evidence, dense-core PCA, and field white-space coverage gaps.
                </p>
              </div>
              <div className="flex flex-wrap gap-2 text-xs font-semibold">
                <a
                  href="/observatory/?lens=researcher&tier=AB"
                  className="rounded-lg bg-[#0A8A7E] px-3 py-1.5 text-white no-underline hover:bg-[#076E64] dark:bg-[#2EE6C5] dark:text-[#061319]"
                >
                  Observatory (Tier A+B) →
                </a>
                <a
                  href="/atlas/"
                  className="rounded-lg border border-[#DCE5E6] px-3 py-1.5 text-[#08131A] no-underline hover:border-[#0A8A7E] dark:border-white/15 dark:text-slate-200"
                >
                  Psychometrics &amp; Gaps
                </a>
              </div>
            </div>

            <div className="bento-card flex flex-col justify-between gap-4 rounded-2xl p-5">
              <div className="space-y-2">
                <span className="inline-flex rounded-full border border-sky-200 bg-sky-50 px-2.5 py-0.5 text-[11px] font-bold text-sky-800 dark:border-sky-500/35 dark:bg-sky-950/60 dark:text-sky-300">
                  Healthcare Data Analysts
                </span>
                <h3 className="font-display text-lg font-extrabold text-[#08131A] dark:text-white">
                  Workflow Cliffs, Judge Bias &amp; Parquet
                </h3>
                <p className="text-xs leading-relaxed text-[#3D515C] dark:text-slate-400">
                  Compare models head-to-head on Pareto cost-vs-accuracy frontiers, inspect open-vs-closed gaps, and export CSV/Parquet.
                </p>
              </div>
              <div className="flex flex-wrap gap-2 text-xs font-semibold">
                <a
                  href="/compare/?lens=analyst"
                  className="rounded-lg bg-[#2563EB] px-3 py-1.5 text-white no-underline hover:bg-[#1D4ED8] dark:bg-sky-400 dark:text-[#061319]"
                >
                  Compare &amp; Pareto →
                </a>
                <a
                  href="/data/#forensics"
                  className="rounded-lg border border-[#DCE5E6] px-3 py-1.5 text-[#08131A] no-underline hover:border-sky-500 dark:border-white/15 dark:text-slate-200"
                >
                  Forensics &amp; Parquet
                </a>
              </div>
            </div>

            <div className="bento-card flex flex-col justify-between gap-4 rounded-2xl p-5">
              <div className="space-y-2">
                <span className="inline-flex rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-[11px] font-bold text-amber-800 dark:border-amber-500/35 dark:bg-amber-950/60 dark:text-amber-300">
                  Data &amp; ML Engineers
                </span>
                <h3 className="font-display text-lg font-extrabold text-[#08131A] dark:text-white">
                  TOPSIS Sizing, Cascades &amp; DuckDB/dbt
                </h3>
                <p className="text-xs leading-relaxed text-[#3D515C] dark:text-slate-400">
                  Simulate System One → LLM cascades, check upgrade regressions and HIPAA/ZDR/VRAM constraints, and query Parquet via SQL.
                </p>
              </div>
              <div className="flex flex-wrap gap-2 text-xs font-semibold">
                <a
                  href="/decide/?lens=engineer"
                  className="rounded-lg bg-[#08131A] px-3 py-1.5 text-white no-underline hover:bg-[#132230] dark:bg-white dark:text-[#08131A]"
                >
                  Decision Engine →
                </a>
                <a
                  href="/data/"
                  className="rounded-lg border border-[#DCE5E6] px-3 py-1.5 text-[#08131A] no-underline hover:border-amber-500 dark:border-white/15 dark:text-slate-200"
                >
                  DuckDB / dbt / DDL
                </a>
              </div>
            </div>
          </div>

          {/* Live Forensics Strip */}
          <div
            data-testid="live-forensics-strip"
            className="grid gap-3 rounded-2xl border border-[#DCE5E6] bg-[#F5F8F8]/80 p-4 sm:grid-cols-2 lg:grid-cols-4 dark:border-white/10 dark:bg-[#0C1620]/80"
          >
            <a href="/data/#forensics" className="space-y-0.5 no-underline">
              <div className="text-[11px] font-bold tracking-wide text-[#5A6F7B] uppercase dark:text-slate-400">
                Judge-Provider Exposure
              </div>
              <div className="tnum font-display text-lg font-extrabold text-[#08131A] dark:text-white">
                {forensicsSummary.judgeExposurePct.toFixed(1)}% ({forensicsSummary.judgeSameCount}/
                {forensicsSummary.judgeTotalCount})
              </div>
              <div className="text-[11px] text-[#076E64] dark:text-[#2EE6C5]">
                Same-provider LLM-judged runs
              </div>
            </a>

            <a href="/data/#forensics" className="space-y-0.5 no-underline">
              <div className="text-[11px] font-bold tracking-wide text-[#5A6F7B] uppercase dark:text-slate-400">
                Upgrade Regressions
              </div>
              <div className="tnum font-display text-lg font-extrabold text-[#DC2626] dark:text-rose-400">
                {forensicsSummary.regressionCount} / {forensicsSummary.regressionPairCount} pairs
              </div>
              <div className="truncate text-[11px] text-[#3D515C] dark:text-slate-400">
                {forensicsSummary.topRegressionLabel ?? 'Lineage score regressions ≥ 1.0 pp'}
              </div>
            </a>

            <a href="/data/#forensics" className="space-y-0.5 no-underline">
              <div className="text-[11px] font-bold tracking-wide text-[#5A6F7B] uppercase dark:text-slate-400">
                Open vs. Closed Cliff
              </div>
              <div className="tnum font-display text-lg font-extrabold text-[#08131A] dark:text-white">
                Domain-Stratified
              </div>
              <div className="truncate text-[11px] text-[#3D515C] dark:text-slate-400">
                {forensicsSummary.topWorkflowDomain ?? 'Proprietary vs open-weight medians'}
              </div>
            </a>

            <a href="/atlas/" className="space-y-0.5 no-underline">
              <div className="text-[11px] font-bold tracking-wide text-[#5A6F7B] uppercase dark:text-slate-400">
                Field White-Space Gaps
              </div>
              <div className="tnum font-display text-lg font-extrabold text-[#D97706] dark:text-amber-400">
                {forensicsSummary.whiteSpaceGapCount} Blind Spots
              </div>
              <div className="truncate text-[11px] text-[#3D515C] dark:text-slate-400">
                {forensicsSummary.topWhiteSpaceLabel ?? 'Region, risk-tier & equity gaps'}
              </div>
            </a>
          </div>
        </section>

        {/* 2B. Live Data-Bound Frontier Leaders Strip */}
        <section data-testid="frontier-strip" className="scroll-reveal space-y-5">
          <div className="flex flex-col gap-2 md:flex-row md:items-end md:justify-between">
            <div>
              <div className="inline-flex items-center gap-1.5 text-xs font-bold tracking-wider text-[#0A8A7E] uppercase dark:text-[#2EE6C5]">
                <Scale className="h-3.5 w-3.5" />
                Live Clinical True Index v2 &amp; Warehouse Snapshot
              </div>
              <h2 className="mt-1 font-display text-2xl font-extrabold tracking-tight text-[#08131A] sm:text-3xl dark:text-white">
                Current Clinical AI Frontier Leaders
              </h2>
              <p className="mt-1 max-w-3xl text-sm text-[#3D515C] dark:text-slate-400">
                Dynamically computed at build time from Clean Pool Bradley-Terry calibration, Tier A/B independent verification, API pricing, and local RAM/VRAM specifications.
              </p>
            </div>
            <a
              href="/compare/"
              className="text-xs font-bold text-[#076E64] hover:underline dark:text-[#2EE6C5]"
            >
              Compare All {rigorMetrics.nModels} Models →
            </a>
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {frontierCards.map((card) => (
              <a
                key={card.key}
                href={card.href}
                data-testid={`frontier-card-${card.key}`}
                className="bento-card flex flex-col justify-between gap-3 rounded-2xl p-5 no-underline"
              >
                <div className="space-y-1.5">
                  <div className="text-[11px] font-bold tracking-wide text-[#5A6F7B] uppercase dark:text-slate-400">
                    {card.roleLabel}
                  </div>
                  <div className="font-display text-lg font-extrabold text-[#08131A] dark:text-white">
                    {card.modelName}
                  </div>
                  <div className="text-xs font-medium text-[#3D515C] dark:text-slate-400">
                    {card.provider}
                  </div>
                </div>

                <div className="space-y-1 border-t border-[#DCE5E6]/80 pt-3 dark:border-white/10">
                  <div
                    className={`tnum font-display text-2xl font-extrabold ${FRONTIER_ACCENT[card.tone]}`}
                  >
                    {card.primaryMetric}
                  </div>
                  <div className="tnum text-xs font-medium text-[#3D515C] dark:text-slate-300">
                    {card.metricSub}
                  </div>
                  <div className="text-[11px] text-[#5A6F7B] dark:text-slate-400">
                    {card.metaLine}
                  </div>
                </div>
              </a>
            ))}
          </div>
        </section>

        {/* 2C. Live Claim-vs-Replication Audit Callout */}
        {claimAlerts.length > 0 && (
          <section data-testid="claim-replication-alerts" className="scroll-reveal space-y-4">
            <div className="flex flex-col gap-2 md:flex-row md:items-end md:justify-between">
              <div>
                <div className="inline-flex items-center gap-1.5 text-xs font-bold tracking-wider text-[#DC2626] uppercase dark:text-rose-400">
                  <AlertTriangle className="h-3.5 w-3.5" />
                  Verified Protocol &amp; Metric Divergences (|Δ| ≥ 10 pp)
                </div>
                <h2 className="mt-1 font-display text-2xl font-extrabold tracking-tight text-[#08131A] sm:text-3xl dark:text-white">
                  Major Score Shifts Across Reporting Protocols
                </h2>
              </div>
              <a
                href="/api/v3/claims_vs_replications.json"
                className="text-xs font-bold text-[#076E64] hover:underline dark:text-[#2EE6C5]"
              >
                Inspect All Verified Replications JSON →
              </a>
            </div>

            <div className="grid gap-4 md:grid-cols-2">
              {claimAlerts.map((alert) => {
                const vMeta = VARIANCE_CLAIM_META[alert.varianceClass];
                return (
                <div
                  key={alert.recordId}
                  data-testid={`claim-alert-${alert.recordId}`}
                  className="glass-card flex flex-col justify-between gap-4 rounded-2xl border-[#FECACA] bg-[#FEF2F2]/60 p-5 dark:border-rose-500/35 dark:bg-rose-950/25"
                >
                  <div className="space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <a
                        href={`/benchmarks/${alert.benchmarkSlug}/`}
                        className="text-xs font-bold text-[#076E64] hover:underline dark:text-[#2EE6C5]"
                      >
                        {alert.benchmarkName} (<code className="font-mono">{alert.benchmarkSlug}</code>)
                      </a>
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="rounded-full border border-[#DCE5E6] bg-white px-2 py-0.5 text-[10px] font-semibold text-[#3D515C] dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-300">
                          {vMeta.badge}
                        </span>
                        <span className="tnum rounded-full border border-[#FECACA] bg-white px-2.5 py-0.5 text-[11px] font-bold text-[#DC2626] dark:border-rose-500/40 dark:bg-rose-950/80 dark:text-rose-300">
                          {alert.replicationGapPp.toFixed(1)} pp gap
                        </span>
                      </div>
                    </div>

                    <h3 className="font-display text-lg font-bold text-[#08131A] dark:text-white">
                      {alert.modelName}{' '}
                      <span className="font-mono text-xs font-normal text-[#5A6F7B] dark:text-slate-400">
                        ({alert.modelId})
                      </span>
                    </h3>

                    <div className="tnum flex flex-wrap items-center gap-3 text-sm font-semibold">
                      <span className="text-[#5A6F7B] dark:text-slate-300">
                        {vMeta.baseline}: <strong className="text-[#08131A] dark:text-white">{alert.selfReportedScore.toFixed(1)}%</strong>
                      </span>
                      <span aria-hidden="true" className="text-[#5A6F7B]">
                        →
                      </span>
                      <span className="text-[#DC2626] dark:text-rose-400">
                        {vMeta.comparator}: <strong>{alert.independentScore.toFixed(2)}%</strong>
                      </span>
                    </div>

                    {alert.notes && (
                      <p className="text-xs leading-relaxed text-[#3D515C] dark:text-slate-300">
                        {alert.notes}
                      </p>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center gap-4 border-t border-[#FECACA]/70 pt-3 text-xs font-semibold dark:border-rose-500/20">
                    <a
                      href={alert.selfReportUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 text-[#3D515C] hover:text-[#08131A] dark:text-slate-300 dark:hover:text-white"
                    >
                      {vMeta.baseline} Source <ExternalLink className="h-3 w-3" />
                    </a>
                    <a
                      href={alert.independentUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 text-[#076E64] hover:underline dark:text-[#2EE6C5]"
                    >
                      {vMeta.comparator} Source <ExternalLink className="h-3 w-3" />
                    </a>
                  </div>
                </div>
                );
              })}
            </div>
          </section>
        )}

        {/* 3. Interactive "Exam-Maxxing Illusion" Split Visualizer */}
        <section data-testid="exam-illusion-section" className="scroll-reveal space-y-6">
          <div className="flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
            <div>
              <div className="inline-flex items-center gap-1.5 text-xs font-bold tracking-wider text-[#0A8A7E] uppercase dark:text-[#2EE6C5]">
                <SlidersHorizontal className="h-3.5 w-3.5" />
                Interactive Exam-Maxxing Illusion Visualizer
              </div>
              <h2 className="mt-1 font-display text-2xl font-extrabold tracking-tight text-[#08131A] sm:text-3xl dark:text-white">
                Same Model ({trueIndexSample.name}). Opposite Conclusions.
              </h2>
              <p className="mt-1 max-w-3xl text-sm text-[#3D515C] dark:text-slate-400">
                Flip between vendor-headline memorized exams and leak-resistant clinical workflows — zero synthetic numbers, 100% primary-sourced measurements.
              </p>
            </div>

            <div className="surface-inset inline-flex rounded-xl p-1 text-xs">
              <button
                type="button"
                data-testid="illusion-hype-btn"
                onClick={() => setRealityBlend(0)}
                className={`tactile rounded-lg px-3 py-1.5 font-semibold ${
                  realityBlend < 50
                    ? 'bg-white text-[#DC2626] shadow-xs dark:bg-[#132230] dark:text-rose-300'
                    : 'text-[#3D515C] dark:text-slate-400'
                }`}
              >
                Vendor Leaderboard Hype
              </button>
              <button
                type="button"
                data-testid="illusion-reality-btn"
                onClick={() => setRealityBlend(100)}
                className={`tactile rounded-lg px-3 py-1.5 font-semibold ${
                  realityBlend >= 50
                    ? 'bg-white text-[#076E64] shadow-xs dark:bg-[#132230] dark:text-[#2EE6C5]'
                    : 'text-[#3D515C] dark:text-slate-400'
                }`}
              >
                Clinical Reality
              </button>
            </div>
          </div>

          <div className="glass-card grid gap-6 rounded-3xl p-5 sm:p-7 lg:grid-cols-12">
            <div className="space-y-4 lg:col-span-5">
              <div className="surface-inset rounded-2xl p-4">
                <div className="flex items-center justify-between text-xs font-semibold text-[#3D515C] dark:text-slate-400">
                  <span>{illusionSummary.modeLabel}</span>
                  <span className="tnum">{realityBlend}% audit filter</span>
                </div>
                <div className="mt-3 flex items-baseline justify-between gap-2">
                  <div>
                    <div className="text-[11px] font-medium text-[#5A6F7B] dark:text-slate-400">
                      Blended Headline Index
                    </div>
                    <div
                      data-testid="illusion-headline-score"
                      className={`tnum font-display text-4xl font-extrabold ${
                        realityBlend < 50
                          ? 'text-[#DC2626] dark:text-rose-400'
                          : 'text-[#076E64] dark:text-[#2EE6C5]'
                      }`}
                    >
                      {illusionSummary.blendedHeadline.toFixed(1)}%
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="text-[11px] font-medium text-[#5A6F7B] dark:text-slate-400">
                      Exposed vs Clean Gap
                    </div>
                    <div className="tnum font-display text-2xl font-extrabold text-[#D97706] dark:text-amber-400">
                      +{trueIndexSample.gapPp.toFixed(1)} pp
                    </div>
                  </div>
                </div>
                <div className="mt-4">
                  <label htmlFor="reality-slider" className="sr-only">
                    Audit Filter Blend Slider
                  </label>
                  <input
                    id="reality-slider"
                    type="range"
                    min={0}
                    max={100}
                    value={realityBlend}
                    onChange={(e) => setRealityBlend(Number(e.target.value))}
                    className="w-full cursor-pointer"
                  />
                  <div className="mt-1 flex justify-between text-[11px] font-medium text-[#5A6F7B] dark:text-slate-400">
                    <span>Raw Unfiltered ({trueIndexSample.rawMean.toFixed(1)}%)</span>
                    <span>True Index ({trueIndexSample.trueIndex.toFixed(1)}%)</span>
                  </div>
                </div>
              </div>

              <div className="rounded-2xl border border-[#DCE5E6] bg-white/70 p-4 text-xs leading-relaxed text-[#3D515C] dark:border-white/10 dark:bg-[#0C1620]/60 dark:text-slate-300">
                <strong className="text-[#08131A] dark:text-white">Why rankings flip (and why pairwise win rates are quarantined):</strong>{' '}
                Static MCQ exams (<code className="font-mono">MedQA</code>,{' '}
                <code className="font-mono">MedMCQA</code>,{' '}
                <code className="font-mono">MMLU-Pro-Med</code>) reward surface memorization above{' '}
                <span className="tnum font-bold">80–96%</span>. On bounded Clean Pool workflows, scores drop sharply. Pairwise win-rate suites (<code className="font-mono">{medhelm.name}</code>) average ~50% against peer pools by construction and are not subtractable from MCQ accuracy.
              </div>
            </div>

            <div className="space-y-3 lg:col-span-7">
              {illusionBars.map((bar) => {
                const isExposed = bar.pool === 'exposed';
                const emphasized = realityBlend >= 50 ? !isExposed : isExposed;
                return (
                  <a
                    key={bar.slug}
                    href={`/benchmarks/${bar.slug}/`}
                    className={`block rounded-xl border p-3 no-underline transition-all duration-300 ${
                      emphasized
                        ? isExposed
                          ? 'border-[#FECACA] bg-[#FEF2F2]/75 dark:border-rose-500/35 dark:bg-rose-950/30'
                          : 'border-[#99F6E4] bg-[#E6F7F5]/75 dark:border-[#2EE6C5]/35 dark:bg-teal-950/30'
                        : 'border-[#DCE5E6]/70 bg-[#F5F8F8]/45 opacity-55 dark:border-white/10 dark:bg-[#0C1620]/45'
                    }`}
                  >
                    <div className="mb-1.5 flex items-center justify-between gap-2 text-xs">
                      <div className="flex min-w-0 items-center gap-2">
                        <span
                          className={`rounded px-1.5 py-0.5 text-[10px] font-bold uppercase ${
                            isExposed
                              ? 'bg-[#DC2626] text-white dark:bg-rose-500 dark:text-[#060C12]'
                              : 'bg-[#0A8A7E] text-white dark:bg-[#2EE6C5] dark:text-[#060C12]'
                          }`}
                        >
                          {isExposed ? 'Exposed Exam' : 'Clean Workflow'}
                        </span>
                        <span className="truncate font-bold text-[#08131A] dark:text-white">
                          {bar.label}
                        </span>
                        <span className="hidden truncate text-[11px] text-[#5A6F7B] sm:inline dark:text-slate-400">
                          · {bar.detail}
                        </span>
                      </div>
                      <span className="tnum font-display text-sm font-extrabold text-[#08131A] dark:text-white">
                        {bar.score.toFixed(1)}%
                      </span>
                    </div>
                    <div className="h-2.5 w-full overflow-hidden rounded-full bg-[#DCE5E6] dark:bg-slate-800">
                      <div
                        className={`h-full rounded-full transition-all duration-500 ${
                          isExposed
                            ? 'bg-gradient-to-r from-[#F59E0B] to-[#DC2626] dark:from-amber-400 dark:to-rose-400'
                            : 'bg-gradient-to-r from-[#0A8A7E] to-[#2563EB] dark:from-[#2EE6C5] dark:to-sky-400'
                        }`}
                        style={{ width: `${Math.min(100, bar.score)}%` }}
                      />
                    </div>
                  </a>
                );
              })}
            </div>
          </div>
        </section>

        {/* 4. Interactive 6-Axis Integrity Rubric Live Preview */}
        <section data-testid="rubric-preview-section" className="scroll-reveal space-y-6">
          <div className="flex flex-col gap-2 md:flex-row md:items-end md:justify-between">
            <div>
              <div className="inline-flex items-center gap-1.5 text-xs font-bold tracking-wider text-[#0A8A7E] uppercase dark:text-[#2EE6C5]">
                <ShieldCheck className="h-3.5 w-3.5" />
                Weighted Methodology + Automatic Veto Caps
              </div>
              <h2 className="mt-1 font-display text-2xl font-extrabold tracking-tight text-[#08131A] sm:text-3xl dark:text-white">
                Interactive 6-Axis Integrity Rubric
              </h2>
              <p className="mt-1 max-w-3xl text-sm text-[#3D515C] dark:text-slate-400">
                Click any axis below to inspect why a Privacy or Grading failure ≤ 2.0/10 overrides high composite potential with a mandatory Tier C/D veto cap.
              </p>
            </div>
            <a
              href="/methodology/"
              className="text-xs font-bold text-[#076E64] hover:underline dark:text-[#2EE6C5]"
            >
              Read Full Methodology →
            </a>
          </div>

          <div className="glass-card grid items-center gap-6 rounded-3xl p-5 sm:p-7 lg:grid-cols-12">
            <div className="space-y-2.5 lg:col-span-6">
              {AXIS_KEYS.map((key) => {
                const meta = AXIS_INFO[key];
                const isSel = key === activeAxis;
                const hScore = medhelm.axes[key].score;
                const qScore = medqa.axes[key].score;
                return (
                  <button
                    key={key}
                    type="button"
                    data-testid={`rubric-axis-${key}`}
                    onClick={() => setActiveAxis(key)}
                    className={`tactile flex w-full items-center justify-between gap-3 rounded-2xl border p-3 text-left ${
                      isSel
                        ? 'border-[#0A8A7E] bg-[#E6F7F5]/75 dark:border-[#2EE6C5]/50 dark:bg-teal-950/45'
                        : 'border-[#DCE5E6] bg-white/75 hover:border-[#B8C8CA] dark:border-white/10 dark:bg-[#0C1620]/70 dark:hover:border-white/25'
                    }`}
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-[#08131A] dark:text-white">{meta.label}</span>
                        <span className="tnum rounded bg-[#EBF1F2] px-1.5 py-0.5 text-[10px] font-bold text-[#3D515C] dark:bg-[#132230] dark:text-slate-300">
                          {Math.round(meta.weight * 100)}%
                        </span>
                        {meta.vetoEligible && (
                          <span className="rounded bg-[#FEF2F2] px-1.5 py-0.5 text-[10px] font-bold text-[#DC2626] dark:bg-rose-950/70 dark:text-rose-300">
                            Veto Axis
                          </span>
                        )}
                      </div>
                      {isSel && (
                        <p className="mt-1.5 text-xs leading-relaxed text-[#3D515C] dark:text-slate-300">
                          {medhelm.axes[key].rationale}
                        </p>
                      )}
                    </div>
                    <div className="tnum shrink-0 text-right text-xs">
                      <div className="font-bold text-[#076E64] dark:text-[#2EE6C5]">
                        {medhelm.name} {hScore.toFixed(1)}
                      </div>
                      <div className="font-semibold text-[#DC2626] dark:text-rose-400">
                        {medqa.name} {qScore.toFixed(1)}
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>

            <div className="flex flex-col items-center justify-center space-y-4 lg:col-span-6">
              <HexRubricComparison
                medhelm={medhelm}
                medqa={medqa}
                activeAxis={activeAxis}
                onSelectAxis={setActiveAxis}
                isDark={isDark}
              />

              <div className="flex flex-wrap items-center justify-center gap-2 text-xs">
                <span
                  className={`tnum inline-flex items-center gap-1.5 rounded-full border px-3 py-1 font-bold ${TIER_STYLES[medhelm.computed.tier].bg} ${TIER_STYLES[medhelm.computed.tier].fg} ${TIER_STYLES[medhelm.computed.tier].border}`}
                >
                  <ShieldCheck className="h-3.5 w-3.5" />
                  {medhelm.name}: {medhelm.computed.effective_score.toFixed(1)} · Tier{' '}
                  {medhelm.computed.tier}
                </span>
                <span
                  className={`tnum inline-flex items-center gap-1.5 rounded-full border px-3 py-1 font-bold ${TIER_STYLES[medqa.computed.tier].bg} ${TIER_STYLES[medqa.computed.tier].fg} ${TIER_STYLES[medqa.computed.tier].border}`}
                >
                  <ShieldAlert className="h-3.5 w-3.5" />
                  {medqa.name}: {medqa.computed.effective_score.toFixed(1)} ·{' '}
                  {medqa.computed.health_status}
                </span>
              </div>
            </div>
          </div>
        </section>

        {/* 5. Verified Audit Spotlight Cards */}
        <section data-testid="audit-spotlights" className="scroll-reveal space-y-6">
          <div>
            <div className="inline-flex items-center gap-1.5 text-xs font-bold tracking-wider text-[#D97706] uppercase dark:text-amber-400">
              <Activity className="h-3.5 w-3.5" />
              Empirical Harness &amp; Verbosity Audits
            </div>
            <h2 className="mt-1 font-display text-2xl font-extrabold tracking-tight text-[#08131A] sm:text-3xl dark:text-white">
              Verified Discrepancy Spotlights
            </h2>
            <p className="mt-1 max-w-3xl text-sm text-[#3D515C] dark:text-slate-400">
              Real-world score swings documented across independent harnesses, observation scaffolds, and verbosity penalties.
            </p>
          </div>

          <div className="grid gap-5 md:grid-cols-3">
            {spotlights.map((sp) => (
              <a
                key={sp.slug + sp.modelName}
                href={`/benchmarks/${sp.slug}/`}
                className="bento-card flex flex-col justify-between gap-4 rounded-2xl p-5 no-underline"
              >
                <div className="space-y-2.5">
                  <div className="flex items-center justify-between gap-2 text-[11px]">
                    <span className="font-bold text-[#076E64] dark:text-[#2EE6C5]">
                      {sp.benchmarkName}
                    </span>
                    <span className="tnum rounded-full border border-[#FDE68A] bg-[#FFFBEB] px-2.5 py-0.5 font-bold text-[#92400E] dark:border-amber-500/35 dark:bg-amber-950/60 dark:text-amber-300">
                      {sp.deltaLabel}
                    </span>
                  </div>
                  <h3 className="font-display text-lg font-bold text-[#08131A] dark:text-white">
                    {sp.headline}
                  </h3>
                  <p className="text-xs leading-relaxed text-[#3D515C] dark:text-slate-400">
                    {sp.summary}
                  </p>
                </div>

                <div className="flex items-center justify-between border-t border-[#DCE5E6]/80 pt-3 text-xs dark:border-white/10">
                  <span className="tnum font-semibold text-[#5A6F7B] dark:text-slate-400">
                    {sp.modelName}: {sp.vendorScore.toFixed(1)}% → {sp.independentScore.toFixed(1)}%
                  </span>
                  <span className="font-bold text-[#076E64] dark:text-[#2EE6C5]">Dossier →</span>
                </div>
              </a>
            ))}
          </div>
        </section>

        {/* 6. Closing Launch Banner + One-Click BibTeX Citation */}
        <section className="glass-card rounded-3xl border-[#0A8A7E]/30 p-6 sm:p-9 dark:border-[#2EE6C5]/30">
          <div className="grid gap-6 lg:grid-cols-12 lg:items-center">
            <div className="space-y-3 lg:col-span-6">
              <p className="text-xs font-bold tracking-wider text-[#0A8A7E] uppercase dark:text-[#2EE6C5]">
                Open Science · Zero Backend · CC-BY-4.0 Data · DOI {rigorMetrics.zenodoDoi}
              </p>
              <h2 className="font-display text-2xl font-extrabold tracking-tight text-[#08131A] sm:text-3xl dark:text-white">
                Explore all {rigorMetrics.nBenchmarks} Benchmark Audits &amp; Clinical True Index v2
              </h2>
              <p className="text-sm leading-relaxed text-[#3D515C] dark:text-slate-300">
                Compare {rigorMetrics.nModels} models on quality vs. cost Pareto frontiers, audit Dirichlet tier stability across policy presets, or query {rigorMetrics.nScores} scores via DuckDB Parquet endpoints.
              </p>
              <div className="flex flex-wrap gap-2.5 pt-1">
                <a
                  href="/observatory/"
                  className="tactile inline-flex items-center gap-2 rounded-xl bg-[#0A8A7E] px-5 py-3 text-sm font-bold text-white no-underline hover:bg-[#076E64] dark:bg-[#2EE6C5] dark:text-[#061319] dark:hover:bg-[#67F3DA]"
                >
                  <span>Enter the Observatory</span>
                  <ArrowRight className="h-4 w-4" />
                </a>
                <a
                  href="/compare/"
                  className="tactile inline-flex items-center gap-2 rounded-xl border border-[#DCE5E6] bg-white px-4 py-3 text-sm font-semibold text-[#08131A] no-underline hover:border-[#0A8A7E] dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-200 dark:hover:border-[#2EE6C5]"
                >
                  <span>Model Compare</span>
                </a>
              </div>
            </div>

            <div className="min-w-0 space-y-2 lg:col-span-6">
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold text-[#08131A] dark:text-white">
                  Cite MedBench Audit Observatory
                </span>
                <button
                  type="button"
                  data-testid="landing-copy-bibtex"
                  onClick={handleCopyBib}
                  className="tactile inline-flex items-center gap-1.5 rounded-lg border border-[#DCE5E6] bg-white px-2.5 py-1 text-xs font-semibold text-[#076E64] hover:border-[#0A8A7E] dark:border-white/15 dark:bg-[#0C1620] dark:text-[#2EE6C5] dark:hover:border-[#2EE6C5]"
                >
                  {copiedBib ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                  {copiedBib ? 'Copied BibTeX' : 'Copy BibTeX'}
                </button>
              </div>
              <pre className="overflow-x-auto rounded-2xl border border-[#DCE5E6] bg-[#0B0F19] p-4 font-mono text-[11px] leading-relaxed text-slate-200 dark:border-white/15">
                {citationBibtex}
              </pre>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
