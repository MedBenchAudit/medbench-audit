import { useMemo } from 'react';
import type { EChartsCoreOption } from 'echarts/core';
import { AXIS_META } from '../lib/config';
import { useTheme } from '../lib/theme';
import type { BenchmarkEntry } from '../lib/types';
import EChart from './EChart';

const LIGHT_COLORS = ['#0D9488', '#4F46E5', '#E11D48', '#D97706', '#7C3AED'];
const DARK_COLORS = ['#2DD4BF', '#818CF8', '#FB7185', '#FBBF24', '#C084FC'];

interface AxisRadarChartProps {
  benchmarks: BenchmarkEntry[];
  height?: number;
}

export default function AxisRadarChart({ benchmarks, height = 320 }: AxisRadarChartProps) {
  const { isDark } = useTheme();

  const option = useMemo<EChartsCoreOption>(() => {
    const palette = isDark ? DARK_COLORS : LIGHT_COLORS;
    const indicators = AXIS_META.map((ax) => ({ name: ax.short, max: 10 }));
    const data = benchmarks.slice(0, 5).map((b, idx) => {
      const color = palette[idx % palette.length];
      return {
        name: b.name,
        value: AXIS_META.map((ax) => b.axes[ax.key].score),
        symbol: 'circle',
        symbolSize: benchmarks.length === 1 ? 6 : 5,
        lineStyle: { color, width: 2 },
        itemStyle: { color },
        areaStyle: { color, opacity: benchmarks.length === 1 ? (isDark ? 0.24 : 0.2) : isDark ? 0.16 : 0.14 },
      };
    });

    return {
      backgroundColor: 'transparent',
      tooltip: {
        trigger: 'item',
        backgroundColor: isDark ? 'rgba(15, 23, 42, 0.94)' : 'rgba(255, 255, 255, 0.96)',
        borderColor: isDark ? 'rgba(148, 163, 184, 0.22)' : '#E2E8F0',
        textStyle: { color: isDark ? '#F8FAFC' : '#0F172A', fontSize: 12 },
      },
      legend:
        benchmarks.length > 1
          ? {
              bottom: 0,
              textStyle: { color: isDark ? '#CBD5E1' : '#475569', fontSize: 12 },
            }
          : undefined,
      radar: {
        indicator: indicators,
        radius: benchmarks.length > 1 ? '62%' : '68%',
        center: ['50%', benchmarks.length > 1 ? '44%' : '50%'],
        splitNumber: 5,
        axisName: {
          color: isDark ? '#CBD5E1' : '#0F172A',
          fontSize: 11,
          fontWeight: 600,
        },
        splitLine: {
          lineStyle: { color: isDark ? 'rgba(148, 163, 184, 0.16)' : '#E2E8F0' },
        },
        splitArea: {
          areaStyle: {
            color: isDark
              ? ['rgba(15, 23, 42, 0.45)', 'rgba(30, 41, 59, 0.22)']
              : ['#FFFFFF', '#F8FAFC'],
          },
        },
        axisLine: {
          lineStyle: { color: isDark ? 'rgba(148, 163, 184, 0.22)' : '#CBD5E1' },
        },
      },
      series: [
        {
          type: 'radar',
          data,
        },
      ],
    };
  }, [benchmarks, isDark]);

  const names = benchmarks.map((b) => b.name).join(', ');
  return (
    <EChart
      option={option}
      height={height}
      ariaLabel={`Six-axis integrity radar chart for ${names}`}
    />
  );
}
