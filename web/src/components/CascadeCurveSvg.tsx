import type { CascadePoint } from '../lib/decisionMath';

interface CascadeCurveSvgProps {
  points: CascadePoint[];
  selectedRate: number;
  tier1Label: string;
  tier2Label: string;
}

export default function CascadeCurveSvg({
  points,
  selectedRate,
  tier1Label,
  tier2Label,
}: CascadeCurveSvgProps) {
  if (points.length === 0) return null;

  const width = 560;
  const height = 240;
  const padL = 52;
  const padR = 20;
  const padT = 20;
  const padB = 38;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const costs = points.map((p) => p.blended_cost_per_task_usd * 1000);
  const accs = points.map((p) => p.blended_accuracy_pct);
  const minCost = Math.min(...costs);
  const maxCost = Math.max(...costs, minCost + 0.01);
  const minAcc = Math.max(0, Math.floor(Math.min(...accs) - 2));
  const maxAcc = Math.min(100, Math.ceil(Math.max(...accs) + 2));
  const accSpan = Math.max(1, maxAcc - minAcc);
  const costSpan = Math.max(0.001, maxCost - minCost);

  const toX = (c: number) => padL + ((c - minCost) / costSpan) * plotW;
  const toY = (a: number) => padT + plotH - ((a - minAcc) / accSpan) * plotH;

  const pathD = points
    .map((p, idx) => {
      const x = toX(p.blended_cost_per_task_usd * 1000).toFixed(1);
      const y = toY(p.blended_accuracy_pct).toFixed(1);
      return `${idx === 0 ? 'M' : 'L'} ${x} ${y}`;
    })
    .join(' ');

  let activePt = points[0];
  let bestDiff = Infinity;
  for (const p of points) {
    const diff = Math.abs(p.escalation_rate - selectedRate);
    if (diff < bestDiff) {
      bestDiff = diff;
      activePt = p;
    }
  }
  const ax = toX(activePt.blended_cost_per_task_usd * 1000);
  const ay = toY(activePt.blended_accuracy_pct);

  return (
    <div className="w-full overflow-x-auto">
      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="w-full max-w-[560px] text-xs"
        role="img"
        aria-label={`Cascade Accuracy vs Cost curve from ${tier1Label} to ${tier2Label}`}
      >
        {/* Grid lines */}
        {[0, 0.25, 0.5, 0.75, 1].map((t) => {
          const y = padT + t * plotH;
          const val = maxAcc - t * accSpan;
          return (
            <g key={`y-${t}`}>
              <line
                x1={padL}
                y1={y}
                x2={width - padR}
                y2={y}
                stroke="currentColor"
                className="text-slate-200 dark:text-slate-800"
                strokeDasharray="3 3"
              />
              <text
                x={padL - 6}
                y={y + 4}
                textAnchor="end"
                className="fill-slate-500 text-[10px] dark:fill-slate-400"
              >
                {val.toFixed(0)}%
              </text>
            </g>
          );
        })}

        {[0, 0.5, 1].map((t) => {
          const x = padL + t * plotW;
          const val = minCost + t * costSpan;
          return (
            <text
              key={`x-${t}`}
              x={x}
              y={height - 14}
              textAnchor="middle"
              className="fill-slate-500 text-[10px] dark:fill-slate-400"
            >
              ${val.toFixed(2)}/1k
            </text>
          );
        })}

        <path
          d={pathD}
          fill="none"
          stroke="#0D9488"
          strokeWidth="2.5"
          strokeLinecap="round"
          strokeLinejoin="round"
        />

        {/* Selected escalation point */}
        <circle cx={ax} cy={ay} r="6" fill="#0F766E" stroke="#FFFFFF" strokeWidth="2" />
        <text
          x={Math.min(width - 95, Math.max(padL + 10, ax + 10))}
          y={Math.max(padT + 14, ay - 10)}
          className="fill-[#0F766E] text-[10px] font-bold dark:fill-teal-300"
        >
          e={(activePt.escalation_rate * 100).toFixed(0)}% · {activePt.blended_accuracy_pct.toFixed(1)}%
        </text>

        <text
          x={padL + plotW / 2}
          y={height - 2}
          textAnchor="middle"
          className="fill-slate-500 text-[10px] dark:fill-slate-400"
        >
          Blended Cost ($ per 1,000 tasks)
        </text>
      </svg>
    </div>
  );
}
