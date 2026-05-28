import React, { useEffect, useState } from 'react';
import { Card, Empty, Spin, Table, Statistic, Row, Col } from 'antd';
import { analysisApi } from '@/services/api';
import LineChart from '@/components/charts/LineChart';
import BarChart from '@/components/charts/BarChart';

interface PreviewPanelProps {
  formValues: Record<string, any>;
}

const PreviewPanel: React.FC<PreviewPanelProps> = ({ formValues }) => {
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<Record<string, any> | null>(null);

  useEffect(() => {
    if (!formValues.metrics || formValues.metrics.length === 0) {
      setResult(null);
      return;
    }

    const fetchPreview = async () => {
      setLoading(true);
      try {
        const res = await analysisApi.createJob({
          name: '_preview_',
          metrics: formValues.metrics,
          dimensions: formValues.dimensions,
          filters: formValues.filters,
        });
        setResult(res.data.data.result_summary);
      } catch {
        setResult(null);
      } finally {
        setLoading(false);
      }
    };

    const timer = setTimeout(fetchPreview, 500);
    return () => clearTimeout(timer);
  }, [formValues]);

  if (!formValues.metrics || formValues.metrics.length === 0) {
    return (
      <Card title="Preview">
        <Empty description="Select metrics to see preview" />
      </Card>
    );
  }

  if (loading) {
    return (
      <Card title="Preview">
        <div style={{ textAlign: 'center', padding: 48 }}>
          <Spin tip="Generating preview..." />
        </div>
      </Card>
    );
  }

  if (!result) {
    return (
      <Card title="Preview">
        <Empty description="No preview data" />
      </Card>
    );
  }

  const template = formValues.template || 'summary';
  const summary = result.summary || {};
  const series = result.series || [];

  return (
    <Card title="Preview">
      {/* Summary cards */}
      {Object.keys(summary).length > 0 && (
        <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
          {Object.entries(summary).slice(0, 4).map(([key, val]) => (
            <Col span={12} key={key}>
              <Card size="small">
                <Statistic
                  title={key}
                  value={typeof val === 'number' ? val : String(val)}
                  valueStyle={{ fontSize: 20 }}
                />
              </Card>
            </Col>
          ))}
        </Row>
      )}

      {/* Template-specific visualization */}
      {template === 'trend' && series.length > 0 && (
        <LineChart
          xData={series.map((s: any) => s.dimensions?.time || '')}
          series={
            formValues.metrics?.map((m: string) => ({
              name: m,
              data: series.map((s: any) => s.metrics?.[m] || 0),
            })) || []
          }
          height={300}
        />
      )}

      {template === 'comparison' && series.length > 0 && (
        <BarChart
          xData={series.map((s: any) => Object.values(s.dimensions || {}).join(' / '))}
          series={
            formValues.metrics?.map((m: string) => ({
              name: m,
              data: series.map((s: any) => s.metrics?.[m] || 0),
            })) || []
          }
          height={300}
        />
      )}

      {/* Data table */}
      {series.length > 0 && (
        <Table
          size="small"
          columns={[
            ...(series[0]?.dimensions
              ? Object.keys(series[0].dimensions).map((key) => ({
                  title: key,
                  dataIndex: ['dimensions', key],
                  key,
                }))
              : []),
            ...(series[0]?.metrics
              ? Object.keys(series[0].metrics).map((key) => ({
                  title: key,
                  dataIndex: ['metrics', key],
                  key,
                }))
              : []),
          ]}
          dataSource={series}
          rowKey={(_, i) => String(i)}
          pagination={false}
          scroll={{ y: 200 }}
        />
      )}
    </Card>
  );
};

export default PreviewPanel;
