import React from 'react';
import { Table, Tag, Empty } from 'antd';
import { useNavigate } from 'react-router-dom';
import type { AnalysisJob } from '@/types';

interface RecentJobsTableProps {
  jobs: AnalysisJob[];
  loading: boolean;
}

const statusColors: Record<string, string> = {
  pending: 'default',
  running: 'processing',
  completed: 'success',
  failed: 'error',
};

const RecentJobsTable: React.FC<RecentJobsTableProps> = ({ jobs, loading }) => {
  const navigate = useNavigate();

  const columns = [
    { title: 'ID', dataIndex: 'id', key: 'id', width: 60 },
    {
      title: 'Name',
      dataIndex: 'name',
      key: 'name',
      ellipsis: true,
    },
    {
      title: 'Status',
      dataIndex: 'status',
      key: 'status',
      width: 120,
      render: (status: string) => (
        <Tag color={statusColors[status] || 'default'}>{status}</Tag>
      ),
    },
    {
      title: 'Created',
      dataIndex: 'created_at',
      key: 'created_at',
      width: 180,
      render: (v: string) => v ? new Date(v).toLocaleString() : '-',
    },
  ];

  return (
    <Table
      columns={columns}
      dataSource={jobs.slice(0, 5)}
      loading={loading}
      rowKey="id"
      size="small"
      pagination={false}
      locale={{
        emptyText: <Empty description="No recent jobs" />,
      }}
      onRow={(record) => ({
        onClick: () => navigate('/analysis'),
        style: { cursor: 'pointer' },
      })}
    />
  );
};

export default RecentJobsTable;
