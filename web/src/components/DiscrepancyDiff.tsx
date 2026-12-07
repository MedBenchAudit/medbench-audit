import { SHOW_DRAFTS } from '../lib/config';
import type { DiscrepancyEntry } from '../lib/types';

interface DiscrepancyDiffProps {
  discrepancies: DiscrepancyEntry[];
  modelNames: Record<string, string>;
}

export default function DiscrepancyDiff({ discrepancies, modelNames }: DiscrepancyDiffProps) {
  if (discrepancies.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-[#CBD5E1] bg-white/70 p-5 text-xs text-[#475569] dark:border-slate-700 dark:bg-slate-900/50 dark:text-slate-400">
        No vendor-vs-independent harness discrepancies logged for this benchmark yet.
      </div>
    );
  }

  return (
    <div className="grid gap-4 md:grid-cols-2">
      {discrepancies.map((d) => {
        const highDelta = Math.abs(d.delta_pp) >= 5.0;
        return (
          <div key={d.id} className="glass-card rounded-2xl p-4 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="font-bold text-[#0F172A] dark:text-white">
                {modelNames[d.model_id] ?? d.model_id}
              </div>
              <div className="flex items-center gap-1.5">
                <span
                  className={`tnum rounded-full px-2.5 py-0.5 font-bold ${
                    highDelta
                      ? 'bg-[#FEF2F2] text-[#DC2626] dark:bg-rose-950/70 dark:text-rose-300'
                      : 'bg-[#FFFBEB] text-[#D97706] dark:bg-amber-950/70 dark:text-amber-300'
                  }`}
                >
                  {d.delta_pp >= 0 ? '+' : ''}
                  {d.delta_pp.toFixed(1)}pp gap
                </span>
                {SHOW_DRAFTS && d.verification_status === 'needs_verification' && (
                  <span className="rounded bg-[#FFFBEB] px-1.5 py-0.5 text-[10px] font-medium text-[#D97706] dark:bg-amber-950/60 dark:text-amber-300">
                    Draft
                  </span>
                )}
              </div>
            </div>

            <div className="mt-3 space-y-2">
              <div>
                <div className="flex justify-between text-[11px]">
                  <span className="text-[#475569] dark:text-slate-400">Vendor Self-Report</span>
                  <span className="tnum font-bold text-[#0F172A] dark:text-white">
                    {d.vendor_score.toFixed(1)}%
                  </span>
                </div>
                <div className="mt-1 h-2 w-full overflow-hidden rounded-full bg-[#F1F5F9] dark:bg-slate-800">
                  <div
                    className="h-full rounded-full bg-[#D97706] dark:bg-amber-400"
                    style={{ width: `${Math.min(100, d.vendor_score)}%` }}
                  />
                </div>
              </div>

              <div>
                <div className="flex justify-between text-[11px]">
                  <span className="text-[#475569] dark:text-slate-400">
                    Independent Audit ({d.independent_harness})
                  </span>
                  <span className="tnum font-bold text-[#0F766E] dark:text-teal-300">
                    {d.independent_score.toFixed(1)}%
                  </span>
                </div>
                <div className="mt-1 h-2 w-full overflow-hidden rounded-full bg-[#F1F5F9] dark:bg-slate-800">
                  <div
                    className="h-full rounded-full bg-[#0D9488] dark:bg-teal-400"
                    style={{ width: `${Math.min(100, d.independent_score)}%` }}
                  />
                </div>
              </div>
            </div>

            <p className="mt-3 leading-relaxed text-[#475569] dark:text-slate-400">
              {d.scaffold_notes}
            </p>
            <p className="tnum mt-2 text-[10px] text-[#94A3B8] dark:text-slate-500">
              Logged {d.date}
            </p>
          </div>
        );
      })}
    </div>
  );
}
