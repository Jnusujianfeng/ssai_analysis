import React from 'react';
import type { EChartsOption } from 'echarts';
import ChartWrapper from './ChartWrapper';
import { CHART_COLORS } from './theme';

interface PieDataItem {
  name: string;
  value: number;
}

interface PieChartProps {
  data: PieDataItem[];
  loading?: boolean;
  height?: number;
  title?: string;
  radius?: string[];
}

const PieChart: React.FC<PieChartProps> = ({
  data,
  loading = false,
  height = 400,
  title,
  radius = ['40%', '70%'],
}) => {
  const isEmpty = !data || data.length === 0;

  const option: EChartsOption = {
    title: title ? { text: title, left: 'center' } : undefined,
    tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)' },
    series: [
      {
        type: 'pie',
        radius,
        center: ['50%', '50%'],
        data: data.map((d, i) => ({
          ...d,
          itemStyle: { color: CHART_COLORS[i % CHART_COLORS.length] },
        })),
        label: { formatter: '{b}: {d}%' },
        emphasis: {
          itemStyle: { shadowBlur: 10, shadowOffsetX: 0, shadowColor: 'rgba(0,0,0,0.5)' },
        },
      },
    ],
  };

  return (
    <ChartWrapper
      option={isEmpty ? {} : option}
      loading={loading}
      empty={isEmpty}
      height={height}
      emptyText="No distribution data available"
    />
  );
};

export default PieChart;
