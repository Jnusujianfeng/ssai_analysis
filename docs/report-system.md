# SSAI 数据分析平台 — 报表系统设计

| 版本 | 日期 | 修订人 | 说明 |
|------|------|--------|------|
| v0.1 | 2026-05-28 | Lead | 初始报表系统设计 |

---

## 1. 报表定义模型

### 1.1 报表结构

一个报表由以下部分组成:

```json
{
  "name": "日报 - 广告位表现",
  "config": {
    "metrics": ["total_requests", "fill_rate", "avg_latency"],
    "dimensions": ["ad_slot_id", "device_type"],
    "filters": {
      "source_id": 1,
      "log_type": "bid_request"
    },
    "time_range": {
      "type": "relative",
      "value": "last_7d"
    },
    "granularity": "day"
  },
  "template": "summary",
  "schedule": "0 8 * * *"
}
```

### 1.2 time_range 类型

| 类型 | 说明 | 示例 |
|------|------|------|
| `relative` | 相对时间 | `last_24h`, `last_7d`, `last_30d`, `this_month`, `last_month` |
| `absolute` | 绝对时间 | `{"start": "2026-05-01", "end": "2026-05-28"}` |

### 1.3 数据流

```
报表定义 ──→ 分析引擎 ──→ 聚合结果 ──→ 模板适配器 ──→ 模板渲染 ──→ 展示/导出
   │                    │              │               │
   │                    ↓              ↓               ↓
  config           SQL + Pandas   适配各模板       PDF/Excel/CSV
                  → 中间 JSON     → 模板数据格式    → 最终文件
```

---

## 2. 模板系统设计

### 2.1 内置模板

| 模板 ID | 名称 | 适用场景 | 可视化元素 |
|---------|------|----------|-----------|
| `summary` | 汇总表 | 关键指标总览 | 统计卡片 + 数据表格 |
| `trend` | 趋势图 | 时间序列分析 | 折线图 + 趋势摘要 |
| `comparison` | 对比图 | 分组对比 | 分组柱状图 + 交叉表 |
| `geo` | 地理分布 | 地域分析 | 热力图 + Top-N 排名 |

### 2.2 模板适配器

每种模板需要一个适配器函数，将分析引擎的输出转换为模板所需的格式:

```python
def adapt_summary(analysis_result: dict) -> dict:
    """转换分析结果为 summary 模板格式"""
    return {
        "summary_cards": [
            {"label": "总请求数", "value": analysis_result["summary"]["total_requests"], "unit": ""},
            {"label": "填充率", "value": f"{analysis_result['summary']['fill_rate']*100:.1f}", "unit": "%"},
        ],
        "table": {
            "columns": ["ad_slot_id", "total_requests", "fill_rate"],
            "rows": [item["metrics"] | item["dimensions"] for item in analysis_result["series"]]
        }
    }
```

### 2.3 自定义模板扩展

- 用户上传 HTML 模板文件，存储在 `reports/templates/custom/`
- 模板使用 Jinja2 语法，上下文数据格式与内置模板一致
- 支持嵌入 ECharts 图表 (CDN 加载)

---

## 3. 可视化组件

### 3.1 图表类型配置

```typescript
interface ChartConfig {
  type: 'line' | 'bar' | 'pie' | 'heatmap' | 'geo';
  data: any;
  options: {
    xField: string;
    yField: string;
    seriesField?: string;    // 分组字段 (bar/line)
    smooth?: boolean;         // 平滑曲线 (line)
    area?: boolean;           // 面积图 (line)
    stack?: boolean;          // 堆叠 (bar)
    radius?: number;          // 饼图半径 (pie)
  };
  interactions?: {
    tooltip: boolean;
    dataZoom: boolean;        // 时间轴缩放 (trend)
    clickToFilter: boolean;   // 点击联动
  };
}
```

### 3.2 图表-图表联动

- 点击饼图某扇区 → 过滤下方数据表 → 仅显示该分组数据
- 拖拽 trend 图时间轴 → 同步更新 stats 卡片数值
- 联动通过 Zustand store `activeFilters` 实现

---

## 4. 导出引擎设计

### 4.1 整体流程

```
┌─────────┐   ┌────────────┐   ┌──────────────┐   ┌──────────────┐
│ 用户点击  │──→│ 创建        │──→│ Celery Export │──→│ 文件生成完成  │
│ 导出按钮  │   │ ExportRecord│   │ Worker       │   │              │
└─────────┘   │ (pending)   │   └──────┬───────┘   └──────┬───────┘
              └────────────┘          │                    │
                                       │                    │
                              ┌────────▼────────┐  ┌───────▼────────┐
                              │ 渲染 HTML       │  │ 更新状态        │
                              │ → 格式转换      │  │ (completed)    │
                              │ → 写入文件      │  │ 生成下载 URL   │
                              └─────────────────┘  └────────────────┘
```

### 4.2 PDF 导出

| 步骤 | 技术 | 说明 |
|------|------|------|
| 1. 查询数据 | 分析引擎 | 获取报表数据 |
| 2. 渲染 HTML | Jinja2 | 模板 + 数据 → HTML |
| 3. 预渲染图表 | ECharts → SVG | 服务端无头渲染或嵌入前端截图 |
| 4. HTML→PDF | WeasyPrint | CSS 样式驱动分页 |
| 5. 保存 | 文件系统 | `exports/report_{id}_{timestamp}.pdf` |

### 4.3 Excel 导出

- 使用 `pandas.ExcelWriter` + `openpyxl` 引擎
- Sheet 结构:
  | Sheet | 内容 |
  |-------|------|
  | `Data` | 原始聚合数据表 |
  | `Summary` | 汇总统计 |
  | `Metadata` | 报表配置信息 |

### 4.4 CSV 导出

- 使用 `pandas.DataFrame.to_csv()`
- UTF-8 with BOM 编码（兼容 Excel 中文打开）
- 适用大数据量场景（无格式限制）

### 4.5 大文件处理

| 数据量 | 策略 |
|--------|------|
| < 10,000 rows | 实时同步生成 |
| 10,000 ~ 100,000 | 异步 Celery 任务 |
| > 100,000 | 异步 + 分 sheet/分文件 + 压缩 ZIP |

---

## 5. 定时报表调度

### 5.1 调度机制

- 使用 Celery Beat `DatabaseScheduler` 从 `reports.schedule` 字段读取 cron 表达式
- 定时任务触发 → 创建 AnalysisJob → 执行分析 → 生成 ExportRecord → 导出文件

### 5.2 Cron 表达式示例

| 表达式 | 说明 |
|--------|------|
| `0 8 * * *` | 每天 8:00 |
| `0 9 * * 1` | 每周一 9:00 |
| `0 8 1 * *` | 每月 1 日 8:00 |
| `0 8 * * 1-5` | 工作日 8:00 |

### 5.3 漏执行恢复

- 服务启动时检查 `export_records` 最近是否有按计划执行的记录
- 最大追补 7 天，超过的不再执行
- 同一个报表同一时段只触发一次（幂等性）

---

## 6. 下载与文件管理

### 6.1 文件规范

```
exports/
  reports/
    {report_id}/
      {name}_{YYYYMMDD}_{HHMMSS}.pdf
      {name}_{YYYYMMDD}_{HHMMSS}.xlsx
      {name}_{YYYYMMDD}_{HHMMSS}.csv
  schedules/
    {report_id}/
      {name}_{YYYYMMDD}.pdf
```

### 6.2 下载认证

- 导出完成后返回 `export_id`，前端轮询状态
- 下载链接附带签名 token: `/api/v1/export/{id}/download?token={hmac_signature}`
- Token 有效期 1 小时

### 6.3 文件清理

| 条件 | 操作 |
|------|------|
| 创建超过 30 天 | 标记 `status=expired`，删除物理文件 |
| 磁盘使用 > 80% | 优先清理最早过期的文件 |
| 手动删除报表 | 级联删除关联的所有导出文件 |

### 6.4 存储抽象

```python
class FileStorageBackend(ABC):
    @abstractmethod
    def save(self, path: str, data: bytes) -> str: ...
    @abstractmethod
    def delete(self, path: str) -> bool: ...
    @abstractmethod
    def get_url(self, path: str, expiry: int) -> str: ...

class LocalFileStorage(FileStorageBackend): ...
class S3FileStorage(FileStorageBackend): ...   # 未来扩展
```

---

## 7. UI 交互设计

### 7.1 报表列表页

```
┌──────────────────────────────────────────────────────────────┐
│  Reports                                      [+ New Report] │
│ ┌──────────────────────────────────────────────────────────┐ │
│ │ 🔍 Search...          [Template: All ▽] [Sort: Newest ▽]│ │
│ ├──────┬──────────┬──────────┬────────┬────────┬─────────┤ │
│ │  ID  │ Name     │ Template │ Status │ Updated│ Actions │ │
│ ├──────┼──────────┼──────────┼────────┼────────┼─────────┤ │
│ │  1   │ 日报-广告位│ Summary  │ 🔄定时  │ 05-28  │ 👁 ⬇ 🗑 │ │
│ │  2   │ 周报-填充率│ Trend    │ ⏹手动  │ 05-27  │ 👁 ⬇ 🗑 │ │
│ └──────┴──────────┴──────────┴────────┴────────┴─────────┘ │
└──────────────────────────────────────────────────────────────┘
```

### 7.2 报表构建器

```
┌──────────────────────────────────────────────────────────────────┐
│  Report Builder                                          [Save] │
├───────────────────────────┬──────────────────────────────────────┤
│  📋 Config               │  👁 Preview                          │
│                           │                                      │
│  Name: [日报-广告位表现]   │  ┌────────────────────────────┐     │
│                           │  │ 📊 总请求数: 150,000        │     │
│  Metrics:                 │  │ 📈 填充率: 80.2%           │     │
│  [x] total_requests       │  │ ⏱ 平均延迟: 42.5ms         │     │
│  [x] fill_rate            │  └────────────────────────────┘     │
│  [ ] avg_latency          │                                      │
│  [ ] error_rate           │  ┌────────────────────────────┐     │
│                           │  │  填充率趋势                 │     │
│  Dimensions:              │  │  ▁▂▃▅▇▆▅▄▃▂▁              │     │
│  [x] ad_slot_id           │  └────────────────────────────┘     │
│  [x] device_type          │                                      │
│                           │                                      │
│  Template: [Summary ▽]    │                                      │
│                           │                                      │
│  Schedule: [0 8 * * *]   │                                      │
│                           │                                      │
└───────────────────────────┴──────────────────────────────────────┘
```

### 7.3 报表详情页

```
┌─────────────────────────────────────────────────────────────────┐
│  Report: 日报-广告位表现                         [PDF] [Excel] [CSV]
├─────────────────────────────────────────────────────────────────┤
│  📅 May 27, 2026                                               │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐          │
│  │ 总请求数  │ │ 填充率    │ │ 平均延迟  │ │ 错误率   │          │
│  │ 150,000  │ │ 80.2%    │ │ 42.5ms   │ │ 1.2%    │          │
│  │ ↑ 5.3%   │ │ ↑ 2.1%   │ │ ↓ 3.1ms  │ │ -0.3%   │          │
│  └──────────┘ └──────────┘ └──────────┘ └──────────┘          │
│                                                                 │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │      Ad Slot Performance by Device Type                   │  │
│  │  ██████████████████████████████████████████████████████   │  │
│  │  ████ slot_001 ████ mobile ████  ████ desktop ████       │  │
│  │  ████ slot_002 ████ ████████████  ██████████████          │  │
│  └──────────────────────────────────────────────────────────┘  │
│                                                                 │
│  Recent Exports:                                                │
│  ✅ 日报-广告位表现_20260528_080000.pdf  (2MB)  [Download]     │
│  ✅ 日报-广告位表现_20260527_080000.xlsx (1.5MB) [Download]     │
└─────────────────────────────────────────────────────────────────┘
```

---

## 8. 关键决策记录

### ADR-RP-001: Jinja2 HTML → WeasyPrint PDF

- **上下文**: 需要生成包含图表和表格的 PDF
- **决策**: 渲染 HTML + WeasyPrint 转 PDF
- **理由**: HTML+CSS 模板更易维护；支持分页、页眉页脚、中文字体；无额外许可证费用
- **替代方案**: ReportLab（编码复杂度高）、wkhtmltopdf（已停止维护）

### ADR-RP-002: Celery 异步导出

- **上下文**: 报表生成可能耗时较长（特别是 PDF 和大型 Excel）
- **决策**: 所有导出通过 Celery Worker 异步执行
- **理由**: 不阻塞 API 响应；支持重试、追踪、并行导出

### ADR-RP-003: relative/absolute 双模式时间范围

- **上下文**: 用户既需要"最近 7 天"这样的动态范围，也需要固定日期范围
- **决策**: 支持 `relative` 和 `absolute` 两种时间类型
- **理由**: 定时报表适合 relative，历史回溯适合 absolute

### ADR-RP-004: 文件存储抽象层

- **上下文**: 开发期用本地文件，生产可能需要对象存储
- **决策**: 定义 `FileStorageBackend` 抽象基类，默认 `LocalFileStorage`
- **理由**: 不影响当前开发，预留扩展点
