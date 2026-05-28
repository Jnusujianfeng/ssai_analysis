import { create } from 'zustand';
import { DataSource, CreateMySQLSourcePayload, CreateFileSourcePayload } from '@/types';
import { dataSourceApi } from '@/services/api';

interface DataSourceFilters {
  source_type?: string;
  status?: string;
  page: number;
  page_size: number;
}

interface DataSourceState {
  sources: DataSource[];
  total: number;
  filters: DataSourceFilters;
  loading: boolean;
  error: string | null;

  setFilters: (filters: Partial<DataSourceFilters>) => void;
  fetchSources: () => Promise<void>;
  addMySQLSource: (data: CreateMySQLSourcePayload) => Promise<void>;
  addFileSource: (data: CreateFileSourcePayload) => Promise<void>;
  deleteSource: (id: number) => Promise<void>;
  syncSource: (id: number) => Promise<void>;
}

const defaultFilters: DataSourceFilters = {
  page: 1,
  page_size: 20,
};

const useDataSourceStore = create<DataSourceState>((set, get) => ({
  sources: [],
  total: 0,
  filters: { ...defaultFilters },
  loading: false,
  error: null,

  setFilters: (partial) => {
    set((state) => ({
      filters: { ...state.filters, ...partial, page: partial.page ?? 1 },
    }));
  },

  fetchSources: async () => {
    set({ loading: true, error: null });
    try {
      const res = await dataSourceApi.list(get().filters);
      const { data } = res.data;
      set({ sources: data.items, total: data.total, loading: false });
    } catch (e: any) {
      set({ error: e.message, loading: false });
    }
  },

  addMySQLSource: async (data) => {
    await dataSourceApi.addMySQL(data);
    await get().fetchSources();
  },

  addFileSource: async (data) => {
    await dataSourceApi.addFile(data);
    await get().fetchSources();
  },

  deleteSource: async (id) => {
    await dataSourceApi.delete(id);
    await get().fetchSources();
  },

  syncSource: async (id) => {
    await dataSourceApi.sync(id);
    // will refresh list after sync completes
    await get().fetchSources();
  },
}));

export default useDataSourceStore;
