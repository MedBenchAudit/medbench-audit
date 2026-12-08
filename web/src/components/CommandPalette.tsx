import { useEffect, useMemo, useRef, useState } from 'react';
import Fuse from 'fuse.js';
import {
  ArrowRight,
  Compass,
  FileText,
  Filter,
  Moon,
  Search,
  Sun,
  X,
} from 'lucide-react';
import { TIER_STYLES } from '../lib/config';
import { useTheme } from '../lib/theme';
import type { AccessLevel, HealthStatus, Modality, TaskTier, Tier } from '../lib/types';

export interface PaletteBenchmarkItem {
  slug: string;
  name: string;
  full_name: string;
  steward: string;
  tier: Tier;
  effective_score: number;
  modality: Modality;
  clinical_task_tier: TaskTier;
  access: AccessLevel;
  health_status: HealthStatus;
  specialties: string[];
}

interface CommandPaletteProps {
  benchmarks: PaletteBenchmarkItem[];
}

interface PagefindSearchResult {
  id: string;
  data: () => Promise<{
    url?: string;
    excerpt?: string;
    meta?: { title?: string };
  }>;
}

interface PagefindModule {
  init?: () => Promise<void>;
  search: (q: string) => Promise<{ results: PagefindSearchResult[] }>;
}

interface PaletteEntry {
  id: string;
  group: 'Benchmarks' | 'Full-Text Search (Pagefind)' | 'Quick Filters' | 'Navigation' | 'Preferences';
  title: string;
  subtitle: string;
  href?: string;
  tier?: Tier;
  score?: number;
  action?: () => void;
}

export const OPEN_CMDK_EVENT = 'medbench-open-cmdk';

export default function CommandPalette({ benchmarks }: CommandPaletteProps) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [activeIndex, setActiveIndex] = useState(0);
  const [pagefindItems, setPagefindItems] = useState<PaletteEntry[]>([]);
  const pagefindRef = useRef<PagefindModule | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const { isDark, toggleTheme } = useTheme();

  useEffect(() => {
    const onKeyDown = (ev: KeyboardEvent) => {
      const target = ev.target as HTMLElement | null;
      const inEditable =
        target &&
        (target.tagName === 'INPUT' ||
          target.tagName === 'TEXTAREA' ||
          target.tagName === 'SELECT' ||
          target.isContentEditable);

      if ((ev.metaKey || ev.ctrlKey) && ev.key.toLowerCase() === 'k') {
        ev.preventDefault();
        setOpen((prev) => !prev);
      } else if (!open && !inEditable && ev.key === '/' && !ev.metaKey && !ev.ctrlKey && !ev.altKey) {
        ev.preventDefault();
        setOpen(true);
      } else if (ev.key === 'Escape' && open) {
        ev.preventDefault();
        setOpen(false);
      }
    };
    const onOpenEvent = () => setOpen(true);

    window.addEventListener('keydown', onKeyDown);
    window.addEventListener(OPEN_CMDK_EVENT, onOpenEvent);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      window.removeEventListener(OPEN_CMDK_EVENT, onOpenEvent);
    };
  }, [open]);

  useEffect(() => {
    if (open) {
      setQuery('');
      setPagefindItems([]);
      setActiveIndex(0);
      window.setTimeout(() => inputRef.current?.focus(), 20);
    }
  }, [open]);

  useEffect(() => {
    const q = query.trim();
    if (!open || q.length < 2) {
      setPagefindItems([]);
      return;
    }

    let cancelled = false;
    const timer = window.setTimeout(async () => {
      try {
        if (!pagefindRef.current) {
          const pfPath = '/pagefind/pagefind.js';
          const mod = (await import(/* @vite-ignore */ pfPath)) as PagefindModule;
          if (mod.init) await mod.init();
          pagefindRef.current = mod;
        }
        const res = await pagefindRef.current.search(q);
        const top = await Promise.all(res.results.slice(0, 6).map((item) => item.data()));
        if (cancelled) return;
        const mapped: PaletteEntry[] = top
          .filter((d) => Boolean(d.url))
          .map((d, idx) => ({
            id: `pf-${idx}-${d.url}`,
            group: 'Full-Text Search (Pagefind)',
            title: d.meta?.title || d.url || 'Search result',
            subtitle: (d.excerpt ?? '').replace(/<[^>]+>/g, '').slice(0, 120) || d.url || '',
            href: d.url,
          }));
        setPagefindItems(mapped);
      } catch {
        if (!cancelled) setPagefindItems([]);
      }
    }, 150);

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [open, query]);

  const fuse = useMemo(
    () =>
      new Fuse(benchmarks, {
        threshold: 0.35,
        keys: ['name', 'full_name', 'slug', 'steward', 'specialties', 'modality', 'clinical_task_tier'],
      }),
    [benchmarks],
  );

  const entries = useMemo<PaletteEntry[]>(() => {
    const q = query.trim();
    const matchedBenchmarks = q ? fuse.search(q).map((r) => r.item) : benchmarks.slice(0, 6);

    const benchItems: PaletteEntry[] = matchedBenchmarks.slice(0, 8).map((b) => ({
      id: `bench-${b.slug}`,
      group: 'Benchmarks',
      title: b.name,
      subtitle: `${b.steward} · ${b.modality} · ${b.access}`,
      href: `/benchmarks/${b.slug}/`,
      tier: b.tier,
      score: b.effective_score,
    }));

    const navItems: PaletteEntry[] = [
      {
        id: 'nav-home',
        group: 'Navigation',
        title: 'Observatory Overview',
        subtitle: 'Clinical True Index v2 & Master Integrity Matrix',
        href: '/observatory/',
      },
      {
        id: 'nav-compare',
        group: 'Navigation',
        title: 'Enterprise Model Compare & Pareto Frontier',
        subtitle: 'Head-to-head quality vs. API cost, HIPAA BAA & coverage heatmap',
        href: '/compare/',
      },
      {
        id: 'nav-disputes',
        group: 'Navigation',
        title: 'Public Audit Dispute Ledger',
        subtitle: 'Primary-evidence challenges, verdicts & governance workflow',
        href: '/disputes/',
      },
      {
        id: 'nav-picker',
        group: 'Navigation',
        title: 'Clinical Benchmark Suite Picker',
        subtitle: 'Assemble a tailored 3 to 5 benchmark evaluation suite',
        href: '/picker/',
      },
      {
        id: 'nav-graveyard',
        group: 'Navigation',
        title: 'Benchmark Graveyard & Saturation Clock',
        subtitle: 'Saturation timelines and retired/vetoed exam benchmarks',
        href: '/graveyard/',
      },
      {
        id: 'nav-methodology',
        group: 'Navigation',
        title: 'Methodology & Governance',
        subtitle: '6-axis rubric weights, veto caps, and True Index math',
        href: '/methodology/',
      },
      {
        id: 'nav-api',
        group: 'Navigation',
        title: 'API & Open Data Explorer',
        subtitle: 'Interactive JSON v1 inspector, CSV/BibTeX exports & SVG badges (/api/)',
        href: '/api/',
      },
      {
        id: 'nav-api-raw',
        group: 'Navigation',
        title: 'Raw JSON API Manifest',
        subtitle: 'Direct machine-readable endpoint directory (/api/v1/index.json)',
        href: '/api/v1/index.json',
      },
    ];

    const filterItems: PaletteEntry[] = [
      {
        id: 'filter-sa',
        group: 'Quick Filters',
        title: 'Filter: Tier S & A Benchmarks',
        subtitle: 'Jump to highest-integrity active clinical benchmarks',
        href: '/observatory/?tier=S,A',
      },
      {
        id: 'filter-private',
        group: 'Quick Filters',
        title: 'Filter: Private & Gated Suites',
        subtitle: 'Leak-resistant held-out and credentialed benchmarks',
        href: '/observatory/?access=Private,Gated',
      },
      {
        id: 'filter-saturated',
        group: 'Quick Filters',
        title: 'Filter: Saturated Legacy Exams',
        subtitle: 'Inspect saturated exam anchors excluded from Clean Pool',
        href: '/observatory/?health=SATURATED',
      },
      {
        id: 'filter-agentic',
        group: 'Quick Filters',
        title: 'Filter: Agentic Clinical Suites',
        subtitle: 'Interactive multi-turn clinical agent evaluations',
        href: '/observatory/?modality=Agentic',
      },
    ];

    const prefItems: PaletteEntry[] = [
      {
        id: 'pref-theme',
        group: 'Preferences',
        title: isDark ? 'Switch to Crisp Light Mode' : 'Switch to Obsidian Dark Mode',
        subtitle: 'Toggle observatory canvas and live ECharts color palette',
        action: () => {
          toggleTheme();
          setOpen(false);
        },
      },
    ];

    const filterStatic = (list: PaletteEntry[]) => {
      if (!q) return list;
      const lower = q.toLowerCase();
      return list.filter(
        (it) =>
          it.title.toLowerCase().includes(lower) || it.subtitle.toLowerCase().includes(lower),
      );
    };

    return [
      ...benchItems,
      ...pagefindItems,
      ...filterStatic(filterItems),
      ...filterStatic(navItems),
      ...filterStatic(prefItems),
    ];
  }, [benchmarks, fuse, query, pagefindItems, isDark, toggleTheme]);

  useEffect(() => {
    setActiveIndex(0);
  }, [query]);

  const executeEntry = (entry: PaletteEntry | undefined) => {
    if (!entry) return;
    if (entry.action) {
      entry.action();
      return;
    }
    if (entry.href) {
      setOpen(false);
      window.location.assign(entry.href);
    }
  };

  if (!open) return null;

  const grouped: Array<{ group: PaletteEntry['group']; items: Array<{ entry: PaletteEntry; idx: number }> }> = [];
  const byGroup = new Map<PaletteEntry['group'], Array<{ entry: PaletteEntry; idx: number }>>();
  entries.forEach((entry, idx) => {
    const arr = byGroup.get(entry.group) ?? [];
    arr.push({ entry, idx });
    byGroup.set(entry.group, arr);
  });
  for (const g of [
    'Benchmarks',
    'Full-Text Search (Pagefind)',
    'Quick Filters',
    'Navigation',
    'Preferences',
  ] as const) {
    const list = byGroup.get(g);
    if (list && list.length > 0) grouped.push({ group: g, items: list });
  }

  return (
    <div
      data-testid="command-palette"
      className="fixed inset-0 z-50 flex items-start justify-center overscroll-contain bg-[#08131A]/45 px-4 pt-[12vh] backdrop-blur-md dark:bg-black/70"
      onClick={(ev) => {
        if (ev.target === ev.currentTarget) setOpen(false);
      }}
    >
      <div
        role="region"
        aria-label="Command palette"
        className="w-full max-w-xl overflow-hidden rounded-2xl border border-[#DCE5E6] bg-white/95 shadow-2xl backdrop-blur-xl dark:border-white/15 dark:bg-[#0C1620]/95"
      >
        <div className="flex items-center gap-3 border-b border-[#DCE5E6] px-4 py-3 dark:border-white/10">
          <Search className="h-4 w-4 shrink-0 text-[#5A6F7B] dark:text-slate-400" />
          <input
            ref={inputRef}
            type="text"
            role="combobox"
            aria-expanded="true"
            aria-controls="cmdk-listbox"
            aria-label="Search benchmarks, pages, or filters"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'ArrowDown') {
                e.preventDefault();
                setActiveIndex((prev) => (entries.length ? (prev + 1) % entries.length : 0));
              } else if (e.key === 'ArrowUp') {
                e.preventDefault();
                setActiveIndex((prev) =>
                  entries.length ? (prev - 1 + entries.length) % entries.length : 0,
                );
              } else if (e.key === 'Enter') {
                e.preventDefault();
                executeEntry(entries[activeIndex]);
              }
            }}
            placeholder="Jump to a benchmark dossier, filter, or page…"
            className="w-full bg-transparent text-sm text-[#08131A] placeholder:text-[#5A6F7B] focus:outline-none dark:text-slate-100 dark:placeholder:text-slate-500"
          />
          <button
            type="button"
            onClick={() => setOpen(false)}
            aria-label="Close command palette"
            className="tactile rounded-md p-1 text-[#5A6F7B] hover:bg-[#EBF1F2] hover:text-[#08131A] dark:text-slate-400 dark:hover:bg-[#132230] dark:hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div id="cmdk-listbox" role="listbox" className="max-h-[58vh] overscroll-contain overflow-y-auto p-2">
          {grouped.length === 0 ? (
            <div className="px-4 py-10 text-center text-xs text-[#64748B] dark:text-slate-400">
              No matching benchmarks or commands for &ldquo;{query}&rdquo;.
            </div>
          ) : (
            grouped.map(({ group, items }) => (
              <div key={group} className="mb-2 last:mb-0">
                <div className="px-2.5 py-1.5 text-[11px] font-semibold text-[#64748B] dark:text-slate-400">
                  {group}
                </div>
                <div className="space-y-0.5">
                  {items.map(({ entry, idx }) => {
                    const selected = idx === activeIndex;
                    const tierStyle = entry.tier ? TIER_STYLES[entry.tier] : null;
                    return (
                      <button
                        key={entry.id}
                        type="button"
                        role="option"
                        aria-selected={selected}
                        onMouseEnter={() => setActiveIndex(idx)}
                        onClick={() => executeEntry(entry)}
                        className={`flex w-full items-center justify-between gap-3 rounded-xl px-3 py-2 text-left transition-colors ${
                          selected
                            ? 'bg-[#F0FDFA] text-[#0F172A] dark:bg-teal-950/60 dark:text-white'
                            : 'text-[#334155] hover:bg-[#F8FAFC] dark:text-slate-300 dark:hover:bg-slate-800/70'
                        }`}
                      >
                        <div className="flex min-w-0 items-center gap-2.5">
                          <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-[#E2E8F0] bg-white text-[#475569] dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300">
                            {entry.group === 'Benchmarks' ? (
                              <FileText className="h-3.5 w-3.5 text-[#0D9488] dark:text-teal-400" />
                            ) : entry.group === 'Quick Filters' ? (
                              <Filter className="h-3.5 w-3.5 text-[#0D9488] dark:text-teal-400" />
                            ) : entry.group === 'Preferences' ? (
                              isDark ? (
                                <Sun className="h-3.5 w-3.5 text-amber-400" />
                              ) : (
                                <Moon className="h-3.5 w-3.5 text-[#475569]" />
                              )
                            ) : (
                              <Compass className="h-3.5 w-3.5 text-[#475569] dark:text-slate-400" />
                            )}
                          </span>
                          <div className="min-w-0">
                            <div className="truncate text-xs font-semibold">{entry.title}</div>
                            <div className="truncate text-[11px] text-[#64748B] dark:text-slate-400">
                              {entry.subtitle}
                            </div>
                          </div>
                        </div>

                        <div className="flex shrink-0 items-center gap-2">
                          {tierStyle && entry.score !== undefined && entry.tier && (
                            <span
                              className={`tnum rounded-md border px-1.5 py-0.5 text-[11px] font-bold ${tierStyle.bg} ${tierStyle.fg} ${tierStyle.border}`}
                            >
                              {entry.score.toFixed(1)} · {entry.tier}
                            </span>
                          )}
                          <ArrowRight
                            className={`h-3.5 w-3.5 transition-opacity ${
                              selected
                                ? 'text-[#0D9488] opacity-100 dark:text-teal-400'
                                : 'opacity-0'
                            }`}
                          />
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>
            ))
          )}
        </div>

        <div className="flex items-center justify-between border-t border-[#E2E8F0] bg-[#F8FAFC] px-4 py-2 text-[11px] text-[#64748B] dark:border-slate-800 dark:bg-slate-900/70 dark:text-slate-400">
          <span>↑↓ Navigate · ↵ Open · Esc Close</span>
          <span className="tnum">{benchmarks.length} active dossiers indexed</span>
        </div>
      </div>
    </div>
  );
}
