import React from 'react';
import { Table, Tag, Button, Space, Dropdown, Modal, message } from 'antd';
import { EyeOutlined, DownloadOutlined, DeleteOutlined, MoreOutlined } from '@ant-design/icons';
import type { Report } from '@/types';
import { exportApi } from '@/services/api';

interface ReportTableProps {
  reports: Report[];
  loading: boolean;
  onView: (id: number) => void;
  onDelete: (id: number) => void;
}

const templateColors: Record<string, string> = {
  summary: 'blue',
  trend: 'green',
  comparison: 'purple',
  geo: 'orange',
};

const ReportTable: React.FC<ReportTableProps> = ({ reports, loading, onView, onDelete }) => {
  const handleExport = async (reportId: number, format: string) => {
    try {
      if (format === 'pdf') await exportApi.pdf(reportId);
      else if (format === 'excel') await exportApi.excel(reportId);
      else if (format === 'csv') await exportApi.csv(reportId);
      message.success(`${format.toUpperCase()} export triggered`);
    } catch {
      message.error(`Failed to trigger ${format} export`);
    }
  };

  const columns = [
    { title: 'ID', dataIndex: 'id', key: 'id', width: 60 },
    { title: 'Name', dataIndex: 'name', key: 'name', ellipsis: true },
    {
      title: 'Template',
      dataIndex: 'template',
      key: 'template',
      width: 130,
      render: (t: string | null) =>
        t ? <Tag color={templateColors[t] || 'default'}>{t}</Tag> : '-',
    },
    {
      title: 'Schedule',
      dataIndex: 'schedule',
      key: 'schedule',
      width: 130,
      render: (s: string | null) => s || 'Manual',
    },
    {
      title: 'Updated',
      dataIndex: 'updated_at',
      key: 'updated_at',
      width: 180,
      render: (v: string) => (v ? new Date(v).toLocaleString() : '-'),
    },
    {
      title: 'Actions',
      key: 'actions',
      width: 200,
      render: (_: any, record: Report) => (
        <Space>
          <Button type="link" size="small" icon={<EyeOutlined />} onClick={() => onView(record.id)}>
            View
          </Button>
          <Dropdown
            menu={{
              items: [
                { key: 'pdf', label: 'Export PDF', onClick: () => handleExport(record.id, 'pdf') },
                { key: 'excel', label: 'Export Excel', onClick: () => handleExport(record.id, 'excel') },
                { key: 'csv', label: 'Export CSV', onClick: () => handleExport(record.id, 'csv') },
              ],
            }}
            trigger={['click']}
          >
            <Button type="link" size="small" icon={<DownloadOutlined />}>
              Export
            </Button>
          </Dropdown>
          <Button
            type="link"
            size="small"
            danger
            icon={<DeleteOutlined />}
            onClick={() => onDelete(record.id)}
          />
        </Space>
      ),
    },
  ];

  return (
    <Table
      columns={columns}
      dataSource={reports}
      loading={loading}
      rowKey="id"
      pagination={{ showSizeChanger: true, showTotal: (t) => `Total ${t} reports` }}
    />
  );
};

export default ReportTable;
