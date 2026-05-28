import React from 'react';
import type { EChartsOption } from 'echarts';
import ChartWrapper from './ChartWrapper';
import { CHART_COLORS } from './theme';

interface LineSeries {
  name: string;
  data: number[];
}

interface LineChartProps {
  xData: string[];
  series: LineSeries[];
  loading?: boolean;
  height?: number;
  title?: string;
  yName?: string;
}

const LineChart: React.FC<LineChartProps> = ({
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
    tooltip: { trigger: 'axis' },
    legend: { type: 'scroll', bottom: 0 },
    grid: { left: '3%', right: '4%', bottom: '15%', containLabel: true },
    xAxis: { type: 'category', data: xData, boundaryGap: false },
    yAxis: { type: 'value', name: yName },
    series: series.map((s, i) => ({
      name: s.name,
      type: 'line',
      smooth: true,
      data: s.data,
      lineStyle: { width: 2, color: CHART_COLORS[i % CHART_COLORS.length] },
      itemStyle: { color: CHART_COLORS[i % CHART_COLORS.length] },
    })),
  };

  return (
    <ChartWrapper
      option={isEmpty ? {} : option}
      loading={loading}
      empty={isEmpty}
      height={height}
      emptyText="No trend data available"
    />
  );
};

export default LineChart;
