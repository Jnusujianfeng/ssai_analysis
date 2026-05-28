import React from 'react';
import { Modal, Form, Input, Select, Switch, message } from 'antd';
import useDataSourceStore from '@/store/useDataSourceStore';

interface AddFileModalProps {
  open: boolean;
  onClose: () => void;
}

const AddFileModal: React.FC<AddFileModalProps> = ({ open, onClose }) => {
  const [form] = Form.useForm();
  const { addFileSource } = useDataSourceStore();

  const handleOk = async () => {
    try {
      const values = await form.validateFields();
      await addFileSource({
        name: values.name,
        config: {
          path: values.path,
          file_pattern: values.file_pattern || '*.log',
          format: values.format || 'csv',
          delimiter: values.delimiter || ',',
          auto_ingest: values.auto_ingest || false,
          watch_subdirectories: values.watch_subdirectories || false,
        },
      });
      message.success('File source added successfully');
      form.resetFields();
      onClose();
    } catch (e: any) {
      if (e.errorFields) return;
      message.error('Failed to add file source');
    }
  };

  return (
    <Modal
      title="Add File Data Source"
      open={open}
      onOk={handleOk}
      onCancel={() => { form.resetFields(); onClose(); }}
      okText="Add"
      cancelText="Cancel"
      width={600}
    >
      <Form form={form} layout="vertical">
        <Form.Item name="name" label="Source Name" rules={[{ required: true, message: 'Please enter a name' }]}>
          <Input placeholder="e.g. CDN Logs" />
        </Form.Item>
        <Form.Item name="path" label="Directory Path" rules={[{ required: true, message: 'Please enter path' }]}>
          <Input placeholder="e.g. /data/logs/ssai/" />
        </Form.Item>
        <Form.Item name="file_pattern" label="File Pattern" initialValue="*.log">
          <Input placeholder="e.g. *.log, *.csv" />
        </Form.Item>
        <Form.Item name="format" label="Format" initialValue="csv">
          <Select
            options={[
              { label: 'CSV', value: 'csv' },
              { label: 'JSON', value: 'json' },
              { label: 'JSONL', value: 'jsonl' },
              { label: 'Plain Text', value: 'plain' },
            ]}
          />
        </Form.Item>
        <Form.Item name="delimiter" label="Delimiter" initialValue=",">
          <Input placeholder="e.g. , or |" />
        </Form.Item>
        <Form.Item name="auto_ingest" label="Auto-Ingest" valuePropName="checked">
          <Switch />
        </Form.Item>
        <Form.Item name="watch_subdirectories" label="Watch Subdirectories" valuePropName="checked">
          <Switch />
        </Form.Item>
      </Form>
    </Modal>
  );
};

export default AddFileModal;
