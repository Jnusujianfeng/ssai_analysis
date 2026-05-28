import React from 'react';
import { Table, Tag, Empty } from 'antd';
import type { LogEntry } from '@/types';

const typeColors: Record<string, string> = {
  ssai_request: 'blue',
  impression: 'green',
  error: 'red',
  system: 'default',
};

interface LogTableProps {
  logs: LogEntry[];
  total: number;
  loading: boolean;
  page: number;
  pageSize: number;
  onPageChange: (page: number, pageSize: number) => void;
  onRowClick: (id: number) => void;
}

const LogTable: React.FC<LogTableProps> = ({
  logs,
  total,
  loading,
  page,
  pageSize,
  onPageChange,
  onRowClick,
}) => {
  const columns = [
    { title: 'ID', dataIndex: 'id', key: 'id', width: 80 },
    {
      title: 'Type',
      dataIndex: 'log_type',
      key: 'log_type',
      width: 130,
      render: (type: string) => (
        <Tag color={typeColors[type] || 'default'}>{type}</Tag>
      ),
    },
    {
      title: 'Source',
      dataIndex: 'source_id',
      key: 'source_id',
      width: 80,
    },
    {
      title: 'Log Time',
      dataIndex: 'log_time',
      key: 'log_time',
      width: 180,
      render: (v: string) => (v ? new Date(v).toLocaleString() : '-'),
    },
    {
      title: 'Raw Data',
      dataIndex: 'raw_data',
      key: 'raw_data',
      ellipsis: true,
      render: (v: string) => (v ? v.substring(0, 120) + (v.length > 120 ? '...' : '') : '-'),
    },
  ];

  return (
    <Table
      columns={columns}
      dataSource={logs}
      loading={loading}
      rowKey="id"
      size="small"
      pagination={{
        current: page,
        pageSize: pageSize,
        total: total,
        showSizeChanger: true,
        pageSizeOptions: ['20', '50', '100', '200'],
        showTotal: (t) => `Total ${t} logs`,
        onChange: onPageChange,
      }}
      onRow={(record) => ({
        onClick: () => onRowClick(record.id),
        style: { cursor: 'pointer' },
      })}
      locale={{
        emptyText: <Empty description="No logs found" />,
      }}
    />
  );
};

export default LogTable;
