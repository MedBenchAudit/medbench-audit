import { useEffect, useState } from 'react';

interface ViewStats {
  label: string;
  n_models: number;
  n_tracked_models?: number;
  n_benchmarks: number;
  observed_pairs: number;
  total_cells: number;
  density_pct: number;
  imputation_used: boolean;
  scope_note?: string;
  diagnostics: {
    is_connected: boolean;
    fiedler_lambda2: number;
    min_vertex_cut: number;
    node_count: number;
    edge_count: number;
  };
}

interface CleanCorePayload {
  schema_version: string;
  tracked_active_frame?: {
    label: string;
    n_models: number;
    n_active_benchmarks: number;
    n_benchmarks: number;
    observed_pairs: number;
    total_cells: number;
    density_pct: number;
  };
  global_archive: ViewStats;
  frontier_clean_core: ViewStats;
}

export default function CleanCoreToggle() {
  const [data, setData] = useState<CleanCorePayload | null>(null);
  const [view, setView] = useState<'core' | 'global'>('core');

  useEffect(() => {
    fetch('/api/v3/clean_core.json')
      .then((r) => (r.ok ? r.json() : null))
      .then((j) => setData(j))
      .catch(() => {});
  }, []);

  if (!data) return null;
  const active = view === 'core' ? data.frontier_clean_core : data.global_archive;

  return (
    <section
      data-testid="dual-view-toggle"
      className="bento-card flex flex-col gap-3 rounded-2xl p-4 sm:flex-row sm:items-center sm:justify-between sm:p-5"
    >
      <div className="min-w-0 space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-bold uppercase tracking-wider text-[#076E64] dark:text-[#2EE6C5]">
            Dual-View Matrix
          </span>
          <span className="rounded-md bg-[#EBF1F2] px-2 py-0.5 font-mono text-[11px] font-semibold text-[#3D515C] dark:bg-[#132230] dark:text-slate-300">
            Zero imputation
          </span>
        </div>
        <p className="tnum text-xs text-[#3D515C] sm:text-sm dark:text-slate-300">
          <strong>{active.label}:</strong> {active.n_models} models × {active.n_benchmarks} benchmarks ·{' '}
          {active.observed_pairs}/{active.total_cells} observed ({active.density_pct.toFixed(1)}% dense) ·{' '}
          <span className="font-mono">
            cut={active.diagnostics.min_vertex_cut} · λ₂={active.diagnostics.fiedler_lambda2.toFixed(4)}
          </span>
        </p>
        {data.tracked_active_frame && (
          <p className="tnum text-[11px] text-[#5A6F7B] dark:text-slate-400">
            Tracked Active Frame: {data.tracked_active_frame.n_models} models ×{' '}
            {data.tracked_active_frame.n_benchmarks} scored ({data.tracked_active_frame.n_active_benchmarks}{' '}
            active) · {data.tracked_active_frame.observed_pairs}/{data.tracked_active_frame.total_cells} (
            {data.tracked_active_frame.density_pct.toFixed(1)}% dense)
            {active.scope_note ? ` · ${active.scope_note}` : ''}
          </p>
        )}
      </div>
      <div className="inline-flex shrink-0 rounded-xl border border-[#DCE5E6] bg-[#F4F8F8] p-1 dark:border-slate-700 dark:bg-[#0B151E]">
        <button
          type="button"
          onClick={() => setView('core')}
          className={`min-h-[36px] rounded-lg px-3 text-xs font-bold transition-colors ${
            view === 'core'
              ? 'bg-[#0A8A7E] text-white dark:bg-[#2EE6C5] dark:text-[#061319]'
              : 'text-[#3D515C] hover:text-[#08131A] dark:text-slate-300 dark:hover:text-white'
          }`}
        >
          Frontier Clean Core
        </button>
        <button
          type="button"
          onClick={() => setView('global')}
          className={`min-h-[36px] rounded-lg px-3 text-xs font-bold transition-colors ${
            view === 'global'
              ? 'bg-[#0A8A7E] text-white dark:bg-[#2EE6C5] dark:text-[#061319]'
              : 'text-[#3D515C] hover:text-[#08131A] dark:text-slate-300 dark:hover:text-white'
          }`}
        >
          Global Archive
        </button>
      </div>
    </section>
  );
}
