import axios from 'axios';
import { message } from 'antd';
import type {
  ApiResponse,
  PaginatedResponse,
  DataSource,
  LogEntry,
  LogFilters,
  AnalysisJob,
  Metric,
  Dimension,
  Report,
  Template,
  ExportRecord,
  DashboardData,
  CreateMySQLSourcePayload,
  CreateFileSourcePayload,
  CreateAnalysisJobPayload,
  CreateReportPayload,
} from '@/types';

const api = axios.create({
  baseURL: '/api/v1',
  timeout: 30000,
});

// Request interceptor
api.interceptors.request.use(
  (config) => {
    if (import.meta.env.DEV) {
      console.log(`[API] ${config.method?.toUpperCase()} ${config.url}`, config.params);
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// Response interceptor
api.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = error.response?.status;
    const detail = error.response?.data?.detail || error.message;

    switch (status) {
      case 401:
        message.error('Login expired, please re-login');
        break;
      case 403:
        message.error('No permission for this operation');
        break;
      case 404:
        message.error('Resource not found');
        break;
      case 500:
        message.error('Internal server error, please try again later');
        break;
      default:
        message.error(detail || 'Request failed, please check network');
    }

    return Promise.reject(error);
  }
);

// Helper: unwrap paginated response
function unwrapPaginated<T>(response: { data: PaginatedResponse<T> }): PaginatedResponse<T> {
  return response.data;
}

// Helper: unwrap single data response
function unwrapData<T>(response: { data: ApiResponse<T> }): T {
  return response.data.data;
}

// -----------------------------------------------------------------------
// Dashboard
// -----------------------------------------------------------------------

export const dashboardApi = {
  getStats: () => api.get<ApiResponse<DashboardData>>('/dashboard/stats'),
};

// -----------------------------------------------------------------------
// Data Sources
// -----------------------------------------------------------------------

export const dataSourceApi = {
  list: (params?: { source_type?: string; status?: string; page?: number; page_size?: number }) =>
    api.get<PaginatedResponse<DataSource>>('/data-sources/', { params }),
  addMySQL: (data: CreateMySQLSourcePayload) =>
    api.post<ApiResponse<DataSource>>('/data-sources/mysql', data),
  addFile: (data: CreateFileSourcePayload) =>
    api.post<ApiResponse<DataSource>>('/data-sources/file', data),
  delete: (id: number) =>
    api.delete<ApiResponse<any>>(`/data-sources/${id}`),
  sync: (id: number, sync_mode?: string) =>
    api.post<ApiResponse<any>>(`/data-sources/${id}/sync`, null, { params: { sync_mode } }),
};

// -----------------------------------------------------------------------
// Logs
// -----------------------------------------------------------------------

export const logApi = {
  query: (params: Partial<LogFilters>) =>
    api.get<PaginatedResponse<LogEntry>>('/logs/', { params }),
  stats: () =>
    api.get<ApiResponse<any>>('/logs/stats'),
  get: (id: number) =>
    api.get<ApiResponse<LogEntry>>(`/logs/${id}`),
};

// -----------------------------------------------------------------------
// Analysis
// -----------------------------------------------------------------------

export const analysisApi = {
  listJobs: (params?: { status?: string; page?: number; page_size?: number }) =>
    api.get<PaginatedResponse<AnalysisJob>>('/analysis/jobs', { params }),
  getJob: (id: number) =>
    api.get<ApiResponse<AnalysisJob>>(`/analysis/jobs/${id}`),
  createJob: (data: CreateAnalysisJobPayload) =>
    api.post<ApiResponse<AnalysisJob>>('/analysis/jobs', data),
  getMetrics: () =>
    api.get<ApiResponse<{ metrics: Metric[] }>>('/analysis/metrics'),
  getDimensions: () =>
    api.get<ApiResponse<{ dimensions: Dimension[] }>>('/analysis/dimensions'),
};

// -----------------------------------------------------------------------
// Reports
// -----------------------------------------------------------------------

export const reportApi = {
  list: (params?: { page?: number; page_size?: number }) =>
    api.get<PaginatedResponse<Report>>('/reports/', { params }),
  get: (id: number) =>
    api.get<ApiResponse<Report>>(`/reports/${id}`),
  create: (data: CreateReportPayload) =>
    api.post<ApiResponse<Report>>('/reports/', data),
  update: (id: number, data: Partial<CreateReportPayload>) =>
    api.put<ApiResponse<Report>>(`/reports/${id}`, data),
  delete: (id: number) =>
    api.delete<ApiResponse<any>>(`/reports/${id}`),
  getTemplates: () =>
    api.get<ApiResponse<{ templates: Template[] }>>('/reports/templates'),
};

// -----------------------------------------------------------------------
// Export
// -----------------------------------------------------------------------

export const exportApi = {
  pdf: (reportId: number) =>
    api.post<ApiResponse<{ export_id: number; status: string }>>(`/export/${reportId}/pdf`),
  excel: (reportId: number) =>
    api.post<ApiResponse<{ export_id: number; status: string }>>(`/export/${reportId}/excel`),
  csv: (reportId: number) =>
    api.post<ApiResponse<{ export_id: number; status: string }>>(`/export/${reportId}/csv`),
  download: (exportId: number) =>
    api.get(`/export/${exportId}/download`, { responseType: 'blob' }),
  records: (reportId: number) =>
    api.get<ApiResponse<ExportRecord[]>>(`/export/records/${reportId}`),
};

export default api;
