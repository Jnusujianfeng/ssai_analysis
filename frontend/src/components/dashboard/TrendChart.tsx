import React from 'react';
import LineChart from '@/components/charts/LineChart';
import type { TrendPoint } from '@/types';

interface TrendChartProps {
  data: TrendPoint[];
  loading: boolean;
}

const TrendChart: React.FC<TrendChartProps> = ({ data, loading }) => {
  return (
    <LineChart
      xData={data.map((d) => d.date)}
      series={[{ name: 'Log Count', data: data.map((d) => d.count) }]}
      loading={loading}
      height={350}
      yName="Log Count"
    />
  );
};

export default TrendChart;
