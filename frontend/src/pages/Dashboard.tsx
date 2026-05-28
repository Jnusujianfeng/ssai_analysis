import React, { useEffect } from 'react';
import { Row, Col, Card } from 'antd';
import StatisticCards from '@/components/dashboard/StatisticCards';
import TrendChart from '@/components/dashboard/TrendChart';
import RecentJobsTable from '@/components/dashboard/RecentJobsTable';
import AlertBanner from '@/components/dashboard/AlertBanner';
import useDashboardStore from '@/store/useDashboardStore';
import useAnalysisStore from '@/store/useAnalysisStore';

const Dashboard: React.FC = () => {
  const { stats, trend, loading, errorSources, fetchStats } = useDashboardStore();
  const { jobs, fetchJobs } = useAnalysisStore();

  useEffect(() => {
    fetchStats();
    fetchJobs();
  }, []);

  return (
    <div>
      <AlertBanner errorSources={errorSources} />
      <div style={{ marginTop: 16 }}>
        <StatisticCards stats={stats} loading={loading} />
      </div>
      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} lg={14}>
          <Card title="Log Ingestion Trend (Last 7 Days)">
            <TrendChart data={trend} loading={loading} />
          </Card>
        </Col>
        <Col xs={24} lg={10}>
          <Card title="Recent Analysis Jobs">
            <RecentJobsTable jobs={jobs} loading={loading} />
          </Card>
        </Col>
      </Row>
    </div>
  );
};

export default Dashboard;
