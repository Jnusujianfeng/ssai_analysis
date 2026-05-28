# SSAI Data Analysis Platform

Server-Side Ad Insertion (SSAI) 多维数据分析平台。

## 功能概览

| 模块 | 功能 |
|------|------|
| **Data Sources** | 支持从 MySQL 数据库和文件系统拉取日志 |
| **Log Storage** | 统一存储日志，支持多维度查询 |
| **Analysis Engine** | 多维度数据分析（时间 / 设备 / 地域 / 广告位等） |
| **Reports** | 可视化报表平台，支持 PDF / Excel / CSV 导出 |
| **Dashboard** | 全局数据看板，实时监控关键指标 |

## 技术栈

### 后端
- **Python FastAPI** — RESTful API
- **SQLAlchemy** (async) — ORM
- **Celery + Redis** — 异步任务队列
- **Pandas / NumPy** — 数据分析

### 前端
- **React 18 + TypeScript**
- **Ant Design 5** — UI 组件
- **ECharts** — 数据可视化
- **Vite** — 构建工具

### 基础设施
- **MySQL 8** — 主数据库
- **Docker Compose** — 容器化部署

## 快速开始

### 前置要求
- Python 3.12+
- Node.js 20+
- MySQL 8.0+
- Redis 7+

### 本地开发

#### 1. 后端
```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example ../.env  # 编辑数据库配置
uvicorn app.main:app --reload --port 8000
```

#### 2. 前端
```bash
cd frontend
npm install
npm run dev  # 默认 http://localhost:3000
```

#### 3. 运行 Celery Worker
```bash
cd backend
source .venv/bin/activate
celery -A app.tasks.celery_app worker -l info -Q ingestion,analysis,export
```

### Docker 部署
```bash
docker-compose up -d
```

## 项目结构

```
ssai_analysis/
├── TEAM.md                     # 开发团队角色定义
├── backend/                    # FastAPI 后端
│   ├── app/
│   │   ├── api/v1/            # RESTful 接口
│   │   ├── core/              # 配置、数据库连接
│   │   ├── models/            # SQLAlchemy 模型
│   │   ├── schemas/           # Pydantic 校验
│   │   ├── services/          # 业务逻辑
│   │   └── tasks/             # Celery 异步任务
│   └── tests/
├── frontend/                   # React 前端
│   └── src/
│       ├── components/        # 通用组件
│       ├── pages/             # 页面
│       ├── services/          # API 调用
│       └── types/             # TypeScript 类型
├── data/                       # 数据层
│   ├── pipelines/             # 数据管道
│   ├── etl/                   # 清洗转换
│   ├── validators/            # 数据校验
│   └── schemas/               # 数据模型定义
├── analysis/                   # 分析层
│   ├── metrics/               # 指标定义
│   └── scripts/               # 分析脚本
├── reports/                    # 报表层
│   ├── generators/            # 报表生成
│   └── templates/             # HTML 模板
├── docker/                     # Docker配置
└── docker-compose.yml          # 容器编排
```

## API 文档

启动后端后访问 `http://localhost:8000/docs` 查看 Swagger 文档。

## 团队

开发团队定义见 [TEAM.md](TEAM.md)。团队采用角色化协作模式：
- 👑 Leader — 统筹全局、技术决策
- 💻 Frontend — 前端 & 可视化
- ⚙️ Backend — API & 任务调度
- 🗄️ Data Admin — 数据 & ETL
- 🧪 QA — 测试 & 质量
- 🔀 MR Manager — 代码审核 & 发布
