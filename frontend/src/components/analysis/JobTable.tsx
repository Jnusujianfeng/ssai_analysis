import React from 'react';
import { Table, Tag, Button, Space, Empty, Tooltip } from 'antd';
import { EyeOutlined } from '@ant-design/icons';
import type { AnalysisJob } from '@/types';

const statusColors: Record<string, string> = {
  pending: 'default',
  running: 'processing',
  completed: 'success',
  failed: 'error',
};

const statusLabels: Record<string, string> = {
  pending: 'Pending',
  running: 'Running',
  completed: 'Completed',
  failed: 'Failed',
};

interface JobTableProps {
  jobs: AnalysisJob[];
  loading: boolean;
  total: number;
  page: number;
  pageSize: number;
  onPageChange: (page: number, pageSize: number) => void;
  onViewDetail: (job: AnalysisJob) => void;
}

const JobTable: React.FC<JobTableProps> = ({
  jobs,
  loading,
  total,
  page,
  pageSize,
  onPageChange,
  onViewDetail,
}) => {
  const columns = [
    { title: 'ID', dataIndex: 'id', key: 'id', width: 60 },
    { title: 'Name', dataIndex: 'name', key: 'name', ellipsis: true },
    {
      title: 'Metrics',
      dataIndex: 'metrics',
      key: 'metrics',
      width: 250,
      ellipsis: true,
      render: (metrics: string[]) =>
        metrics?.map((m) => <Tag key={m}>{m}</Tag>) || '-',
    },
    {
      title: 'Status',
      dataIndex: 'status',
      key: 'status',
      width: 120,
      render: (status: string) => (
        <Tag color={statusColors[status]}>{statusLabels[status] || status}</Tag>
      ),
    },
    {
      title: 'Created',
      dataIndex: 'created_at',
      key: 'created_at',
      width: 180,
      render: (v: string) => (v ? new Date(v).toLocaleString() : '-'),
    },
    {
      title: 'Actions',
      key: 'actions',
      width: 80,
      render: (_: any, record: AnalysisJob) => (
        <Tooltip title="View details">
          <Button
            type="link"
            icon={<EyeOutlined />}
            onClick={() => onViewDetail(record)}
          />
        </Tooltip>
      ),
    },
  ];

  return (
    <Table
      columns={columns}
      dataSource={jobs}
      loading={loading}
      rowKey="id"
      pagination={{
        current: page,
        pageSize: pageSize,
        total: total,
        showSizeChanger: true,
        showTotal: (t) => `Total ${t} jobs`,
        onChange: onPageChange,
      }}
      locale={{
        emptyText: <Empty description="No analysis jobs" />,
      }}
    />
  );
};

export default JobTable;
