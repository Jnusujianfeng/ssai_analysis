import React from 'react';
import ReactEChartsCore from 'echarts-for-react';
import { Spin, Empty } from 'antd';
import type { EChartsOption } from 'echarts';

interface ChartWrapperProps {
  option: EChartsOption;
  loading?: boolean;
  height?: number | string;
  empty?: boolean;
  emptyText?: string;
}

const ChartWrapper: React.FC<ChartWrapperProps> = ({
  option,
  loading = false,
  height = 400,
  empty = false,
  emptyText = 'No data',
}) => {
  if (empty) {
    return (
      <div style={{ height, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
        <Empty description={emptyText} />
      </div>
    );
  }

  return (
    <Spin spinning={loading}>
      <ReactEChartsCore
        option={option}
        style={{ height: typeof height === 'number' ? height : height }}
        notMerge
        lazyUpdate
        showLoading={false}
      />
    </Spin>
  );
};

export default ChartWrapper;
