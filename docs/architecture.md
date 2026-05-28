# SSAI 数据分析平台 — 系统架构设计

| 版本 | 日期 | 修订人 | 说明 |
|------|------|--------|------|
| v0.1 | 2026-05-28 | Lead | 初始架构设计 |

---

## 1. 总体架构

```
┌─────────────────────────────────────────────────────────────────────┐
│                         Presentation Layer                         │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌───────┐  │
│  │   Dashboard  │  │  Data Sources│  │   Analysis   │  │Reports│  │
│  │   (看板)     │  │  (数据源管理) │  │   (分析任务)  │  │ (报表) │  │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘  └───┬───┘  │
│         │                 │                 │              │       │
│  ┌──────┴─────────────────┴─────────────────┴──────────────┴───┐  │
│  │                    API Gateway (REST)                        │  │
│  └──────────────────────────┬───────────────────────────────────┘  │
├─────────────────────────────┼─────────────────────────────────────┤
│                    Service Layer (Backend)                        │
│  ┌──────────────────────────┼───────────────────────────────────┐  │
│  │           ┌──────────────┴──────────────┐                    │  │
│  │           │         FastAPI App          │                    │  │
│  │           ├─────────────────────────────┤                    │  │
│  │  ┌────────▼────────┐  ┌────────────────▼───────────────┐    │  │
│  │  │ Data Ingestion   │  │     Analysis Engine            │    │  │
│  │  │ - MySQL Puller   │  │     - Multi-dim Aggregation    │    │  │
│  │  │ - File Importer  │  │     - Metric Computation       │    │  │
│  │  │ - Log Parser     │  │     - Dimension Slicing        │    │  │
│  │  └────────┬─────────┘  └────────────────┬───────────────┘    │  │
│  │           │                              │                    │  │
│  │  ┌────────▼─────────────────────────────────▼──────────────┐ │  │
│  │  │              Report Service                            │ │  │
│  │  │     PDF · Excel · CSV · Template Engine                │ │  │
│  │  └────────────────────────────────────────────────────────┘ │  │
│  └─────────────────────────────────────────────────────────────┘  │
│                                                                    │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │              Async Task Queue (Celery + Redis)               │  │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────────┐   │  │
│  │  │ Ingestion     │  │ Analysis     │  │ Export           │   │  │
│  │  │ Workers       │  │ Workers      │  │ Workers          │   │  │
│  │  └──────────────┘  └──────────────┘  └──────────────────┘   │  │
│  └──────────────────────────────────────────────────────────────┘  │
├─────────────────────────────────────────────────────────────────────┤
│                      Data Layer                                     │
│  ┌────────────────────┐  ┌────────────────┐  ┌───────────────────┐ │
│  │   MySQL (Primary)  │  │   File Storage  │  │   Redis Cache     │ │
│  │   - log_entries    │  │   - Log files   │  │   - Job queue     │ │
│  │   - data_sources   │  │   - Exports     │  │   - Result cache  │ │
│  │   - analysis_jobs  │  │   - Backups     │  │   - Rate limit    │ │
│  │   - reports/exports│  │                │  │                   │ │
│  └────────────────────┘  └────────────────┘  └───────────────────┘ │
└─────────────────────────────────────────────────────────────────────┘
```

### 分层说明

| 层级 | 职责 | 技术选型 |
|------|------|----------|
| **Presentation** | 用户界面、数据可视化、报表交互 | React 18 + TypeScript + Ant Design + ECharts |
| **API Gateway** | 请求路由、认证鉴权、数据校验 | FastAPI (Python 3.12) |
| **Service** | 业务逻辑编排 | FastAPI + SQLAlchemy async |
| **Async Task** | 耗时任务异步执行 | Celery + Redis |
| **Data** | 数据持久化、缓存 | MySQL 8 + Redis 7 + File System |

---

## 2. 技术选型与理由

### 2.1 后端：Python FastAPI

| 决策 | 选择 | 理由 |
|------|------|------|
| 框架 | FastAPI | async 原生支持高性能 IO；自动生成 OpenAPI 文档；Pydantic 模型校验 |
| ORM | SQLAlchemy 2.0 async | 成熟稳定；async session 支持高并发；Alembic 迁移工具 |
| 任务队列 | Celery + Redis | 分布式任务调度成熟方案；支持任务追踪、重试、优先级 |
| 数据分析 | Pandas + NumPy | 生态丰富，适合结构化数据聚合分析 |

### 2.2 前端：React

| 决策 | 选择 | 理由 |
|------|------|------|
| 框架 | React 18 + TypeScript | 类型安全；组件生态丰富 |
| UI 库 | Ant Design 5 | 企业级组件库；支持中文国际化 |
| 图表 | ECharts | 高性能大数据量渲染；丰富图表类型 |
| 构建 | Vite | 快速 HMR；按需编译 |
| 状态管理 | Zustand | 轻量、无 boilerplate |

### 2.3 数据层

| 决策 | 选择 | 理由 |
|------|------|------|
| 主数据库 | MySQL 8 | 现有基础设施兼容；支持 JSON 类型；窗口函数 |
| 缓存/队列 | Redis 7 | 高性能；支持多种数据结构和流式消费 |
| 文件存储 | 本地文件系统 | 开发期简单；可扩展为 S3/MinIO |

---

## 3. 数据流

### 3.1 核心数据流

```
外部 MySQL ──→ MySQL Pipeline ──→ Log Parser ──→ log_entries 表
       (JDBC/配置连接)     (批量拉取)     (清洗格式化)    (存储)

日志文件 ──→ File Pipeline ──→ Log Parser ──→ log_entries 表
  (上传/监控)   (格式检测)     (解析清洗)

     ↓
log_entries ──→ Analysis Engine ──→ 聚合结果 ──→ Report Gen ──→ PDF/Excel/CSV
  (存储层)      (多维分析)         (缓存)       (模板渲染)     (导出)
```

### 3.2 数据采集流程（详）

```
┌──────────────┐     ┌──────────────────┐     ┌──────────────────┐
│ Data Source  │────→│ Ingestion Worker │────→│ LogEntry Storage │
│ (MySQL/File) │     │ (Celery Task)    │     │ (MySQL + JSON)   │
└──────────────┘     └──────────────────┘     └──────────────────┘
                           │
                           ↓
                     ┌──────────────────┐
                     │  Schema Validate  │
                     │  Transform &      │
                     │  Normalize        │
                     └──────────────────┘
```

- **MySQL 源**: 用户配置连接 → 定时/手动触发 → Celery Worker 执行查询 → 批量拉取 → 逐行解析为 LogEntry → 批量写入
- **文件源**: 用户上传或配置目录 → Worker 发现文件 → 按格式解析 (CSV/JSON/Log) → 清洗 → 写入

### 3.3 分析流程

```
用户选择指标+维度 ──→ Analysis Job 创建 ──→ Celery Worker 执行
                                              │
                                     ┌────────┴────────┐
                                     │  SQL Aggregation │
                                     │  Pandas 计算     │
                                     │  结果缓存        │
                                     └────────┬────────┘
                                              ↓
                                          结果返回 ──→ Dashboard / Report
```

---

## 4. 部署架构

### 4.1 开发环境

```
localhost:8000  (FastAPI)      ──→  localhost:3306  (MySQL)
localhost:3000  (Vite Dev)     ──→  localhost:6379  (Redis)
localhost:6379  (Redis)
```

### 4.2 Docker Compose 部署

```
                ┌─────────────┐
                │   Nginx     │  (端口 80)
                │ (Frontend)  │
                └──────┬──────┘
                       │ /api/ 反向代理
                ┌──────▼──────┐
                │  FastAPI    │  (端口 8000)
                │  Backend    │
                └──┬──────┬───┘
                   │      │
           ┌───────▼┐  ┌──▼────────┐
           │ MySQL  │  │  Redis    │
           │  (3306)│  │  (6379)   │
           └────────┘  └───────────┘
           ┌────────────────────────┐
           │   Celery Workers       │
           │  ingestion/analysis/   │
           │  export                │
           └────────────────────────┘
```

### 4.3 扩展方向

- **水平扩展**: FastAPI 多实例 + Nginx 负载均衡
- **任务队列**: Celery Worker 按队列独立扩展
- **数据层**: MySQL 读写分离 + 分表
- **文件存储**: 本地 → MinIO/S3 对象存储

---

## 5. 关键决策记录

### ADR-001: 使用 Celery 而非内置 asyncio 任务

- **上下文**: 需要异步执行耗时的日志拉取和分析任务
- **决策**: 采用 Celery + Redis broker
- **理由**: 支持任务持久化、重试、优先级、分布式 Worker 扩展；与 FastAPI 异步不冲突
- **替代方案**: FastAPI BackgroundTasks（不支持持久化、不适合长时间任务）

### ADR-002: 日志存储采用单表 + JSON 字段

- **上下文**: 不同来源的日志 schema 差异大
- **决策**: log_entries 表用 `parsed_data JSON` 存储结构化数据 + 关键字段建索引
- **理由**: 灵活应对多变 schema；JSON 字段可被 MySQL 8 索引查询
- **替代方案**: 每种日志类型建独立表（维护成本高、查询不便）

### ADR-003: 前端使用 Zustand 而非 Redux

- **上下文**: 需要轻量状态管理
- **决策**: Zustand
- **理由**: API 简洁、无 Provider 嵌套、TypeScript 友好、Tree-shakable
- **替代方案**: Redux Toolkit（boilerplate 多、适合大型团队）
