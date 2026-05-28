import React, { useEffect, useState } from 'react';
import { Card, Button, Space, Modal, message } from 'antd';
import { DatabaseOutlined, FileOutlined } from '@ant-design/icons';
import FilterBar from '@/components/data-source/FilterBar';
import DataSourceTable from '@/components/data-source/DataSourceTable';
import AddMySQLModal from '@/components/data-source/AddMySQLModal';
import AddFileModal from '@/components/data-source/AddFileModal';
import useDataSourceStore from '@/store/useDataSourceStore';

const DataSourceList: React.FC = () => {
  const {
    sources, total, filters, loading,
    fetchSources, setFilters, deleteSource, syncSource,
  } = useDataSourceStore();

  const [mysqlModalOpen, setMysqlModalOpen] = useState(false);
  const [fileModalOpen, setFileModalOpen] = useState(false);

  useEffect(() => {
    fetchSources();
  }, [filters]);

  const handleDelete = (id: number) => {
    Modal.confirm({
      title: 'Delete Data Source',
      content: 'Are you sure you want to delete this data source? This action cannot be undone.',
      okText: 'Delete',
      okType: 'danger',
      cancelText: 'Cancel',
      onOk: async () => {
        try {
          await deleteSource(id);
          message.success('Data source deleted');
        } catch {
          message.error('Failed to delete data source');
        }
      },
    });
  };

  const handleSync = async (id: number) => {
    try {
      await syncSource(id);
      message.success('Sync triggered successfully');
    } catch {
      message.error('Failed to trigger sync');
    }
  };

  return (
    <Card
      title="Data Sources"
      extra={
        <Space>
          <Button
            type="primary"
            icon={<DatabaseOutlined />}
            onClick={() => setMysqlModalOpen(true)}
          >
            Add MySQL
          </Button>
          <Button
            icon={<FileOutlined />}
            onClick={() => setFileModalOpen(true)}
          >
            Add File Source
          </Button>
        </Space>
      }
    >
      <FilterBar
        filters={{
          source_type: filters.source_type,
          status: filters.status,
        }}
        onChange={(partial) => setFilters(partial)}
      />
      <DataSourceTable
        sources={sources}
        loading={loading}
        total={total}
        page={filters.page}
        pageSize={filters.page_size}
        onPageChange={(page, pageSize) => setFilters({ page, page_size: pageSize })}
        onSync={handleSync}
        onDelete={handleDelete}
      />
      <AddMySQLModal open={mysqlModalOpen} onClose={() => setMysqlModalOpen(false)} />
      <AddFileModal open={fileModalOpen} onClose={() => setFileModalOpen(false)} />
    </Card>
  );
};

export default DataSourceList;
