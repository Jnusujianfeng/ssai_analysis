import React from 'react';
import { Modal, Form, Input, InputNumber, message } from 'antd';
import useDataSourceStore from '@/store/useDataSourceStore';

interface AddMySQLModalProps {
  open: boolean;
  onClose: () => void;
}

const AddMySQLModal: React.FC<AddMySQLModalProps> = ({ open, onClose }) => {
  const [form] = Form.useForm();
  const { addMySQLSource } = useDataSourceStore();

  const handleOk = async () => {
    try {
      const values = await form.validateFields();
      await addMySQLSource({
        name: values.name,
        config: {
          host: values.host,
          port: values.port || 3306,
          user: values.user,
          password: values.password,
          database: values.database,
          query: values.query,
          incremental_key: values.incremental_key || 'create_time',
          incremental_type: values.incremental_type || 'timestamp',
        },
      });
      message.success('MySQL source added successfully');
      form.resetFields();
      onClose();
    } catch (e: any) {
      if (e.errorFields) return; // validation error
      message.error('Failed to add MySQL source');
    }
  };

  return (
    <Modal
      title="Add MySQL Data Source"
      open={open}
      onOk={handleOk}
      onCancel={() => { form.resetFields(); onClose(); }}
      okText="Add"
      cancelText="Cancel"
      width={600}
    >
      <Form form={form} layout="vertical">
        <Form.Item name="name" label="Source Name" rules={[{ required: true, message: 'Please enter a name' }]}>
          <Input placeholder="e.g. Production Ad Logs" />
        </Form.Item>
        <Form.Item name="host" label="Host" rules={[{ required: true, message: 'Please enter host' }]}>
          <Input placeholder="e.g. 192.168.1.100" />
        </Form.Item>
        <Form.Item name="port" label="Port" initialValue={3306}>
          <InputNumber min={1} max={65535} style={{ width: '100%' }} />
        </Form.Item>
        <Form.Item name="database" label="Database" rules={[{ required: true, message: 'Please enter database name' }]}>
          <Input placeholder="e.g. ad_logs" />
        </Form.Item>
        <Form.Item name="user" label="User" rules={[{ required: true, message: 'Please enter user' }]}>
          <Input placeholder="e.g. reader" />
        </Form.Item>
        <Form.Item name="password" label="Password" rules={[{ required: true, message: 'Please enter password' }]}>
          <Input.Password placeholder="Connection password" />
        </Form.Item>
        <Form.Item name="query" label="SQL Query">
          <Input.TextArea rows={2} placeholder="SELECT * FROM bid_requests WHERE $__CONDITIONS__" />
        </Form.Item>
        <Form.Item name="incremental_key" label="Incremental Key" initialValue="create_time">
          <Input placeholder="e.g. create_time or id" />
        </Form.Item>
      </Form>
    </Modal>
  );
};

export default AddMySQLModal;
