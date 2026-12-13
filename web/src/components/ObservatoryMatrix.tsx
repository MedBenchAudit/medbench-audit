import { useEffect, useMemo, useState } from 'react';
import Fuse from 'fuse.js';
import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  RotateCcw,
  Scale,
  Search,
  SlidersHorizontal,
  X,
} from 'lucide-react';
import { AXIS_META, SHOW_DRAFTS, TIER_STYLES } from '../lib/config';
import { readParams, writeParams } from '../lib/urlState';
import type {
  AccessLevel,
  AxisKey,
  BenchmarkEntry,
  BenchmarkStabilityRow,
  ClinicalDomain,
  ClinicalModality,
  ClinicalRiskTier,
  HealthStatus,
  Modality,
  ModelV2Entry,
  PolicyPresetKey,
  PublicationDqSummary,
  PublicationModelRow,
  StabilityReportV2,
  TaskTier,
  Tier,
  TrueIndexV2Report,
} from '../lib/types';
import CompareModal from './CompareModal';
import AnalystActionBar from './AnalystActionBar';

interface ObservatoryMatrixProps {
  benchmarks?: BenchmarkEntry[];
  stability?: StabilityReportV2;
  dataAsOf?: string;
  treeSha256?: string;
  trueIndexV2?: TrueIndexV2Report;
  modelsV2?: ModelV2Entry[];
  dqSummary?: PublicationDqSummary;
}

type SortField = 'rank' | 'name' | 'task' | 'modality' | 'composite' | 'stability' | 'domain' | 'power' | 'year';
type SortDir = 'asc' | 'desc';

const ALL_DOMAINS: Array<{ key: ClinicalDomain; label: string }> = [
  { key: 'clinical_reasoning_diagnosis', label: 'Clinical Reasoning' },
  { key: 'documentation_billing_ops', label: 'Docs & Billing' },
  { key: 'agentic_ehr_fhir', label: 'Agentic EHR/FHIR' },
  { key: 'safety_ethics_hallucination', label: 'Safety & Ethics' },
  { key: 'multimodal_specialty', label: 'Multimodal' },
  { key: 'static_exam_baseline', label: 'Static Exam' },
];

const ALL_TIERS: Tier[] = ['S', 'A', 'B', 'C', 'D'];
const ALL_TASKS: TaskTier[] = ['Document/Communicate', 'Detect/Interpret', 'Act/Coordinate'];
const ALL_MODALITIES: Modality[] = ['Text', 'Multimodal', 'Agentic'];
const ALL_ACCESS: AccessLevel[] = ['Private', 'Gated', 'Open'];
const ALL_HEALTH: HealthStatus[] = ['ACTIVE', 'SATURATED', 'RETIRED'];
const PRESET_KEYS: PolicyPresetKey[] = [
  'balanced_default',
  'hospital_deployment',
  'frontier_research',
];

const CONSTRUCT_MODALITY_LABELS: Array<{ key: ClinicalModality; label: string }> = [
  { key: 'single_turn_mcq', label: 'MCQ' },
  { key: 'multi_turn_dialogue', label: 'Dialogue' },
  { key: 'ehr_tool_agent', label: 'EHR Agent' },
  { key: 'multimodal_imaging', label: 'Imaging' },
  { key: 'clinical_documentation', label: 'Docs' },
];

const CONSTRUCT_RISK_LABELS: Array<{ key: ClinicalRiskTier; label: string }> = [
  { key: 'administrative', label: 'Administrative' },
  { key: 'documentation', label: 'Documentation' },
  { key: 'triage', label: 'Triage' },
  { key: 'clinical_decision_support', label: 'Decision Support' },
];

function toggleInList<T>(list: T[], item: T): T[] {
  return list.includes(item) ? list.filter((x) => x !== item) : [...list, item];
}

function tierForScore(score: number): Tier {
  if (score >= 8.5) return 'S';
  if (score >= 7.0) return 'A';
  if (score >= 5.0) return 'B';
  if (score >= 3.0) return 'C';
  return 'D';
}

function stabilityBadgeStyle(pct: number): string {
  if (pct >= 95) {
    return 'border-[#A7F3D0] bg-[#ECFDF5] text-[#059669] dark:border-emerald-500/35 dark:bg-emerald-950/50 dark:text-emerald-300';
  }
  if (pct >= 70) {
    return 'border-[#99F6E4] bg-[#F0FDFA] text-[#0F766E] dark:border-teal-500/35 dark:bg-teal-950/50 dark:text-teal-300';
  }
  return 'border-[#FDE68A] bg-[#FFFBEB] text-[#B45309] dark:border-amber-500/40 dark:bg-amber-950/60 dark:text-amber-300';
}

export default function ObservatoryMatrix(props: ObservatoryMatrixProps) {
  const [loaded, setLoaded] = useState<{
    benchmarks: BenchmarkEntry[];
    stability: StabilityReportV2;
    trueIndexV2: TrueIndexV2Report;
    modelsV2: ModelV2Entry[];
  } | null>(null);

  useEffect(() => {
    if (props.benchmarks && props.stability && props.trueIndexV2 && props.modelsV2) return;
    let active = true;
    Promise.all([
      fetch('/api/v2/benchmarks.json').then((r) => r.json()),
      fetch('/api/v2/stability.json').then((r) => r.json()),
      fetch('/api/v2/true_index.json').then((r) => r.json()),
      fetch('/api/v2/models.json').then((r) => r.json()),
    ])
      .then(([benchmarks, stability, trueIndexV2, modelsV2]) => {
        if (active) setLoaded({ benchmarks, stability, trueIndexV2, modelsV2 });
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [props.benchmarks, props.stability, props.trueIndexV2, props.modelsV2]);

  const benchmarks = props.benchmarks ?? loaded?.benchmarks;
  const stability = props.stability ?? loaded?.stability;
  const trueIndexV2 = props.trueIndexV2 ?? loaded?.trueIndexV2;
  const modelsV2 = props.modelsV2 ?? loaded?.modelsV2;

  if (!benchmarks) {
    return (
      <div className="glass-card rounded-2xl p-6 text-sm text-[#5A6F7B] dark:text-slate-400">
        Loading Integrity Matrix &amp; Dirichlet Stability diagnostics…
      </div>
    );
  }

  return (
    <ObservatoryMatrixInner
      {...props}
      benchmarks={benchmarks}
      stability={stability}
      trueIndexV2={trueIndexV2}
      modelsV2={modelsV2}
    />
  );
}

function ObservatoryMatrixInner({
  benchmarks,
  stability,
  dataAsOf = '2026-12-08',
  treeSha256 = '000000000000',
  trueIndexV2,
  modelsV2 = [],
  dqSummary,
}: ObservatoryMatrixProps & { benchmarks: BenchmarkEntry[] }) {
  const [query, setQuery] = useState('');
  const [tiers, setTiers] = useState<Tier[]>([]);
  const [tasks, setTasks] = useState<TaskTier[]>([]);
  const [modalities, setModalities] = useState<Modality[]>([]);
  const [accesses, setAccesses] = useState<AccessLevel[]>([]);
  const [healths, setHealths] = useState<HealthStatus[]>([]);
  const [constructMods, setConstructMods] = useState<ClinicalModality[]>([]);
  const [constructRisks, setConstructRisks] = useState<ClinicalRiskTier[]>([]);
  const [domains, setDomains] = useState<ClinicalDomain[]>([]);
  const [verifiedOnly, setVerifiedOnly] = useState(false);
  const [sortField, setSortField] = useState<SortField>('composite');
  const [sortDir, setSortDir] = useState<SortDir>('desc');
  const [compareSlugs, setCompareSlugs] = useState<string[]>([]);
  const [modalOpen, setModalOpen] = useState(false);

  const [presetKey, setPresetKey] = useState<PolicyPresetKey>('balanced_default');
  const [customDrawerOpen, setCustomDrawerOpen] = useState(false);
  const [customActive, setCustomActive] = useState(false);
  const [customWeightsPct, setCustomWeightsPct] = useState<Record<AxisKey, number>>({
    privacy: 25,
    originality: 20,
    freshness: 15,
    grading: 20,
    safety: 10,
    scope: 10,
  });
  const [hydrated, setHydrated] = useState(false);

  useEffect(() => {
    const p = readParams();
    const split = (key: string) =>
      (p.get(key) ?? '')
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean);

    if (p.get('q')) setQuery(p.get('q') ?? '');
    const t = split('tier').filter((v): v is Tier => ALL_TIERS.includes(v as Tier));
    if (t.length) setTiers(t);
    const tk = split('task').filter((v): v is TaskTier => ALL_TASKS.includes(v as TaskTier));
    if (tk.length) setTasks(tk);
    const md = split('modality').filter((v): v is Modality => ALL_MODALITIES.includes(v as Modality));
    if (md.length) setModalities(md);
    const ac = split('access').filter((v): v is AccessLevel => ALL_ACCESS.includes(v as AccessLevel));
    if (ac.length) setAccesses(ac);
    const hl = split('health').filter((v): v is HealthStatus => ALL_HEALTH.includes(v as HealthStatus));
    if (hl.length) setHealths(hl);
    const cm = split('cmod').filter((v): v is ClinicalModality =>
      CONSTRUCT_MODALITY_LABELS.some((x) => x.key === v),
    );
    if (cm.length) setConstructMods(cm);
    const cr = split('crisk').filter((v): v is ClinicalRiskTier =>
      CONSTRUCT_RISK_LABELS.some((x) => x.key === v),
    );
    if (cr.length) setConstructRisks(cr);
    const dm = split('domain').filter((v): v is ClinicalDomain =>
      ALL_DOMAINS.some((x) => x.key === v),
    );
    if (dm.length) setDomains(dm);
    const pk = p.get('preset') as PolicyPresetKey | null;
    if (pk && PRESET_KEYS.includes(pk)) setPresetKey(pk);
    if (p.get('verified') === '1') setVerifiedOnly(true);
    const sf = p.get('sort') as SortField | null;
    if (sf && ['rank', 'name', 'task', 'modality', 'composite', 'stability', 'domain', 'power', 'year'].includes(sf)) {
      setSortField(sf);
    }
    const sd = p.get('dir') as SortDir | null;
    if (sd && ['asc', 'desc'].includes(sd)) setSortDir(sd);
    const validSlugs = new Set(benchmarks.map((b) => b.slug));
    const cmp = split('compare')
      .filter((s) => validSlugs.has(s))
      .slice(0, 5);
    if (cmp.length) {
      setCompareSlugs(cmp);
      if (p.get('openCompare') === '1') setModalOpen(true);
    }
    setHydrated(true);
  }, [benchmarks]);

  useEffect(() => {
    if (!hydrated) return;
    writeParams(
      {
        q: query.trim() || null,
        tier: tiers.length ? tiers.join(',') : null,
        task: tasks.length ? tasks.join(',') : null,
        modality: modalities.length ? modalities.join(',') : null,
        access: accesses.length ? accesses.join(',') : null,
        health: healths.length ? healths.join(',') : null,
        cmod: constructMods.length ? constructMods.join(',') : null,
        crisk: constructRisks.length ? constructRisks.join(',') : null,
        domain: domains.length ? domains.join(',') : null,
        preset: presetKey,
        verified: verifiedOnly ? '1' : null,
        sort: sortField,
        dir: sortDir,
        compare: compareSlugs.length ? compareSlugs.join(',') : null,
      },
      { sort: 'composite', dir: 'desc', preset: 'balanced_default' },
    );
  }, [
    hydrated,
    query,
    tiers,
    tasks,
    modalities,
    accesses,
    healths,
    constructMods,
    constructRisks,
    domains,
    presetKey,
    verifiedOnly,
    sortField,
    sortDir,
    compareSlugs,
  ]);

  const activePreset = stability?.presets[presetKey];

  const normalizedCustomWeights = useMemo(() => {
    const sum = Object.values(customWeightsPct).reduce((acc, v) => acc + v, 0);
    if (sum <= 0) {
      return { privacy: 0.25, originality: 0.2, freshness: 0.15, grading: 0.2, safety: 0.1, scope: 0.1 };
    }
    return {
      privacy: customWeightsPct.privacy / sum,
      originality: customWeightsPct.originality / sum,
      freshness: customWeightsPct.freshness / sum,
      grading: customWeightsPct.grading / sum,
      safety: customWeightsPct.safety / sum,
      scope: customWeightsPct.scope / sum,
    };
  }, [customWeightsPct]);

  const activeWeights = customActive
    ? normalizedCustomWeights
    : (activePreset?.weights ?? normalizedCustomWeights);

  const stabilityBySlug = useMemo(() => {
    const map = new Map<string, BenchmarkStabilityRow>();
    for (const row of stability?.benchmarks ?? []) {
      map.set(row.slug, row);
    }
    return map;
  }, [stability]);

  const activeMetricsBySlug = useMemo(() => {
    const map = new Map<
      string,
      { effective_score: number; tier: Tier; rank: number; veto_capped: boolean; in_clean_pool: boolean }
    >();

    if (!customActive && activePreset) {
      for (const row of activePreset.benchmarks) {
        map.set(row.slug, {
          effective_score: row.effective_score,
          tier: row.tier,
          rank: row.rank,
          veto_capped: row.veto_capped,
          in_clean_pool: row.in_clean_pool,
        });
      }
      return map;
    }

    const computed = benchmarks.map((b) => {
      const raw = AXIS_META.reduce(
        (acc, ax) => acc + activeWeights[ax.key] * b.axes[ax.key].score,
        0,
      );
      const vetoed = b.axes.privacy.score <= 2.0 || b.axes.grading.score <= 2.0;
      const effRaw = vetoed ? Math.min(raw, 4.9) : raw;
      const eff = Math.round(effRaw * 10) / 10;
      const tier = tierForScore(eff);
      const inClean =
        !b.exclude_from_true_index_pool &&
        (tier === 'S' || tier === 'A') &&
        b.computed.health_status === 'ACTIVE' &&
        !b.computed.contaminated;
      return {
        slug: b.slug,
        raw,
        effective_score: eff,
        tier,
        veto_capped: vetoed,
        in_clean_pool: inClean,
      };
    });
    computed.sort(
      (a, b) =>
        b.effective_score - a.effective_score ||
        b.raw - a.raw ||
        a.slug.localeCompare(b.slug),
    );
    computed.forEach((row, i) => {
      map.set(row.slug, {
        effective_score: row.effective_score,
        tier: row.tier,
        rank: i + 1,
        veto_capped: row.veto_capped,
        in_clean_pool: row.in_clean_pool,
      });
    });
    return map;
  }, [benchmarks, activePreset, customActive, activeWeights]);

  const cleanPoolCount = useMemo(() => {
    let n = 0;
    for (const m of activeMetricsBySlug.values()) {
      if (m.in_clean_pool) n += 1;
    }
    return n;
  }, [activeMetricsBySlug]);

  const fuse = useMemo(
    () =>
      new Fuse(benchmarks, {
        threshold: 0.35,
        keys: [
          'name',
          'full_name',
          'slug',
          'steward',
          'specialties',
          'citation.title',
          'citation.authors',
          'clinical_task_tier',
          'modality',
        ],
      }),
    [benchmarks],
  );

  const filtered = useMemo(() => {
    const base = query.trim() ? fuse.search(query.trim()).map((r) => r.item) : benchmarks;
    const out = base.filter((b) => {
      const m = activeMetricsBySlug.get(b.slug);
      const tier = m?.tier ?? b.computed.tier;
      if (tiers.length && !tiers.includes(tier)) return false;
      if (tasks.length && !tasks.includes(b.clinical_task_tier)) return false;
      if (modalities.length && !modalities.includes(b.modality)) return false;
      if (accesses.length && !accesses.includes(b.access)) return false;
      if (healths.length && !healths.includes(b.computed.health_status)) return false;
      if (
        constructMods.length &&
        (!b.construct || !constructMods.includes(b.construct.modality))
      ) {
        return false;
      }
      if (
        constructRisks.length &&
        (!b.construct || !constructRisks.includes(b.construct.risk_tier))
      ) {
        return false;
      }
      if (domains.length) {
        const dom = b.v3?.clinical_domain ?? null;
        if (!dom || !domains.includes(dom)) return false;
      }
      if (verifiedOnly && b.verification_status !== 'verified') return false;
      return true;
    });

    const mult = sortDir === 'asc' ? 1 : -1;
    return [...out].sort((a, b) => {
      const ma = activeMetricsBySlug.get(a.slug);
      const mb = activeMetricsBySlug.get(b.slug);
      if (sortField === 'rank') {
        return ((ma?.rank ?? a.computed.rank) - (mb?.rank ?? b.computed.rank)) * mult;
      }
      if (sortField === 'name') return a.name.localeCompare(b.name) * mult;
      if (sortField === 'task') {
        return a.clinical_task_tier.localeCompare(b.clinical_task_tier) * mult;
      }
      if (sortField === 'modality') return a.modality.localeCompare(b.modality) * mult;
      if (sortField === 'stability') {
        const sa = stabilityBySlug.get(a.slug)?.tier_stability_pct ?? 0;
        const sb = stabilityBySlug.get(b.slug)?.tier_stability_pct ?? 0;
        if (sa !== sb) return (sa - sb) * mult;
      }
      if (sortField === 'domain') {
        const da = a.v3?.clinical_domain ?? '';
        const db = b.v3?.clinical_domain ?? '';
        if (da !== db) return da.localeCompare(db) * mult;
      }
      if (sortField === 'power') {
        const na = a.v3?.sample_size_n ?? a.n_items ?? 0;
        const nb = b.v3?.sample_size_n ?? b.n_items ?? 0;
        if (na !== nb) return (na - nb) * mult;
      }
      if (sortField === 'year') {
        if (a.release_year !== b.release_year) return (a.release_year - b.release_year) * mult;
      }
      const effA = ma?.effective_score ?? a.computed.effective_score;
      const effB = mb?.effective_score ?? b.computed.effective_score;
      const diff = effA - effB;
      if (diff !== 0) return diff * mult;
      return a.slug.localeCompare(b.slug);
    });
  }, [
    benchmarks,
    fuse,
    query,
    tiers,
    tasks,
    modalities,
    accesses,
    healths,
    constructMods,
    constructRisks,
    domains,
    verifiedOnly,
    sortField,
    sortDir,
    activeMetricsBySlug,
    stabilityBySlug,
  ]);

  const handleSort = (field: SortField) => {
    if (sortField === field) {
      setSortDir((prev) => (prev === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortField(field);
      setSortDir(field === 'composite' || field === 'stability' ? 'desc' : 'asc');
    }
  };

  const selectPreset = (key: PolicyPresetKey) => {
    setPresetKey(key);
    setCustomActive(false);
    const w = stability?.presets[key]?.weights;
    if (w) {
      setCustomWeightsPct({
        privacy: Math.round(w.privacy * 100),
        originality: Math.round(w.originality * 100),
        freshness: Math.round(w.freshness * 100),
        grading: Math.round(w.grading * 100),
        safety: Math.round(w.safety * 100),
        scope: Math.round(w.scope * 100),
      });
    }
  };

  const sortIcon = (field: SortField) => {
    if (sortField !== field) return <ArrowUpDown className="h-3.5 w-3.5 text-[#94A3B8]" />;
    return sortDir === 'asc' ? (
      <ArrowUp className="h-3.5 w-3.5 text-[#0D9488] dark:text-teal-400" />
    ) : (
      <ArrowDown className="h-3.5 w-3.5 text-[#0D9488] dark:text-teal-400" />
    );
  };

  const ariaSort = (field: SortField): 'ascending' | 'descending' | 'none' => {
    if (sortField !== field) return 'none';
    return sortDir === 'asc' ? 'ascending' : 'descending';
  };

  const compareEntries = useMemo(
    () =>
      compareSlugs
        .map((s) => benchmarks.find((b) => b.slug === s))
        .filter((b): b is BenchmarkEntry => Boolean(b)),
    [compareSlugs, benchmarks],
  );

  const hasFilters =
    Boolean(query.trim()) ||
    tiers.length > 0 ||
    tasks.length > 0 ||
    modalities.length > 0 ||
    accesses.length > 0 ||
    healths.length > 0 ||
    constructMods.length > 0 ||
    constructRisks.length > 0 ||
    verifiedOnly;

  const chipClass = (active: boolean) =>
    active
      ? 'tactile border-[#0A8A7E] bg-[#E6F7F5] text-[#076E64] dark:border-[#2EE6C5]/50 dark:bg-teal-950/60 dark:text-[#2EE6C5]'
      : 'tactile border-[#DCE5E6] bg-white text-[#3D515C] hover:border-[#B8C8CA] hover:bg-[#F5F8F8] dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-300 dark:hover:border-white/25';

  return (
    <section aria-labelledby="matrix-heading" className="space-y-4">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2
            id="matrix-heading"
            className="font-display text-2xl font-bold tracking-tight text-[#08131A] dark:text-white"
          >
            Benchmark Integrity Matrix
          </h2>
          <p className="text-sm text-[#3D515C] dark:text-slate-400">
            Audited across 6 methodological axes with hard veto caps, Policy Presets, and Dirichlet Tier Stability %.
          </p>
        </div>
        <p className="tnum text-xs font-medium text-[#3D515C] dark:text-slate-400">
          Showing <span className="font-bold text-[#08131A] dark:text-white">{filtered.length}</span> of{' '}
          {benchmarks.length} benchmarks ·{' '}
          <span className="font-semibold text-[#076E64] dark:text-[#2EE6C5]">
            {cleanPoolCount} Clean Pool
          </span>
        </p>
      </div>

      {/* Institutional Policy Preset Selector + Advanced Weight Drawer */}
      {stability && (
        <div className="glass-card space-y-3 rounded-2xl p-4 sm:p-5">
          <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-bold tracking-wide text-[#08131A] uppercase dark:text-slate-200">
                  Institutional Policy Preset
                </span>
                {customActive && (
                  <span className="rounded-full border border-[#FDE68A] bg-[#FFFBEB] px-2 py-0.5 text-[11px] font-semibold text-[#B45309] dark:border-amber-500/40 dark:bg-amber-950/60 dark:text-amber-300">
                    Custom weights active
                  </span>
                )}
              </div>
              <p className="text-xs text-[#5A6F7B] dark:text-slate-400">
                {customActive
                  ? 'Live browser evaluation under your custom normalized weights (v1 veto rules preserved).'
                  : activePreset?.description}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div
                className="surface-inset inline-flex flex-wrap items-center gap-1 rounded-xl p-1 text-xs"
                role="group"
                aria-label="Institutional Policy Presets"
              >
                {PRESET_KEYS.map((key) => {
                  const p = stability.presets[key];
                  const isSel = !customActive && presetKey === key;
                  return (
                    <button
                      key={key}
                      type="button"
                      data-testid={`preset-${key}`}
                      onClick={() => selectPreset(key)}
                      className={`tactile min-h-[40px] rounded-lg px-3 py-1.5 font-semibold transition-colors sm:min-h-[36px] ${
                        isSel
                          ? 'bg-white text-[#076E64] shadow-xs dark:bg-[#132230] dark:text-[#2EE6C5]'
                          : 'text-[#3D515C] hover:text-[#08131A] dark:text-slate-400 dark:hover:text-white'
                      }`}
                    >
                      {p.label}
                    </button>
                  );
                })}
              </div>

              <button
                type="button"
                data-testid="toggle-custom-weights"
                aria-expanded={customDrawerOpen}
                onClick={() => setCustomDrawerOpen((prev) => !prev)}
                className={`tactile inline-flex min-h-[40px] items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-semibold sm:min-h-[36px] ${
                  customDrawerOpen || customActive
                    ? 'border-[#0A8A7E]/50 bg-[#E6F7F5] text-[#076E64] dark:border-[#2EE6C5]/40 dark:bg-teal-950/60 dark:text-[#2EE6C5]'
                    : 'border-[#DCE5E6] bg-white text-[#3D515C] hover:border-[#B8C8CA] dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-300'
                }`}
              >
                <SlidersHorizontal className="h-3.5 w-3.5" />
                Advanced: Custom Rubric Weights
                {customDrawerOpen ? (
                  <ChevronUp className="h-3.5 w-3.5" />
                ) : (
                  <ChevronDown className="h-3.5 w-3.5" />
                )}
              </button>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
            {AXIS_META.map((ax) => (
              <span
                key={ax.key}
                className="tnum rounded-md bg-[#EDF3F4] px-2 py-0.5 font-medium text-[#3D515C] dark:bg-[#132230] dark:text-slate-300"
              >
                {ax.short} {(activeWeights[ax.key] * 100).toFixed(0)}%
              </span>
            ))}
          </div>

          {customDrawerOpen && (
            <div
              data-testid="custom-weights-drawer"
              className="surface-inset space-y-3 rounded-xl border border-[#DCE5E6] p-4 dark:border-white/10"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-xs font-semibold text-[#08131A] dark:text-white">
                  What-If Axis Weight Simulator (Normalized to 100%, Hard Veto Caps Preserved)
                </p>
                <button
                  type="button"
                  onClick={() => selectPreset(presetKey)}
                  className="tactile inline-flex items-center gap-1 rounded-lg border border-[#DCE5E6] bg-white px-2.5 py-1 text-[11px] font-semibold text-[#3D515C] hover:text-[#08131A] dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-300 dark:hover:text-white"
                >
                  <RotateCcw className="h-3 w-3" />
                  Reset to {activePreset?.label ?? 'Preset'}
                </button>
              </div>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {AXIS_META.map((ax) => (
                  <label key={ax.key} className="space-y-1 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-medium text-[#3D515C] dark:text-slate-300">
                        {ax.label}
                      </span>
                      <span className="tnum font-bold text-[#076E64] dark:text-[#2EE6C5]">
                        {(normalizedCustomWeights[ax.key] * 100).toFixed(0)}%
                      </span>
                    </div>
                    <input
                      type="range"
                      min={0}
                      max={50}
                      step={5}
                      value={customWeightsPct[ax.key]}
                      onChange={(e) => {
                        setCustomActive(true);
                        const val = Number(e.target.value);
                        setCustomWeightsPct((prev) => ({ ...prev, [ax.key]: val }));
                      }}
                      className="w-full accent-[#0A8A7E] dark:accent-[#2EE6C5]"
                    />
                  </label>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Search & Filter Panel */}
      <div className="glass-card space-y-3 rounded-2xl p-4 sm:p-5">
        <div className="flex flex-col gap-3 md:flex-row md:items-center">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-[#5A6F7B] dark:text-slate-400" />
            <input
              type="search"
              data-testid="matrix-search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Filter benchmarks, stewards, specialties, or citations…"
              className="w-full rounded-xl border border-[#DCE5E6] bg-[#EDF3F4] py-2 pr-3 pl-9 text-sm text-[#08131A] placeholder:text-[#5A6F7B] focus:border-[#0A8A7E] focus:bg-white focus:outline-none dark:border-white/15 dark:bg-[#070F16] dark:text-slate-100 dark:placeholder:text-slate-500 dark:focus:border-[#2EE6C5] dark:focus:bg-[#0C1620]"
            />
          </div>

          <select
            aria-label="Sort benchmarks by"
            value={sortField}
            onChange={(e) => {
              const val = e.target.value as SortField;
              setSortField(val);
              setSortDir(
                val === 'composite' || val === 'stability' || val === 'power' || val === 'year'
                  ? 'desc'
                  : 'asc',
              );
            }}
            className="rounded-xl border border-[#DCE5E6] bg-white px-3 py-2 text-xs font-medium text-[#08131A] dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-200"
          >
            <option value="composite">Sort: Canonical Integrity</option>
            <option value="domain">Sort: Workflow Domain</option>
            <option value="power">Sort: Sample Size / Power</option>
            <option value="stability">Sort: Tier Stability %</option>
            <option value="year">Sort: Release Year</option>
            <option value="name">Sort: Name</option>
          </select>

          <label className="inline-flex min-h-[44px] sm:min-h-[34px] cursor-pointer items-center gap-2 rounded-xl border border-[#DCE5E6] bg-white px-3 py-2 text-xs font-medium text-[#08131A] dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-200">
            <input
              type="checkbox"
              checked={verifiedOnly}
              onChange={(e) => setVerifiedOnly(e.target.checked)}
              className="h-4 w-4 accent-[#0A8A7E] dark:accent-[#2EE6C5]"
            />
            Verified only
          </label>

          {hasFilters && (
            <button
              type="button"
              onClick={() => {
                setQuery('');
                setTiers([]);
                setTasks([]);
                setModalities([]);
                setAccesses([]);
                setHealths([]);
                setConstructMods([]);
                setConstructRisks([]);
                setDomains([]);
                setVerifiedOnly(false);
              }}
              className="tactile inline-flex items-center gap-1 rounded-xl border border-[#DCE5E6] px-3 py-2 text-xs font-medium text-[#3D515C] hover:bg-[#F5F8F8] hover:text-[#08131A] dark:border-white/15 dark:text-slate-300 dark:hover:bg-[#132230] dark:hover:text-white"
            >
              <X className="h-3.5 w-3.5" />
              Reset filters
            </button>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-xs">
          <div className="flex flex-wrap items-center gap-1" data-testid="domain-filter-pills">
            <span className="font-semibold text-[#475569] dark:text-slate-400">Workflow Domain:</span>
            {ALL_DOMAINS.map((dm) => (
              <button
                key={dm.key}
                type="button"
                onClick={() => setDomains((prev) => toggleInList(prev, dm.key))}
                className={`min-h-[40px] sm:min-h-[32px] rounded-full border px-3 py-2 sm:py-1 font-medium transition-colors ${chipClass(
                  domains.includes(dm.key),
                )}`}
              >
                {dm.label}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-1">
            <span className="font-semibold text-[#475569] dark:text-slate-400">Tier:</span>
            {ALL_TIERS.map((t) => {
              const active = tiers.includes(t);
              return (
                <button
                  key={t}
                  type="button"
                  onClick={() => setTiers((prev) => toggleInList(prev, t))}
                  className={`min-h-[40px] sm:min-h-[32px] rounded-full border px-3 py-2 sm:py-1 font-semibold transition-colors ${
                    active
                      ? `${TIER_STYLES[t].bg} ${TIER_STYLES[t].fg} ${TIER_STYLES[t].border}`
                      : 'border-[#E2E8F0] bg-white text-[#475569] hover:bg-[#F8FAFC] dark:border-slate-700/80 dark:bg-slate-900/70 dark:text-slate-300'
                  }`}
                >
                  {t}
                </button>
              );
            })}
          </div>

          <div className="flex flex-wrap items-center gap-1">
            <span className="font-semibold text-[#475569] dark:text-slate-400">Task:</span>
            {ALL_TASKS.map((tk) => (
              <button
                key={tk}
                type="button"
                onClick={() => setTasks((prev) => toggleInList(prev, tk))}
                className={`min-h-[40px] sm:min-h-[32px] rounded-full border px-3 py-2 sm:py-1 font-medium transition-colors ${chipClass(
                  tasks.includes(tk),
                )}`}
              >
                {tk}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-1">
            <span className="font-semibold text-[#475569] dark:text-slate-400">Modality:</span>
            {ALL_MODALITIES.map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => setModalities((prev) => toggleInList(prev, m))}
                className={`min-h-[40px] sm:min-h-[32px] rounded-full border px-3 py-2 sm:py-1 font-medium transition-colors ${chipClass(
                  modalities.includes(m),
                )}`}
              >
                {m}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-1">
            <span className="font-semibold text-[#475569] dark:text-slate-400">Access:</span>
            {ALL_ACCESS.map((a) => (
              <button
                key={a}
                type="button"
                onClick={() => setAccesses((prev) => toggleInList(prev, a))}
                className={`min-h-[40px] sm:min-h-[32px] rounded-full border px-3 py-2 sm:py-1 font-medium transition-colors ${chipClass(
                  accesses.includes(a),
                )}`}
              >
                {a}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-1">
            <span className="font-semibold text-[#475569] dark:text-slate-400">Health:</span>
            {ALL_HEALTH.map((h) => (
              <button
                key={h}
                type="button"
                onClick={() => setHealths((prev) => toggleInList(prev, h))}
                className={`min-h-[40px] sm:min-h-[32px] rounded-full border px-3 py-2 sm:py-1 font-medium transition-colors ${chipClass(
                  healths.includes(h),
                )}`}
              >
                {h}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-1">
            <span className="font-semibold text-[#475569] dark:text-slate-400">Construct:</span>
            {CONSTRUCT_MODALITY_LABELS.map((cm) => (
              <button
                key={cm.key}
                type="button"
                onClick={() => setConstructMods((prev) => toggleInList(prev, cm.key))}
                className={`min-h-[40px] sm:min-h-[32px] rounded-full border px-3 py-2 sm:py-1 font-medium transition-colors ${chipClass(
                  constructMods.includes(cm.key),
                )}`}
              >
                {cm.label}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-1">
            <span className="font-semibold text-[#475569] dark:text-slate-400">Clinical Risk:</span>
            {CONSTRUCT_RISK_LABELS.map((cr) => (
              <button
                key={cr.key}
                type="button"
                onClick={() => setConstructRisks((prev) => toggleInList(prev, cr.key))}
                className={`min-h-[40px] rounded-full border px-3 py-2 font-medium transition-colors sm:min-h-[32px] sm:py-1 ${chipClass(
                  constructRisks.includes(cr.key),
                )}`}
              >
                {cr.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Analyst Utility Bar */}
      <AnalystActionBar
        filename={`medbench-audit-observatory-${presetKey}.csv`}
        rowLabel="filtered suites"
        dataAsOf={dataAsOf}
        treeSha256={treeSha256}
        activeBenchmarkSlugs={filtered.map((b) => b.slug)}
        filterSummary={`Preset: ${presetKey}, ${filtered.length} suites`}
        dqSummary={dqSummary}
        publicationModels={
          trueIndexV2
            ? trueIndexV2.ranked_models.map((rm): PublicationModelRow => {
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
              })
            : undefined
        }
        columns={[
          { key: 'rank', label: 'rank' },
          { key: 'slug', label: 'slug' },
          { key: 'name', label: 'name' },
          { key: 'steward', label: 'steward' },
          { key: 'tier', label: 'tier' },
          { key: 'effective_score', label: 'effective_score' },
          { key: 'in_clean_pool', label: 'in_clean_pool' },
          { key: 'tier_stability_pct', label: 'tier_stability_pct' },
          { key: 'clinical_task_tier', label: 'clinical_task_tier' },
          { key: 'modality', label: 'modality' },
          { key: 'construct_modality', label: 'construct_modality' },
          { key: 'construct_risk_tier', label: 'construct_risk_tier' },
          { key: 'rubric_type', label: 'rubric_type' },
          { key: 'physician_baseline_pct', label: 'physician_baseline_pct' },
          { key: 'access', label: 'access' },
          { key: 'health_status', label: 'health_status' },
          { key: 'privacy', label: 'privacy' },
          { key: 'originality', label: 'originality' },
          { key: 'freshness', label: 'freshness' },
          { key: 'grading', label: 'grading' },
          { key: 'safety', label: 'safety' },
          { key: 'scope', label: 'scope' },
        ]}
        rows={filtered.map((b) => {
          const activeMetric = activeMetricsBySlug.get(b.slug);
          const stabRow = stabilityBySlug.get(b.slug);
          return {
            rank: activeMetric?.rank ?? b.computed.rank,
            slug: b.slug,
            name: b.name,
            steward: b.steward,
            tier: activeMetric?.tier ?? b.computed.tier,
            effective_score: activeMetric?.effective_score ?? b.computed.effective_score,
            in_clean_pool: activeMetric?.in_clean_pool ?? b.computed.default_pool === 'clean',
            tier_stability_pct: stabRow?.tier_stability_pct ?? '',
            clinical_task_tier: b.clinical_task_tier,
            modality: b.modality,
            construct_modality: b.construct?.modality ?? '',
            construct_risk_tier: b.construct?.risk_tier ?? '',
            rubric_type: b.clinical_rubric_profile?.rubric_type ?? '',
            physician_baseline_pct: b.clinical_rubric_profile?.physician_baseline_pct ?? '',
            access: b.access,
            health_status: b.computed.health_status,
            privacy: b.axes.privacy.score,
            originality: b.axes.originality.score,
            freshness: b.axes.freshness.score,
            grading: b.axes.grading.score,
            safety: b.axes.safety.score,
            scope: b.axes.scope.score,
          };
        })}
      />

      {/* Table */}
      <div className="glass-card overflow-x-auto rounded-2xl">
        <table className="w-full min-w-[1140px] border-collapse text-left text-xs">
          <thead>
            <tr className="border-b border-[#DCE5E6] bg-[#F5F8F8]/90 text-xs font-semibold text-[#3D515C] dark:border-white/10 dark:bg-[#070F16]/80 dark:text-slate-300">
              <th className="w-10 px-3 py-3 text-center">Cmp</th>
              <th className="w-12 px-2 py-3" aria-sort={ariaSort('rank')}>
                <button
                  type="button"
                  onClick={() => handleSort('rank')}
                  className="inline-flex items-center gap-1 hover:text-[#0F172A] dark:hover:text-white"
                >
                  # {sortIcon('rank')}
                </button>
              </th>
              <th className="px-3 py-3" aria-sort={ariaSort('name')}>
                <button
                  type="button"
                  onClick={() => handleSort('name')}
                  className="inline-flex items-center gap-1 hover:text-[#0F172A] dark:hover:text-white"
                >
                  Benchmark &amp; steward {sortIcon('name')}
                </button>
              </th>
              <th className="px-3 py-3" aria-sort={ariaSort('task')}>
                <button
                  type="button"
                  onClick={() => handleSort('task')}
                  className="inline-flex items-center gap-1 hover:text-[#0F172A] dark:hover:text-white"
                >
                  Task tier {sortIcon('task')}
                </button>
              </th>
              <th className="px-3 py-3" aria-sort={ariaSort('modality')}>
                <button
                  type="button"
                  onClick={() => handleSort('modality')}
                  className="inline-flex items-center gap-1 hover:text-[#0F172A] dark:hover:text-white"
                >
                  Modality {sortIcon('modality')}
                </button>
              </th>
              <th className="px-3 py-3" aria-sort={ariaSort('composite')}>
                <button
                  type="button"
                  data-testid="sort-composite"
                  onClick={() => handleSort('composite')}
                  className="inline-flex items-center gap-1 hover:text-[#0F172A] dark:hover:text-white"
                >
                  Index score {sortIcon('composite')}
                </button>
              </th>
              {stability && (
                <th className="px-3 py-3" aria-sort={ariaSort('stability')}>
                  <button
                    type="button"
                    data-testid="sort-stability"
                    onClick={() => handleSort('stability')}
                    title="Dirichlet Tier Stability % across 1,000 weight perturbations (5th-95th score band)"
                    className="inline-flex items-center gap-1 hover:text-[#0F172A] dark:hover:text-white"
                  >
                    Tier stability {sortIcon('stability')}
                  </button>
                </th>
              )}
              <th className="px-3 py-3">Integrity vector (P · O · F · G · S · Sc)</th>
              <th className="px-3 py-3">Warnings</th>
              <th className="px-3 py-3 text-right">Dossier</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#DCE5E6]/75 dark:divide-white/8">
            {filtered.map((b) => {
              const activeMetric = activeMetricsBySlug.get(b.slug);
              const effScore = activeMetric?.effective_score ?? b.computed.effective_score;
              const activeTier = activeMetric?.tier ?? b.computed.tier;
              const activeRank = activeMetric?.rank ?? b.computed.rank;
              const st = TIER_STYLES[activeTier];
              const stabRow = stabilityBySlug.get(b.slug);
              const isChecked = compareSlugs.includes(b.slug);
              const disableCheck = !isChecked && compareSlugs.length >= 5;

              return (
                <tr
                  key={b.slug}
                  data-testid="matrix-row"
                  data-slug={b.slug}
                  className="transition-colors hover:bg-[#F5F8F8] dark:hover:bg-white/[0.03]"
                >
                  <td className="px-2 py-2 text-center">
                    <label className="inline-flex min-h-[44px] sm:min-h-[32px] cursor-pointer items-center justify-center px-2">
                      <input
                        type="checkbox"
                        data-testid="compare-checkbox"
                        checked={isChecked}
                        disabled={disableCheck}
                        aria-label={`Select ${b.name} for comparison`}
                        onChange={() =>
                          setCompareSlugs((prev) =>
                            prev.includes(b.slug)
                              ? prev.filter((s) => s !== b.slug)
                              : prev.length < 5
                                ? [...prev, b.slug]
                                : prev,
                          )
                        }
                        className="h-4 w-4 cursor-pointer rounded accent-[#0D9488] disabled:cursor-not-allowed disabled:opacity-40"
                      />
                    </label>
                  </td>
                  <td className="tnum px-2 py-3.5 font-semibold text-[#64748B] dark:text-slate-400">
                    {String(activeRank).padStart(2, '0')}
                  </td>
                  <td className="px-3 py-3.5">
                    <div className="flex items-center gap-1.5">
                      <a
                        href={`/benchmarks/${b.slug}/`}
                        className="inline-flex min-h-[36px] items-center text-sm font-semibold text-[#0F172A] transition-colors hover:text-[#0D9488] sm:min-h-0 dark:text-white dark:hover:text-teal-300"
                      >
                        {b.name}
                      </a>
                      {SHOW_DRAFTS && b.verification_status === 'needs_verification' && (
                        <span
                          className="inline-block h-2 w-2 rounded-full bg-[#D97706]"
                          title="Unverified Draft — pending human clinical sign-off"
                        />
                      )}
                    </div>
                    <div className="mt-0.5 text-[11px] text-[#64748B] dark:text-slate-400">
                      {b.steward} · {b.release_year} ·{' '}
                      <button
                        type="button"
                        onClick={() => setAccesses((prev) => toggleInList(prev, b.access))}
                        title={`Filter by Access: ${b.access}`}
                        className="font-medium text-[#334155] underline-offset-2 hover:text-[#0D9488] hover:underline dark:text-slate-300 dark:hover:text-teal-300"
                      >
                        {b.access}
                      </button>
                    </div>
                  </td>
                  <td className="px-3 py-3.5">
                    <button
                      type="button"
                      onClick={() => setTasks((prev) => toggleInList(prev, b.clinical_task_tier))}
                      title={`Filter by Task tier: ${b.clinical_task_tier}`}
                      className="text-left text-[#475569] underline-offset-2 hover:text-[#0D9488] hover:underline dark:text-slate-300 dark:hover:text-teal-300"
                    >
                      {b.clinical_task_tier}
                    </button>
                  </td>
                  <td className="px-3 py-3.5">
                    <button
                      type="button"
                      onClick={() => setModalities((prev) => toggleInList(prev, b.modality))}
                      title={`Filter by Modality: ${b.modality}`}
                      className="rounded-md bg-[#F1F5F9] px-2 py-0.5 text-[11px] font-medium text-[#334155] transition-colors hover:bg-[#E2E8F0] dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
                    >
                      {b.modality}
                    </button>
                  </td>
                  <td className="px-3 py-3.5">
                    <a
                      href={`/benchmarks/${b.slug}/`}
                      className={`tnum inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg border px-2.5 py-1 text-xs font-bold no-underline transition-opacity hover:opacity-85 ${st.bg} ${st.fg} ${st.border}`}
                    >
                      {effScore.toFixed(1)} · Tier {activeTier}
                    </a>
                  </td>
                  {stability && (
                    <td className="px-3 py-3.5">
                      {stabRow ? (
                        <div
                          className="space-y-0.5"
                          title={`Dirichlet stability (seed=42, n=1000): S ${(stabRow.tier_distribution.S * 100).toFixed(0)}%, A ${(stabRow.tier_distribution.A * 100).toFixed(0)}%, B ${(stabRow.tier_distribution.B * 100).toFixed(0)}%, C ${(stabRow.tier_distribution.C * 100).toFixed(0)}%, D ${(stabRow.tier_distribution.D * 100).toFixed(0)}%`}
                        >
                          <span
                            data-testid="tier-stability-badge"
                            className={`tnum inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-bold ${stabilityBadgeStyle(
                              stabRow.tier_stability_pct,
                            )}`}
                          >
                            {stabRow.tier_stability_pct.toFixed(1)}%
                          </span>
                          <div className="tnum text-xs text-[#5A6F7B] sm:text-[11px] dark:text-slate-400">
                            {stabRow.score_p05.toFixed(1)}–{stabRow.score_p95.toFixed(1)}
                          </div>
                        </div>
                      ) : (
                        <span className="text-[#94A3B8]">—</span>
                      )}
                    </td>
                  )}
                  <td className="px-3 py-3.5">
                    <a
                      href={`/benchmarks/${b.slug}/`}
                      className="grid w-[224px] grid-cols-6 gap-1.5 no-underline"
                      aria-label={`Open ${b.name} dossier — 6-axis integrity vector`}
                    >
                      {AXIS_META.map((ax) => {
                        const axisData = b.axes[ax.key];
                        const score = axisData.score;
                        const fillClass =
                          score >= 8
                            ? 'bg-emerald-500 dark:bg-emerald-400'
                            : score >= 6.5
                              ? 'bg-teal-500 dark:bg-teal-400'
                              : score >= 4
                                ? 'bg-amber-500 dark:bg-amber-400'
                                : 'bg-rose-500 dark:bg-rose-400';
                        return (
                          <div
                            key={ax.key}
                            title={`${ax.label}: ${score.toFixed(1)}/10 (${axisData.risk_level} risk)`}
                            className="space-y-1"
                          >
                            <div className="flex items-center justify-between text-xs sm:text-[11px] leading-none">
                              <span className="text-[#64748B] dark:text-slate-400">
                                {ax.short.slice(0, 2)}
                              </span>
                              <span className="tnum font-semibold text-[#0F172A] dark:text-slate-200">
                                {score.toFixed(score % 1 === 0 ? 0 : 1)}
                              </span>
                            </div>
                            <div className="h-2 w-full overflow-hidden rounded-sm bg-[#E2E8F0] dark:bg-slate-800">
                              <div
                                className={`h-full rounded-sm ${fillClass}`}
                                style={{ width: `${Math.max(8, score * 10)}%` }}
                              />
                            </div>
                          </div>
                        );
                      })}
                    </a>
                  </td>
                  <td className="px-3 py-3.5">
                    <div className="flex flex-wrap gap-1">
                      {b.computed.warning_chips.length === 0 ? (
                        <span className="text-[11px] text-[#94A3B8] dark:text-slate-500">—</span>
                      ) : (
                        b.computed.warning_chips.map((chip) => (
                          <a
                            key={chip}
                            href={chip === 'Saturated' || chip === 'Retired' ? '/graveyard/' : `/benchmarks/${b.slug}/`}
                            className={`rounded-full px-2 py-0.5 text-xs font-semibold no-underline transition-opacity hover:opacity-80 sm:text-[11px] ${
                              chip === 'Vetoed' || chip === 'Retired'
                                ? 'bg-[#FEF2F2] text-[#DC2626] dark:bg-rose-950/70 dark:text-rose-300'
                                : 'bg-[#FFFBEB] text-[#D97706] dark:bg-amber-950/70 dark:text-amber-300'
                            }`}
                          >
                            {chip}
                          </a>
                        ))
                      )}
                    </div>
                  </td>
                  <td className="px-3 py-3.5 text-right">
                    <a
                      href={`/benchmarks/${b.slug}/`}
                      className="inline-flex items-center gap-1 font-semibold text-[#0F766E] hover:underline dark:text-teal-300"
                    >
                      Dossier
                      <ExternalLink className="h-3 w-3" />
                    </a>
                  </td>
                </tr>
              );
            })}
            {filtered.length === 0 && (
              <tr>
                <td
                  colSpan={stability ? 10 : 9}
                  className="px-4 py-10 text-center text-sm text-[#475569] dark:text-slate-400"
                >
                  No benchmarks match the active filters.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {/* Sticky Compare Tray */}
      {compareEntries.length > 0 && (
        <div className="compare-tray fixed inset-x-0 bottom-4 z-30 mx-auto max-w-4xl px-4">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-white/15 bg-[#0F172A]/95 px-4 py-3 text-white shadow-2xl backdrop-blur-md dark:bg-[#020617]/95">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#5EEAD4]">
                <Scale className="h-4 w-4" />
                Compare ({compareEntries.length}/5)
              </span>
              {compareEntries.map((b) => (
                <span
                  key={b.slug}
                  className="inline-flex items-center gap-1 rounded-full border border-white/10 bg-white/10 px-2.5 py-0.5 text-xs"
                >
                  <a href={`/benchmarks/${b.slug}/`} className="text-white hover:text-[#5EEAD4] hover:underline">
                    {b.name}
                  </a>
                  <button
                    type="button"
                    onClick={() =>
                      setCompareSlugs((prev) => prev.filter((s) => s !== b.slug))
                    }
                    className="text-white/70 hover:text-white"
                    aria-label={`Remove ${b.name} from comparison`}
                  >
                    <X className="h-3 w-3" />
                  </button>
                </span>
              ))}
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setCompareSlugs([])}
                className="rounded-lg border border-white/20 px-3 py-1.5 text-xs font-medium text-white/80 transition-colors hover:bg-white/10"
              >
                Clear
              </button>
              <button
                type="button"
                data-testid="compare-open"
                onClick={() => setModalOpen(true)}
                className="rounded-lg bg-[#0D9488] px-3.5 py-1.5 text-xs font-semibold text-white transition-colors hover:bg-[#14B8A6]"
              >
                Compare ({compareEntries.length})
              </button>
            </div>
          </div>
        </div>
      )}

      {modalOpen && compareEntries.length > 0 && (
        <CompareModal benchmarks={compareEntries} onClose={() => setModalOpen(false)} />
      )}
    </section>
  );
}
