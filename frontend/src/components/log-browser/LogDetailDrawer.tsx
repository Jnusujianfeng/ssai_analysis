import React from 'react';
import { Drawer, Descriptions, Card, Spin, Tag, Empty } from 'antd';
import type { LogEntry } from '@/types';

interface LogDetailDrawerProps {
  open: boolean;
  log: LogEntry | null;
  loading: boolean;
  onClose: () => void;
}

const typeColors: Record<string, string> = {
  ssai_request: 'blue',
  impression: 'green',
  error: 'red',
};

const LogDetailDrawer: React.FC<LogDetailDrawerProps> = ({
  open,
  log,
  loading,
  onClose,
}) => {
  return (
    <Drawer
      title={log ? `Log #${log.id}` : 'Log Detail'}
      placement="right"
      width={640}
      open={open}
      onClose={onClose}
      loading={loading}
    >
      {loading ? (
        <div style={{ textAlign: 'center', padding: 48 }}>
          <Spin size="large" />
        </div>
      ) : !log ? (
        <Empty description="No log selected" />
      ) : (
        <>
          <Descriptions column={2} bordered size="small" style={{ marginBottom: 16 }}>
            <Descriptions.Item label="ID">{log.id}</Descriptions.Item>
            <Descriptions.Item label="Source ID">{log.source_id}</Descriptions.Item>
            <Descriptions.Item label="Type">
              <Tag color={typeColors[log.log_type] || 'default'}>{log.log_type}</Tag>
            </Descriptions.Item>
            <Descriptions.Item label="Batch ID">{log.batch_id || '-'}</Descriptions.Item>
            <Descriptions.Item label="Log Time" span={2}>
              {log.log_time ? new Date(log.log_time).toLocaleString() : '-'}
            </Descriptions.Item>
            <Descriptions.Item label="Ingested At" span={2}>
              {log.ingested_at ? new Date(log.ingested_at).toLocaleString() : '-'}
            </Descriptions.Item>
          </Descriptions>

          <Card title="Raw Data" size="small" style={{ marginBottom: 16 }}>
            <pre
              style={{
                maxHeight: 200,
                overflow: 'auto',
                fontSize: 12,
                background: '#f5f5f5',
                padding: 8,
                borderRadius: 4,
                whiteSpace: 'pre-wrap',
                wordBreak: 'break-all',
              }}
            >
              {log.raw_data || '-'}
            </pre>
          </Card>

          <Card title="Parsed Data" size="small">
            <pre
              style={{
                maxHeight: 400,
                overflow: 'auto',
                fontSize: 12,
                background: '#f5f5f5',
                padding: 8,
                borderRadius: 4,
                whiteSpace: 'pre-wrap',
                wordBreak: 'break-all',
              }}
            >
              {log.parsed_data
                ? JSON.stringify(log.parsed_data, null, 2)
                : 'No parsed data'}
            </pre>
          </Card>
        </>
      )}
    </Drawer>
  );
};

export default LogDetailDrawer;
