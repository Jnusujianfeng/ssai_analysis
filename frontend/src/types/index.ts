// ---------------------------------------------------------------------------
// Core domain types
// ---------------------------------------------------------------------------

export interface DataSource {
  id: number;
  name: string;
  source_type: 'mysql' | 'file';
  config: Record<string, any>;
  status: 'active' | 'inactive' | 'error';
  last_sync_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface LogEntry {
  id: number;
  source_id: number;
  log_type: string;
  raw_data: string;
  parsed_data: Record<string, any> | null;
  log_time: string;
  ingested_at: string;
  batch_id?: string;
}

export interface AnalysisJob {
  id: number;
  name: string;
  metrics: string[];
  dimensions: string[] | null;
  filters: Record<string, any> | null;
  status: 'pending' | 'running' | 'completed' | 'failed';
  result_summary: Record<string, any> | null;
  error_message: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface Report {
  id: number;
  name: string;
  config: Record<string, any>;
  template: string | null;
  schedule: string | null;
  created_at: string;
  updated_at: string;
}

export interface Metric {
  name: string;
  label: string;
  type: 'count' | 'sum' | 'avg' | 'distinct' | 'ratio' | 'p95' | 'p99';
}

export interface Dimension {
  name: string;
  label: string;
  levels?: string[];
}

export interface ExportRecord {
  id: number;
  report_id: number;
  format: 'pdf' | 'excel' | 'csv';
  file_path: string | null;
  file_size: number | null;
  status: 'pending' | 'processing' | 'completed' | 'failed';
  error_message: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface Template {
  id: string;
  name: string;
  description: string;
}

// ---------------------------------------------------------------------------
// API response types
// ---------------------------------------------------------------------------

export interface ApiResponse<T> {
  code: number;
  message: string;
  data: T;
}

export interface PaginatedData<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface PaginatedResponse<T> {
  code: number;
  message: string;
  data: PaginatedData<T>;
}

// ---------------------------------------------------------------------------
// Dashboard types
// ---------------------------------------------------------------------------

export interface DashboardStats {
  data_source_count: number;
  log_count: number;
  job_count: number;
  report_count: number;
}

export interface TrendPoint {
  date: string;
  count: number;
}

export interface DashboardData {
  stats: DashboardStats;
  trend: TrendPoint[];
}

// ---------------------------------------------------------------------------
// Log filter types
// ---------------------------------------------------------------------------

export interface LogFilters {
  source_id?: number;
  log_type?: string;
  start_time?: string;
  end_time?: string;
  q?: string;
  page: number;
  page_size: number;
}

// ---------------------------------------------------------------------------
// Request payload types
// ---------------------------------------------------------------------------

export interface CreateMySQLSourcePayload {
  name: string;
  config: {
    host: string;
    port: number;
    user: string;
    password: string;
    database: string;
    query?: string;
    incremental_key?: string;
    incremental_type?: string;
    initial_value?: string;
    batch_size?: number;
    poll_interval_sec?: number;
  };
}

export interface CreateFileSourcePayload {
  name: string;
  config: {
    path: string;
    file_pattern?: string;
    format: 'csv' | 'json' | 'jsonl' | 'plain';
    delimiter?: string;
    encoding?: string;
    auto_ingest?: boolean;
    watch_subdirectories?: boolean;
  };
}

export interface CreateAnalysisJobPayload {
  name: string;
  metrics: string[];
  dimensions?: string[];
  filters?: {
    source_id?: number;
    log_type?: string;
    start_time?: string;
    end_time?: string;
  };
}

export interface CreateReportPayload {
  name: string;
  config: {
    metrics: string[];
    dimensions?: string[];
    filters?: Record<string, any>;
    time_range?: Record<string, any>;
    granularity?: string;
  };
  template?: string;
  schedule?: string;
}
