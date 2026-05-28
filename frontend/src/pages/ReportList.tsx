import React, { useEffect } from 'react';
import { Card, Button, Space, Modal, message } from 'antd';
import { PlusOutlined } from '@ant-design/icons';
import { useNavigate } from 'react-router-dom';
import ReportTable from '@/components/reports/ReportTable';
import useReportStore from '@/store/useReportStore';

const ReportList: React.FC = () => {
  const navigate = useNavigate();
  const { reports, loading, fetchReports, deleteReport } = useReportStore();

  useEffect(() => {
    fetchReports();
  }, []);

  const handleDelete = (id: number) => {
    Modal.confirm({
      title: 'Delete Report',
      content: 'Are you sure you want to delete this report? Related exports will also be removed.',
      okText: 'Delete',
      okType: 'danger',
      cancelText: 'Cancel',
      onOk: async () => {
        try {
          await deleteReport(id);
          message.success('Report deleted');
        } catch {
          message.error('Failed to delete report');
        }
      },
    });
  };

  const handleView = (id: number) => {
    navigate(`/reports/${id}`);
  };

  return (
    <Card
      title="Reports"
      extra={
        <Space>
          <Button type="primary" icon={<PlusOutlined />} onClick={() => navigate('/reports/builder')}>
            New Report
          </Button>
        </Space>
      }
    >
      <ReportTable
        reports={reports}
        loading={loading}
        onView={handleView}
        onDelete={handleDelete}
      />
    </Card>
  );
};

export default ReportList;
