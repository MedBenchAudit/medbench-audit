import { useMemo, useState } from 'react';
import { formatModelDisplayName, solveParetoLabelLayout } from '../lib/paretoLabelLayout';
import type { HipaaBaaPosture, RankedModelV2 } from '../lib/types';

export interface ParetoModelPoint {
  model_id: string;
  name: string;
  bt_rank: number;
  bt_index: number;
  ci_low: number;
  ci_high: number;
  open_weight: boolean;
  vram_gb: number | null;
  input_cost_per_1m_usd: number | null;
  output_cost_per_1m_usd: number | null;
  blended_cost: number | null;
  hipaa_baa_posture: HipaaBaaPosture;
  k_clean: number;
}

interface ParetoScatterSvgProps {
  points: ParetoModelPoint[];
  selectedIds: string[];
  onSelectModel?: (modelId: string) => void;
}

export function buildParetoPoint(
  ranked: RankedModelV2,
  meta: {
    vram_gb: number | null;
    input_cost_per_1m_usd: number | null;
    output_cost_per_1m_usd: number | null;
    hipaa_baa_posture: HipaaBaaPosture;
  },
): ParetoModelPoint {
  const inp = meta.input_cost_per_1m_usd;
  const out = meta.output_cost_per_1m_usd;
  const blended =
    inp !== null && out !== null && 0.75 * inp + 0.25 * out > 0
      ? Number((0.75 * inp + 0.25 * out).toFixed(4))
      : null;

  return {
    model_id: ranked.model_id,
    name: formatModelDisplayName(ranked.name, ranked.model_id),
    bt_rank: ranked.bt_rank,
    bt_index: ranked.bt_index,
    ci_low: ranked.ci_low,
    ci_high: ranked.ci_high,
    open_weight: ranked.open_weight,
    vram_gb: meta.vram_gb,
    input_cost_per_1m_usd: inp,
    output_cost_per_1m_usd: out,
    blended_cost: blended,
    hipaa_baa_posture: meta.hipaa_baa_posture,
    k_clean: ranked.k_clean,
  };
}

export default function ParetoScatterSvg({
  points,
  selectedIds,
  onSelectModel,
}: ParetoScatterSvgProps) {
  const [hoveredId, setHoveredId] = useState<string | null>(null);

  const width = 880;
  const height = 450;
  const padTop = 30;
  const padBottom = 56;
  const selfHostX0 = 62;
  const selfHostX1 = 192;
  const plotX0 = 224;
  const plotX1 = 846;

  const {
    selfHostPoints,
    paidPoints,
    frontierIds,
    frontierPath,
    minY,
    maxY,
    ticksLog,
  } = useMemo(() => {
    const selfHost = points.filter(
      (p) => p.open_weight && (p.blended_cost === null || p.blended_cost <= 0),
    );
    const paid = points
      .filter((p) => p.blended_cost !== null && p.blended_cost > 0)
      .sort((a, b) => (a.blended_cost ?? 0) - (b.blended_cost ?? 0) || b.bt_index - a.bt_index);

    const allY = [...selfHost, ...paid].map((p) => p.bt_index);
    const rawMinY = allY.length ? Math.min(...allY) : 25;
    const rawMaxY = allY.length ? Math.max(...allY) : 80;
    const yLo = Math.max(0, Math.floor((rawMinY - 4) / 5) * 5);
    const yHi = Math.min(100, Math.ceil((rawMaxY + 4) / 5) * 5);

    const frontier: ParetoModelPoint[] = [];
    let bestSoFar = -Infinity;
    for (const p of paid) {
      if (p.bt_index > bestSoFar) {
        frontier.push(p);
        bestSoFar = p.bt_index;
      }
    }
    const fIds = new Set(frontier.map((p) => p.model_id));

    const logs = paid.map((p) => Math.log10(Math.max(p.blended_cost ?? 0.01, 0.01)));
    const minLog = logs.length ? Math.min(-1, Math.floor(Math.min(...logs) * 2) / 2) : -1;
    const maxLog = logs.length ? Math.max(1.5, Math.ceil(Math.max(...logs) * 2) / 2) : 1.5;

    const toX = (cost: number) => {
      const safeLog = Math.log10(Math.max(cost, 1e-6));
      const span = Math.max(maxLog - minLog, 0.5);
      return plotX0 + ((safeLog - minLog) / span) * (plotX1 - plotX0);
    };
    const toY = (bt: number) => {
      const span = Math.max(yHi - yLo, 10);
      return height - padBottom - ((bt - yLo) / span) * (height - padTop - padBottom);
    };

    const fPath =
      frontier.length >= 2
        ? frontier
            .map(
              (p, i) =>
                `${i === 0 ? 'M' : 'L'} ${toX(p.blended_cost ?? 1).toFixed(1)} ${toY(p.bt_index).toFixed(1)}`,
            )
            .join(' ')
        : '';

    const candidateCosts = [0.1, 0.25, 0.5, 1, 2, 5, 10, 20, 40];
    const tickItems = candidateCosts
      .filter((c) => {
        const l = Math.log10(c);
        return l >= minLog - 0.05 && l <= maxLog + 0.05;
      })
      .map((c) => ({ cost: c, x: toX(c) }));

    return {
      selfHostPoints: selfHost.map((p, idx) => ({
        point: p,
        x: selfHostX0 + 44 + (idx % 2) * 58,
        y: toY(p.bt_index),
      })),
      paidPoints: paid.map((p) => ({
        point: p,
        x: toX(p.blended_cost ?? 1),
        y: toY(p.bt_index),
      })),
      frontierIds: fIds,
      frontierPath: fPath,
      minY: yLo,
      maxY: yHi,
      ticksLog: tickItems,
    };
  }, [points]);

  const toYAxis = (val: number) => {
    const span = Math.max(maxY - minY, 10);
    return height - padBottom - ((val - minY) / span) * (height - padTop - padBottom);
  };

  const yTicks = useMemo(() => {
    const step = maxY - minY > 45 ? 10 : 5;
    const vals: number[] = [];
    for (let v = minY; v <= maxY; v += step) vals.push(v);
    return vals;
  }, [minY, maxY]);

  const activeHover = useMemo(
    () => points.find((p) => p.model_id === hoveredId) ?? null,
    [points, hoveredId],
  );

  const placedLabels = useMemo(() => {
    const labelInputs = [
      ...selfHostPoints.map(({ point, x, y }) => ({
        id: point.model_id,
        label: formatModelDisplayName(point.name, point.model_id),
        x,
        y,
        priority: selectedIds.includes(point.model_id) || hoveredId === point.model_id ? 3 : 1,
        preferRight: true,
      })),
      ...paidPoints
        .filter(
          ({ point }) =>
            frontierIds.has(point.model_id) ||
            selectedIds.includes(point.model_id) ||
            hoveredId === point.model_id,
        )
        .map(({ point, x, y }) => ({
          id: point.model_id,
          label: formatModelDisplayName(point.name, point.model_id),
          x,
          y,
          priority: selectedIds.includes(point.model_id) || hoveredId === point.model_id ? 3 : 2,
        })),
    ];
    const allDots = [
      ...selfHostPoints.map(({ x, y }) => ({ x, y })),
      ...paidPoints.map(({ x, y }) => ({ x, y })),
    ];
    const obstacles = [
      { left: selfHostX0, top: padTop, right: selfHostX1, bottom: padTop + 38 },
      { left: 0, top: 0, right: selfHostX0 + 10, bottom: height },
    ];
    return solveParetoLabelLayout(
      labelInputs,
      { minX: selfHostX0 + 12, maxX: width - 12, minY: 16, maxY: height - padBottom - 4 },
      allDots,
      obstacles,
    );
  }, [selfHostPoints, paidPoints, frontierIds, selectedIds, hoveredId]);

  if (points.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-[#DCE5E6] p-8 text-center text-xs text-[#5A6F7B] dark:border-white/15 dark:text-slate-400">
        No ranked models match the active enterprise filters.
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="w-full max-w-full overflow-x-auto pb-2">
        <div className="min-w-[680px] sm:min-w-0">
          <svg
            viewBox={`0 0 ${width} ${height}`}
            role="img"
            aria-label="Clinical True Index v2 quality versus blended API cost Pareto frontier"
            className="block h-auto w-full max-w-full"
          >
          {/* Self-Hostable Lane */}
          <rect
            x={selfHostX0}
            y={padTop}
            width={selfHostX1 - selfHostX0}
            height={height - padTop - padBottom}
            rx={10}
            className="fill-[#ECFDF5]/60 stroke-[#A7F3D0] dark:fill-emerald-950/30 dark:stroke-emerald-500/30"
          />
          <text
            x={(selfHostX0 + selfHostX1) / 2}
            y={padTop + 16}
            textAnchor="middle"
            className="fill-[#059669] text-[10px] font-bold dark:fill-emerald-300"
          >
            Self-Hostable
          </text>
          <text
            x={(selfHostX0 + selfHostX1) / 2}
            y={padTop + 28}
            textAnchor="middle"
            className="fill-[#076E64] text-[11px] font-medium dark:fill-emerald-400/80"
          >
            (Open Weights · No API Fee)
          </text>

          {/* Horizontal Y gridlines */}
          {yTicks.map((val) => {
            const y = toYAxis(val);
            return (
              <g key={val}>
                <line
                  x1={selfHostX0}
                  x2={plotX1}
                  y1={y}
                  y2={y}
                  stroke="currentColor"
                  strokeDasharray="3 4"
                  className="text-[#CBD5E1] dark:text-slate-700"
                />
                <text
                  x={selfHostX0 - 8}
                  y={y + 3.5}
                  textAnchor="end"
                  className="fill-[#5A6F7B] text-[10px] font-medium dark:fill-slate-400"
                >
                  {val}
                </text>
              </g>
            );
          })}

          {/* Vertical cost gridlines (log10) */}
          {ticksLog.map((t) => (
            <g key={t.cost}>
              <line
                x1={t.x}
                x2={t.x}
                y1={padTop}
                y2={height - padBottom}
                stroke="currentColor"
                strokeDasharray="3 4"
                className="text-[#E2E8F0] dark:text-slate-800"
              />
              <text
                x={t.x}
                y={height - padBottom + 17}
                textAnchor="middle"
                className="fill-[#5A6F7B] text-[10px] font-medium dark:fill-slate-400"
              >
                ${t.cost}
              </text>
            </g>
          ))}

          {/* Axes labels */}
          <text
            x={18}
            y={(padTop + height - padBottom) / 2}
            textAnchor="middle"
            transform={`rotate(-90 18 ${(padTop + height - padBottom) / 2})`}
            className="fill-[#3D515C] text-[11px] font-semibold dark:fill-slate-300"
          >
            Clinical True Index v2 (bt_index)
          </text>
          <text
            x={(plotX0 + plotX1) / 2}
            y={height - 12}
            textAnchor="middle"
            className="fill-[#3D515C] text-[11px] font-semibold dark:fill-slate-300"
          >
            Blended API Cost per 1M Tokens (0.75 × input + 0.25 × output, log10 USD)
          </text>

          {/* Pareto Frontier Polyline */}
          {frontierPath && (
            <path
              d={frontierPath}
              fill="none"
              strokeWidth={2.5}
              className="stroke-[#0A8A7E] dark:stroke-[#2EE6C5]"
            />
          )}

          {/* Self-Hostable Open-Weight Points */}
          {selfHostPoints.map(({ point, x, y }) => {
            const isSelected = selectedIds.includes(point.model_id);
            const isHovered = hoveredId === point.model_id;
            return (
              <g
                key={point.model_id}
                className="cursor-pointer"
                onMouseEnter={() => setHoveredId(point.model_id)}
                onMouseLeave={() => setHoveredId(null)}
                onClick={() => onSelectModel?.(point.model_id)}
              >
                <circle
                  cx={x}
                  cy={y}
                  r={isSelected || isHovered ? 7.5 : 6}
                  className={
                    isSelected
                      ? 'fill-[#059669] stroke-white stroke-2 dark:fill-emerald-300 dark:stroke-[#060C12]'
                      : 'fill-[#10B981] stroke-white stroke-1.5 dark:fill-emerald-400 dark:stroke-[#060C12]'
                  }
                />
              </g>
            );
          })}

          {/* Priced API Points */}
          {paidPoints.map(({ point, x, y }) => {
            const isFrontier = frontierIds.has(point.model_id);
            const isSelected = selectedIds.includes(point.model_id);
            return (
              <g
                key={point.model_id}
                className="cursor-pointer"
                onMouseEnter={() => setHoveredId(point.model_id)}
                onMouseLeave={() => setHoveredId(null)}
                onClick={() => onSelectModel?.(point.model_id)}
              >
                <circle
                  cx={x}
                  cy={y}
                  r={isSelected ? 8 : isFrontier ? 6.5 : 5}
                  className={
                    isFrontier
                      ? 'fill-[#0A8A7E] stroke-white stroke-2 dark:fill-[#2EE6C5] dark:stroke-[#060C12]'
                      : point.open_weight
                        ? 'fill-[#0EA5E9] stroke-white stroke-1.5 dark:fill-sky-400 dark:stroke-[#060C12]'
                        : 'fill-[#64748B] stroke-white stroke-1.5 dark:fill-slate-400 dark:stroke-[#060C12]'
                  }
                />
              </g>
            );
          })}

          {/* Collision-Solved, Viewport-Clamped Labels */}
          {placedLabels.map((lbl) => (
            <g key={`lbl-${lbl.id}`} className="pointer-events-none">
              {lbl.needsLeader && (
                <line
                  x1={lbl.dotX}
                  y1={lbl.dotY}
                  x2={lbl.anchorCenterX}
                  y2={lbl.anchorCenterY}
                  stroke="currentColor"
                  strokeWidth={1}
                  opacity={0.45}
                  className="text-[#64748B] dark:text-slate-400"
                />
              )}
              <text
                data-svg-label="true"
                x={lbl.x}
                y={lbl.y}
                textAnchor={lbl.textAnchor}
                className="fill-[#08131A] text-[11px] font-semibold dark:fill-slate-100"
              >
                {lbl.label}
              </text>
            </g>
          ))}
          </svg>
        </div>
      </div>
      <p className="mt-1 text-xs text-[#5A6F7B] sm:hidden dark:text-slate-400">
        Swipe chart horizontally to inspect all models
      </p>

      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#5A6F7B] dark:text-slate-400">
        <div className="flex flex-wrap items-center gap-4">
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block h-2.5 w-2.5 rounded-full bg-[#0A8A7E] dark:bg-[#2EE6C5]" />
            Pareto Frontier (non-dominated API models)
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block h-2.5 w-2.5 rounded-full bg-[#10B981]" />
            Self-Hostable Open-Weight (no vendor list fee)
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block h-2.5 w-2.5 rounded-full bg-[#64748B]" />
            API-Priced Peer
          </span>
        </div>
        {activeHover ? (
          <span className="tnum font-semibold text-[#08131A] dark:text-white">
            {activeHover.name} (#{activeHover.bt_rank}) · BT {activeHover.bt_index.toFixed(2)} ·{' '}
            {activeHover.blended_cost !== null
              ? `$${activeHover.blended_cost.toFixed(2)}/1M blended`
              : activeHover.vram_gb !== null
                ? `Self-host (${activeHover.vram_gb} GB VRAM)`
                : 'Self-host'}
          </span>
        ) : (
          <span>Click any plotted model point to inspect it in Model Slot A.</span>
        )}
      </div>
    </div>
  );
}
