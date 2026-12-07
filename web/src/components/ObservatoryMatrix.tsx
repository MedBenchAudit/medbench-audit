import { useEffect, useMemo, useState } from 'react';
import Fuse from 'fuse.js';
import { ArrowDown, ArrowUp, ArrowUpDown, ExternalLink, Scale, Search, X } from 'lucide-react';
import { AXIS_META, SHOW_DRAFTS, TIER_STYLES } from '../lib/config';
import { readParams, writeParams } from '../lib/urlState';
import type {
  AccessLevel,
  BenchmarkEntry,
  HealthStatus,
  Modality,
  TaskTier,
  Tier,
} from '../lib/types';
import CompareModal from './CompareModal';

interface ObservatoryMatrixProps {
  benchmarks: BenchmarkEntry[];
}

type SortField = 'rank' | 'name' | 'task' | 'modality' | 'composite';
type SortDir = 'asc' | 'desc';

const ALL_TIERS: Tier[] = ['S', 'A', 'B', 'C', 'D'];
const ALL_TASKS: TaskTier[] = ['Document/Communicate', 'Detect/Interpret', 'Act/Coordinate'];
const ALL_MODALITIES: Modality[] = ['Text', 'Multimodal', 'Agentic'];
const ALL_ACCESS: AccessLevel[] = ['Private', 'Gated', 'Open'];
const ALL_HEALTH: HealthStatus[] = ['ACTIVE', 'SATURATED', 'RETIRED'];

function toggleInList<T>(list: T[], item: T): T[] {
  return list.includes(item) ? list.filter((x) => x !== item) : [...list, item];
}

export default function ObservatoryMatrix({ benchmarks }: ObservatoryMatrixProps) {
  const [query, setQuery] = useState('');
  const [tiers, setTiers] = useState<Tier[]>([]);
  const [tasks, setTasks] = useState<TaskTier[]>([]);
  const [modalities, setModalities] = useState<Modality[]>([]);
  const [accesses, setAccesses] = useState<AccessLevel[]>([]);
  const [healths, setHealths] = useState<HealthStatus[]>([]);
  const [verifiedOnly, setVerifiedOnly] = useState(false);
  const [sortField, setSortField] = useState<SortField>('composite');
  const [sortDir, setSortDir] = useState<SortDir>('desc');
  const [compareSlugs, setCompareSlugs] = useState<string[]>([]);
  const [modalOpen, setModalOpen] = useState(false);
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
    if (p.get('verified') === '1') setVerifiedOnly(true);
    const sf = p.get('sort') as SortField | null;
    if (sf && ['rank', 'name', 'task', 'modality', 'composite'].includes(sf)) setSortField(sf);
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
        verified: verifiedOnly ? '1' : null,
        sort: sortField,
        dir: sortDir,
        compare: compareSlugs.length ? compareSlugs.join(',') : null,
      },
      { sort: 'composite', dir: 'desc' },
    );
  }, [
    hydrated,
    query,
    tiers,
    tasks,
    modalities,
    accesses,
    healths,
    verifiedOnly,
    sortField,
    sortDir,
    compareSlugs,
  ]);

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
      if (tiers.length && !tiers.includes(b.computed.tier)) return false;
      if (tasks.length && !tasks.includes(b.clinical_task_tier)) return false;
      if (modalities.length && !modalities.includes(b.modality)) return false;
      if (accesses.length && !accesses.includes(b.access)) return false;
      if (healths.length && !healths.includes(b.computed.health_status)) return false;
      if (verifiedOnly && b.verification_status !== 'verified') return false;
      return true;
    });

    const mult = sortDir === 'asc' ? 1 : -1;
    return [...out].sort((a, b) => {
      if (sortField === 'rank') return (a.computed.rank - b.computed.rank) * mult;
      if (sortField === 'name') return a.name.localeCompare(b.name) * mult;
      if (sortField === 'task') return a.clinical_task_tier.localeCompare(b.clinical_task_tier) * mult;
      if (sortField === 'modality') return a.modality.localeCompare(b.modality) * mult;
      const diff = a.computed.effective_score - b.computed.effective_score;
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
    verifiedOnly,
    sortField,
    sortDir,
  ]);

  const handleSort = (field: SortField) => {
    if (sortField === field) {
      setSortDir((prev) => (prev === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortField(field);
      setSortDir(field === 'composite' ? 'desc' : 'asc');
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
            Audited across 6 methodological axes with hard veto caps for public leakage and broken grading.
          </p>
        </div>
        <p className="tnum text-xs font-medium text-[#3D515C] dark:text-slate-400">
          Showing <span className="font-bold text-[#08131A] dark:text-white">{filtered.length}</span> of{' '}
          {benchmarks.length} benchmarks
        </p>
      </div>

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

          <label className="inline-flex cursor-pointer items-center gap-2 rounded-xl border border-[#DCE5E6] bg-white px-3 py-2 text-xs font-medium text-[#08131A] dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-200">
            <input
              type="checkbox"
              checked={verifiedOnly}
              onChange={(e) => setVerifiedOnly(e.target.checked)}
              className="accent-[#0A8A7E] dark:accent-[#2EE6C5]"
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
          <div className="flex flex-wrap items-center gap-1">
            <span className="font-semibold text-[#475569] dark:text-slate-400">Tier:</span>
            {ALL_TIERS.map((t) => {
              const active = tiers.includes(t);
              return (
                <button
                  key={t}
                  type="button"
                  onClick={() => setTiers((prev) => toggleInList(prev, t))}
                  className={`rounded-full border px-2.5 py-0.5 font-semibold transition-colors ${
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
                className={`rounded-full border px-2.5 py-0.5 font-medium transition-colors ${chipClass(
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
                className={`rounded-full border px-2.5 py-0.5 font-medium transition-colors ${chipClass(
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
                className={`rounded-full border px-2.5 py-0.5 font-medium transition-colors ${chipClass(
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
                className={`rounded-full border px-2.5 py-0.5 font-medium transition-colors ${chipClass(
                  healths.includes(h),
                )}`}
              >
                {h}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Table */}
      <div className="glass-card overflow-x-auto rounded-2xl">
        <table className="w-full min-w-[1080px] border-collapse text-left text-xs">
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
              <th className="px-3 py-3">Integrity vector (P · O · F · G · S · Sc)</th>
              <th className="px-3 py-3">Warnings</th>
              <th className="px-3 py-3 text-right">Dossier</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#DCE5E6]/75 dark:divide-white/8">
            {filtered.map((b) => {
              const st = TIER_STYLES[b.computed.tier];
              const isChecked = compareSlugs.includes(b.slug);
              const disableCheck = !isChecked && compareSlugs.length >= 5;

              return (
                <tr
                  key={b.slug}
                  data-testid="matrix-row"
                  data-slug={b.slug}
                  className="transition-colors hover:bg-[#F5F8F8] dark:hover:bg-white/[0.03]"
                >
                  <td className="px-3 py-3.5 text-center">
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
                  </td>
                  <td className="tnum px-2 py-3.5 font-semibold text-[#64748B] dark:text-slate-400">
                    {String(b.computed.rank).padStart(2, '0')}
                  </td>
                  <td className="px-3 py-3.5">
                    <div className="flex items-center gap-1.5">
                      <a
                        href={`/benchmarks/${b.slug}/`}
                        className="text-sm font-semibold text-[#0F172A] transition-colors hover:text-[#0D9488] dark:text-white dark:hover:text-teal-300"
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
                      {b.computed.effective_score.toFixed(1)} · Tier {b.computed.tier}
                    </a>
                  </td>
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
                            <div className="flex items-center justify-between text-[10px] leading-none">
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
                            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold no-underline transition-opacity hover:opacity-80 ${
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
                  colSpan={9}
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
