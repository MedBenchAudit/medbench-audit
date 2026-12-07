import { useEffect, useRef } from 'react';
import type { EChartsCoreOption } from 'echarts/core';

interface EChartProps {
  option: EChartsCoreOption;
  height?: number;
  ariaLabel: string;
  className?: string;
  onChartClick?: (params: unknown) => void;
}

export default function EChart({
  option,
  height = 320,
  ariaLabel,
  className = '',
  onChartClick,
}: EChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<{
    setOption: (o: EChartsCoreOption, notMerge?: boolean) => void;
    resize: () => void;
    dispose: () => void;
    on: (event: string, handler: (params: unknown) => void) => void;
    off: (event: string) => void;
  } | null>(null);
  const optionRef = useRef(option);
  optionRef.current = option;
  const clickRef = useRef(onChartClick);
  clickRef.current = onChartClick;

  useEffect(() => {
    let active = true;
    let observer: ResizeObserver | null = null;

    import('../lib/echarts').then(({ echarts }) => {
      if (!active || !containerRef.current) return;
      const instance = echarts.init(containerRef.current);
      chartRef.current = instance;
      instance.setOption(optionRef.current, true);

      instance.on('click', (params: unknown) => {
        clickRef.current?.(params);
      });

      observer = new ResizeObserver(() => {
        instance.resize();
      });
      observer.observe(containerRef.current);
    });

    return () => {
      active = false;
      observer?.disconnect();
      chartRef.current?.dispose();
      chartRef.current = null;
    };
  }, []);

  useEffect(() => {
    chartRef.current?.setOption(option, true);
  }, [option]);

  return (
    <div
      ref={containerRef}
      role="img"
      aria-label={ariaLabel}
      className={`w-full ${onChartClick ? 'cursor-pointer' : ''} ${className}`}
      style={{ height: `${height}px` }}
    />
  );
}
