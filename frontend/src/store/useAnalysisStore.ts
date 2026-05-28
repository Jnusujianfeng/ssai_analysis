import { create } from 'zustand';
import { AnalysisJob, Metric, Dimension, CreateAnalysisJobPayload } from '@/types';
import { analysisApi } from '@/services/api';

interface AnalysisFilters {
  status?: string;
  page: number;
  page_size: number;
}

interface AnalysisState {
  jobs: AnalysisJob[];
  total: number;
  filters: AnalysisFilters;
  metrics: Metric[];
  dimensions: Dimension[];
  loading: boolean;
  metricsLoading: boolean;

  setFilters: (filters: Partial<AnalysisFilters>) => void;
  fetchJobs: () => Promise<void>;
  fetchMetrics: () => Promise<void>;
  fetchDimensions: () => Promise<void>;
  createJob: (data: CreateAnalysisJobPayload) => Promise<AnalysisJob>;
  getJob: (id: number) => Promise<AnalysisJob>;
}

const defaultFilters: AnalysisFilters = {
  page: 1,
  page_size: 20,
};

const useAnalysisStore = create<AnalysisState>((set, get) => ({
  jobs: [],
  total: 0,
  filters: { ...defaultFilters },
  metrics: [],
  dimensions: [],
  loading: false,
  metricsLoading: false,

  setFilters: (partial) => {
    set((state) => ({
      filters: { ...state.filters, ...partial, page: partial.page ?? 1 },
    }));
  },

  fetchJobs: async () => {
    set({ loading: true });
    try {
      const params = { ...get().filters };
      const res = await analysisApi.listJobs(params);
      const { data } = res.data;
      set({ jobs: data.items, total: data.total, loading: false });
    } catch {
      set({ loading: false });
    }
  },

  fetchMetrics: async () => {
    set({ metricsLoading: true });
    try {
      const res = await analysisApi.getMetrics();
      set({ metrics: res.data.data.metrics, metricsLoading: false });
    } catch {
      set({ metricsLoading: false });
    }
  },

  fetchDimensions: async () => {
    try {
      const res = await analysisApi.getDimensions();
      set({ dimensions: res.data.data.dimensions });
    } catch {
      // silent fail
    }
  },

  createJob: async (data) => {
    const res = await analysisApi.createJob(data);
    await get().fetchJobs();
    return res.data.data;
  },

  getJob: async (id) => {
    const res = await analysisApi.getJob(id);
    return res.data.data;
  },
}));

export default useAnalysisStore;
