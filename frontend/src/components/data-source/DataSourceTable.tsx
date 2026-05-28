import React from 'react';
import { Table, Tag, Button, Space, Tooltip, Empty } from 'antd';
import { SyncOutlined, DeleteOutlined } from '@ant-design/icons';
import type { DataSource } from '@/types';

interface DataSourceTableProps {
  sources: DataSource[];
  loading: boolean;
  total: number;
  page: number;
  pageSize: number;
  onPageChange: (page: number, pageSize: number) => void;
  onSync: (id: number) => void;
  onDelete: (id: number) => void;
}

const statusColors: Record<string, string> = {
  active: 'green',
  inactive: 'default',
  error: 'red',
};

const typeColors: Record<string, string> = {
  mysql: 'blue',
  file: 'purple',
};

const DataSourceTable: React.FC<DataSourceTableProps> = ({
  sources,
  loading,
  total,
  page,
  pageSize,
  onPageChange,
  onSync,
  onDelete,
}) => {
  const columns = [
    { title: 'ID', dataIndex: 'id', key: 'id', width: 60 },
    { title: 'Name', dataIndex: 'name', key: 'name', ellipsis: true },
    {
      title: 'Type',
      dataIndex: 'source_type',
      key: 'source_type',
      width: 100,
      render: (type: string) => <Tag color={typeColors[type]}>{type}</Tag>,
    },
    {
      title: 'Status',
      dataIndex: 'status',
      key: 'status',
      width: 100,
      render: (status: string) => (
        <Tag color={statusColors[status]}>{status}</Tag>
      ),
    },
    {
      title: 'Last Sync',
      dataIndex: 'last_sync_at',
      key: 'last_sync_at',
      width: 180,
      render: (v: string | null) =>
        v ? new Date(v).toLocaleString() : '-',
    },
    {
      title: 'Actions',
      key: 'actions',
      width: 120,
      render: (_: any, record: DataSource) => (
        <Space>
          <Tooltip title="Sync now">
            <Button
              type="link"
              icon={<SyncOutlined />}
              onClick={() => onSync(record.id)}
            />
          </Tooltip>
          <Tooltip title="Delete">
            <Button
              type="link"
              danger
              icon={<DeleteOutlined />}
              onClick={() => onDelete(record.id)}
            />
          </Tooltip>
        </Space>
      ),
    },
  ];

  return (
    <Table
      columns={columns}
      dataSource={sources}
      loading={loading}
      rowKey="id"
      pagination={{
        current: page,
        pageSize: pageSize,
        total: total,
        showSizeChanger: true,
        showTotal: (t) => `Total ${t} sources`,
        onChange: onPageChange,
      }}
      locale={{
        emptyText: <Empty description="No data sources configured" />,
      }}
    />
  );
};

export default DataSourceTable;
