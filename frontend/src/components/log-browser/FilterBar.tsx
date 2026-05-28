import React from 'react';
import { Row, Col, Select, DatePicker, Input } from 'antd';
import dayjs from 'dayjs';
import type { LogFilters } from '@/types';

const { RangePicker } = DatePicker;

interface FilterBarProps {
  filters: LogFilters;
  sources: Array<{ id: number; name: string }>;
  onFilterChange: (filters: Partial<LogFilters>) => void;
}

const LOG_TYPES = [
  { label: 'All Types', value: '' },
  { label: 'ssai_request', value: 'ssai_request' },
  { label: 'impression', value: 'impression' },
  { label: 'error', value: 'error' },
];

const FilterBar: React.FC<FilterBarProps> = ({ filters, sources, onFilterChange }) => {
  return (
    <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
      <Col xs={24} sm={12} md={6}>
        <Select
          placeholder="Data Source"
          allowClear
          style={{ width: '100%' }}
          value={filters.source_id}
          onChange={(v) => onFilterChange({ source_id: v })}
          options={[
            { label: 'All Sources', value: undefined },
            ...sources.map((s) => ({ label: s.name, value: s.id })),
          ]}
        />
      </Col>
      <Col xs={24} sm={12} md={4}>
        <Select
          placeholder="Log Type"
          allowClear
          style={{ width: '100%' }}
          value={filters.log_type}
          onChange={(v) => onFilterChange({ log_type: v })}
          options={LOG_TYPES}
        />
      </Col>
      <Col xs={24} sm={12} md={8}>
        <RangePicker
          style={{ width: '100%' }}
          value={
            filters.start_time && filters.end_time
              ? [dayjs(filters.start_time), dayjs(filters.end_time)]
              : null
          }
          onChange={(dates) =>
            onFilterChange({
              start_time: dates?.[0]?.toISOString(),
              end_time: dates?.[1]?.toISOString(),
            })
          }
          showTime
          presets={[
            { label: 'Last 1h', value: [dayjs().subtract(1, 'hour'), dayjs()] },
            { label: 'Last 24h', value: [dayjs().subtract(24, 'hour'), dayjs()] },
            { label: 'Last 7d', value: [dayjs().subtract(7, 'day'), dayjs()] },
          ]}
        />
      </Col>
      <Col xs={24} sm={12} md={6}>
        <Input.Search
          placeholder="Full-text search..."
          allowClear
          value={filters.q}
          onChange={(e) => onFilterChange({ q: e.target.value })}
          onSearch={() => onFilterChange({ q: filters.q })}
        />
      </Col>
    </Row>
  );
};

export default FilterBar;
