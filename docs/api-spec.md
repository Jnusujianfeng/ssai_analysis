# SSAI 数据分析平台 — API 接口规范

| 版本 | 日期 | 修订人 | 说明 |
|------|------|--------|------|
| v0.1 | 2026-05-28 | Lead | 初始 API 设计 |

---

## 1. 设计规范

### 1.1 通用规则

- **Base URL**: `/api/v1`
- **协议**: RESTful
- **请求体**: JSON (`application/json`)
- **响应格式**: 统一 JSON 结构
- **分页**: 支持 `page` + `page_size` 参数
- **日期**: ISO 8601 (`YYYY-MM-DDTHH:mm:ssZ`)
- **时区**: 除特殊说明外使用 UTC

### 1.2 统一响应格式

**成功响应:**
```json
{
  "code": 0,
  "message": "success",
  "data": { ... }
}
```

**列表响应:**
```json
{
  "code": 0,
  "message": "success",
  "data": {
    "items": [...],
    "total": 100,
    "page": 1,
    "page_size": 20
  }
}
```

**错误响应:**
```json
{
  "code": 40001,
  "message": "参数校验失败",
  "detail": { "field": "name", "reason": "不能为空" }
}
```

### 1.3 错误码定义

| 范围 | 含义 |
|------|------|
| 0 | 成功 |
| 40000-40099 | 请求参数错误 |
| 40100-40199 | 认证鉴权错误 |
| 40400-40499 | 资源不存在 |
| 50000-50099 | 服务端内部错误 |
| 50200-50299 | 外部服务调用失败 |

---

## 2. 接口列表

### 2.1 健康检查

#### `GET /health`

**Response:**
```json
{
  "code": 0,
  "message": "success",
  "data": {
    "status": "ok",
    "version": "0.1.0"
  }
}
```

---

### 2.2 数据源管理

#### `GET /api/v1/data-sources` — 数据源列表

Query 参数:

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| source_type | string | 否 | 过滤: mysql / file |
| status | string | 否 | 过滤: active / inactive / error |
| page | int | 否 | 默认 1 |
| page_size | int | 否 | 默认 20, 最大 100 |

**Response `200 OK`:**
```json
{
  "code": 0,
  "data": {
    "items": [
      {
        "id": 1,
        "name": "Production Ad Logs",
        "source_type": "mysql",
        "config": { "host": "192.168.1.100", "port": 3306, "database": "ad_logs" },
        "status": "active",
        "last_sync_at": "2026-05-28T10:00:00Z",
        "created_at": "2026-05-01T00:00:00Z",
        "updated_at": "2026-05-28T10:00:00Z"
      }
    ],
    "total": 1,
    "page": 1,
    "page_size": 20
  }
}
```

#### `POST /api/v1/data-sources/mysql` — 添加 MySQL 数据源

**Request:**
```json
{
  "name": "Production Ad Logs",
  "config": {
    "host": "192.168.1.100",
    "port": 3306,
    "user": "reader",
    "password": "encrypted",
    "database": "ad_logs",
    "query": "SELECT * FROM bid_requests WHERE time >= :start AND time < :end",
    "incremental_key": "time",
    "poll_interval_sec": 300
  }
}
```

**Response `201 Created`:**
```json
{ "code": 0, "data": { "id": 1, "name": "Production Ad Logs", "source_type": "mysql", "status": "active" } }
```

#### `POST /api/v1/data-sources/file` — 添加文件数据源

**Request:**
```json
{
  "name": "CDN Logs",
  "config": {
    "path": "/data/logs/ssai/",
    "file_pattern": "*.log",
    "format": "csv",
    "auto_ingest": true
  }
}
```

#### `DELETE /api/v1/data-sources/{id}` — 删除数据源

**Response `200 OK`**

#### `POST /api/v1/data-sources/{id}/sync` — 触发同步

**Response `202 Accepted`:**
```json
{ "code": 0, "data": { "job_id": "batch-uuid", "status": "running" } }
```

---

### 2.3 日志查询

#### `GET /api/v1/logs` — 查询日志

Query 参数:

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| source_id | int | 否 | 按数据源过滤 |
| log_type | string | 否 | 按日志类型过滤 |
| start_time | datetime | 否 | 开始时间 (含) |
| end_time | datetime | 否 | 结束时间 (不含) |
| q | string | 否 | 全文搜索 (匹配 raw_data) |
| page | int | 否 | 默认 1 |
| page_size | int | 否 | 默认 100, 最大 1000 |

**Response `200 OK`:**
```json
{
  "code": 0,
  "data": {
    "items": [
      {
        "id": 10001,
        "source_id": 1,
        "log_type": "bid_request",
        "raw_data": "2026-05-28T10:00:00Z | REQ | slot_123 | creative_456 | mobile | 200 | 45ms",
        "parsed_data": {
          "ad_slot_id": "slot_123",
          "creative_id": "creative_456",
          "device_type": "mobile",
          "status_code": 200,
          "latency_ms": 45
        },
        "log_time": "2026-05-28T10:00:00Z",
        "ingested_at": "2026-05-28T10:05:00Z"
      }
    ],
    "total": 50000,
    "page": 1,
    "page_size": 100
  }
}
```

#### `GET /api/v1/logs/stats` — 日志统计概览

**Response:**
```json
{
  "code": 0,
  "data": {
    "total_logs": 1500000,
    "by_source": [
      { "source_id": 1, "source_name": "Production", "count": 1000000 },
      { "source_id": 2, "source_name": "CDN Logs", "count": 500000 }
    ],
    "by_type": {
      "bid_request": 800000,
      "impression": 500000,
      "error": 200000
    }
  }
}
```

#### `GET /api/v1/logs/{id}` — 单条日志详情

---

### 2.4 分析任务

#### `GET /api/v1/analysis/jobs` — 分析任务列表

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| status | string | 否 | pending/running/completed/failed |
| page | int | 否 | 默认 1 |
| page_size | int | 否 | 默认 20 |

#### `POST /api/v1/analysis/jobs` — 创建分析任务

**Request:**
```json
{
  "name": "昨日广告位填充率分析",
  "metrics": ["total_requests", "total_impressions", "fill_rate", "avg_latency"],
  "dimensions": ["ad_slot_id", "device_type"],
  "filters": {
    "log_time": { "gte": "2026-05-27T00:00:00Z", "lt": "2026-05-28T00:00:00Z" },
    "source_id": 1
  }
}
```

**Response `201 Created`:**
```json
{ "code": 0, "data": { "id": 10, "status": "pending" } }
```

#### `GET /api/v1/analysis/jobs/{id}` — 任务详情

**Response:**
```json
{
  "code": 0,
  "data": {
    "id": 10,
    "name": "昨日广告位填充率分析",
    "metrics": ["total_requests", "fill_rate"],
    "dimensions": ["ad_slot_id", "device_type"],
    "status": "completed",
    "result_summary": {
      "total_requests": 150000,
      "total_impressions": 120000,
      "fill_rate": 0.8,
      "breakdown": [
        { "ad_slot_id": "slot_001", "device_type": "mobile", "total_requests": 50000, "fill_rate": 0.85 },
        { "ad_slot_id": "slot_001", "device_type": "desktop", "total_requests": 30000, "fill_rate": 0.75 },
        ...
      ]
    },
    "created_at": "2026-05-28T00:00:00Z",
    "completed_at": "2026-05-28T00:05:00Z",
    "started_at": "2026-05-28T00:00:01Z"
  }
}
```

#### `GET /api/v1/analysis/metrics` — 可用指标列表

**Response:**
```json
{
  "code": 0,
  "data": {
    "metrics": [
      { "name": "total_requests", "label": "总请求数", "type": "count" },
      { "name": "total_impressions", "label": "总展示数", "type": "count" },
      { "name": "fill_rate", "label": "填充率", "type": "ratio" },
      { "name": "avg_latency", "label": "平均延迟 (ms)", "type": "avg" },
      { "name": "p95_latency", "label": "P95 延迟 (ms)", "type": "p95" },
      { "name": "error_rate", "label": "错误率", "type": "ratio" },
      { "name": "total_bid_price", "label": "总出价", "type": "sum" },
      { "name": "avg_bid_price", "label": "平均出价", "type": "avg" },
      { "name": "unique_devices", "label": "独立设备数", "type": "distinct" },
      { "name": "unique_creatives", "label": "独立创意数", "type": "distinct" }
    ]
  }
}
```

#### `GET /api/v1/analysis/dimensions` — 可用维度列表

**Response:**
```json
{
  "code": 0,
  "data": {
    "dimensions": [
      { "name": "time", "label": "时间", "levels": ["hour", "day", "week", "month"] },
      { "name": "device_type", "label": "设备类型" },
      { "name": "country", "label": "国家" },
      { "name": "region", "label": "地区" },
      { "name": "ad_slot_id", "label": "广告位" },
      { "name": "creative_id", "label": "创意" },
      { "name": "status_code", "label": "状态码" }
    ]
  }
}
```

---

### 2.5 报表

#### `GET /api/v1/reports` — 报表列表

#### `POST /api/v1/reports` — 创建报表

**Request:**
```json
{
  "name": "日报 - 广告位表现",
  "config": {
    "metrics": ["total_requests", "fill_rate", "avg_latency"],
    "dimensions": ["ad_slot_id", "device_type"],
    "filters": { "log_time": { "gte": "now-7d", "lt": "now" } }
  },
  "template": "summary",
  "schedule": "0 8 * * *"
}
```

#### `GET /api/v1/reports/{id}` — 报表详情

#### `PUT /api/v1/reports/{id}` — 更新报表

#### `DELETE /api/v1/reports/{id}` — 删除报表

#### `GET /api/v1/reports/templates` — 可用模板列表

**Response:**
```json
{
  "code": 0,
  "data": {
    "templates": [
      { "id": "summary", "name": "汇总表", "description": "表格汇总展示" },
      { "id": "trend", "name": "趋势图", "description": "时间趋势折线图" },
      { "id": "comparison", "name": "对比图", "description": "分组对比柱状图" },
      { "id": "geo", "name": "地理分布", "description": "地图热力图" }
    ]
  }
}
```

---

### 2.6 导出

#### `POST /api/v1/export/{report_id}/pdf` — 导出 PDF

**Response `202 Accepted`:**
```json
{ "code": 0, "data": { "export_id": 50, "status": "processing" } }
```

#### `POST /api/v1/export/{report_id}/excel` — 导出 Excel

#### `POST /api/v1/export/{report_id}/csv` — 导出 CSV

#### `GET /api/v1/export/{export_id}/download` — 下载导出文件

**Response:** 文件流下载（Content-Disposition: attachment）

---

## 3. 分页规范

所有列表接口统一使用以下分页参数:

| 参数 | 默认 | 最大值 | 说明 |
|------|------|--------|------|
| page | 1 | - | 页码，从 1 开始 |
| page_size | 20 | 1000 | 每页条数 |

响应中包含:

```json
{
  "items": [...],
  "total": 1000,
  "page": 1,
  "page_size": 20,
  "total_pages": 50
}
```

---

## 4. 过滤规范

- 时间范围: `start_time` / `end_time` 或 `filters.log_time.{gte,gt,lte,lt}`
- 枚举匹配: 直接传值如 `?status=active`
- 多值: 逗号分隔如 `?log_type=bid_request,impression`
- 模糊匹配: `?q=keyword` (搜索 raw_data 字段)

---

## 5. 排序规范

使用 `sort` 参数，格式: `field:direction`

- `?sort=log_time:desc` — 按时间降序
- `?sort=created_at:asc` — 按创建时间升序
- 多字段: `sort=source_id:asc,log_time:desc`
