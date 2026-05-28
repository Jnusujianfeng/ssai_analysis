import React, { useEffect, useState } from 'react';
import {
  Card, Form, Input, Select, Button, Row, Col,
  DatePicker, Space, message, Switch,
} from 'antd';
import { useNavigate } from 'react-router-dom';
import dayjs from 'dayjs';
import PreviewPanel from '@/components/reports/PreviewPanel';
import useReportStore from '@/store/useReportStore';
import useAnalysisStore from '@/store/useAnalysisStore';
import type { CreateReportPayload } from '@/types';

const { RangePicker } = DatePicker;

const ReportBuilder: React.FC = () => {
  const [form] = Form.useForm();
  const navigate = useNavigate();
  const { templates, fetchTemplates, createReport } = useReportStore();
  const { metrics, dimensions, fetchMetrics, fetchDimensions } = useAnalysisStore();
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    fetchTemplates();
    fetchMetrics();
    fetchDimensions();
  }, []);

  const handlePreview = () => {
    // Triggered by watching form values in PreviewPanel
  };

  const handleSave = async () => {
    try {
      const values = await form.validateFields();
      setLoading(true);

      const filters: Record<string, any> = {};
      if (values.source_id) filters.source_id = values.source_id;
      if (values.log_type) filters.log_type = values.log_type;
      if (values.time_range) {
        filters.start_time = values.time_range[0]?.toISOString();
        filters.end_time = values.time_range[1]?.toISOString();
      }

      const payload: CreateReportPayload = {
        name: values.name,
        config: {
          metrics: values.metrics || [],
          dimensions: values.dimensions || [],
          filters: Object.keys(filters).length > 0 ? filters : undefined,
          granularity: values.granularity || 'day',
        },
        template: values.template || 'summary',
        schedule: values.schedule || undefined,
      };

      await createReport(payload);
      message.success('Report saved successfully');
      setLoading(false);
      navigate('/reports');
    } catch (e: any) {
      setLoading(false);
      if (e.errorFields) return;
      message.error('Failed to save report');
    }
  };

  const formValues = Form.useWatch([], form);

  return (
    <Card title="Report Builder">
      <Row gutter={24}>
        <Col xs={24} lg={14}>
          <Form form={form} layout="vertical">
            <Form.Item
              name="name"
              label="Report Name"
              rules={[{ required: true, message: 'Please enter a report name' }]}
            >
              <Input placeholder="e.g. Daily Report - Ad Slot Performance" />
            </Form.Item>

            <Form.Item
              name="metrics"
              label="Metrics"
              rules={[{ required: true, message: 'Please select at least one metric' }]}
            >
              <Select
                mode="multiple"
                placeholder="Select metrics"
                options={metrics.map((m) => ({
                  label: `${m.label} (${m.type})`,
                  value: m.name,
                }))}
              />
            </Form.Item>

            <Form.Item name="dimensions" label="Dimensions">
              <Select
                mode="multiple"
                placeholder="Select dimensions (optional)"
                options={dimensions.map((d) => ({
                  label: d.label,
                  value: d.name,
                }))}
              />
            </Form.Item>

            <Form.Item name="template" label="Template" initialValue="summary">
              <Select
                placeholder="Select template"
                options={templates.map((t) => ({
                  label: t.name,
                  value: t.id,
                }))}
              />
            </Form.Item>

            <Form.Item name="schedule" label="Schedule (Cron Expression)">
              <Input placeholder="e.g. 0 8 * * * (daily at 8am)" />
            </Form.Item>

            <Card title="Filters" size="small" style={{ marginBottom: 16 }}>
              <Form.Item name="source_id" label="Data Source">
                <Select
                  allowClear
                  placeholder="All sources"
                  options={[{ label: 'All Sources', value: undefined }]}
                />
              </Form.Item>

              <Form.Item name="log_type" label="Log Type">
                <Select
                  allowClear
                  placeholder="All types"
                  options={[
                    { label: 'ssai_request', value: 'ssai_request' },
                    { label: 'impression', value: 'impression' },
                    { label: 'error', value: 'error' },
                  ]}
                />
              </Form.Item>

              <Form.Item name="time_range" label="Time Range">
                <RangePicker
                  style={{ width: '100%' }}
                  showTime
                  presets={[
                    { label: 'Last 24h', value: [dayjs().subtract(24, 'hour'), dayjs()] },
                    { label: 'Last 7d', value: [dayjs().subtract(7, 'day'), dayjs()] },
                    { label: 'Last 30d', value: [dayjs().subtract(30, 'day'), dayjs()] },
                    { label: 'This Month', value: [dayjs().startOf('month'), dayjs()] },
                  ]}
                />
              </Form.Item>
            </Card>

            <Space>
              <Button type="primary" onClick={handleSave} loading={loading}>
                Save Report
              </Button>
              <Button onClick={() => navigate('/reports')}>Cancel</Button>
            </Space>
          </Form>
        </Col>

        <Col xs={24} lg={10}>
          <PreviewPanel formValues={formValues || {}} />
        </Col>
      </Row>
    </Card>
  );
};

export default ReportBuilder;
