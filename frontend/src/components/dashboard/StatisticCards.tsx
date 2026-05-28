import React from 'react';
import { Row, Col, Card, Statistic, Skeleton } from 'antd';
import {
  DatabaseOutlined,
  CloudDownloadOutlined,
  BarChartOutlined,
  FileTextOutlined,
} from '@ant-design/icons';
import type { DashboardStats } from '@/types';

interface StatisticCardsProps {
  stats: DashboardStats;
  loading: boolean;
}

const StatisticCards: React.FC<StatisticCardsProps> = ({ stats, loading }) => {
  if (loading) {
    return (
      <Row gutter={[16, 16]}>
        {[1, 2, 3, 4].map((i) => (
          <Col xs={24} sm={12} lg={6} key={i}>
            <Card><Skeleton active paragraph={{ rows: 1 }} /></Card>
          </Col>
        ))}
      </Row>
    );
  }

  const cards = [
    {
      title: 'Data Sources',
      value: stats.data_source_count,
      icon: <DatabaseOutlined style={{ color: '#1890ff' }} />,
    },
    {
      title: 'Log Entries',
      value: stats.log_count,
      icon: <CloudDownloadOutlined style={{ color: '#52c41a' }} />,
    },
    {
      title: 'Analysis Jobs',
      value: stats.job_count,
      icon: <BarChartOutlined style={{ color: '#722ed1' }} />,
    },
    {
      title: 'Reports',
      value: stats.report_count,
      icon: <FileTextOutlined style={{ color: '#fa8c16' }} />,
    },
  ];

  return (
    <Row gutter={[16, 16]}>
      {cards.map((card) => (
        <Col xs={24} sm={12} lg={6} key={card.title}>
          <Card hoverable>
            <Statistic title={card.title} value={card.value} prefix={card.icon} />
          </Card>
        </Col>
      ))}
    </Row>
  );
};

export default StatisticCards;
