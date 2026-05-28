import React, { useEffect, useState } from 'react';
import { Card, Button, Modal, Descriptions, Tag, message } from 'antd';
import { PlusOutlined } from '@ant-design/icons';
import FilterBar from '@/components/analysis/FilterBar';
import JobTable from '@/components/analysis/JobTable';
import NewAnalysisDrawer from '@/components/analysis/NewAnalysisDrawer';
import useAnalysisStore from '@/store/useAnalysisStore';
import type { AnalysisJob } from '@/types';

const AnalysisJobs: React.FC = () => {
  const {
    jobs, total, filters, loading,
    fetchJobs, setFilters,
  } = useAnalysisStore();

  const [drawerOpen, setDrawerOpen] = useState(false);
  const [detailModal, setDetailModal] = useState<AnalysisJob | null>(null);

  useEffect(() => {
    fetchJobs();
  }, [filters]);

  const handleViewDetail = (job: AnalysisJob) => {
    setDetailModal(job);
  };

  const statusLabels: Record<string, string> = {
    pending: 'Pending',
    running: 'Running',
    completed: 'Completed',
    failed: 'Failed',
  };

  const statusColors: Record<string, string> = {
    pending: 'default',
    running: 'processing',
    completed: 'success',
    failed: 'error',
  };

  return (
    <Card
      title="Analysis Jobs"
      extra={
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setDrawerOpen(true)}>
          New Analysis
        </Button>
      }
    >
      <FilterBar
        activeStatus={filters.status || ''}
        onChange={(status) => setFilters({ status: status || undefined })}
      />
      <JobTable
        jobs={jobs}
        loading={loading}
        total={total}
        page={filters.page}
        pageSize={filters.page_size}
        onPageChange={(page, pageSize) => setFilters({ page, page_size: pageSize })}
        onViewDetail={handleViewDetail}
      />

      <NewAnalysisDrawer open={drawerOpen} onClose={() => setDrawerOpen(false)} />

      <Modal
        title={`Job #${detailModal?.id}: ${detailModal?.name}`}
        open={!!detailModal}
        onCancel={() => setDetailModal(null)}
        footer={null}
        width={700}
      >
        {detailModal && (
          <>
            <Descriptions column={2} bordered size="small" style={{ marginBottom: 16 }}>
              <Descriptions.Item label="ID">{detailModal.id}</Descriptions.Item>
              <Descriptions.Item label="Status">
                <Tag color={statusColors[detailModal.status]}>
                  {statusLabels[detailModal.status]}
                </Tag>
              </Descriptions.Item>
              <Descriptions.Item label="Metrics">
                {Array.isArray(detailModal.metrics) ? detailModal.metrics.join(', ') : JSON.stringify(detailModal.metrics)}
              </Descriptions.Item>
              <Descriptions.Item label="Dimensions">
                {detailModal.dimensions ? (Array.isArray(detailModal.dimensions) ? detailModal.dimensions.join(', ') : JSON.stringify(detailModal.dimensions)) : '-'}
              </Descriptions.Item>
              <Descriptions.Item label="Created">
                {detailModal.created_at ? new Date(detailModal.created_at).toLocaleString() : '-'}
              </Descriptions.Item>
              <Descriptions.Item label="Completed">
                {detailModal.completed_at ? new Date(detailModal.completed_at).toLocaleString() : '-'}
              </Descriptions.Item>
            </Descriptions>

            {detailModal.result_summary && (
              <pre
                style={{
                  maxHeight: 300,
                  overflow: 'auto',
                  fontSize: 12,
                  background: '#f5f5f5',
                  padding: 8,
                  borderRadius: 4,
                }}
              >
                {JSON.stringify(detailModal.result_summary, null, 2)}
              </pre>
            )}

            {detailModal.error_message && (
              <pre
                style={{
                  color: '#ff4d4f',
                  fontSize: 12,
                  background: '#fff2f0',
                  padding: 8,
                  borderRadius: 4,
                }}
              >
                {detailModal.error_message}
              </pre>
            )}
          </>
        )}
      </Modal>
    </Card>
  );
};

export default AnalysisJobs;
