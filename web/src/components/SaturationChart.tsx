import { useMemo } from 'react';
import type { EChartsCoreOption } from 'echarts/core';
import { useTheme } from '../lib/theme';
import type { Saturation } from '../lib/types';
import EChart from './EChart';

interface SaturationChartProps {
  name: string;
  saturation: Saturation;
  saturationThreshold: number | null;
}

export default function SaturationChart({
  name,
  saturation,
  saturationThreshold,
}: SaturationChartProps) {
  const { isDark } = useTheme();

  const option = useMemo<EChartsCoreOption>(() => {
    const pts = [...saturation.trajectory].sort((a, b) => a.date.localeCompare(b.date));
    const dates = pts.map((p) => p.date);
    const values = pts.map((p) => p.sota);

    const lineAccent = isDark ? '#2DD4BF' : '#0D9488';
    const axisLabelColor = isDark ? '#94A3B8' : '#475569';
    const gridLineColor = isDark ? 'rgba(148, 163, 184, 0.14)' : '#E2E8F0';

    const markLineData: Array<Record<string, unknown>> = [];
    if (saturation.human_baseline !== null) {
      const hColor = isDark ? '#60A5FA' : '#2563EB';
      markLineData.push({
        yAxis: saturation.human_baseline,
        name: saturation.human_baseline_label ?? 'Human Baseline',
        lineStyle: { color: hColor, type: 'dashed', width: 1.5 },
        label: {
          formatter: `Human (${saturation.human_baseline.toFixed(0)}%)`,
          color: hColor,
          position: 'insideEndTop',
        },
      });
    }
    if (saturationThreshold !== null) {
      const sColor = isDark ? '#FB7185' : '#DC2626';
      markLineData.push({
        yAxis: saturationThreshold,
        name: 'Saturation Threshold',
        lineStyle: { color: sColor, type: 'dotted', width: 1.5 },
        label: {
          formatter: `Saturation (${saturationThreshold.toFixed(1)}%)`,
          color: sColor,
          position: 'insideStartBottom',
        },
      });
    }

    const markAreaData =
      saturation.noise_ceiling_low !== null && saturation.noise_ceiling_high !== null
        ? [
            [
              {
                name: `Label-Noise Ceiling (${saturation.noise_ceiling_low}–${saturation.noise_ceiling_high}%)`,
                yAxis: saturation.noise_ceiling_low,
                itemStyle: { color: isDark ? 'rgba(251, 191, 36, 0.16)' : 'rgba(217, 119, 6, 0.14)' },
                label: { color: isDark ? '#FCD34D' : '#B45309', fontSize: 10, position: 'insideTopRight' },
              },
              { yAxis: saturation.noise_ceiling_high },
            ],
          ]
        : [];

    return {
      backgroundColor: 'transparent',
      tooltip: {
        trigger: 'axis',
        backgroundColor: isDark ? 'rgba(15, 23, 42, 0.94)' : 'rgba(255, 255, 255, 0.96)',
        borderColor: isDark ? 'rgba(148, 163, 184, 0.22)' : '#E2E8F0',
        textStyle: { color: isDark ? '#F8FAFC' : '#0F172A', fontSize: 12 },
        formatter: (params: unknown) => {
          const list = Array.isArray(params) ? params : [params];
          const item = list[0] as { dataIndex?: number } | undefined;
          const pt = typeof item?.dataIndex === 'number' ? pts[item.dataIndex] : undefined;
          if (!pt) return '';
          return [
            `<strong>${pt.date}</strong>`,
            `Verified SOTA: <strong>${pt.sota.toFixed(1)}%</strong>`,
            `Model: ${pt.model}`,
          ].join('<br/>');
        },
      },
      grid: { left: 46, right: 20, top: 24, bottom: 32 },
      xAxis: {
        type: 'category',
        data: dates,
        axisLabel: { color: axisLabelColor, fontSize: 11 },
        axisLine: { lineStyle: { color: gridLineColor } },
      },
      yAxis: {
        type: 'value',
        min: 0,
        max: 100,
        axisLabel: { formatter: '{value}%', color: axisLabelColor, fontSize: 11 },
        splitLine: { lineStyle: { color: gridLineColor } },
      },
      series: [
        {
          name: 'Reported SOTA',
          type: 'line',
          data: values,
          smooth: 0.25,
          symbol: 'circle',
          symbolSize: 7,
          lineStyle: { color: lineAccent, width: 2.5 },
          itemStyle: { color: lineAccent },
          areaStyle: {
            color: isDark ? 'rgba(45, 212, 191, 0.10)' : 'rgba(13, 148, 136, 0.08)',
          },
          markArea: markAreaData.length ? { silent: true, data: markAreaData } : undefined,
          markLine: markLineData.length
            ? { silent: true, symbol: 'none', data: markLineData }
            : undefined,
        },
      ],
    };
  }, [saturation, saturationThreshold, isDark]);

  if (saturation.trajectory.length === 0) {
    return (
      <div
        data-testid="saturation-empty"
        className="flex h-[300px] flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-[#CBD5E1] bg-[#F8FAFC] p-6 text-center dark:border-slate-700 dark:bg-slate-900/50"
      >
        <p className="text-sm font-semibold text-[#0F172A] dark:text-white">
          Awaiting verified score records
        </p>
        <p className="max-w-sm text-xs text-[#475569] dark:text-slate-400">
          No primary-sourced SOTA trajectory points are ingested for {name} yet. Monotonic SOTA
          curves populate automatically via <code className="font-mono">import-scores --sync-sota</code>.
        </p>
        {saturation.human_baseline !== null && (
          <span className="tnum mt-1 inline-flex items-center rounded-full border border-[#BFDBFE] bg-[#EFF6FF] px-3 py-1 text-[11px] font-semibold text-[#1D4ED8] dark:border-blue-500/35 dark:bg-blue-950/60 dark:text-blue-300">
            Verified Human Baseline: {saturation.human_baseline.toFixed(1)}%
            {saturation.human_baseline_label ? ` · ${saturation.human_baseline_label}` : ''}
          </span>
        )}
      </div>
    );
  }

  return (
    <EChart
      option={option}
      height={300}
      ariaLabel={`Saturation trajectory chart for ${name} compared against estimated label-noise ceiling`}
    />
  );
}
