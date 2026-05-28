import { create } from 'zustand';
import { DashboardStats, TrendPoint } from '@/types';
import { dashboardApi, dataSourceApi, analysisApi, reportApi, logApi } from '@/services/api';

interface DashboardState {
  stats: DashboardStats;
  trend: TrendPoint[];
  loading: boolean;
  errorSources: Array<{ name: string; error: string }>;
  recentJobs: Array<{ id: number; name: string; status: string; created_at: string }>;

  fetchStats: () => Promise<void>;
}

const useDashboardStore = create<DashboardState>((set) => ({
  stats: { data_source_count: 0, log_count: 0, job_count: 0, report_count: 0 },
  trend: [],
  loading: false,
  errorSources: [],
  recentJobs: [],

  fetchStats: async () => {
    set({ loading: true });
    try {
      // Try dedicated dashboard endpoint first
      const dashRes = await dashboardApi.getStats();
      const { stats, trend } = dashRes.data.data;
      set({
        stats,
        trend,
        loading: false,
      });
    } catch {
      // Fallback: gather stats from individual endpoints
      try {
        const [dsRes, logRes, jobRes, reportRes] = await Promise.all([
          dataSourceApi.list({ page_size: 1 }).catch(() => null),
          logApi.stats().catch(() => null),
          analysisApi.listJobs({ page_size: 1 }).catch(() => null),
          reportApi.list({ page_size: 1 }).catch(() => null),
        ]);

        const dataSourceCount = dsRes?.data?.data?.total ?? 0;
        const logCount = logRes?.data?.data?.total_logs ?? 0;
        const jobCount = jobRes?.data?.data?.total ?? 0;
        const reportCount = reportRes?.data?.data?.total ?? 0;

        set({
          stats: {
            data_source_count: dataSourceCount,
            log_count: logCount,
            job_count: jobCount,
            report_count: reportCount,
          },
          trend: [],
          loading: false,
        });
      } catch {
        set({ loading: false });
      }
    }
  },
}));

export default useDashboardStore;
