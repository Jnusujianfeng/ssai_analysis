# SSAI 数据分析平台 — 分析引擎设计

| 版本 | 日期 | 修订人 | 说明 |
|------|------|--------|------|
| v0.1 | 2026-05-28 | Lead | 初始分析引擎设计 |

---

## 1. 分析模型架构

### 1.1 星型模型

```
                        ┌──────────────────┐
                        │   time_dim       │
                        │ (逻辑维度, 从     │
                        │  log_time 提取)   │
                        └────────┬─────────┘
                                 │
       ┌──────────────┐         ┌┴──────────────────┐
       │ device_dim   │────────→│   log_entries     │←─────────┐
       │ (parsed_data │         │   (Fact Table)    │          │geo_dim
       │  JSON 提取)  │         │                    │←─────────┤(parsed_data)
       └──────────────┘         │  - log_time       │          │
                                │  - parsed_data    │          │
       ┌──────────────┐         │    .device_type   │          │
       │ ad_slot_dim  │────────→│    .country       │          │
       │ (parsed_data  │        │    .ad_slot_id    │          │
       │  JSON 提取)   │        │    .latency_ms    │          │
       └──────────────┘         │    ...            │          │
                                └──────────────────┘          │
       ┌──────────────┐                                       │
       │ creative_dim │───────────────────────────────────────┘
       └──────────────┘
```

- **事实表**: `log_entries` — 每条日志一行，核心度量字段在 `parsed_data` JSON 中
- **维度表**: 不建物理表，通过 `JSON_EXTRACT(parsed_data, '$.field')` 从 JSON 中动态提取

### 1.2 两种执行模式

| 模式 | 适用场景 | 响应时间 | 实现方式 |
|------|----------|----------|----------|
| **实时模式** | Dashboard 查询、轻量聚合 | < 30s | 纯 SQL 聚合，MySQL 直接计算 |
| **批量模式** | 复杂多维分析、大数据量 | 30s ~ 5min | SQL + Pandas 后处理，Celery Worker |

**自动选择逻辑:**
- 涉及 `p95`/`p99`/`fill_rate`/`error_rate` 等需要 Pandas 后处理的指标 → 批量模式
- 数据量 > 100 万行 → 批量模式（异步）
- 纯 count/sum/avg + 简单维度 → 实时模式

---

## 2. 指标系统设计

### 2.1 指标定义格式

```python
@dataclass
class MetricDefinition:
    name: str                    # 指标标识
    label: str                   # 中文名称
    description: str             # 描述
    category: str                # base / cardinality / percentile / ratio
    aggregation: str             # count / sum / avg / distinct / p95 / p99 / formula
    field: str | None = None     # 字段名（None 表示需特殊计算）
    formula: str | None = None   # ratio 类型的计算表达式
    unit: str = ""               # 单位
```

### 2.2 指标分类

| 类别 | 计算方式 | 指标 |
|------|----------|------|
| **Base** | SQL 聚合函数 `COUNT/SUM/AVG/MIN/MAX` | `total_requests`(count), `total_bid_price`(sum), `avg_latency`(avg) |
| **Cardinality** | SQL `COUNT(DISTINCT ...)` | `unique_devices`(distinct device_type), `unique_creatives`(distinct creative_id) |
| **Percentile** | Pandas `df[field].quantile()` | `p50_latency`, `p95_latency`, `p99_latency` |
| **Ratio** | Pandas 后处理 `A / B` | `fill_rate = impressions / requests`, `error_rate = errors / total` |

**扩展机制:**
- **装饰器注册**: `@metric_register.register(name="custom_metric")`
- **配置文件注册**: YAML 文件定义指标公式
- **插件发现**: 扫描 `analysis/metrics/` 目录自动注册

### 2.3 指标计算流程

```
Base/Cardinality:  SQL GROUP BY → 直接返回结果
Percentile:        SQL 查询原始值 → Pandas df.groupby().quantile()
Ratio:             SQL 分别计算分子分母 → Pandas 除法计算比率
```

---

## 3. 维度系统设计

### 3.1 维度定义

| 维度 | 类型 | 层级 | JSON 路径 |
|------|------|------|-----------|
| time | 时间 | hour → day → week → month → quarter | log_time (单独字段) |
| device_type | 枚举 | - | parsed_data->>'$.device_type' |
| country | 地理 | country → region | parsed_data->>'$.country' |
| region | 地理 | - | parsed_data->>'$.region' |
| ad_slot_id | 实体 | - | parsed_data->>'$.ad_slot_id' |
| creative_id | 实体 | - | parsed_data->>'$.creative_id' |
| status_code | 枚举 | - | parsed_data->>'$.status_code' |
| os_type | 枚举 | - | parsed_data->>'$.os_type' |
| browser | 枚举 | - | parsed_data->>'$.browser' |

### 3.2 时间维度层次

```
quarter (Q1 2026)
    └── month (2026-01)
           └── week (W03 2026)
                  └── day (2026-01-15)
                         └── hour (14:00)
```

- **向下钻取 (Drill-down)**: quarter → month → week → day → hour
- **向上聚合 (Roll-up)**: hour → day → week → month → quarter
- 实现: SQL `DATE_FORMAT(log_time, format)` 按层级截断时间

### 3.3 维度提取

```sql
-- 示例: 按设备类型和国家分组查询
SELECT
    JSON_UNQUOTE(JSON_EXTRACT(parsed_data, '$.device_type')) AS device_type,
    JSON_UNQUOTE(JSON_EXTRACT(parsed_data, '$.country')) AS country,
    DATE_FORMAT(log_time, '%Y-%m-%d') AS day,
    COUNT(*) AS total_requests,
    AVG(JSON_EXTRACT(parsed_data, '$.latency_ms')) AS avg_latency
FROM log_entries
WHERE log_time >= '2026-05-01' AND log_time < '2026-06-01'
GROUP BY device_type, country, day
ORDER BY day;
```

---

## 4. 分析任务执行流程

### 4.1 完整流程

```
┌──────────┐    ┌────────────┐    ┌──────────────┐    ┌─────────────┐
│ 用户提交  │───→│ API 校验   │───→│ 创建 Job     │───→│ Celery 入队  │
│ (metrics/ │    │ 参数合法性  │    │ (status=     │    │ (analysis   │
│  dims/    │    │ 检查       │    │  pending)    │    │  queue)     │
│  filters) │    └────────────┘    └──────────────┘    └──────┬──────┘
└──────────┘                                                   │
                                                      ┌───────┴───────┐
                                                      │ Celery Worker  │
                                                      │ 开始执行       │
                                                      └───────┬───────┘
                                                              │
                     ┌────────────────────────────────────────┐│
                     │  1. 校验指标和维度是否存在               ││
                     │  2. 解析 filters 生成 WHERE 条件        ││
                     │  3. 解析 time_range 生成时间过滤        ││
                     │  4. 检查 Redis 缓存 (key=hash)          ││
                     │  5. 命中缓存 → 直接返回                 ││
                     │  6. 未命中 → 构建 SQL                   ││
                     │  7. 执行 SQL 查询                       ││
                     │  8. Pandas 后处理 (ratio/percentile)    ││
                     │  9. 写入 Redis 缓存                     ││
                     │  10. 更新 Job 状态 + 存储结果            ││
                     └────────────────────────────────────────┘│
                                                              │
                                                      ┌───────┴───────┐
                                                      │ 返回结果       │
                                                      │ 通知前端       │
                                                      └───────────────┘
```

### 4.2 SQL 生成伪代码

```python
class AnalysisEngine:
    def _build_sql(self, job: AnalysisJob) -> str:
        metrics = job.metrics       # ["total_requests", "fill_rate", ...]
        dimensions = job.dimensions  # ["device_type", "country"]
        filters = job.filters        # {"log_time": {"gte": "...", "lt": "..."}}

        # 维度列: JSON_EXTRACT 提取
        dim_cols = []
        for dim in dimensions:
            json_path = DIMENSION_MAP[dim].json_path
            dim_cols.append(f"JSON_UNQUOTE(JSON_EXTRACT(parsed_data, '{json_path}')) AS {dim}")

        # 指标聚合: 基础指标用 SQL 聚合, 复杂指标留给 Pandas
        agg_cols = []
        pandas_metrics = []
        for m in metrics:
            if METRIC_MAP[m].category in ("base", "cardinality"):
                agg_cols.append(METRIC_MAP[m].to_sql_expr())
            else:
                # percentile/ratio: 查询原始值, Pandas 后处理
                agg_cols.append(f"JSON_EXTRACT(parsed_data, '$.{METRIC_MAP[m].field}') AS {m}_raw")
                pandas_metrics.append(m)

        # WHERE 条件
        where_clauses = ["1=1"]
        for key, cond in filters.items():
            if key == "log_time":
                if "gte" in cond: where_clauses.append(f"log_time >= '{cond['gte']}'")
                if "lt" in cond:  where_clauses.append(f"log_time < '{cond['lt']}'")
            else:
                json_path = DIMENSION_MAP.get(key, {}).get("json_path")
                if json_path:
                    where_clauses.append(f"JSON_EXTRACT(parsed_data, '{json_path}') = '{cond}'")

        sql = f"""
            SELECT {', '.join(dim_cols + agg_cols)}
            FROM log_entries
            WHERE {' AND '.join(where_clauses)}
            GROUP BY {', '.join(dimensions)}
            ORDER BY {dimensions[0] if dimensions else 'log_time'}
        """
        return sql, pandas_metrics
```

### 4.3 大数据量处理

| 策略 | 说明 |
|------|------|
| **分区裁剪** | WHERE 条件自动限定 log_time 范围，仅扫描相关分区 |
| **分批拉取** | 结果集大时分页拉取，避免 OOM |
| **预聚合回退** | 查询预先聚合好的小时/天级别汇总表 |
| **超时保护** | SQL `MAX_EXECUTION_TIME=60000` + Python asyncio timeout |

---

## 5. 缓存策略

### 5.1 三层缓存

```
L1: Redis Result Cache ─── key=sha256(metrics+dims+filters+time)
    TTL=5min, 每次写入时刷新

L2: MySQL Pre-aggregation ─── preagg_hourly / preagg_daily 表
    由定时 Celery 任务（每小时/每天）预先聚合常见维度组合
    查询优先命中预聚合表，命中率 ~70%

L3: Metadata Cache ─── Redis 缓存指标列表、维度列表
    TTL=1h, 手动清除（当配置变更时）
```

### 5.2 L1 缓存键设计

```python
import hashlib, json

def cache_key(metrics: list, dimensions: list, filters: dict) -> str:
    raw = json.dumps({
        "metrics": sorted(metrics),
        "dimensions": sorted(dimensions) if dimensions else [],
        "filters": _normalize_filters(filters),
    }, sort_keys=True)
    return "analysis:result:" + hashlib.sha256(raw.encode()).hexdigest()[:32]
```

### 5.3 缓存失效

| 事件 | 失效策略 |
|------|----------|
| 新数据摄入完成 | 清除受影响时间范围的 L1 缓存 |
| 用户手动刷新 | 清除该查询的 L1 缓存 |
| TTL 到期 | 自动失效 |
| 预聚合更新 | 重建预聚合表 + 清除关联 L1 |

---

## 6. 可视化输出格式

### 6.1 统一响应结构

```json
{
  "summary": {
    "total_requests": 150000,
    "total_impressions": 120000,
    "fill_rate": 0.8,
    "avg_latency_ms": 42.5
  },
  "series": [
    {
      "dimensions": { "ad_slot_id": "slot_001", "device_type": "mobile" },
      "metrics": { "total_requests": 50000, "fill_rate": 0.85, "avg_latency_ms": 35.2 }
    },
    {
      "dimensions": { "ad_slot_id": "slot_001", "device_type": "desktop" },
      "metrics": { "total_requests": 30000, "fill_rate": 0.75, "avg_latency_ms": 48.7 }
    }
  ]
}
```

### 6.2 时间序列格式

```json
{
  "timeseries": [
    { "timestamp": "2026-05-27T00:00:00Z", "total_requests": 12000, "fill_rate": 0.82 },
    { "timestamp": "2026-05-27T01:00:00Z", "total_requests": 11500, "fill_rate": 0.79 },
    ...
  ]
}
```

### 6.3 高基数维度分页

当维度取值超过 100 个时，按指标值排序返回 Top-N，剩余归为 "其他":

```json
{
  "series": [ /* Top 100 */, { "dimensions": { "ad_slot_id": "其他" }, "metrics": { "total_requests": 5000 } } ],
  "total_groups": 350,
  "truncated": true
}
```

---

## 7. 错误处理

| 错误类型 | HTTP 状态码 | 处理方式 |
|----------|-------------|----------|
| 指标名称不存在 | 400 | 返回错误 + 相似指标建议 |
| 维度名称不存在 | 400 | 返回错误 + 相似维度建议 |
| 时间范围不合法 | 400 | 返回错误说明 |
| 查询超时 | 504 | 建议使用批量模式 |
| 数据源异常 | 502 | 返回缓存结果 (stale) 或错误 |
| 空结果集 | 200 | 返回零值填充结果 + 警告 |

---

## 8. 关键决策记录

### ADR-AN-001: 维度动态提取而非物理维度表

- **上下文**: 不同来源日志的维度字段不同
- **决策**: 使用 `JSON_EXTRACT` 动态提取，不建物理维度表
- **理由**: 避免 ETL 同步维度表复杂度；适应灵活 schema

### ADR-AN-002: SQL + Pandas 混合计算

- **上下文**: 百分位数和比率指标无法用纯 SQL 高效计算
- **决策**: 基础聚合用 SQL，百分位/比率用 Pandas 后处理
- **理由**: 利用 MySQL 的 GROUP BY 能力减少数据传输量，只用 Pandas 处理必要部分

### ADR-AN-003: Redis 查询结果缓存 5 分钟

- **上下文**: Dashboard 需要快速响应，相同查询频繁触发
- **决策**: L1 缓存 TTL=5 分钟，key 哈希化
- **理由**: 平衡数据新鲜度和查询性能；5 分钟对分析场景足够

### ADR-AN-004: 预聚合回退策略

- **上下文**: 数十亿级数据量时实时聚合不可接受
- **决策**: 定时预聚合 + 查询自动路由到预聚合表
- **理由**: 将 95% 的查询降级到秒级响应
