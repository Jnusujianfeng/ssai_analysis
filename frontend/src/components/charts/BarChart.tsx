import React from 'react';
import type { EChartsOption } from 'echarts';
import ChartWrapper from './ChartWrapper';
import { CHART_COLORS } from './theme';

interface BarSeries {
  name: string;
  data: number[];
}

interface BarChartProps {
  xData: string[];
  series: BarSeries[];
  loading?: boolean;
  height?: number;
  title?: string;
  yName?: string;
}

const BarChart: React.FC<BarChartProps> = ({
  xData,
  series,
  loading = false,
  height = 400,
  title,
  yName = '',
}) => {
  const isEmpty = !xData || xData.length === 0 || !series || series.length === 0;

  const option: EChartsOption = {
    title: title ? { text: title, left: 'center' } : undefined,
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    legend: { type: 'scroll', bottom: 0 },
    grid: { left: '3%', right: '4%', bottom: '15%', containLabel: true },
    xAxis: { type: 'category', data: xData, axisLabel: { rotate: xData.length > 8 ? 30 : 0 } },
    yAxis: { type: 'value', name: yName },
    series: series.map((s, i) => ({
      name: s.name,
      type: 'bar',
      data: s.data,
      itemStyle: { color: CHART_COLORS[i % CHART_COLORS.length] },
    })),
  };

  return (
    <ChartWrapper
      option={isEmpty ? {} : option}
      loading={loading}
      empty={isEmpty}
      height={height}
      emptyText="No comparison data available"
    />
  );
};

export default BarChart;
