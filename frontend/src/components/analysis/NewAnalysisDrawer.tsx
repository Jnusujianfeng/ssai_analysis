import React, { useEffect, useState } from 'react';
import {
  Drawer, Steps, Button, Form, Input, Checkbox, Select, DatePicker,
  Space, message, Descriptions, Card,
} from 'antd';
import dayjs from 'dayjs';
import useAnalysisStore from '@/store/useAnalysisStore';
import type { CreateAnalysisJobPayload } from '@/types';

const { Step } = Steps;
const { RangePicker } = DatePicker;

interface NewAnalysisDrawerProps {
  open: boolean;
  onClose: () => void;
}

const NewAnalysisDrawer: React.FC<NewAnalysisDrawerProps> = ({ open, onClose }) => {
  const [form] = Form.useForm();
  const { metrics, dimensions, fetchMetrics, fetchDimensions, createJob } = useAnalysisStore();
  const [currentStep, setCurrentStep] = useState(0);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (open) {
      fetchMetrics();
      fetchDimensions();
      setCurrentStep(0);
      form.resetFields();
    }
  }, [open]);

  const handleNext = async () => {
    try {
      await form.validateFields();
      setCurrentStep((s) => Math.min(s + 1, 3));
    } catch {
      // validation failed
    }
  };

  const handleSubmit = async () => {
    try {
      const values = await form.validateFields();
      setSubmitting(true);

      const filters: Record<string, any> = {};
      if (values.source_id) filters.source_id = values.source_id;
      if (values.log_type) filters.log_type = values.log_type;
      if (values.time_range) {
        filters.start_time = values.time_range[0]?.toISOString();
        filters.end_time = values.time_range[1]?.toISOString();
      }

      const payload: CreateAnalysisJobPayload = {
        name: values.name,
        metrics: values.metrics || [],
        dimensions: values.dimensions || [],
        filters: Object.keys(filters).length > 0 ? filters : undefined,
      };

      await createJob(payload);
      message.success('Analysis job created successfully');
      setSubmitting(false);
      onClose();
    } catch (e: any) {
      setSubmitting(false);
      if (e.errorFields) return;
      message.error('Failed to create analysis job');
    }
  };

  const selectedMetrics = Form.useWatch('metrics', form) || [];
  const selectedDims = Form.useWatch('dimensions', form) || [];

  return (
    <Drawer
      title="New Analysis Job"
      placement="right"
      width={600}
      open={open}
      onClose={onClose}
      footer={
        <Space style={{ float: 'right' }}>
          {currentStep > 0 && (
            <Button onClick={() => setCurrentStep((s) => s - 1)}>Previous</Button>
          )}
          {currentStep < 3 ? (
            <Button type="primary" onClick={handleNext}>Next</Button>
          ) : (
            <Button type="primary" loading={submitting} onClick={handleSubmit}>
              Submit
            </Button>
          )}
        </Space>
      }
    >
      <Steps current={currentStep} size="small" style={{ marginBottom: 24 }}>
        <Step title="Name" />
        <Step title="Metrics" />
        <Step title="Dimensions & Filters" />
        <Step title="Confirm" />
      </Steps>

      <Form form={form} layout="vertical">
        {currentStep === 0 && (
          <Form.Item
            name="name"
            label="Job Name"
            rules={[{ required: true, message: 'Please enter a job name' }]}
          >
            <Input placeholder="e.g. Yesterday's Fill Rate Analysis" />
          </Form.Item>
        )}

        {currentStep === 1 && (
          <Form.Item
            name="metrics"
            label="Select Metrics"
            rules={[{ required: true, message: 'Please select at least one metric' }]}
          >
            <Checkbox.Group>
              <Space direction="vertical" style={{ width: '100%' }}>
                {metrics.map((m) => (
                  <Checkbox key={m.name} value={m.name}>
                    {m.label} (<code>{m.type}</code>)
                  </Checkbox>
                ))}
              </Space>
            </Checkbox.Group>
          </Form.Item>
        )}

        {currentStep === 2 && (
          <>
            <Form.Item name="dimensions" label="Select Dimensions">
              <Checkbox.Group>
                <Space wrap>
                  {dimensions.map((d) => (
                    <Checkbox key={d.name} value={d.name}>
                      {d.label}
                    </Checkbox>
                  ))}
                </Space>
              </Checkbox.Group>
            </Form.Item>

            <Form.Item name="source_id" label="Data Source">
              <Select
                allowClear
                placeholder="Filter by source (optional)"
                options={[{ label: 'All Sources', value: undefined }]}
              />
            </Form.Item>

            <Form.Item name="log_type" label="Log Type">
              <Select
                allowClear
                placeholder="Filter by log type (optional)"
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
                ]}
              />
            </Form.Item>
          </>
        )}

        {currentStep === 3 && (
          <Card title="Job Summary" size="small">
            <Descriptions column={1} size="small">
              <Descriptions.Item label="Name">
                {form.getFieldValue('name')}
              </Descriptions.Item>
              <Descriptions.Item label="Metrics">
                {selectedMetrics.join(', ') || 'None'}
              </Descriptions.Item>
              <Descriptions.Item label="Dimensions">
                {selectedDims.join(', ') || 'None'}
              </Descriptions.Item>
            </Descriptions>
          </Card>
        )}
      </Form>
    </Drawer>
  );
};

export default NewAnalysisDrawer;
