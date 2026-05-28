import React from 'react';
import { Tabs } from 'antd';

interface FilterBarProps {
  activeStatus: string;
  onChange: (status: string) => void;
}

const STATUS_TABS = [
  { key: '', label: 'All' },
  { key: 'pending', label: 'Pending' },
  { key: 'running', label: 'Running' },
  { key: 'completed', label: 'Completed' },
  { key: 'failed', label: 'Failed' },
];

const FilterBar: React.FC<FilterBarProps> = ({ activeStatus, onChange }) => {
  return (
    <Tabs
      activeKey={activeStatus || 'all'}
      onChange={(key) => onChange(key === 'all' ? '' : key)}
      items={STATUS_TABS.map((t) => ({
        key: t.key || 'all',
        label: t.label,
      }))}
    />
  );
};

export default FilterBar;
