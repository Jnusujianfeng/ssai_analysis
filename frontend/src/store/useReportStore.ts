import { create } from 'zustand';
import { Report, Template, CreateReportPayload } from '@/types';
import { reportApi } from '@/services/api';

interface ReportState {
  reports: Report[];
  total: number;
  templates: Template[];
  loading: boolean;
  currentReport: Report | null;

  fetchReports: () => Promise<void>;
  fetchTemplates: () => Promise<void>;
  createReport: (data: CreateReportPayload) => Promise<void>;
  updateReport: (id: number, data: Partial<CreateReportPayload>) => Promise<void>;
  deleteReport: (id: number) => Promise<void>;
  getReport: (id: number) => Promise<void>;
}

const useReportStore = create<ReportState>((set, get) => ({
  reports: [],
  total: 0,
  templates: [],
  loading: false,
  currentReport: null,

  fetchReports: async () => {
    set({ loading: true });
    try {
      const res = await reportApi.list();
      const { data } = res.data;
      set({ reports: data.items, total: data.total, loading: false });
    } catch {
      set({ loading: false });
    }
  },

  fetchTemplates: async () => {
    try {
      const res = await reportApi.getTemplates();
      set({ templates: res.data.data.templates });
    } catch {
      // silent fail
    }
  },

  createReport: async (data) => {
    await reportApi.create(data);
    await get().fetchReports();
  },

  updateReport: async (id, data) => {
    await reportApi.update(id, data);
    await get().fetchReports();
  },

  deleteReport: async (id) => {
    await reportApi.delete(id);
    await get().fetchReports();
  },

  getReport: async (id) => {
    try {
      const res = await reportApi.get(id);
      set({ currentReport: res.data.data });
    } catch {
      // silent fail
    }
  },
}));

export default useReportStore;
