import { useMemo } from 'react';
import type { EChartsCoreOption } from 'echarts/core';
import { useTheme } from '../lib/theme';
import type { GraveyardItem } from '../lib/types';
import EChart from './EChart';

interface SaturationClockProps {
  items: GraveyardItem[];
}

export default function SaturationClock({ items }: SaturationClockProps) {
  const { isDark } = useTheme();

  const ordered = useMemo(
    () =>
      [...items].sort(
        (a, b) => a.release_year - b.release_year || a.name.localeCompare(b.name),
      ),
    [items],
  );

  const option = useMemo<EChartsCoreOption>(() => {
    const names = ordered.map((i) => i.name);
    const startYears = ordered.map((i) => i.release_year);
    const durations = ordered.map((i) => {
      const sat = i.health_status === 'SATURATED' || i.health_status === 'RETIRED';
      const span = sat
        ? Math.max(0.5, i.years_to_saturation ?? Math.max(1, i.years_active))
        : Math.max(0.5, 2026 - i.release_year + 0.5);
      return {
        value: Number(span.toFixed(1)),
        slug: i.slug,
        itemStyle: {
          color: sat ? (isDark ? '#FBBF24' : '#D97706') : isDark ? '#2DD4BF' : '#0D9488',
          borderRadius: [0, 4, 4, 0],
        },
        status: i.health_status,
        releaseYear: i.release_year,
        satDate: i.saturated_date,
      };
    });

    return {
      backgroundColor: 'transparent',
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        backgroundColor: isDark ? 'rgba(15, 23, 42, 0.94)' : 'rgba(255, 255, 255, 0.96)',
        borderColor: isDark ? 'rgba(148, 163, 184, 0.22)' : '#E2E8F0',
        textStyle: { color: isDark ? '#F8FAFC' : '#0F172A', fontSize: 12 },
        formatter: (params: unknown) => {
          const list = Array.isArray(params) ? params : [params];
          const bar = list[1] as {
            name: string;
            data: { value: number; status: string; releaseYear: number; satDate: string | null };
          };
          if (!bar) return '';
          const d = bar.data;
          return [
            `<strong>${bar.name}</strong>`,
            `Released: ${d.releaseYear}`,
            d.satDate
              ? `Saturated: ${d.satDate} (${d.value} yrs)`
              : `Status: ${d.status} (${d.value} yrs active)`,
          ].join('<br/>');
        },
      },
      grid: { left: 12, right: 20, top: 18, bottom: 28, containLabel: true },
      xAxis: {
        type: 'value',
        min: 2018,
        max: 2027,
        axisLabel: {
          color: isDark ? '#94A3B8' : '#475569',
          formatter: (v: number) => String(Math.round(v)),
        },
        splitLine: { lineStyle: { color: isDark ? 'rgba(148, 163, 184, 0.14)' : '#E2E8F0' } },
      },
      yAxis: {
        type: 'category',
        data: names,
        inverse: true,
        axisLabel: {
          color: isDark ? '#E2E8F0' : '#0F172A',
          fontSize: 11,
          width: 136,
          overflow: 'truncate',
        },
        axisLine: { lineStyle: { color: isDark ? 'rgba(148, 163, 184, 0.22)' : '#CBD5E1' } },
      },
      series: [
        {
          name: 'Release Offset',
          type: 'bar',
          stack: 'timeline',
          silent: true,
          itemStyle: { color: 'transparent' },
          data: startYears,
        },
        {
          name: 'Survival Window',
          type: 'bar',
          stack: 'timeline',
          barMaxWidth: 14,
          data: durations,
        },
      ],
    };
  }, [ordered, isDark]);

  const handleBarClick = (params: unknown) => {
    const p = params as { data?: { slug?: string }; dataIndex?: number };
    const slug = p?.data?.slug ?? (typeof p?.dataIndex === 'number' ? ordered[p.dataIndex]?.slug : undefined);
    if (slug && typeof window !== 'undefined') {
      window.location.assign(`/benchmarks/${slug}/`);
    }
  };

  return (
    <EChart
      option={option}
      height={Math.max(360, ordered.length * 28 + 60)}
      onChartClick={handleBarClick}
      ariaLabel="Saturation clock timeline comparing release year to saturation or active lifespan across active benchmarks; click any bar to open its dossier"
    />
  );
}
