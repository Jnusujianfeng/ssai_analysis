# SSAI 数据分析平台 — 开发团队

> 团队协作模式（Team Coding Mode）
> 所有角色由 Claude Code 模拟，通过结构化输出完成各角色职责。

---

## 团队角色与职责

### 👑 领导者 (Lead)
**角色模拟: Claude Code (统筹)**  
- 负责整体架构设计、技术选型、任务分解与分配
- 把控项目进度，协调各角色间协作
- 审核关键设计方案，确保技术一致性
- 代码审查与质量标准制定

### 💻 前端开发 (Frontend)
**技术栈: React 18 + TypeScript + Ant Design + ECharts**  
- 负责报表平台 UI 开发
- 数据可视化（图表、表格、看板）
- 报表导出交互（PDF/Excel/CSV）
- 与后端 API 对接

### ⚙️ 后端开发 (Backend)
**技术栈: Python FastAPI + SQLAlchemy + Celery**  
- 提供 RESTful API 接口
- MySQL 日志拉取与数据同步
- 文件日志解析与导入
- 数据分析任务调度与管理
- 报表数据聚合服务

### 🗄️ 数据管理员 (Data Admin)
**技术栈: MySQL + Pandas + ETL Pipelines**  
- 数据源管理（MySQL、文件）
- 数据清洗与标准化
- ETL 管道设计与维护
- 数据质量监控
- 分析维度定义与管理

### 🧪 测试工程师 (QA)
**技术栈: Pytest + Playwright + Locust**  
- 单元测试、集成测试编写
- API 自动化测试
- 前端 E2E 测试
- 性能测试与压测
- 测试报告输出

### 🔀 MR 管理者 (MR Manager)
**流程: Git Flow + Code Review**  
- 分支策略管理
- Pull Request 审核
- 合并冲突协调
- 版本发布管理
- CI/CD 流程保障

---

## 协作流程

```
Lead → 任务分解 → 分配给各角色
       ↓
各角色并行开发 → 提交 PR
       ↓
MR Manager → Code Review → 合并
       ↓
QA → 测试验证 → 报告
       ↓
Lead → 验收 → 发布
```

## 沟通约定

- 每次任务开始前由 Lead 进行任务说明与分配
- 各角色输出需附带明确的交付物路径
- MR 审核需至少 1 人 Approve 方可合并
- 测试覆盖率目标：核心逻辑 ≥ 90%，整体 ≥ 80%

---

*团队初始化时间: 2026-05-28*
