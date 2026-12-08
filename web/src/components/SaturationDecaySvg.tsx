import type { SaturationPointV2 } from '../lib/types';

interface SaturationDecaySvgProps {
  points: SaturationPointV2[];
  physicianBaselinePct: number | null;
  saturationThresholdPct?: number;
}

export default function SaturationDecaySvg({
  points,
  physicianBaselinePct,
  saturationThresholdPct = 90,
}: SaturationDecaySvgProps) {
  if (points.length < 2) return null;

  const sorted = [...points].sort((a, b) => a.date.localeCompare(b.date));
  const width = 620;
  const height = 220;
  const padL = 44;
  const padR = 26;
  const padT = 22;
  const padB = 42;

  const times = sorted.map((p) => Date.parse(p.date));
  const minT = Math.min(...times);
  const maxT = Math.max(...times);
  const tSpan = Math.max(maxT - minT, 1);

  const toX = (dateStr: string, idx: number) => {
    if (maxT === minT) {
      return padL + (idx / Math.max(sorted.length - 1, 1)) * (width - padL - padR);
    }
    return padL + ((Date.parse(dateStr) - minT) / tSpan) * (width - padL - padR);
  };
  const toY = (pct: number) =>
    height - padB - (Math.min(Math.max(pct, 0), 100) / 100) * (height - padT - padB);

  const pathD = sorted
    .map((p, i) => `${i === 0 ? 'M' : 'L'} ${toX(p.date, i).toFixed(1)} ${toY(p.score_pct).toFixed(1)}`)
    .join(' ');

  return (
    <div
      data-testid="saturation-decay-svg"
      className="rounded-xl border border-[#DCE5E6] bg-[#F8FAFC]/80 p-3 dark:border-white/10 dark:bg-[#070F16]/85"
    >
      <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2 text-[11px] font-semibold text-[#3D515C] dark:text-slate-300">
        <span>Verified SOTA Trajectory ({sorted.length} dated points)</span>
        <span className="text-[10px] font-normal text-[#5A6F7B] dark:text-slate-400">
          Dashed lines: 90% saturation threshold
          {physicianBaselinePct !== null ? ` · Physician baseline (${physicianBaselinePct.toFixed(1)}%)` : ''}
        </span>
      </div>
      <div className="w-full overflow-x-auto">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          role="img"
          aria-label="Dated SOTA saturation trajectory"
          className="h-auto w-full min-w-[420px]"
        >
          {[0, 25, 50, 75, 100].map((v) => {
            const y = toY(v);
            return (
              <g key={v}>
                <line
                  x1={padL}
                  x2={width - padR}
                  y1={y}
                  y2={y}
                  stroke="currentColor"
                  strokeDasharray="2 4"
                  className="text-[#CBD5E1] dark:text-slate-800"
                />
                <text
                  x={padL - 6}
                  y={y + 3}
                  textAnchor="end"
                  className="fill-[#5A6F7B] text-[9.5px] dark:fill-slate-400"
                >
                  {v}%
                </text>
              </g>
            );
          })}

          {/* 90% saturation threshold */}
          <line
            x1={padL}
            x2={width - padR}
            y1={toY(saturationThresholdPct)}
            y2={toY(saturationThresholdPct)}
            stroke="#D97706"
            strokeWidth={1.3}
            strokeDasharray="5 4"
          />
          <text
            x={width - padR}
            y={toY(saturationThresholdPct) - 4}
            textAnchor="end"
            className="fill-[#D97706] text-[9px] font-semibold dark:fill-amber-400"
          >
            {saturationThresholdPct}% Saturation
          </text>

          {/* Physician baseline if published */}
          {physicianBaselinePct !== null && (
            <>
              <line
                x1={padL}
                x2={width - padR}
                y1={toY(physicianBaselinePct)}
                y2={toY(physicianBaselinePct)}
                stroke="#0284C7"
                strokeWidth={1.3}
                strokeDasharray="4 4"
              />
              <text
                x={padL + 4}
                y={toY(physicianBaselinePct) - 4}
                className="fill-[#0284C7] text-[9px] font-semibold dark:fill-sky-400"
              >
                Physician ({physicianBaselinePct.toFixed(1)}%)
              </text>
            </>
          )}

          <path d={pathD} fill="none" strokeWidth={2.2} className="stroke-[#0A8A7E] dark:stroke-[#2EE6C5]" />

          {sorted.map((p, idx) => {
            const x = toX(p.date, idx);
            const y = toY(p.score_pct);
            return (
              <g key={`${p.date}-${p.model_id}`}>
                <circle
                  cx={x}
                  cy={y}
                  r={4.2}
                  className="fill-[#0A8A7E] stroke-white stroke-1.5 dark:fill-[#2EE6C5] dark:stroke-[#070F16]"
                />
                <text
                  x={x}
                  y={y - 7}
                  textAnchor="middle"
                  className="fill-[#08131A] text-[9px] font-semibold dark:fill-slate-200"
                >
                  {p.score_pct.toFixed(1)}%
                </text>
                <text
                  x={x}
                  y={height - 14}
                  textAnchor="middle"
                  className="fill-[#5A6F7B] text-[9px] dark:fill-slate-400"
                >
                  {p.date.slice(0, 7)}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}
