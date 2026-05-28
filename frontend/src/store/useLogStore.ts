import { create } from 'zustand';
import { LogEntry, LogFilters } from '@/types';
import { logApi } from '@/services/api';

interface LogState {
  logs: LogEntry[];
  total: number;
  filters: LogFilters;
  loading: boolean;
  selectedLog: LogEntry | null;
  detailLoading: boolean;

  setFilters: (filters: Partial<LogFilters>) => void;
  fetchLogs: () => Promise<void>;
  fetchLogDetail: (id: number) => Promise<void>;
  clearDetail: () => void;
}

const defaultFilters: LogFilters = {
  page: 1,
  page_size: 20,
};

const useLogStore = create<LogState>((set, get) => ({
  logs: [],
  total: 0,
  filters: { ...defaultFilters },
  loading: false,
  selectedLog: null,
  detailLoading: false,

  setFilters: (partial) => {
    set((state) => ({
      filters: { ...state.filters, ...partial, page: partial.page ?? 1 },
    }));
  },

  fetchLogs: async () => {
    set({ loading: true });
    try {
      const res = await logApi.query(get().filters);
      const { data } = res.data;
      set({ logs: data.items, total: data.total, loading: false });
    } catch {
      set({ loading: false });
    }
  },

  fetchLogDetail: async (id) => {
    set({ detailLoading: true });
    try {
      const res = await logApi.get(id);
      set({ selectedLog: res.data.data, detailLoading: false });
    } catch {
      set({ detailLoading: false });
    }
  },

  clearDetail: () => {
    set({ selectedLog: null });
  },
}));

export default useLogStore;
