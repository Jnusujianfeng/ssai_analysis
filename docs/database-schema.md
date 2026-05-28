# SSAI 数据分析平台 — 数据库设计

| 版本 | 日期 | 修订人 | 说明 |
|------|------|--------|------|
| v0.1 | 2026-05-28 | Lead | 初始数据库设计 |

---

## 1. 设计原则

- **按时间分区**: 日志表按月分区，便于归档和查询
- **JSON 灵活存储**: `parsed_data` 字段用 MySQL JSON 类型，适配异构日志
- **索引策略**: 查询维度建索引，避免全表扫描
- **外键逻辑关联**: 为保持写入性能，表间使用逻辑外键而非物理外键
- **审计字段**: 所有表包含 `created_at` / `updated_at`

---

## 2. 表结构总览

```
┌─────────────────┐       ┌─────────────────┐
│   data_sources  │       │   log_entries   │
├─────────────────┤       ├─────────────────┤
│ PK id           │──┐    │ PK id           │
│ name            │  │    │ FK source_id    │──── 1:N
│ source_type     │  └────│ log_type        │
│ config (JSON)   │       │ raw_data (TEXT) │
│ status          │       │ parsed_data(JSON)│
│ created_at      │       │ log_time        │
│ updated_at      │       │ ingested_at     │
└─────────────────┘       │ batch_id        │
                          └─────────────────┘
                                  │
                                  │ 1:N
                          ┌───────┴──────────┐
                          │  analysis_jobs    │
                  ┌───────├──────────────────┤
                  │       │ PK id            │
                  │       │ name             │
                  │       │ metrics (JSON)   │
                  │       │ dimensions (JSON)│
          ┌───────┴──┐    │ filters (JSON)   │
          │  reports │    │ status           │
          ├──────────┤    │ result_summary   │
          │ PK id    │    │ created_at       │
          │ name     │    │ completed_at     │
          │ config   │    └──────────────────┘
          │ template │
          │ created  │
          │ updated  │
          └────┬─────┘
               │ 1:N
          ┌────┴──────────┐
          │ export_records │
          ├───────────────┤
          │ PK id          │
          │ FK report_id   │
          │ format         │
          │ file_path      │
          │ status         │
          │ created_at     │
          │ completed_at   │
          └───────────────┘
```

---

## 3. 表详情

### 3.1 `data_sources` — 数据源配置

存储 MySQL 和文件数据源的连接配置。

```sql
CREATE TABLE data_sources (
    id          INT           PRIMARY KEY AUTO_INCREMENT,
    name        VARCHAR(128)  NOT NULL COMMENT '数据源名称',
    source_type ENUM('mysql', 'file') NOT NULL COMMENT '数据源类型',
    config      JSON          NOT NULL COMMENT '连接配置 (JSON)',
    status      ENUM('active', 'inactive', 'error') NOT NULL DEFAULT 'active',
    last_sync_at DATETIME     NULL COMMENT '最近同步时间',
    created_at  DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at  DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

    INDEX idx_status (status),
    INDEX idx_type (source_type)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='数据源配置';
```

**config 字段结构 (MySQL 类型):**
```json
{
  "host": "192.168.1.100",
  "port": 3306,
  "user": "reader",
  "password": "encrypted_password",
  "database": "ad_logs",
  "query": "SELECT * FROM bid_requests WHERE time >= ? AND time < ?",
  "incremental_key": "time",
  "poll_interval_sec": 300
}
```

**config 字段结构 (File 类型):**
```json
{
  "path": "/data/logs/ssai/",
  "file_pattern": "*.log",
  "format": "csv",
  "delimiter": ",",
  "encoding": "utf-8",
  "auto_ingest": true,
  "watch_subdirectories": true
}
```

### 3.2 `log_entries` — 日志条目

统一的日志存储表。所有来源的日志经过解析后存入此表。

```sql
CREATE TABLE log_entries (
    id          BIGINT        NOT NULL AUTO_INCREMENT,
    source_id   INT           NOT NULL COMMENT '关联 data_sources.id',
    log_type    VARCHAR(64)   NOT NULL COMMENT '日志类型: bid_request/impression/error/...',
    raw_data    TEXT          NOT NULL COMMENT '原始日志文本',
    parsed_data JSON          NULL COMMENT '解析后的结构化数据',
    log_time    DATETIME      NOT NULL COMMENT '日志原始时间戳',
    ingested_at DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '入库时间',
    batch_id    VARCHAR(64)   NULL COMMENT '批次ID, 用于追踪',

    PRIMARY KEY (id, log_time),
    INDEX idx_source (source_id),
    INDEX idx_type (log_type),
    INDEX idx_batch (batch_id),
    INDEX idx_log_time (log_time)

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
  PARTITION BY RANGE (TO_DAYS(log_time)) (
    PARTITION p202601 VALUES LESS THAN (TO_DAYS('2026-02-01')),
    PARTITION p202602 VALUES LESS THAN (TO_DAYS('2026-03-01')),
    PARTITION p202603 VALUES LESS THAN (TO_DAYS('2026-04-01')),
    PARTITION p202604 VALUES LESS THAN (TO_DAYS('2026-05-01')),
    PARTITION p202605 VALUES LESS THAN (TO_DAYS('2026-06-01')),
    PARTITION p202606 VALUES LESS THAN (TO_DAYS('2026-07-01')),
    PARTITION p_future VALUES LESS THAN MAXVALUE
)
COMMENT='日志条目（按月分区）';
```

> **分区维护**: 每月初自动增加新分区。超过 6 个月的分区可归档后删除或迁移至历史库。

### 3.3 `analysis_jobs` — 分析任务

```sql
CREATE TABLE analysis_jobs (
    id              INT           PRIMARY KEY AUTO_INCREMENT,
    name            VARCHAR(128)  NOT NULL COMMENT '任务名称',
    metrics         JSON          NOT NULL COMMENT '选择的指标列表',
    dimensions      JSON          NULL COMMENT '分组维度列表',
    filters         JSON          NULL COMMENT '过滤条件',
    status          ENUM('pending', 'running', 'completed', 'failed')
                                  NOT NULL DEFAULT 'pending',
    result_summary  JSON          NULL COMMENT '结果摘要（预聚合数据）',
    error_message   TEXT          NULL COMMENT '失败原因',
    created_at      DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    started_at      DATETIME      NULL,
    completed_at    DATETIME      NULL,

    INDEX idx_status (status),
    INDEX idx_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='分析任务';
```

**metrics 字段示例:**
```json
["total_requests", "total_impressions", "fill_rate", "avg_latency"]
```

**dimensions 字段示例:**
```json
["device_type", "country", "ad_slot_id"]
```

**filters 字段示例:**
```json
{"log_time": {"gte": "2026-05-01", "lt": "2026-06-01"}, "status_code": 200}
```

### 3.4 `reports` — 报表定义

```sql
CREATE TABLE reports (
    id          INT           PRIMARY KEY AUTO_INCREMENT,
    name        VARCHAR(128)  NOT NULL COMMENT '报表名称',
    config      JSON          NOT NULL COMMENT '包含 metrics/dimensions/filters',
    template    VARCHAR(64)   NULL COMMENT '模板标识',
    schedule    VARCHAR(64)   NULL COMMENT '定时调度表达式 (cron)',
    created_at  DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at  DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

    INDEX idx_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='报表定义';
```

### 3.5 `export_records` — 导出记录

```sql
CREATE TABLE export_records (
    id           INT           PRIMARY KEY AUTO_INCREMENT,
    report_id    INT           NOT NULL COMMENT '关联 reports.id',
    format       ENUM('pdf', 'excel', 'csv') NOT NULL,
    file_path    VARCHAR(256)  NULL COMMENT '导出文件路径',
    file_size    BIGINT        NULL COMMENT '文件大小 (bytes)',
    status       ENUM('pending', 'processing', 'completed', 'failed')
                               NOT NULL DEFAULT 'pending',
    error_message TEXT         NULL,
    created_at   DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at DATETIME      NULL,

    INDEX idx_report (report_id),
    INDEX idx_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='导出记录';
```

---

## 4. 分区与归档策略

### 4.1 日志表分区

`log_entries` 表使用 **RANGE 分区**，按月切割：

| 分区 | 范围 | 说明 |
|------|------|------|
| p202601 | < 2026-02-01 | 1 月数据 |
| p202602 | < 2026-03-01 | 2 月数据 |
| ... | ... | ... |
| p_future | MAXVALUE | 未来数据写入此分区 |

### 4.2 分区维护脚本（示例）

```sql
-- 每月初执行：添加新分区
ALTER TABLE log_entries REORGANIZE PARTITION p_future INTO (
    PARTITION p202607 VALUES LESS THAN (TO_DAYS('2026-08-01')),
    PARTITION p_future VALUES LESS THAN MAXVALUE
);

-- 归档 6 个月前的分区
ALTER TABLE log_entries EXCHANGE PARTITION p202601 WITH TABLE log_entries_202601;
```

### 4.3 数据保留策略

| 数据 | 保留时长 | 处置方式 |
|------|----------|----------|
| 原始日志 | 6 个月 | 分区导出归档后删除 |
| 聚合结果 | 永久 | 保留在 analysis_jobs.result_summary |
| 报表导出 | 永久 | 保留在文件系统/对象存储 |
| 数据源配置 | 永久 | 保留 |

---

## 5. 索引策略

| 表 | 索引 | 类型 | 用途 |
|----|------|------|------|
| log_entries | (id, log_time) | PRIMARY | 主键 + 分区键 |
| log_entries | source_id | BTREE | 按数据源过滤 |
| log_entries | log_type | BTREE | 按日志类型查询 |
| log_entries | log_time | BTREE | 按时间范围过滤 |
| log_entries | batch_id | BTREE | 按批次追踪 |
| analysis_jobs | status | BTREE | 任务列表过滤 |
| export_records | report_id | BTREE | 关联报表查询 |

---

## 6. ETL 辅助表

平台运行时自动维护以下辅助表，用于数据管理。

### 6.1 `ingestion_batches` — 批次追踪

```sql
CREATE TABLE ingestion_batches (
    id          VARCHAR(64)   PRIMARY KEY COMMENT '批次ID (UUID)',
    source_id   INT           NOT NULL,
    status      ENUM('running', 'completed', 'failed') NOT NULL DEFAULT 'running',
    total_rows  INT           NULL,
    success_rows INT          NULL,
    error_rows  INT          NULL,
    started_at  DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at DATETIME     NULL,

    INDEX idx_source (source_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='数据拉取批次追踪';
```

---

## 7. 关键决策记录

### ADR-DB-001: 不使用物理外键

- **上下文**: 多表之间存在关联关系
- **决策**: 仅保留逻辑外键（通过 application 层保证一致性）
- **理由**: 物理外键影响写入性能，且分区表不支持外键
- **替代方案**: 物理外键（MySQL 分区表限制不兼容）

### ADR-DB-002: log_entries 使用 BIGINT 主键

- **上下文**: 日志量可能极大（数亿到十亿级）
- **决策**: 使用 BIGINT 自增主键 + log_time 组成复合主键
- **理由**: INT 上限 42 亿可能不足；按月分区 + 复合主键提升时间范围查询性能

### ADR-DB-003: parsed_data 使用 JSON 而非 TEXT

- **上下文**: 不同日志类型 schema 不同
- **决策**: MySQL JSON 类型
- **理由**: JSON 类型支持索引（`JSON_EXTRACT` / `->>` 表达式）、自动校验、节省存储（部分数据 in-place 更新）
