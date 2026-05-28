import React, { useEffect, useState } from 'react';
import { Card } from 'antd';
import FilterBar from '@/components/log-browser/FilterBar';
import LogTable from '@/components/log-browser/LogTable';
import LogDetailDrawer from '@/components/log-browser/LogDetailDrawer';
import useLogStore from '@/store/useLogStore';
import useDataSourceStore from '@/store/useDataSourceStore';
import type { LogEntry } from '@/types';

const LogBrowser: React.FC = () => {
  const {
    logs, total, filters, loading, selectedLog, detailLoading,
    fetchLogs, setFilters, fetchLogDetail, clearDetail,
  } = useLogStore();

  const { sources, fetchSources } = useDataSourceStore();
  const [drawerOpen, setDrawerOpen] = useState(false);

  useEffect(() => {
    fetchSources();
  }, []);

  useEffect(() => {
    fetchLogs();
  }, [filters]);

  const handleRowClick = async (id: number) => {
    setDrawerOpen(true);
    await fetchLogDetail(id);
  };

  const handleCloseDrawer = () => {
    setDrawerOpen(false);
    clearDetail();
  };

  const sourceOptions = sources.map((s) => ({ id: s.id, name: s.name }));

  return (
    <Card title="Log Browser">
      <FilterBar
        filters={filters}
        sources={sourceOptions}
        onFilterChange={(partial) => {
          setFilters(partial);
        }}
      />
      <LogTable
        logs={logs}
        total={total}
        loading={loading}
        page={filters.page}
        pageSize={filters.page_size}
        onPageChange={(page, pageSize) => setFilters({ page, page_size: pageSize })}
        onRowClick={handleRowClick}
      />
      <LogDetailDrawer
        open={drawerOpen}
        log={selectedLog}
        loading={detailLoading}
        onClose={handleCloseDrawer}
      />
    </Card>
  );
};

export default LogBrowser;
