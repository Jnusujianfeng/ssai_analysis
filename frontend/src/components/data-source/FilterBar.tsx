import React from 'react';
import { Row, Col, Select, Input, Space } from 'antd';

interface SourceFilters {
  source_type?: string;
  status?: string;
  q?: string;
}

interface FilterBarProps {
  filters: SourceFilters;
  onChange: (filters: Partial<SourceFilters>) => void;
}

const FilterBar: React.FC<FilterBarProps> = ({ filters, onChange }) => {
  return (
    <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
      <Col xs={24} sm={8} md={6}>
        <Select
          placeholder="Source Type"
          allowClear
          style={{ width: '100%' }}
          value={filters.source_type}
          onChange={(v) => onChange({ source_type: v })}
          options={[
            { label: 'All Types', value: undefined },
            { label: 'MySQL', value: 'mysql' },
            { label: 'File', value: 'file' },
          ]}
        />
      </Col>
      <Col xs={24} sm={8} md={6}>
        <Select
          placeholder="Status"
          allowClear
          style={{ width: '100%' }}
          value={filters.status}
          onChange={(v) => onChange({ status: v })}
          options={[
            { label: 'All Status', value: undefined },
            { label: 'Active', value: 'active' },
            { label: 'Inactive', value: 'inactive' },
            { label: 'Error', value: 'error' },
          ]}
        />
      </Col>
      <Col xs={24} sm={8} md={6}>
        <Input.Search
          placeholder="Search by name"
          allowClear
          value={filters.q}
          onChange={(e) => onChange({ q: e.target.value })}
          onSearch={() => onChange({ q: filters.q })}
        />
      </Col>
    </Row>
  );
};

export default FilterBar;
