# SSAI 数据分析平台 —— 前端技术规格说明书

| 文档版本 | 修订日期 | 修订人 | 修订内容 |
|---------|---------|-------|---------|
| v0.1 | 2026-05-28 | Claude | 初始版本，覆盖路由、组件树、状态管理、API 集成、UX 模式和可视化 |

---

## 目录

1. [导航与路由结构](#1-导航与路由结构)
2. [组件树设计](#2-组件树设计)
3. [状态管理 (Zustand)](#3-状态管理-zustand)
4. [API 集成](#4-api-集成)
5. [UI/UX 设计模式](#5-uiux-设计模式)
6. [数据可视化 (ECharts)](#6-数据可视化-echarts)
7. [国际化与本地化](#7-国际化与本地化)
8. [附录：目录结构](#8-附录目录结构)

---

## 1. 导航与路由结构

### 1.1 路由表

所有路由均在 `App.tsx` 中定义，包裹在 `AppLayout` 布局组件内。`/` 自动重定向到 `/dashboard`。

```
/                       → Navigate to /dashboard
/dashboard              → 仪表盘
/data-sources           → 数据源管理（CRUD）
/logs                   → 日志浏览与搜索
/analysis               → 分析任务列表与创建
/reports                → 报告列表
/reports/builder        → 新建/编辑报告
/reports/:id            → 报告详情页（预留路由，当前未实现）
```

### 1.2 侧边栏导航

`AppLayout` 中的侧边栏（Sider）包含以下菜单项，使用 Ant Design 图标：

| 路径 | 标签 | 图标组件 |
|------|------|---------|
| /dashboard | Dashboard | `<DashboardOutlined />` |
| /data-sources | Data Sources | `<DatabaseOutlined />` |
| /logs | Log Browser | `<PartitionOutlined />` |
| /analysis | Analysis | `<BarChartOutlined />` |
| /reports | Reports | `<FileTextOutlined />` |

- **高亮策略**：Menu 的 `selectedKeys` 绑定 `location.pathname`，当前路径完全匹配时高亮对应菜单项。
- **伸缩策略**：Sider 可折叠（`collapsible`），折叠后显示缩写标题 "SSAI"，展开显示 "SSAI Analysis"。
- **响应式**：后续可增加 `breakpoint="lg"`，在小屏幕上自动收起。

### 1.3 面包屑策略

当前各页面标题已在 Card 组件的 `title` 属性中体现。如需面包屑导航，可在 `AppLayout` 的 Header 区域下方追加面包屑组件：

```
<Breadcrumb>
  <Breadcrumb.Item>Home</Breadcrumb.Item>
  <Breadcrumb.Item>Data Sources</Breadcrumb.Item>
</Breadcrumb>
```

建议做法：根据 `location.pathname` 自动生成面包屑路径。例如 `/data-sources` 拆分为 `["Home", "Data Sources"]`。映射表定义在常量文件 `src/constants/breadcrumbs.ts` 中。

---

## 2. 组件树设计

### 2.1 Dashboard（仪表盘）

```
Dashboard
├── StatisticCards                  (src/components/dashboard/StatisticCards.tsx)
│   ├── Card > Statistic           [数据源总数]  icon=DatabaseOutlined
│   ├── Card > Statistic           [日志条目总数] icon=CloudDownloadOutlined
│   ├── Card > Statistic           [分析任务数]   icon=BarChartOutlined
│   └── Card > Statistic           [报告总数]     icon=FileTextOutlined
├── TrendChart                      (src/components/dashboard/TrendChart.tsx)
│   └── ECharts 折线图             [日志入库趋势：近7天/30天的日志量]
├── RecentJobsTable                 (src/components/dashboard/RecentJobsTable.tsx)
│   └── Table + Tag                [最近5条分析任务：ID, name, status, created_at]
└── AlertBanner                     (src/components/dashboard/AlertBanner.tsx)
    └── Alert (type="warning")      [显示处于 error 状态的数据源]
```

**数据流**：

```
useDashboardStore.fetchStats()
    ├── 返回 stats: { dataSourceCount, logCount, jobCount, reportCount }
    └── 返回 trend: Array<{ date: string, count: number }>
```

**StatisticCards 核心属性**：

| 属性 | 类型 | 说明 |
|------|------|------|
| stats | `DashboardStats` | 四项统计数值 |
| loading | `boolean` | 骨架屏状态 |

**TrendChart 核心属性**：

| 属性 | 类型 | 说明 |
|------|------|------|
| data | `Array<{date: string, count: number}>` | 趋势数据 |
| loading | `boolean` | 加载状态（显示 Spin） |

**AlertBanner 核心属性**：

| 属性 | 类型 | 说明 |
|------|------|------|
| errorSources | `Array<{name: string, error: string}>` | 异常数据源列表 |

---

### 2.2 DataSourceList（数据源管理）

```
DataSourceList
├── FilterBar                        (src/components/data-source/FilterBar.tsx)
│   ├── Select [source_type]        mysql / file / all
│   ├── Select [status]             active / inactive / error / all
│   └── Input.Search [name]         按名称搜索
├── DataSourceTable                  (src/components/data-source/DataSourceTable.tsx)
│   └── Table
│       ├── columns: id, name, type(Tag), status(Tag), last_sync, actions
│       └── dataSource: DataSource[]
├── AddMySQLModal                    (src/components/data-source/AddMySQLModal.tsx)
│   └── Modal > Form
│       ├── name (Input, required)
│       ├── host (Input, required)
│       ├── port (InputNumber, 默认 3306)
│       ├── database (Input, required)
│       ├── user (Input, required)
│       └── password (Input.Password, required)
├── AddFileModal                     (src/components/data-source/AddFileModal.tsx)
│   └── Modal > Form
│       ├── name (Input, required)
│       ├── path (Input, required)
│       ├── file_pattern (Input, 例如 "*.log")
│       ├── format (Select: csv / json / plain)
│       └── auto_ingest (Switch)
└── SyncButton                       (内嵌于 Table 的 action 列)
    ├── Button 带 loading 状态
    └── 点击 -> useDataSourceStore.syncSource(id)
```

**状态标记颜色方案**：

| status | Tag color |
|--------|----------|
| active | green |
| inactive | default |
| error | red |

**数据流**：

```
页面加载 -> useDataSourceStore.fetchSources()
  ├── API GET /data-sources/
  └── 更新 sources[], loading

新增数据源 -> AddMySQLModal / AddFileModal 表单提交
  ├── API POST /data-sources/mysql 或 /data-sources/file
  └── 成功后重新 fetching

同步操作 -> SyncButton 点击
  ├── 该行显示 loading 图标
  ├── API POST /data-sources/{id}/sync
  └── 完成后刷新列表
```

---

### 2.3 LogBrowser（日志浏览器）

```
LogBrowser
├── FilterBar                        (src/components/log-browser/FilterBar.tsx)
│   ├── Select [source_id]          数据源下拉（从 DataSourceStore 获取）
│   ├── Select [log_type]           日志类型下拉（request / response / error / system）
│   ├── DatePicker.RangePicker      时间范围（快捷预设：最近1小时/24小时/7天）
│   └── Input.Search [q]            全文搜索
├── LogTable                         (src/components/log-browser/LogTable.tsx)
│   ├── Table
│   │   └── columns: id, log_type(Tag), source_id, log_time, raw_data(截断)
│   └── onRow 点击 -> 打开 LogDetailDrawer
└── LogDetailDrawer                  (src/components/log-browser/LogDetailDrawer.tsx)
    └── Drawer
        ├── Descriptions [元数据信息]
        ├── Card [raw_data]         原始数据，JSON 格式化显示
        └── Card [parsed_data]      解析后数据，JSON 树形显示
```

**Tag 颜色方案**：

| log_type | Tag color |
|----------|----------|
| request | blue |
| response | green |
| error | red |
| system | default |

**分页**：后端返回 `{ items: LogEntry[], total: number }`，前端 Table 使用 `pagination={{ total, pageSize, current, onChange }}`。

**数据流**：

```
页面加载 / 用户切换过滤器
    -> useLogStore.fetchLogs(filters)
    -> API GET /logs/?source_id=&log_type=&start_time=&end_time=&q=&page=&page_size=
    -> 更新 logs[], total, loading

点击某行日志
    -> API GET /logs/{id} (或直接使用 table 中已加载的数据)
    -> 打开 LogDetailDrawer
```

---

### 2.4 AnalysisJobs（分析任务）

```
AnalysisJobs
├── FilterBar                        (src/components/analysis/FilterBar.tsx)
│   └── Tabs (status 筛选)
│       ├── Tab: All
│       ├── Tab: Pending
│       ├── Tab: Running
│       ├── Tab: Completed
│       └── Tab: Failed
├── JobTable                         (src/components/analysis/JobTable.tsx)
│   ├── Table
│   │   └── columns: id, name, metrics(Tag), status(Tag), created_at, action(查看详情)
│   └── dataSource: AnalysisJob[]
└── NewAnalysisDrawer                (src/components/analysis/NewAnalysisDrawer.tsx)
    └── Drawer > Steps
        ├── Step 1: Select Metrics
        │   ├── Checkbox.Group (分类分组：count / sum / avg / distinct)
        │   └── 数据来源: useAnalysisStore.getMetricsList()
        ├── Step 2: Select Dimensions
        │   ├── Checkbox.Group
        │   └── 数据来源: useAnalysisStore.getDimensionsList()
        ├── Step 3: Filters
        │   ├── Select [source] 数据源筛选
        │   ├── Select [log_type] 日志类型筛选
        │   └── RangePicker 时间范围筛选
        └── Step 4: Confirm & Submit
            ├── 汇总展示（metrics / dimensions / filters）
            └── Button [Submit] -> API POST /analysis/jobs
```

**Status Tag 颜色方案**：

| status | Tag color | 中文标签 |
|--------|----------|---------|
| pending | default | 待处理 |
| running | processing | 运行中 |
| completed | success | 已完成 |
| failed | error | 失败 |

**数据流**：

```
页面加载 -> useAnalysisStore.fetchJobs()
  -> API GET /analysis/jobs
  -> 更新 jobs[], loading

点击 "New Analysis" 按钮 -> 打开 NewAnalysisDrawer
  -> Drawer 打开时调用 useAnalysisStore.fetchMetrics() 和 fetchDimensions()
  -> 用户逐步选择 -> Step 4 提交
  -> API POST /analysis/jobs
  -> 关闭 Drawer，重新 fetchJobs()

TA B 切换 -> 前端过滤，仅请求 API 时带 status 参数
```

---

### 2.5 Reports（报告模块）

#### 2.5.1 ReportList（报告列表）

```
ReportList
└── Card
    ├── title: "Reports"
    └── extra: Button [New Report] -> navigate('/reports/builder')
    └── ReportTable                  (src/components/reports/ReportTable.tsx)
        ├── Table
        │   └── columns: id, name, template(Tag), schedule, updated_at, actions
        └── dataSource: Report[]
```

**Action 列**：

| 操作 | 触发 | 行为 |
|------|------|------|
| 查看 | Button | navigate(`/reports/${id}`) |
| 导出 | Dropdown | 下拉菜单：PDF / Excel / CSV |
| 删除 | Button | Modal.confirm -> API DELETE /reports/{id} -> 刷新 |

#### 2.5.2 ViewReportPage（报告详情页，预留）

```
ViewReportPage                       (src/pages/ViewReport.tsx)
├── SummaryCards
│   ├── Statistic [报告名称]
│   ├── Statistic [创建时间]
│   └── Statistic [更新时间]
├── ReportContent                    (根据 template 动态渲染)
│   ├── template=summary  -> Table
│   ├── template=trend    -> LineChart
│   └── template=comparison -> BarChart
├── ExportButtons
│   ├── Button [PDF]
│   ├── Button [Excel]
│   └── Button [CSV]
└── ScheduleInfo
    └── Descriptions [cron 表达式 / 上次执行 / 下次执行]
```

#### 2.5.3 ReportBuilder（报告构建器）

```
ReportBuilder
├── PageHeader
│   ├── title: "Report Builder"
│   └── subTitle: "Configure your report"
├── Row (gutter=24)
│   ├── Col span={14}               // 左面板 - 配置表单
│   │   └── Form (layout=vertical)
│   │       ├── Form.Item [name]        Input, required
│   │       ├── Form.Item [metrics]     Select (mode=multiple), 从 API 获取选项
│   │       ├── Form.Item [dimensions]  Select (mode=multiple), 从 API 获取选项
│   │       ├── Form.Item [template]    Select
│   │       │   ├── summary       -> 汇总表
│   │       │   ├── trend         -> 趋势图
│   │       │   └── comparison    -> 对比图
│   │       ├── Form.Item [schedule_cron] Input (可选 cron 表达式)
│   │       ├── Form.Item [filters]
│   │       │   ├── Select [source]
│   │       │   ├── Select [log_type]
│   │       │   └── RangePicker [time_range]
│   │       └── Space
│   │           ├── Button [Preview]      -> 刷新右侧预览
│   │           └── Button [Save Report]  -> 提交表单
│   └── Col span={10}                // 右面板 - 实时预览
│       └── PreviewPanel
│           ├── 未生成时: Empty 占位
│           └── 生成后: ECharts 或 Table（根据 template）
```

**数据流**：

```
页面加载 -> useReportStore.getTemplates() 获取模板列表
用户填写表单 -> 数据仅本地维护，不提交到 store
点击 Preview -> 根据当前 form 值调用 API 获取样本数据 -> 渲染预览
点击 Save -> useReportStore.createReport(values)
  -> API POST /reports/
  -> Toast 提示成功，navigate('/reports')
```

---

## 3. 状态管理 (Zustand)

Store 文件统一放在 `src/store/` 目录下，每个 Store 独立一个文件。

### 3.1 useDataSourceStore

```typescript
// src/store/useDataSourceStore.ts

import { create } from 'zustand';
import { DataSource } from '@/types';
import { dataSourceApi } from '@/services/api';

interface DataSourceState {
  // State
  sources: DataSource[];
  loading: boolean;
  error: string | null;

  // Actions
  fetchSources: () => Promise<void>;
  addSource: (type: 'mysql' | 'file', config: Record<string, any>) => Promise<void>;
  syncSource: (id: number) => Promise<void>;
}

const useDataSourceStore = create<DataSourceState>((set, get) => ({
  sources: [],
  loading: false,
  error: null,

  fetchSources: async () => {
    set({ loading: true, error: null });
    try {
      const res = await dataSourceApi.list();
      set({ sources: res.data, loading: false });
    } catch (e: any) {
      set({ error: e.message, loading: false });
    }
  },

  addSource: async (type, config) => {
    const api = type === 'mysql' ? dataSourceApi.addMySQL : dataSourceApi.addFile;
    await api(config);
    await get().fetchSources();
  },

  syncSource: async (id) => {
    await dataSourceApi.sync(id);
    await get().fetchSources();
  },
}));
```

### 3.2 useLogStore

```typescript
// src/store/useLogStore.ts

import { create } from 'zustand';
import { LogEntry } from '@/types';
import { logApi } from '@/services/api';

interface LogFilters {
  source_id?: number;
  log_type?: string;
  start_time?: string;
  end_time?: string;
  q?: string;
  page: number;
  page_size: number;
}

interface LogState {
  // State
  logs: LogEntry[];
  total: number;
  filters: LogFilters;
  loading: boolean;

  // Actions
  setFilters: (filters: Partial<LogFilters>) => void;
  fetchLogs: () => Promise<void>;
  fetchLogDetail: (id: number) => Promise<LogEntry>;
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

  setFilters: (partial) => {
    set((state) => ({
      filters: { ...state.filters, ...partial, page: partial.page ?? 1 },
    }));
  },

  fetchLogs: async () => {
    set({ loading: true });
    try {
      const res = await logApi.query(get().filters);
      set({ logs: res.data.items, total: res.data.total, loading: false });
    } catch {
      set({ loading: false });
    }
  },

  fetchLogDetail: async (id) => {
    const res = await logApi.get(id);
    return res.data;
  },
}));
```

### 3.3 useAnalysisStore

```typescript
// src/store/useAnalysisStore.ts

import { create } from 'zustand';
import { AnalysisJob, Metric, Dimension } from '@/types';
import { analysisApi } from '@/services/api';

interface AnalysisState {
  // State
  jobs: AnalysisJob[];
  metrics: Metric[];
  dimensions: Dimension[];
  loading: boolean;

  // Actions
  fetchJobs: (status?: string) => Promise<void>;
  fetchMetrics: () => Promise<void>;
  fetchDimensions: () => Promise<void>;
  createJob: (data: {
    name: string;
    metrics: string[];
    dimensions?: string[];
    filters?: Record<string, any>;
  }) => Promise<void>;
}

const useAnalysisStore = create<AnalysisState>((set, get) => ({
  jobs: [],
  metrics: [],
  dimensions: [],
  loading: false,

  fetchJobs: async (status) => {
    set({ loading: true });
    try {
      const params = status && status !== 'all' ? { status } : {};
      const res = await analysisApi.listJobs({ params });
      set({ jobs: res.data, loading: false });
    } catch {
      set({ loading: false });
    }
  },

  fetchMetrics: async () => {
    const res = await analysisApi.getMetrics();
    set({ metrics: res.data });
  },

  fetchDimensions: async () => {
    const res = await analysisApi.getDimensions();
    set({ dimensions: res.data });
  },

  createJob: async (data) => {
    await analysisApi.createJob(data);
    await get().fetchJobs();
  },
}));
```

### 3.4 useReportStore

```typescript
// src/store/useReportStore.ts

import { create } from 'zustand';
import { Report } from '@/types';
import { reportApi } from '@/services/api';

interface ReportState {
  // State
  reports: Report[];
  templates: Array<{ name: string; label: string }>;
  loading: boolean;

  // Actions
  fetchReports: () => Promise<void>;
  fetchTemplates: () => Promise<void>;
  createReport: (data: Record<string, any>) => Promise<void>;
  deleteReport: (id: number) => Promise<void>;
}

const useReportStore = create<ReportState>((set, get) => ({
  reports: [],
  templates: [],
  loading: false,

  fetchReports: async () => {
    set({ loading: true });
    try {
      const res = await reportApi.list();
      set({ reports: res.data, loading: false });
    } catch {
      set({ loading: false });
    }
  },

  fetchTemplates: async () => {
    const res = await reportApi.getTemplates();
    set({ templates: res.data });
  },

  createReport: async (data) => {
    await reportApi.create(data);
    await get().fetchReports();
  },

  deleteReport: async (id) => {
    // 使用 axios.delete 或其他方法
    await reportApi.delete(id);
    await get().fetchReports();
  },
}));
```

### 3.5 useDashboardStore

```typescript
// src/store/useDashboardStore.ts

import { create } from 'zustand';
import { logApi } from '@/services/api';

interface DashboardStats {
  dataSourceCount: number;
  logCount: number;
  jobCount: number;
  reportCount: number;
}

interface TrendPoint {
  date: string;
  count: number;
}

interface DashboardState {
  // State
  stats: DashboardStats;
  trend: TrendPoint[];
  loading: boolean;

  // Actions
  fetchStats: () => Promise<void>;
}

const useDashboardStore = create<DashboardState>((set) => ({
  stats: { dataSourceCount: 0, logCount: 0, jobCount: 0, reportCount: 0 },
  trend: [],
  loading: false,

  fetchStats: async () => {
    set({ loading: true });
    try {
      // 并行请求
      const [logStatsRes, dsRes, jobRes, reportRes] = await Promise.all([
        logApi.stats(),
        // 注：实际项目中建议使用专门的 dashboard API
        // 此处使用各模块 API 组合
        // dataSourceStats, analysisStats, reportStats
      ]);

      // 需要后端提供聚合端点 GET /dashboard/stats
      // 暂用以下逻辑
      const res = await fetch('/api/v1/dashboard/stats').then(r => r.json());
      set({
        stats: {
          dataSourceCount: res.data_source_count,
          logCount: res.log_count,
          jobCount: res.job_count,
          reportCount: res.report_count,
        },
        trend: res.trend || [],
        loading: false,
      });
    } catch {
      set({ loading: false });
    }
  },
}));
```

### 3.6 Store 之间的交互

Store 之间不直接相互引用。当一个操作需要跨 Store 更新数据时，在组件层调用多个 action：

```typescript
// 示例：同步数据源后同时刷新仪表盘
const handleSync = async (id: number) => {
  await useDataSourceStore.getState().syncSource(id);
  await useDashboardStore.getState().fetchStats();
};
```

---

## 4. API 集成

### 4.1 Axios 实例配置

```typescript
// src/services/api.ts — 当前实现
const api = axios.create({
  baseURL: '/api/v1',        // 通过 Vite proxy 转发到后端 8000 端口
  timeout: 30000,             // 30 秒超时
});
```

### 4.2 请求拦截器

```typescript
api.interceptors.request.use(
  (config) => {
    // 占位：后续在此处添加 Authorization header
    // const token = localStorage.getItem('token');
    // if (token) config.headers.Authorization = `Bearer ${token}`;

    // 请求日志（开发环境）
    if (import.meta.env.DEV) {
      console.log(`[API] ${config.method?.toUpperCase()} ${config.url}`, config.params);
    }
    return config;
  },
  (error) => Promise.reject(error)
);
```

### 4.3 响应拦截器

```typescript
api.interceptors.response.use(
  (response) => {
    // 直接返回 response.data 的简化版
    // 实际情况根据后端响应结构调整：统一放在 data.data 中？
    return response;
  },
  (error) => {
    const status = error.response?.status;

    switch (status) {
      case 401:
        // 未授权：跳转登录页（预留）
        // window.location.href = '/login';
        message.error('登录已过期，请重新登录');
        break;
      case 403:
        message.error('无权限执行此操作');
        break;
      case 500:
        message.error('服务器内部错误，请稍后重试');
        break;
      default:
        message.error(error.response?.data?.detail || '请求失败，请检查网络');
    }

    return Promise.reject(error);
  }
);
```

### 4.4 API 端点映射

#### 数据源

| 方法 | API 端点 | 请求参数 | 响应类型 |
|------|---------|---------|---------|
| `dataSourceApi.list()` | GET /data-sources/ | — | `DataSource[]` |
| `dataSourceApi.addMySQL(data)` | POST /data-sources/mysql | `{ name, host, port, database, user, password }` | `DataSource` |
| `dataSourceApi.addFile(data)` | POST /data-sources/file | `{ name, path, file_pattern, format, auto_ingest }` | `DataSource` |
| `dataSourceApi.sync(id)` | POST /data-sources/{id}/sync | — | `{ message: string }` |

#### 日志

| 方法 | API 端点 | 请求参数 | 响应类型 |
|------|---------|---------|---------|
| `logApi.query(params)` | GET /logs/ | source_id, log_type, start_time, end_time, q, page, page_size | `{ items: LogEntry[], total: number }` |
| `logApi.stats()` | GET /logs/stats | — | `{ total: number, ... }` |
| `logApi.get(id)` | GET /logs/{id} | — | `LogEntry` |

#### 分析

| 方法 | API 端点 | 请求参数 | 响应类型 |
|------|---------|---------|---------|
| `analysisApi.listJobs(params)` | GET /analysis/jobs | status（可选） | `AnalysisJob[]` |
| `analysisApi.createJob(data)` | POST /analysis/jobs | `{ name, metrics[], dimensions[], filters{} }` | `AnalysisJob` |
| `analysisApi.getMetrics()` | GET /analysis/metrics | — | `Metric[]` |
| `analysisApi.getDimensions()` | GET /analysis/dimensions | — | `Dimension[]` |

#### 报告

| 方法 | API 端点 | 请求参数 | 响应类型 |
|------|---------|---------|---------|
| `reportApi.list()` | GET /reports/ | — | `Report[]` |
| `reportApi.create(data)` | POST /reports/ | `{ name, config{}, template }` | `Report` |
| `reportApi.getTemplates()` | GET /reports/templates | — | `Array<{ name, label }>` |

#### 导出

| 方法 | API 端点 | 请求参数 | 响应类型 |
|------|---------|---------|---------|
| `exportApi.pdf(id)` | POST /export/{id}/pdf | — | Blob（文件流） |
| `exportApi.excel(id)` | POST /export/{id}/excel | — | Blob（文件流） |
| `exportApi.csv(id)` | POST /export/{id}/csv | — | Blob（文件流） |

### 4.5 TypeScript 请求/响应类型补充

当前 `types/index.ts` 已有基础类型，补充以下类型：

```typescript
// 分页响应
export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

// 通用 API 响应（如果后端统一包装）
export interface ApiResponse<T> {
  code: number;
  message: string;
  data: T;
}

// 创建 MySQL 数据源的请求体
export interface CreateMySQLSourcePayload {
  name: string;
  host: string;
  port: number;       // 默认 3306
  database: string;
  user: string;
  password: string;
  query?: string;     // 自定义 SQL 查询
}

// 创建文件数据源的请求体
export interface CreateFileSourcePayload {
  name: string;
  path: string;
  file_pattern?: string; // 例如 "*.log"
  format: 'csv' | 'json' | 'plain';
  auto_ingest?: boolean;
}

// 创建分析任务的请求体
export interface CreateAnalysisJobPayload {
  name: string;
  metrics: string[];         // metric name 数组
  dimensions?: string[];     // dimension name 数组
  filters?: {
    source_id?: number;
    log_type?: string;
    start_time?: string;
    end_time?: string;
  };
}

// 创建报告的请求体
export interface CreateReportPayload {
  name: string;
  metrics: string[];
  dimensions?: string[];
  template: string;
  schedule_cron?: string;    // 可选的 cron 表达式
  filters?: {
    source_id?: number;
    log_type?: string;
    start_time?: string;
    end_time?: string;
  };
}
```

---

## 5. UI/UX 设计模式

### 5.1 页面布局规范

```
+--------------------------------------------------+
| Header: "SSAI Data Analysis Platform" (白色)      |
+--------------------------------------------------+
| Sidebar |  Content (Card wrapper)                |
| (深色)   |                                        |
|         |  +----------------------------------+  |
|         |  | Card title       [Extra Buttons]  |  |
|         |  +----------------------------------+  |
|         |  |  Page content                     |  |
|         |  |  (Table / Form / Charts / etc.)   |  |
|         |  +----------------------------------+  |
+--------------------------------------------------+
```

**规范**：
- 每一页内容使用 `<Card>` 包裹，`title` 属性作为页面标题。
- 全局性操作按钮放在 Card 的 `extra` 区域。
- 表格内部操作（编辑/删除/同步）放在 Table 的 action 列。
- Content 区域 margin: 24px。

### 5.2 空状态

使用 Ant Design 的 `Empty` 组件：

```
用户首次进入一个列表页（无数据时）：
┌──────────────────────────────────┐
│                                  │
│        [Empty 插图]              │
│    No Data Sources Yet           │
│    Click "Add" to get started    │
│                                  │
└──────────────────────────────────┘
```

```tsx
// 模板
{!loading && sources.length === 0 ? (
  <Empty description="暂无数据源，点击上方按钮添加" />
) : (
  <Table ... />
)}
```

### 5.3 加载状态

- **初次加载**：使用 `Skeleton` 组件占位表格和卡片区域。
- **表格加载**：使用 Table 自带的 `loading` prop。
- **按钮加载**：使用 Button 的 `loading` prop（同步、提交操作）。
- **图表加载**：使用 `<Spin spinning={loading}>` 包裹图表区域。

```tsx
// Table loading 示例
<Table
  columns={columns}
  dataSource={sources}
  loading={loading}
  rowKey="id"
/>
```

### 5.4 错误状态

使用 `Result` 组件提供重试功能：

```tsx
if (error) {
  return (
    <Result
      status="error"
      title="加载失败"
      subTitle={error}
      extra={
        <Button type="primary" onClick={fetchSources}>
          重试
        </Button>
      }
    />
  );
}
```

### 5.5 通知与提示

| 场景 | 组件 | 位置 |
|------|------|------|
| 操作成功 | `message.success('...')` | 顶部居中 |
| 操作失败 | `message.error('...')` | 顶部居中 |
| 异步任务完成 | `notification.success({ message, description })` | 右上角 |
| 删除确认 | `Modal.confirm({ title, content, onOk })` | 居中弹窗 |
| 表单校验 | Form.Item 的 validateStatus | 输入框下方 |

```tsx
// 删除确认示例
const handleDelete = (id: number) => {
  Modal.confirm({
    title: '确认删除',
    content: '删除后无法恢复，是否继续？',
    okText: '确认删除',
    okType: 'danger',
    cancelText: '取消',
    onOk: async () => {
      await deleteReport(id);
      message.success('报告已删除');
    },
  });
};
```

### 5.6 响应式布局

- 侧边栏：可折叠，在小屏幕（<992px）默认收起。
- 统计卡片：使用 `Row` + `Col` 响应式布局：

```tsx
<Row gutter={[16, 16]}>
  <Col xs={24} sm={12} lg={6}>
    <StatisticCard ... />
  </Col>
  <Col xs={24} sm={12} lg={6}>
    <StatisticCard ... />
  </Col>
  {/* ... */}
</Row>
```

### 5.7 颜色与主题

| Token | 值 | 用途 |
|-------|-----|------|
| `@primary-color` | `#1890ff` | 主色调（Ant Design 默认） |
| `@layout-header-background` | `#fff` | 顶部导航背景 |
| `@layout-sider-background` | `#001529` | 侧边栏背景（深色） |
| `@success-color` | `#52c41a` | 成功/已完成状态 |
| `@warning-color` | `#faad14` | 警告/待处理状态 |
| `@error-color` | `#ff4d4f` | 错误/失败状态 |
| `@processing-color` | `#1890ff` | 运行中状态 |

当前在 `AppLayout.tsx` 中使用硬编码样式。后续可提取为 CSS 变量或 Ant Design ThemeProvider 配置。

---

## 6. 数据可视化 (ECharts)

### 6.1 通用图表封装组件

```
src/components/charts/
├── ChartWrapper.tsx      // 通用容器，自动 resize
├── LineChart.tsx         // 折线图
├── BarChart.tsx          // 柱状图
├── PieChart.tsx          // 饼图
└── HeatmapChart.tsx      // 热力图
```

### 6.2 ChartWrapper 封装

```tsx
// src/components/charts/ChartWrapper.tsx
import React, { useRef, useEffect } from 'react';
import ReactEChartsCore from 'echarts-for-react';
import { Spin, Empty } from 'antd';

interface ChartWrapperProps {
  option: echarts.EChartsOption;
  loading?: boolean;
  height?: number | string;
  empty?: boolean;          // 是否显示空状态
  emptyText?: string;
}

const ChartWrapper: React.FC<ChartWrapperProps> = ({
  option,
  loading = false,
  height = 400,
  empty = false,
  emptyText = '暂无数据',
}) => {
  if (empty) {
    return (
      <div style={{ height, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
        <Empty description={emptyText} />
      </div>
    );
  }

  return (
    <Spin spinning={loading}>
      <ReactEChartsCore
        option={option}
        style={{ height: typeof height === 'number' ? height : height }}
        notMerge
        lazyUpdate
        showLoading={false}
      />
    </Spin>
  );
};
```

### 6.3 主题色匹配

ECharts 颜色使用 Ant Design 调色板：

```typescript
// src/components/charts/theme.ts
export const CHART_COLORS = [
  '#1890ff', // 主蓝色
  '#52c41a', // 绿色
  '#faad14', // 黄色
  '#ff4d4f', // 红色
  '#722ed1', // 紫色
  '#13c2c2', // 青色
  '#eb2f96', // 粉色
  '#fa8c16', // 橙色
];
```

### 6.4 常用图表配置

#### 折线图（TrendChart）

```typescript
// 趋势图：x轴=时间，y轴=日志数量
const getLineOption = (data: Array<{ date: string; count: number }>): echarts.EChartsOption => ({
  tooltip: {
    trigger: 'axis',
  },
  grid: {
    left: '3%',
    right: '4%',
    bottom: '3%',
    containLabel: true,
  },
  xAxis: {
    type: 'category',
    data: data.map((d) => d.date),
    boundaryGap: false,
    axisLabel: {
      // 根据数据点数量自动旋转
      rotate: data.length > 14 ? 45 : 0,
    },
  },
  yAxis: {
    type: 'value',
    name: '日志数量',
  },
  series: [
    {
      name: '日志量',
      type: 'line',
      smooth: true,          // 平滑曲线
      areaStyle: {           // 面积填充
        color: {
          type: 'linear',
          x: 0, y: 0, x2: 0, y2: 1,
          colorStops: [
            { offset: 0, color: 'rgba(24, 144, 255, 0.3)' },
            { offset: 1, color: 'rgba(24, 144, 255, 0.02)' },
          ],
        },
      },
      lineStyle: {
        width: 2,
        color: '#1890ff',
      },
      data: data.map((d) => d.count),
    },
  ],
});
```

#### 柱状图（分组对比）

```typescript
const getBarOption = (
  categories: string[],
  series: Array<{ name: string; data: number[] }>
): echarts.EChartsOption => ({
  tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
  grid: { left: '3%', right: '4%', bottom: '3%', containLabel: true },
  xAxis: { type: 'category', data: categories, axisLabel: { rotate: 30 } },
  yAxis: { type: 'value' },
  series: series.map((s, i) => ({
    name: s.name,
    type: 'bar',
    data: s.data,
    itemStyle: { color: CHART_COLORS[i % CHART_COLORS.length] },
  })),
});
```

#### 饼图

```typescript
const getPieOption = (data: Array<{ name: string; value: number }>): echarts.EChartsOption => ({
  tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)' },
  series: [{
    type: 'pie',
    radius: ['40%', '70%'],         // 环形饼图
    center: ['50%', '50%'],
    data: data.map((d, i) => ({
      ...d,
      itemStyle: { color: CHART_COLORS[i % CHART_COLORS.length] },
    })),
    label: { formatter: '{b}: {d}%' },
    emphasis: {
      itemStyle: { shadowBlur: 10, shadowOffsetX: 0, shadowColor: 'rgba(0,0,0,0.5)' },
    },
  }],
});
```

#### 热力图

```typescript
const getHeatmapOption = (
  xLabels: string[],
  yLabels: string[],
  data: Array<[number, number, number]>
): echarts.EChartsOption => ({
  tooltip: {
    formatter: (params: any) =>
      `${yLabels[params.value[1]]} x ${xLabels[params.value[0]]}: ${params.value[2]}`,
  },
  grid: { left: '8%', right: '4%', bottom: '10%', containLabel: true },
  xAxis: { type: 'category', data: xLabels, splitArea: { show: true } },
  yAxis: { type: 'category', data: yLabels, splitArea: { show: true } },
  visualMap: {
    min: 0,
    max: Math.max(...data.map((d) => d[2])),
    calculable: true,
    orient: 'horizontal',
    left: 'center',
    bottom: '0%',
    inRange: { color: ['#f0f5ff', '#1890ff', '#0050b3'] },
  },
  series: [{
    type: 'heatmap',
    data,
    label: { show: data.length < 50 },
    emphasis: {
      itemStyle: { shadowBlur: 10, shadowColor: 'rgba(0,0,0,0.5)' },
    },
  }],
});
```

### 6.5 resize 策略

- `echarts-for-react` 默认监听窗口 resize 事件，自动调整图表大小。
- 图表容器使用百分比或 vw/vh 单位宽度，避免固定宽度。
- 图表所在 Card 的父容器保持 100% 宽度。

### 6.6 无数据处理

当图表数据为空时，不渲染 ECharts，而是展示 `Empty` 组件：

```tsx
const isEmpty = !data || data.length === 0;

return (
  <ChartWrapper
    option={isEmpty ? {} : lineOption}
    empty={isEmpty}
    emptyText="暂无数据，请调整筛选条件"
  />
);
```

---

## 7. 国际化与本地化

### 7.1 Ant Design 国际化

当前已在 `main.tsx` 中配置：

```tsx
import zhCN from 'antd/locale/zh_CN';

<ConfigProvider locale={zhCN}>
  <BrowserRouter>
    <App />
  </BrowserRouter>
</ConfigProvider>
```

这使 Ant Design 组件（日期选择器、分页器、表单校验等）自动显示中文文本。

### 7.2 应用内容

应用内所有文案直接使用简体中文：
- 页面标题、按钮文字、表格列头均使用中文。
- 日期格式：`YYYY-MM-DD HH:mm:ss`
- 数字格式：千分位逗号分隔（Ant Design Statistic 默认支持）

### 7.3 图表国际化

- 图表轴标签、tooltip、图例等均使用中文。
- 在 getLineOption 等函数中直接写中文标签，如 `name: '日志数量'`。
- 时间轴格式使用 `dayjs` 本地化格式。

### 7.4 后续扩展

当前不引入 i18n 框架。如需国际化扩展：
- 使用 `react-i18next` + `i18next`。
- 将常量字符串抽取到 `src/locales/zh-CN.ts` 文件中。
- 图表配置中的中文同样需要抽取。

---

## 8. 附录：目录结构

```
frontend/
├── index.html
├── package.json
├── tsconfig.json
├── vite.config.ts
└── src/
    ├── main.tsx                        # 入口文件，ConfigProvider + Router
    ├── App.tsx                         # 路由定义
    ├── index.css                       # 全局样式
    │
    ├── components/
    │   ├── common/
    │   │   └── AppLayout.tsx           # 侧边栏布局
    │   ├── dashboard/
    │   │   ├── StatisticCards.tsx      # 统计卡片
    │   │   ├── TrendChart.tsx          # 趋势图表
    │   │   ├── RecentJobsTable.tsx     # 近期任务表
    │   │   └── AlertBanner.tsx         # 告警横幅
    │   ├── data-source/
    │   │   ├── FilterBar.tsx           # 筛选栏
    │   │   ├── DataSourceTable.tsx     # 数据源表格
    │   │   ├── AddMySQLModal.tsx       # 添加 MySQL 弹窗
    │   │   └── AddFileModal.tsx        # 添加文件数据源弹窗
    │   ├── log-browser/
    │   │   ├── FilterBar.tsx           # 筛选栏
    │   │   ├── LogTable.tsx            # 日志表格
    │   │   └── LogDetailDrawer.tsx     # 日志详情抽屉
    │   ├── analysis/
    │   │   ├── FilterBar.tsx           # 状态筛选 Tabs
    │   │   ├── JobTable.tsx            # 任务表格
    │   │   └── NewAnalysisDrawer.tsx   # 新建任务向导
    │   ├── reports/
    │   │   ├── ReportTable.tsx         # 报告表格
    │   │   ├── ViewReportPage.tsx      # 报告详情
    │   │   └── PreviewPanel.tsx        # 构建器预览面板
    │   └── charts/
    │       ├── ChartWrapper.tsx        # 图表通用容器
    │       ├── LineChart.tsx           # 折线图
    │       ├── BarChart.tsx            # 柱状图
    │       ├── PieChart.tsx            # 饼图
    │       ├── HeatmapChart.tsx        # 热力图
    │       └── theme.ts               # 颜色与主题常量
    │
    ├── pages/
    │   ├── Dashboard.tsx               # 仪表盘页
    │   ├── DataSourceList.tsx          # 数据源列表页
    │   ├── LogBrowser.tsx              # 日志浏览页
    │   ├── AnalysisJobs.tsx            # 分析任务页
    │   ├── ReportList.tsx              # 报告列表页
    │   ├── ReportBuilder.tsx           # 报告构建器页
    │   └── ViewReport.tsx              # 报告详情页（待实现）
    │
    ├── store/
    │   ├── useDataSourceStore.ts       # 数据源状态
    │   ├── useLogStore.ts              # 日志状态
    │   ├── useAnalysisStore.ts         # 分析任务状态
    │   ├── useReportStore.ts           # 报告状态
    │   └── useDashboardStore.ts        # 仪表盘状态
    │
    ├── services/
    │   └── api.ts                      # Axios 实例与 API 函数
    │
    ├── types/
    │   └── index.ts                    # TypeScript 接口定义
    │
    └── utils/
        └── index.ts                    # 工具函数（待补充）
```

---

## 附录：组件 Props 快速参考

### Dashboard 组件

| 组件文件 | Props | 类型 | 默认值 |
|---------|-------|------|-------|
| StatisticCards | stats, loading | `DashboardStats, boolean` | - |
| TrendChart | data, loading | `TrendPoint[], boolean` | - |
| RecentJobsTable | jobs, loading | `AnalysisJob[], boolean` | - |
| AlertBanner | errorSources | `Array<{name, error}>` | `[]` |

### DataSource 组件

| 组件文件 | Props | 类型 | 默认值 |
|---------|-------|------|-------|
| FilterBar | filters, onChange | `{source_type?, status?, q?}, (f) => void` | - |
| DataSourceTable | sources, loading, onSync | `DataSource[], boolean, (id) => void` | - |
| AddMySQLModal | open, onClose, onSuccess | `boolean, () => void, () => void` | - |
| AddFileModal | open, onClose, onSuccess | `boolean, () => void, () => void` | - |

### LogBrowser 组件

| 组件文件 | Props | 类型 |
|---------|-------|------|
| FilterBar | filters, sources, onFilterChange | `LogFilters, DataSource[], (f) => void` |
| LogTable | logs, total, loading, pagination, onRowClick | `LogEntry[], number, boolean, PaginationConfig, (id) => void` |
| LogDetailDrawer | open, log, onClose | `boolean, LogEntry | null, () => void` |

### Analysis 组件

| 组件文件 | Props | 类型 |
|---------|-------|------|
| FilterBar | activeStatus, onChange | `string, (status) => void` |
| JobTable | jobs, loading | `AnalysisJob[], boolean` |
| NewAnalysisDrawer | open, onClose | `boolean, () => void` |

### Report 组件

| 组件文件 | Props | 类型 |
|---------|-------|------|
| ReportTable | reports, loading | `Report[], boolean` |
| PreviewPanel | formValues | `Record<string, any>` |
| ViewReportPage | - | 路由参数 `:id` |

---

## 附录：数据流图

### 通用页面数据流

```
[用户操作] -> [Page Component]
                   |
                   v
         [Zustand Store Action]
                   |
                   v
         [API Service Function]
                   |
                   v
         [Axios HTTP Request]
                   |
              +----+----+
              |         |
              v         v
         [Success]   [Error]
              |         |
              v         v
    [更新 Store]   [message.error]
    [重新渲染]     [保留旧数据]
```

### 跨页面数据流示例

```
创建分析任务（AnalysisJobs 页）后，Dashboard 页显示最新任务：

1. NewAnalysisDrawer 提交 -> useAnalysisStore.createJob()
2. createJob() 内调用 API POST /analysis/jobs
3. 成功后刷新当前页面任务列表
4. 用户导航到 Dashboard 时，Dashboard 通过 fetchStats() 获取最新统计
```

```
同步数据源（DataSourceList 页）后，日志浏览器看到新数据：

1. 点击 Sync 按钮 -> useDataSourceStore.syncSource(id)
2. API POST /data-sources/{id}/sync
3. 后端开始异步同步任务
4. 用户切换到 LogBrowser 时，通过 fetchLogs() 查询新入库的日志
5. （可选）使用轮询或 WebSocket 通知用户同步完成
```
