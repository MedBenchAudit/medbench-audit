import { AXIS_META } from '../lib/config';
import type { Axes, RiskLevel } from '../lib/types';

interface RiskOfBiasTableProps {
  axes: Axes;
}

const RISK_STYLE: Record<RiskLevel, { dot: string; label: string; badge: string }> = {
  low: {
    dot: 'bg-emerald-500',
    label: 'Low Risk',
    badge: 'bg-[#ECFDF5] text-[#059669] dark:bg-emerald-950/60 dark:text-emerald-300',
  },
  moderate: {
    dot: 'bg-amber-500',
    label: 'Moderate',
    badge: 'bg-[#FFFBEB] text-[#D97706] dark:bg-amber-950/60 dark:text-amber-300',
  },
  high: {
    dot: 'bg-rose-500',
    label: 'High Risk',
    badge: 'bg-[#FEF2F2] text-[#DC2626] dark:bg-rose-950/60 dark:text-rose-300',
  },
};

function hostnameFor(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '');
  } catch {
    return url;
  }
}

export default function RiskOfBiasTable({ axes }: RiskOfBiasTableProps) {
  return (
    <div className="glass-card overflow-hidden rounded-2xl">
      <div className="border-b border-[#E2E8F0] bg-[#F8FAFC]/80 px-4 py-2.5 dark:border-slate-800 dark:bg-slate-900/60">
        <h3 className="text-xs font-bold text-[#475569] dark:text-slate-300">
          Cochrane-Style Risk-of-Bias Matrix
        </h3>
      </div>
      <div className="divide-y divide-[#E2E8F0]/80 dark:divide-slate-800/80">
        {AXIS_META.map((ax) => {
          const item = axes[ax.key];
          const rs = RISK_STYLE[item.risk_level];
          return (
            <div
              key={ax.key}
              data-testid="rob-row"
              className="flex flex-col gap-2 px-4 py-3 text-xs sm:flex-row sm:items-start sm:justify-between"
            >
              <div className="min-w-0 flex-1 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className={`inline-block h-2.5 w-2.5 rounded-full ${rs.dot}`} />
                  <span className="font-semibold text-[#0F172A] dark:text-white">{ax.label}</span>
                  <span className="tnum text-[11px] text-[#64748B] dark:text-slate-400">
                    ({(ax.weight * 100).toFixed(0)}%)
                  </span>
                  <span className={`rounded-full px-2 py-0.5 text-xs font-semibold sm:text-[11px] ${rs.badge}`}>
                    {rs.label}
                  </span>
                </div>
                <p className="leading-relaxed text-[#475569] dark:text-slate-400">
                  {item.rationale}
                </p>
                <div className="flex flex-wrap items-center gap-2 pt-0.5">
                  {item.evidence_urls.map((u, idx) =>
                    u === 'TODO_VERIFY' ? (
                      <span
                        key={`todo-${idx}`}
                        className="rounded border border-[#FDE68A] bg-[#FFFBEB] px-2 py-0.5 text-xs font-medium text-[#D97706] sm:text-[11px] dark:border-amber-500/35 dark:bg-amber-950/60 dark:text-amber-300"
                      >
                        Evidence pending verification
                      </span>
                    ) : (
                      <a
                        key={u}
                        href={u}
                        target="_blank"
                        rel="noreferrer"
                        className="rounded border border-[#E2E8F0] bg-[#F8FAFC] px-2 py-0.5 text-xs font-medium text-[#0F766E] transition-colors hover:border-[#0D9488] hover:underline sm:text-[11px] dark:border-slate-700 dark:bg-slate-800/80 dark:text-teal-300 dark:hover:border-teal-400"
                      >
                        {hostnameFor(u)} ↗
                      </a>
                    ),
                  )}
                </div>
              </div>
              <div className="tnum shrink-0 text-right text-sm font-bold text-[#0F172A] dark:text-white">
                {item.score.toFixed(1)}
                <span className="text-xs font-normal text-[#64748B] dark:text-slate-400">/10</span>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
