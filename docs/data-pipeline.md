# SSAI 数据分析平台 — 数据管道设计

| 版本 | 日期 | 修订人 | 说明 |
|------|------|--------|------|
| v0.1 | 2026-05-28 | Lead | 初始数据管道设计 |

---

## 目录

1. [总体管道架构](#1-总体管道架构)
2. [MySQL 数据源接入](#2-mysql-数据源接入)
3. [文件数据源接入](#3-文件数据源接入)
4. [日志解析与转换](#4-日志解析与转换)
5. [批次追踪与可观测性](#5-批次追踪与可观测性)
6. [错误处理与韧性](#6-错误处理与韧性)
7. [性能设计](#7-性能设计)
8. [关键决策记录 (ADR)](#8-关键决策记录-adr)

---

## 1. 总体管道架构

### 1.1 管道分层

数据管道分为三大阶段：**采集 (Ingestion)**、**解析 (Parsing)**、**存储 (Storage)**，由 Celery Worker 异步编排执行。

```
                                ┌─────────────────────────────────────┐
                                │         Celery Broker (Redis)       │
                                │  ┌──────────────┐ ┌──────────────┐ │
                                │  │  ingestion   │ │  parsing     │ │
                                │  │  queue       │ │  queue       │ │
                                │  └──────────────┘ └──────────────┘ │
                                └──────────┬──────────────────────────┘
                                           │ dispatch
                                           │
                    ┌──────────────────────┼──────────────────────────┐
                    │                      │                          │
              ┌─────▼──────────┐   ┌───────▼────────┐   ┌────────────▼──────┐
              │ MySQL Pipeline │   │ File Pipeline  │   │ Parsing Pipeline  │
              │ (Worker Group) │   │ (Worker Group) │   │ (Worker Group)    │
              └─────┬──────────┘   └───────┬────────┘   └────────────┬──────┘
                    │                      │                          │
                    ▼                      ▼                          ▼
    ┌───────────────────────┐  ┌──────────────────────┐  ┌───────────────────────┐
    │  MySQL Source Connect │  │  File Discovery      │  │  Parser Registry      │
    │  - Connection Pool    │  │  - Dir Watch         │  │  - SSAI Request       │
    │  - Batch Query        │  │  - Pattern Match     │  │  - Impression         │
    │  - Incremental Sync   │  │  - Format Detect     │  │  - Error Log          │
    │  - Cursor Pagination  │  │  - Stream Parse      │  │  - Custom Parser      │
    └───────────┬───────────┘  └──────────┬───────────┘  └───────────┬───────────┘
                │                         │                          │
                └─────────────────────────┼──────────────────────────┘
                                          │
                                          ▼
                              ┌───────────────────────┐
                              │   Transformer Chain   │
                              │                       │
                              │  Normalize Timestamps │
                              │  → Extract Fields     │
                              │  → Validate Schema    │
                              │  → Enrich Context     │
                              └───────────┬───────────┘
                                          │
                                          ▼
                              ┌───────────────────────┐
                              │   Bulk Insert Writer  │
                              │   (batch commit)      │
                              └───────────┬───────────┘
                                          │
                                          ▼
                              ┌───────────────────────┐
                              │    log_entries 表      │
                              │  (MySQL, 按月分区)     │
                              └───────────────────────┘
```

### 1.2 端到端数据流

```
MySQL 外部数据库
  │
  │  (连接配置 -> 连接池 -> 分页查询)
  ▼
原始数据行 (Raw Rows)
  │
  │  (格式化为 raw_data TEXT)
  ▼
JSON 消息 → Redis 队列 (ingestion queue)
  │
  │  (Celery Worker 消费)
  ▼
Parsing Worker
  │
  │  1. 按 log_type 选择 Parser
  │  2. 执行 Transformer Chain
  │  3. Schema 校验
  ▼
结构化数据 (parsed_data JSON)
  │
  │  (Bulk Insert, 每批 5000 条)
  ▼
log_entries 表 (MySQL)
```

```
文件系统 (日志文件)
  │
  │  (上传 / 目录监控 / 格式检测)
  ▼
文件流 (Streaming Reader)
  │
  │  (行级解析, 逐行发送至 Redis 队列)
  ▼
JSON 消息 → Redis 队列 (ingestion queue)
  │
  │  (后续流程与 MySQL 管道一致)
  ▼
...Parsing → Storage...
```

### 1.3 Celery Worker 编排

| Worker 组 | 队列名称 | 消费任务 | 并发数 | 说明 |
|-----------|----------|----------|--------|------|
| **ingestion-mysql** | `ingestion` | `pull_mysql_logs` | 按需 (默认 4) | 连接外部 MySQL，批量拉取 |
| **ingestion-file** | `ingestion` | `import_file_logs` | 按需 (默认 2) | 解析文件，逐行发送 |
| **parsing** | `parsing` | `parse_and_store` | 按需 (默认 4) | 解析、转换、校验、写入 |
| **analysis** | `analysis` | 分析任务 | 按需 (默认 2) | 聚合计算 (另见分析引擎设计) |
| **export** | `export` | 导出任务 | 按需 (默认 1) | 报表导出 |

**管道调度流程 (以 MySQL 源为例):**

```python
# 伪代码: 数据管道调度逻辑

@celery_app.task(queue='ingestion', acks_late=True)
def pull_mysql_logs(source_id: int):
    """阶段 1: 从 MySQL 源拉取原始数据"""
    source = get_data_source(source_id)
    batches = create_batches(source, batch_size=5000)
    for batch in batches:
        rows = execute_query(source, batch.query)
        for row in rows:
            # 将原始行发送至 parsing 队列
            parse_and_store.delay(
                source_id=source.id,
                log_type=detect_log_type(source, row),
                raw_data=serialize_row(row),
                batch_id=batch.batch_id
            )
    return {"source_id": source_id, "batches": len(batches)}


@celery_app.task(queue='parsing', acks_late=True)
def parse_and_store(source_id: int, log_type: str, raw_data: str, batch_id: str):
    """阶段 2: 解析、转换、存储"""
    parser = parser_registry.get(log_type)
    parsed = parser.parse(raw_data)
    validated = schema_validator.validate(parsed)
    entry = LogEntry(
        source_id=source_id,
        log_type=log_type,
        raw_data=raw_data,
        parsed_data=validated.data,
        log_time=validated.log_time,
        batch_id=batch_id,
    )
    bulk_writer.add(entry)  # 累积至批大小后 flush
```

### 1.4 关键设计原则

1. **管道解耦**: 采集与解析分离为独立 Worker，可独立扩缩容
2. **异步非阻塞**: 全程使用异步 I/O (FastAPI async + SQLAlchemy async + async MySQL driver)
3. **至少一次语义**: Celery `acks_late=True` + 任务幂等性设计，确保数据不丢失
4. **背压机制**: Redis 队列长度作为背压信号，队列积压时自动降速
5. **可追溯**: 每个数据行携带 `batch_id`，支持从源头到存储的全链路追踪

---

## 2. MySQL 数据源接入

### 2.1 连接配置格式

存储在 `data_sources.config` 字段中 (JSON):

```json
{
  "host": "192.168.1.100",
  "port": 3306,
  "user": "reader",
  "password": "AES256加密密文",
  "database": "ad_logs",
  "charset": "utf8mb4",

  "query": "SELECT * FROM bid_requests WHERE $__CONDITIONS__",
  "incremental_key": "create_time",
  "incremental_type": "timestamp",
  "initial_value": "2026-01-01 00:00:00",

  "batch_size": 5000,
  "max_batch_mb": 64,
  "poll_interval_sec": 300,
  "sync_mode": "incremental",

  "connection_timeout_sec": 30,
  "read_timeout_sec": 120,
  "max_connections": 5,
  "rate_limit_qps": 1000
}
```

| 配置项 | 类型 | 必填 | 说明 |
|--------|------|------|------|
| `host` | string | 是 | MySQL 主机地址 |
| `port` | int | 是 | 端口，默认 3306 |
| `user` | string | 是 | 连接用户名 |
| `password` | string | 是 | 连接密码 (AES-256 加密存储) |
| `database` | string | 是 | 数据库名 |
| `charset` | string | 否 | 字符集，默认 utf8mb4 |
| `query` | string | 是 | SQL 查询模板，`$__CONDITIONS__` 占位符由系统替换 |
| `incremental_key` | string | 增量模式必填 | 增量键字段名 (timestamp 或 auto_increment 列) |
| `incremental_type` | string | 否 | `timestamp` 或 `id`，默认 `timestamp` |
| `initial_value` | string | 否 | 首次同步起始值 |
| `batch_size` | int | 否 | 每批拉取行数，默认 5000 |
| `max_batch_mb` | int | 否 | 单批最大数据量 MB，默认 64 |
| `poll_interval_sec` | int | 否 | 轮询间隔秒数，默认 300 |
| `sync_mode` | string | 否 | `incremental` 或 `full_refresh`，默认 `incremental` |
| `connection_timeout_sec` | int | 否 | 连接超时，默认 30 |
| `read_timeout_sec` | int | 否 | 读取超时，默认 120 |
| `max_connections` | int | 否 | 连接池大小，默认 5 |
| `rate_limit_qps` | int | 否 | 每秒最大查询次数，默认 1000 |

### 2.2 连接池管理

使用 `SQLAlchemy create_engine` + `QueuePool` 管理外部 MySQL 连接。与平台主数据库的连接池分离。

```python
# 伪代码: 连接池管理

from sqlalchemy import create_engine
from sqlalchemy.pool import QueuePool

class MySQLSourceConnector:
    """为每个数据源管理独立的连接池"""

    _pools: dict[int, engine] = {}

    @classmethod
    def get_engine(cls, source_id: int, config: dict) -> Engine:
        """获取或创建连接池"""
        if source_id not in cls._pools:
            connect_url = (
                f"mysql+asyncmy://{config['user']}:{config['password']}"
                f"@{config['host']}:{config['port']}/{config['database']}"
                f"?charset={config.get('charset', 'utf8mb4')}"
            )
            engine = create_engine(
                connect_url,
                poolclass=QueuePool,
                pool_size=config.get('max_connections', 5),
                max_overflow=2,
                pool_timeout=config.get('connection_timeout_sec', 30),
                pool_pre_ping=True,  # 连接前健康检查
                connect_args={
                    "connect_timeout": config.get('connection_timeout_sec', 30),
                    "read_timeout": config.get('read_timeout_sec', 120),
                }
            )
            cls._pools[source_id] = engine
        return cls._pools[source_id]

    @classmethod
    def remove_engine(cls, source_id: int):
        """数据源删除或更新时清理连接池"""
        if source_id in cls._pools:
            cls._pools[source_id].dispose()
            del cls._pools[source_id]
```

**连接管理规则:**

- 连接池按 `source_id` 隔离，一个数据源一个池
- `pool_pre_ping=True`: 每次借用连接前执行 `SELECT 1` 检查
- 空闲连接超过 `pool_timeout` 自动回收
- 连接数上限由 `max_connections` 控制，避免压垮源数据库
- 数据源更新配置或删除时，及时 `dispose()` 释放连接

### 2.3 批量拉取策略

#### 2.3.1 游标分页 (Cursor-Based Pagination)

为避免 `OFFSET` 在大数据集上的性能退化，使用 **游标分页** (keyset pagination):

```python
# 伪代码: 游标分页批量拉取
# 假设 incremental_key = "create_time", incremental_type = "timestamp"

async def pull_batches(source, session):
    config = source.config
    batch_size = config.get('batch_size', 5000)
    last_value = get_last_sync_value(source.id)  # 上次同步的增量键值

    while True:
        # 生成带游标的查询
        query = build_paginated_query(
            base_sql=config['query'],
            key=config['incremental_key'],
            last_value=last_value,
            batch_size=batch_size,
            direction='asc'
        )
        # 例如实际生成的 SQL:
        # SELECT * FROM bid_requests
        # WHERE create_time >= '2026-05-27 10:00:00'
        # ORDER BY create_time ASC
        # LIMIT 5000

        rows = await session.execute(query)
        batch = rows.fetchall()

        if not batch:
            break  # 无更多数据

        # 处理当前批次
        yield batch

        # 更新游标: 取本批最后一条记录的值
        last_value = get_key_value(batch[-1], config['incremental_key'])

        # 避免数据重复: 最后一条可能会被下一批包含
        # 实际使用 > last_value (见 2.3.2 增量同步设计)
```

#### 2.3.2 两种分页模式的对比

| 特性 | 游标分页 (推荐) | OFFSET 分页 |
|------|----------------|-------------|
| 大数据集性能 | O(log N)，稳定 | O(N)，越往后越慢 |
| 数据一致性 | 好 (基于值定位) | 差 (插入/删除导致偏移) |
| 实现复杂度 | 稍高 (需排序键) | 简单 |
| 适用场景 | 增量同步、大表全量 | 小表、一次性查询 |

### 2.4 增量同步设计

#### 2.4.1 同步跟踪机制

平台维护每个数据源的 `last_sync_value`，存储于独立的同步跟踪表中:

```sql
CREATE TABLE ingestion_sync_tracker (
    source_id        INT           NOT NULL PRIMARY KEY,
    incremental_key  VARCHAR(64)   NOT NULL COMMENT '增量键字段名',
    last_sync_value  VARCHAR(128)  NULL COMMENT '上次同步到的值 (时间戳或ID)',
    last_sync_at     DATETIME      NULL COMMENT '上次同步时间',
    sync_count       BIGINT        NOT NULL DEFAULT 0 COMMENT '累计同步行数',
    version          INT           NOT NULL DEFAULT 1 COMMENT '乐观锁版本号',

    FOREIGN KEY (source_id) REFERENCES data_sources(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='增量同步追踪';
```

#### 2.4.2 增量同步流程

```
                    ┌─────────────────────────┐
                    │  同步触发器              │
                    │  (定时 / 手动 / API)     │
                    └────────────┬────────────┘
                                 │
                    ┌────────────▼────────────┐
                    │  读取 last_sync_value    │
                    │  FROM ingestion_sync_tracker  │
                    └────────────┬────────────┘
                                 │
                    ┌────────────▼────────────┐
                    │  构造增量查询:           │
                    │  WHERE key > last_value │
                    │  ORDER BY key ASC       │
                    │  LIMIT batch_size       │
                    └────────────┬────────────┘
                                 │
                    ┌────────────▼────────────┐
                    │  执行查询 → 获取一批     │
                    └────────────┬────────────┘
                                 │
                    ┌────────────▼────────────┐
                    │  解析 → 校验 → 写入      │
                    └────────────┬────────────┘
                                 │
                    ┌────────────▼────────────┐
                    │  更新 last_sync_value    │
                    │  (乐观锁, version++)    │
                    └────────────┬────────────┘
                                 │
                    ┌────────────▼────────────┐
                    │  还有更多数据? ──→ 继续  │
                    │         ↓               │
                    │        结束              │
                    └─────────────────────────┘
```

#### 2.4.3 时间戳增量同步

```python
# 伪代码: 时间戳增量同步

async def incremental_sync_timestamp(source, session):
    config = source.config
    key = config['incremental_key']  # 例如 'create_time'
    tracker = await get_sync_tracker(source.id)

    if tracker.last_sync_value:
        start = tracker.last_sync_value  # '2026-05-27 10:00:00'
    else:
        start = config.get('initial_value', '2026-01-01 00:00:00')

    now = datetime.utcnow()
    batch_size = config.get('batch_size', 5000)

    while start < now:
        end = min(start + timedelta(minutes=5), now)  # 每次拉 5 分钟窗口

        sql = f"""
            SELECT * FROM ({config['query']}) AS _sub
            WHERE {key} >= :start AND {key} < :end
            ORDER BY {key} ASC
            LIMIT :limit
        """
        rows = await session.execute(sql, {
            'start': start,
            'end': end,
            'limit': batch_size,
        })
        batch = rows.fetchall()

        if batch:
            yield batch
            # 更新追踪值
            start = get_key_value(batch[-1], key)
        else:
            start = end  # 窗口内无数据，跳过

    # 更新追踪记录
    await update_sync_tracker(source.id, last_sync_value=start)
```

#### 2.4.4 自增 ID 增量同步

```python
# 伪代码: ID 增量同步 (更简单，无需时间窗口)

async def incremental_sync_id(source, session):
    config = source.config
    key = config['incremental_key']  # 例如 'id'
    tracker = await get_sync_tracker(source.id)

    last_id = int(tracker.last_sync_value or config.get('initial_value', 0))
    batch_size = config.get('batch_size', 5000)

    while True:
        sql = f"""
            SELECT * FROM ({config['query']}) AS _sub
            WHERE {key} > :last_id
            ORDER BY {key} ASC
            LIMIT :limit
        """
        rows = await session.execute(sql, {
            'last_id': last_id,
            'limit': batch_size,
        })
        batch = rows.fetchall()

        if not batch:
            break

        yield batch
        last_id = get_key_value(batch[-1], key)

    await update_sync_tracker(source.id, last_sync_value=str(last_id))
```

### 2.5 全量刷新 vs 增量同步

| 特性 | 增量同步 | 全量刷新 |
|------|----------|----------|
| 使用场景 | 定时同步新增/变更数据 | 首次接入 / 数据修复 / 重新处理 |
| 数据量 | 小，仅增量部分 | 大，全表 |
| 执行时间 | 短 (秒~分钟级) | 长 (分钟~小时级) |
| 对源库压力 | 低 | 高 |
| 重复处理 | 否 (精确追踪游标) | 是 (需配合 dedup) |
| 实现方式 | `WHERE key > last_value` | `SELECT * FROM table` + 分页 |
| 触发方式 | 定时 / 事件驱动 | 手动触发 |

**全量刷新时需注意:**

1. 建议在源库低峰期执行
2. 先 `TRUNCATE` 目标数据再重新拉取 (或标记全量批次 ID 后清理)
3. 自动调整批大小和限速，避免源库负载过高
4. 全量刷新完成后，重置 `last_sync_value` 为最新值

### 2.6 错误处理

#### MySQL 连接/查询错误分类

| 错误类型 | 示例 | 处理策略 |
|----------|------|----------|
| 连接超时 | `TimeoutError`, `OperationalError` | 重试 3 次，指数退避 |
| 认证失败 | `AccessDeniedError` | 标记数据源为 `error`，不重试 |
| 查询超时 | `TimeoutError` (read_timeout) | 降低 batch_size 后重试 |
| SQL 语法错误 | `ProgrammingError` | 标记数据源为 `error`，上报错误 |
| 服务器断开 | `InterfaceError` | 重连后重试 |
| 锁等待超时 | `LockWaitTimeout` | 降低 QPS 后重试 |
| 数据截断 | `DataError` | 记录错误行，继续其他行 |

```python
# 伪代码: MySQL 拉取错误处理

import asyncio
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

# 可重试的错误类型
RETRYABLE_EXCEPTIONS = (
    TimeoutError,
    ConnectionError,
    DatabaseOperationError,  # 自定义包装
)

@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=16),
    retry=retry_if_exception_type(RETRYABLE_EXCEPTIONS),
    before_sleep=lambda retry_state: logger.warning(
        f"MySQL 拉取重试 #{retry_state.attempt_number}, "
        f"source_id={source_id}, 等待 {retry_state.next_action.sleep} 秒"
    ),
)
async def pull_with_retry(source, session):
    try:
        return await do_pull(source, session)
    except NonRetryableError as e:
        # 永久错误: 标记数据源为 error
        await mark_source_error(source.id, str(e))
        raise
```

---

## 3. 文件数据源接入

### 3.1 支持的格式

| 格式 | 扩展名 | 解析方式 | 说明 |
|------|--------|----------|------|
| CSV | `.csv`, `.tsv` | `csv.DictReader` | 支持自定义分隔符和引号字符 |
| JSON | `.json` | `json.loads` | 支持 JSON 数组和 JSON Lines |
| JSONL | `.jsonl`, `.ndjson` | 逐行 `json.loads` | 每行一个 JSON 对象 |
| 纯文本日志 | `.log`, `.txt` | 正则解析 | 按行匹配预定义正则规则 |
| Parquet | `.parquet` | `pyarrow.parquet` | 列式存储，支持谓词下推 |
| Excel | `.xlsx` | `openpyxl` | 有限支持，仅用于小文件 |

### 3.2 文件发现机制

#### 3.2.1 目录监控配置

```json
{
  "path": "/data/logs/ssai/",
  "file_pattern": "*.log",
  "format": "ssai_request",
  "encoding": "utf-8",
  "delimiter": "|",
  "auto_ingest": true,
  "watch_subdirectories": true,
  "recursive_scan": true,
  "process_existing": true,
  "delete_after_ingest": false,
  "archive_after_ingest": true,
  "archive_path": "/data/logs/ssai/archived/",
  "min_file_age_sec": 60,
  "ignore_patterns": [".tmp", ".partial", ".bak"]
}
```

#### 3.2.2 文件发现流程

```
                    ┌─────────────────────────┐
                    │  定时扫描 / Watch Event │
                    └────────────┬────────────┘
                                 │
                    ┌────────────▼────────────┐
                    │  列出目录下所有文件       │
                    │  glob(file_pattern)       │
                    └────────────┬────────────┘
                                 │
                    ┌────────────▼────────────┐
                    │  过滤:                   │
                    │  - 匹配 ignore_patterns │
                    │  - 文件修改时间 < min_age │
                    │  - 已被处理过 (processed)│
                    └────────────┬────────────┘
                                 │
                    ┌────────────▼────────────┐
                    │  格式检测               │
                    │  (扩展名 + 内容嗅探)    │
                    └────────────┬────────────┘
                                 │
                    ┌────────────▼────────────┐
                    │  加入处理队列 (Redis)   │
                    │  file_ingestion_queue   │
                    └────────────┬────────────┘
                                 │
                    ┌────────────▼────────────┐
                    │  Worker 取出并处理       │
                    └─────────────────────────┘
```

#### 3.2.3 文件处理状态跟踪

```sql
CREATE TABLE file_ingestion_tracker (
    id              INT           PRIMARY KEY AUTO_INCREMENT,
    source_id       INT           NOT NULL,
    file_path       VARCHAR(512)  NOT NULL COMMENT '文件绝对路径',
    file_name       VARCHAR(256)  NOT NULL COMMENT '文件名',
    file_size       BIGINT        NOT NULL COMMENT '文件大小 (bytes)',
    file_hash       VARCHAR(64)   NULL COMMENT '文件 SHA256 哈希',
    format          VARCHAR(32)   NOT NULL COMMENT '检测到的格式',
    status          ENUM('pending', 'processing', 'completed', 'failed')
                                  NOT NULL DEFAULT 'pending',
    total_rows      INT           NULL,
    success_rows    INT           NULL,
    error_rows      INT           NULL,
    error_message   TEXT          NULL,
    started_at      DATETIME      NULL,
    completed_at    DATETIME      NULL,
    created_at      DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,

    INDEX idx_source_status (source_id, status),
    UNIQUE KEY uk_file_hash (file_hash),
    INDEX idx_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='文件接入追踪';
```

### 3.3 文件上传流程

用户通过 API 上传文件，后端处理流程:

```
┌─────────┐     POST /api/v1/data-sources/{id}/upload
│  Client  │───────────────────────────────────────┐
└─────────┘                                       │
                                                  ▼
                                     ┌─────────────────────────┐
                                     │  FastAPI 端点接收文件   │
                                     │  UploadFile (流式接收)  │
                                     └────────────┬────────────┘
                                                  │
                                     ┌────────────▼────────────┐
                                     │  写入临时目录           │
                                     │  /tmp/ssai_uploads/     │
                                     └────────────┬────────────┘
                                                  │
                                     ┌────────────▼────────────┐
                                     │  格式自动检测:           │
                                     │  - 由扩展名初步判断      │
                                     │  - 读取前 8KB 内容嗅探   │
                                     └────────────┬────────────┘
                                                  │
                         ┌────────────────────────┼────────────┐
                         │                        │            │
                    ┌────▼────┐            ┌──────▼──────┐    │
                    │ 检测通过  │            │  检测失败    │    │
                    └────┬────┘            └──────┬──────┘    │
                         │                       │            │
                    ┌────▼────┐            ┌──────▼──────┐    │
                    │ 移动至   │            │ 返回 400     │    │
                    │ 持久化   │            │ 错误响应     │    │
                    │ 目录     │            └─────────────┘    │
                    └────┬────┘                                │
                         │                                     │
                    ┌────▼────┐                                │
                    │ 创建     │                                │
                    │ file_   │                                │
                    │ ingestion│                                │
                    │ tracker  │                                │
                    │ (pending)│                                │
                    └────┬────┘                                │
                         │                                     │
                    ┌────▼────┐                                │
                    │ 触发     │                                │
                    │ Celery   │────────────────────────────────┘
                    │ Task     │
                    └─────────┘
```

### 3.4 自动接入 (Auto-Ingest)

对于配置了 `auto_ingest: true` 的数据源，系统自动监控目录:

#### 方案 A: 定时扫描 (推荐)

```python
# 伪代码: 定时扫描 + 文件处理

@celery_app.task(queue='ingestion')
def scan_directory_source(source_id: int):
    """定时扫描数据源目录"""
    source = get_data_source(source_id)
    config = source.config
    base_path = Path(config['path'])
    pattern = config.get('file_pattern', '*')
    min_age = config.get('min_file_age_sec', 60)

    # 列出待处理文件
    candidates = []
    for file_path in base_path.rglob(pattern) if config.get('recursive_scan') else base_path.glob(pattern):
        if not file_path.is_file():
            continue
        # 跳过忽略模式
        if any(file_path.match(ig) for ig in config.get('ignore_patterns', [])):
            continue
        # 跳过过新文件 (写入可能未完成)
        if (time.time() - file_path.stat().st_mtime) < min_age:
            continue
        # 跳过已处理文件
        if is_file_processed(file_path):
            continue
        candidates.append(file_path)

    # 按修改时间排序 (旧文件优先)
    candidates.sort(key=lambda p: p.stat().st_mtime)

    for file_path in candidates:
        import_file_logs.delay(source_id, str(file_path))

    return {"source_id": source_id, "found": len(candidates)}
```

#### 方案 B: Watchdog 事件驱动 (可选增强)

使用 `watchdog` 库监听文件系统事件:

```python
# 伪代码: Watchdog 实时监控

from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

class LogFileHandler(FileSystemEventHandler):
    def __init__(self, source_id, config):
        self.source_id = source_id
        self.config = config
        self.debounce = {}  # 防抖

    def on_created(self, event):
        if event.is_directory:
            return
        if not self._matches_pattern(event.src_path):
            return
        # 防抖: 等待文件写入完成
        key = event.src_path
        now = time.time()
        if key in self.debounce and (now - self.debounce[key]) < 60:
            return
        self.debounce[key] = now
        import_file_logs.delay(self.source_id, event.src_path)
```

**推荐使用方案 A (定时扫描) 作为主要机制**:
- 更简单可靠，无需常驻进程
- 天然支持批量处理
- 避免文件写入不完全的问题 (通过 `min_file_age_sec` 控制)
- 方案 B 可做为实时性要求高的场景的补充

### 3.5 大文件处理: 流式解析

为避免大文件导致内存溢出 (OOM)，所有文件解析采用流式/逐行方式:

```python
# 伪代码: 流式 CSV 解析

from io import TextIOWrapper

async def stream_parse_csv(file_path: str, batch_size: int = 5000):
    """逐行读取 CSV，按批发送至队列"""
    buffer = []
    with open(file_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row_num, row in enumerate(reader, start=1):
            buffer.append(row)
            if len(buffer) >= batch_size:
                yield buffer
                buffer.clear()
        if buffer:
            yield buffer


async def stream_parse_jsonl(file_path: str, batch_size: int = 5000):
    """逐行读取 JSONL"""
    buffer = []
    with open(file_path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
                buffer.append(record)
            except json.JSONDecodeError:
                # 记录错误行，继续
                log_parse_error(file_path, line_num, line)
                continue

            if len(buffer) >= batch_size:
                yield buffer
                buffer.clear()
        if buffer:
            yield buffer


async def stream_parse_log(file_path: str, regex_pattern: str, batch_size: int = 5000):
    """逐行读取日志文本，使用正则提取字段"""
    pattern = re.compile(regex_pattern)
    buffer = []
    with open(file_path, 'r', encoding='utf-8') as f:
        for line_num, line in enumerate(f, start=1):
            match = pattern.match(line.strip())
            if match:
                buffer.append(match.groupdict())
            else:
                log_parse_error(file_path, line_num, line)

            if len(buffer) >= batch_size:
                yield buffer
                buffer.clear()
        if buffer:
            yield buffer
```

**内存控制策略:**

| 策略 | 说明 | 适用场景 |
|------|------|----------|
| 逐行读取 | 一次只读一行到内存 | CSV, JSONL, 日志文本 |
| 分块读取 | 读固定字节数 (如 64MB) | 大 JSON 数组文件 |
| 生成器管道 | yield 按批返回 | 所有场景 |
| Pandas chunked | `pd.read_csv(chunksize=5000)` | CSV 场景，需要 Pandas 计算 |
| PyArrow 流式 | `pyarrow.parquet.ParquetFile.iter_batches()` | Parquet 场景 |

**JSON 数组文件的特殊处理:**

对于 JSON 数组文件 (非 JSONL)，无法直接逐行解析。使用 **流式 JSON 解析器** (如 `ijson`) 在不加载整个文件的情况下遍历数组:

```python
import ijson

async def stream_parse_json_array(file_path: str, batch_size: int = 5000):
    """流式解析 JSON 数组 (无需全部加载到内存)"""
    buffer = []
    with open(file_path, 'rb') as f:
        parser = ijson.parse(f)
        for prefix, event, value in parser:
            if prefix == 'item' and event == 'start_map':
                record = {}
                # 收集 map 内容 (ijson 逐事件处理)
                # ...
                buffer.append(record)
                if len(buffer) >= batch_size:
                    yield buffer
                    buffer.clear()
        if buffer:
            yield buffer
```

---

## 4. 日志解析与转换

### 4.1 解析器注册表 (Parser Registry)

采用 **策略模式 + 注册表** 实现可插拔的解析器架构:

```python
# 伪代码: 解析器注册表

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

@dataclass
class ParseResult:
    """解析结果"""
    success: bool
    parsed_data: Optional[dict] = None
    log_time: Optional[datetime] = None
    log_type: str = ''
    error_message: Optional[str] = None
    raw_data: str = ''


class BaseParser(ABC):
    """解析器基类"""

    @abstractmethod
    def parse(self, raw_data: str, **kwargs) -> ParseResult:
        """将原始数据解析为结构化数据"""
        ...

    @property
    @abstractmethod
    def log_type(self) -> str:
        """此解析器处理的日志类型标识"""
        ...


class ParserRegistry:
    """解析器注册表 — 单例"""

    _parsers: dict[str, type[BaseParser]] = {}

    @classmethod
    def register(cls, log_type: str, parser_cls: type[BaseParser]):
        """注册解析器"""
        cls._parsers[log_type] = parser_cls

    @classmethod
    def get(cls, log_type: str) -> BaseParser:
        """获取解析器实例"""
        parser_cls = cls._parsers.get(log_type)
        if not parser_cls:
            raise ValueError(f"未知日志类型: {log_type}，可用类型: {list(cls._parsers.keys())}")
        return parser_cls()

    @classmethod
    def list_types(cls) -> list[str]:
        return list(cls._parsers.keys())


# 装饰器方式注册
def register_parser(log_type: str):
    def wrapper(cls):
        ParserRegistry.register(log_type, cls)
        return cls
    return wrapper
```

### 4.2 内置解析器

#### 4.2.1 SSAI 请求日志解析器

```python
@register_parser('ssai_request')
class SSAIRequestParser(BaseParser):
    """SSAI 广告请求日志解析器

    输入格式示例 (管道符分隔):
    2026-05-28 10:00:00.123 | REQ | slot_123 | creative_456 | mobile | 200 | 45 | US | 0.50

    字段说明:
    - timestamp: 请求时间
    - type: 日志类型 (固定 REQ)
    - ad_slot_id: 广告位 ID
    - creative_id: 创意 ID
    - device_type: 设备类型
    - status_code: HTTP 状态码
    - latency_ms: 响应延迟 (毫秒)
    - country: 国家代码
    - bid_price: 出价金额
    """

    @property
    def log_type(self) -> str:
        return 'ssai_request'

    def parse(self, raw_data: str, **kwargs) -> ParseResult:
        try:
            parts = [p.strip() for p in raw_data.split('|')]
            if len(parts) < 7:
                return ParseResult(
                    success=False,
                    raw_data=raw_data,
                    error_message=f"字段数不足: 期望 >=7, 实际 {len(parts)}"
                )

            timestamp_str = parts[0]
            log_time = self._parse_timestamp(timestamp_str)

            parsed = {
                'ad_slot_id': parts[2],
                'creative_id': parts[3],
                'device_type': parts[4],
                'status_code': int(parts[5]),
                'latency_ms': int(parts[6]),
                'country': parts[7] if len(parts) > 7 else None,
                'bid_price': float(parts[8]) if len(parts) > 8 else None,
            }

            return ParseResult(
                success=True,
                parsed_data=parsed,
                log_time=log_time,
                log_type=self.log_type,
                raw_data=raw_data,
            )
        except (ValueError, IndexError) as e:
            return ParseResult(
                success=False,
                raw_data=raw_data,
                error_message=f"解析失败: {str(e)}"
            )

    def _parse_timestamp(self, ts: str) -> datetime:
        """兼容多种时间戳格式"""
        formats = [
            '%Y-%m-%d %H:%M:%S.%f',
            '%Y-%m-%d %H:%M:%S',
            '%Y/%m/%d %H:%M:%S',
            '%d/%b/%Y:%H:%M:%S',
        ]
        for fmt in formats:
            try:
                return datetime.strptime(ts.strip(), fmt)
            except ValueError:
                continue
        raise ValueError(f"无法解析时间戳: {ts}")
```

#### 4.2.2 展示日志解析器

```python
@register_parser('impression')
class ImpressionParser(BaseParser):
    """广告展示日志解析器

    输入格式示例 (JSON):
    {"time":"2026-05-28T10:01:00Z","type":"impression","slot":"slot_123","creative":"creative_456",
     "device":"mobile","country":"US","duration":30,"completed":true}
    """

    @property
    def log_type(self) -> str:
        return 'impression'

    def parse(self, raw_data: str, **kwargs) -> ParseResult:
        try:
            data = json.loads(raw_data)

            log_time = self._parse_timestamp(data.get('time', ''))

            parsed = {
                'ad_slot_id': data.get('slot'),
                'creative_id': data.get('creative'),
                'device_type': data.get('device'),
                'country': data.get('country'),
                'impression_duration': data.get('duration'),
                'completed': data.get('completed', False),
                'revenue': data.get('revenue'),
            }

            return ParseResult(
                success=True,
                parsed_data=parsed,
                log_time=log_time,
                log_type=self.log_type,
                raw_data=raw_data,
            )
        except (json.JSONDecodeError, ValueError) as e:
            return ParseResult(
                success=False,
                raw_data=raw_data,
                error_message=f"impression 解析失败: {str(e)}"
            )
```

#### 4.2.3 错误日志解析器

```python
@register_parser('error')
class ErrorLogParser(BaseParser):
    """SSAI 错误日志解析器

    输入格式示例:
    2026-05-28 10:00:05.678 | ERROR | timeout | slot_123 | connection timeout after 5000ms

    字段: timestamp | ERROR | error_code | ad_slot_id | error_message
    """

    @property
    def log_type(self) -> str:
        return 'error'

    def parse(self, raw_data: str, **kwargs) -> ParseResult:
        try:
            parts = [p.strip() for p in raw_data.split('|')]
            if len(parts) < 4:
                return ParseResult(
                    success=False,
                    raw_data=raw_data,
                    error_message=f"error 日志字段数不足: {len(parts)}"
                )

            parsed = {
                'error_code': parts[2],
                'ad_slot_id': parts[3] if len(parts) > 3 else None,
                'error_message': '|'.join(parts[4:]).strip() if len(parts) > 4 else None,
                'severity': self._classify_severity(parts[2]),
            }

            log_time = self._parse_timestamp(parts[0])

            return ParseResult(
                success=True,
                parsed_data=parsed,
                log_time=log_time,
                log_type=self.log_type,
                raw_data=raw_data,
            )
        except Exception as e:
            return ParseResult(
                success=False,
                raw_data=raw_data,
                error_message=f"error 日志解析失败: {str(e)}"
            )

    def _classify_severity(self, error_code: str) -> str:
        critical_codes = {'fatal', 'crash', 'data_loss'}
        warning_codes = {'timeout', 'retry', 'degraded'}
        if error_code.lower() in critical_codes:
            return 'critical'
        elif error_code.lower() in warning_codes:
            return 'warning'
        return 'info'
```

### 4.3 转换器链 (Transformer Chain)

解析器输出原始 `parsed_data` 后，经过转换器链进行标准化处理:

```python
# 伪代码: 转换器链

from abc import ABC, abstractmethod

class Transformer(ABC):
    """转换器基类"""

    @abstractmethod
    async def transform(self, entry: LogEntry) -> LogEntry:
        ...

class TransformerChain:
    """转换器链 — 按顺序执行"""

    def __init__(self):
        self.transformers: list[Transformer] = []

    def add(self, transformer: Transformer):
        self.transformers.append(transformer)
        return self

    async def execute(self, entry: LogEntry) -> LogEntry:
        for transformer in self.transformers:
            entry = await transformer.transform(entry)
        return entry


# ===== 内置转换器 =====

class TimestampNormalizer(Transformer):
    """标准化时间戳: 统一转为 UTC datetime"""

    async def transform(self, entry: LogEntry) -> LogEntry:
        if entry.log_time is None:
            entry.log_time = datetime.utcnow()
        elif entry.log_time.tzinfo is not None:
            # 有时区信息则转为 UTC
            entry.log_time = entry.log_time.astimezone(pytz.UTC).replace(tzinfo=None)
        return entry


class FieldExtractor(Transformer):
    """从 parsed_data 提取关键字段到顶层"""

    # 需要提取到顶层的字段映射
    FIELD_MAP = {
        'ssai_request': ['ad_slot_id', 'device_type', 'country', 'status_code'],
        'impression': ['ad_slot_id', 'device_type', 'country'],
        'error': ['error_code', 'ad_slot_id'],
    }

    async def transform(self, entry: LogEntry) -> LogEntry:
        fields = self.FIELD_MAP.get(entry.log_type, [])
        for field in fields:
            if field in entry.parsed_data:
                setattr(entry, f'_{field}', entry.parsed_data[field])
        return entry


class DataValidator(Transformer):
    """数据校验: 必需字段检查、类型转换、空值处理"""

    # 校验规则: 日志类型 → 字段 → 规则
    VALIDATION_RULES = {
        'ssai_request': {
            'required': ['ad_slot_id', 'status_code'],
            'types': {
                'status_code': int,
                'latency_ms': int,
                'bid_price': float,
            },
            'null_ratio_threshold': 0.3,  # 空值率超过 30% 告警
        },
        'impression': {
            'required': ['ad_slot_id', 'creative_id'],
            'types': {
                'impression_duration': int,
                'revenue': float,
            },
            'null_ratio_threshold': 0.3,
        },
        'error': {
            'required': ['error_code'],
            'types': {},
            'null_ratio_threshold': 0.5,
        },
    }

    async def transform(self, entry: LogEntry) -> LogEntry:
        rules = self.VALIDATION_RULES.get(entry.log_type)
        if not rules:
            return entry

        data = entry.parsed_data

        # 必需字段检查
        for field in rules.get('required', []):
            if field not in data or data[field] is None:
                data[f'{field}_valid'] = False
                data[f'{field}_error'] = '必需字段缺失'
            else:
                data[f'{field}_valid'] = True

        # 类型转换
        for field, expected_type in rules.get('types', {}).items():
            if field in data and data[field] is not None:
                try:
                    data[field] = expected_type(data[field])
                except (ValueError, TypeError):
                    data[f'{field}_valid'] = False
                    data[f'{field}_error'] = f'类型转换失败: 期望 {expected_type.__name__}'

        return entry


class DataEnricher(Transformer):
    """数据增强: 添加派生字段、查找关联信息"""

    GEO_MAP = {
        'US': 'United States',
        'CN': 'China',
        'JP': 'Japan',
        'GB': 'United Kingdom',
        # ...
    }

    async def transform(self, entry: LogEntry) -> LogEntry:
        data = entry.parsed_data

        # 国家全名
        if data.get('country'):
            data['country_full'] = self.GEO_MAP.get(data['country'], data['country'])

        # 设备类型分组
        device = data.get('device_type', '')
        if device in ('mobile', 'tablet'):
            data['device_group'] = 'mobile'
        elif device in ('desktop', 'laptop'):
            data['device_group'] = 'desktop'
        else:
            data['device_group'] = 'other'

        # 时间段分类
        if entry.log_time:
            hour = entry.log_time.hour
            if 6 <= hour < 12:
                data['time_period'] = 'morning'
            elif 12 <= hour < 18:
                data['time_period'] = 'afternoon'
            elif 18 <= hour < 24:
                data['time_period'] = 'evening'
            else:
                data['time_period'] = 'night'

        return entry
```

### 4.4 转换器链的执行流程

```
原始日志行 (raw_data)
    │
    ▼
┌──────────────────────────────────┐
│  1. Parser.parse(raw_data)       │
│     原始解析: 提取基础字段        │
│    输出: ParseResult             │
│    失败 → 记录 error_rows, 跳过   │
└──────────────┬───────────────────┘
               ▼
┌──────────────────────────────────┐
│  2. TimestampNormalizer          │
│     - 统一格式为 datetime        │
│     - 转 UTC                     │
│     - 填补缺失时间戳             │
└──────────────┬───────────────────┘
               ▼
┌──────────────────────────────────┐
│  3. FieldExtractor               │
│     - 提取关键字段到结构体顶层   │
│     - 便于后续索引和查询         │
└──────────────┬───────────────────┘
               ▼
┌──────────────────────────────────┐
│  4. DataValidator                │
│     - 必需字段检查               │
│     - 类型强制转换               │
│     - 空值率统计                 │
│    标记: valid / invalid         │
└──────────────┬───────────────────┘
               ▼
┌──────────────────────────────────┐
│  5. DataEnricher                 │
│     - 派生字段 (time_period)     │
│     - 关联信息 (country_full)    │
│     - 维度分组 (device_group)    │
└──────────────┬───────────────────┘
               ▼
         写入 log_entries
```

### 4.5 Schema 校验规则

详细的字段级校验规则:

```python
# 伪代码: Schema 校验规则定义

VALIDATION_RULES = {
    'ssai_request': {
        'fields': [
            {
                'name': 'ad_slot_id',
                'type': 'string',
                'required': True,
                'pattern': r'^slot_[a-zA-Z0-9]+$',
                'nullable': False,
                'description': '广告位 ID',
            },
            {
                'name': 'creative_id',
                'type': 'string',
                'required': True,
                'nullable': True,  # 允许空值
                'description': '创意 ID',
            },
            {
                'name': 'status_code',
                'type': 'integer',
                'required': True,
                'range': [100, 599],
                'nullable': False,
                'description': 'HTTP 状态码',
            },
            {
                'name': 'latency_ms',
                'type': 'integer',
                'required': False,
                'range': [0, 300000],  # 最大 5 分钟
                'nullable': True,
                'description': '延迟 (毫秒)',
            },
        ],
        'null_ratio_alarm': 0.3,   # 字段空值率超 30% 触发告警
        'error_rate_alarm': 0.05,  # 解析失败率超 5% 触发告警
    },
}
```

**校验执行逻辑:**

```python
async def validate_entry(entry: LogEntry, rules: dict) -> tuple[bool, list[str]]:
    """校验单条日志，返回 (是否通过, 错误列表)"""
    errors = []
    data = entry.parsed_data or {}

    for field_rule in rules['fields']:
        name = field_rule['name']
        value = data.get(name)

        # 必需检查
        if field_rule.get('required') and not field_rule.get('nullable', True):
            if value is None or (isinstance(value, str) and value.strip() == ''):
                errors.append(f"{name}: 必需字段为空")
                continue

        # 类型检查
        if value is not None:
            expected = field_rule['type']
            if expected == 'integer':
                if not isinstance(value, int):
                    try:
                        data[name] = int(value)
                    except (ValueError, TypeError):
                        errors.append(f"{name}: 无法转为整数 (actual={value})")
            elif expected == 'float':
                if not isinstance(value, (int, float)):
                    try:
                        data[name] = float(value)
                    except (ValueError, TypeError):
                        errors.append(f"{name}: 无法转为浮点数 (actual={value})")
            # ... 更多类型

        # 正则校验
        if value and field_rule.get('pattern'):
            if not re.match(field_rule['pattern'], str(value)):
                errors.append(f"{name}: 格式不匹配 (pattern={field_rule['pattern']})")

        # 范围校验
        if value is not None and field_rule.get('range'):
            lo, hi = field_rule['range']
            if not (lo <= value <= hi):
                errors.append(f"{name}: 值越界 ({value} not in [{lo}, {hi}])")

    return len(errors) == 0, errors
```

### 4.6 解析失败处理

| 失败类型 | 处理方式 | 记录位置 |
|----------|----------|----------|
| 格式错误 (无法解析) | 跳过该行，记入 `error_rows` | `ingestion_batches.error_rows` |
| 校验失败 (缺少必需字段) | 如果 `parsed_data` 有部分数据则存储，标记无效字段 | `parsed_data` 中增加 `_validation_errors` |
| 类型转换失败 | 保留原始值，标记错误 | `parsed_data._type_errors` |
| 大字段截断 | 截断并写入 | `ingestion_batches.error_rows` |
| 编码错误 (UTF-8 解码失败) | 尝试 `latin-1` 兜底 | 记录错误行号和字符位置 |

**解析失败记录表:**

```sql
CREATE TABLE parse_errors (
    id              BIGINT        PRIMARY KEY AUTO_INCREMENT,
    source_id       INT           NOT NULL COMMENT '数据源 ID',
    batch_id        VARCHAR(64)   NULL COMMENT '批次 ID',
    file_name       VARCHAR(256)  NULL COMMENT '文件名 (文件源)',
    line_number     INT           NULL COMMENT '行号',
    raw_data        TEXT          NOT NULL COMMENT '失败的原始数据',
    error_type      VARCHAR(64)   NOT NULL COMMENT '错误类型: parse_error/validation_error/type_error',
    error_message   TEXT          NOT NULL COMMENT '错误详情',
    created_at      DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,

    INDEX idx_source (source_id),
    INDEX idx_batch (batch_id),
    INDEX idx_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='解析失败记录';
```

---

## 5. 批次追踪与可观测性

### 5.1 `ingestion_batches` 表设计

```sql
CREATE TABLE ingestion_batches (
    id              VARCHAR(64)   PRIMARY KEY COMMENT '批次 UUID',
    source_id       INT           NOT NULL COMMENT '关联 data_sources.id',
    batch_type      ENUM('mysql_pull', 'file_import', 'manual_upload')
                                  NOT NULL COMMENT '批次类型',
    status          ENUM('running', 'completed', 'failed', 'partial')
                                  NOT NULL DEFAULT 'running' COMMENT '批次状态',

    total_rows      INT           NOT NULL DEFAULT 0 COMMENT '总处理行数',
    success_rows    INT           NOT NULL DEFAULT 0 COMMENT '成功行数',
    error_rows      INT           NOT NULL DEFAULT 0 COMMENT '失败行数',
    parse_error_rows INT          NOT NULL DEFAULT 0 COMMENT '解析失败行数',

    file_path       VARCHAR(512)  NULL COMMENT '关联的文件路径 (文件源)',
    query_summary   VARCHAR(256)  NULL COMMENT '执行的 SQL 摘要 (MySQL 源)',
    incremental_from VARCHAR(128) NULL COMMENT '增量起始值',
    incremental_to   VARCHAR(128) NULL COMMENT '增量结束值',

    duration_sec    DECIMAL(10,2) NULL COMMENT '执行耗时 (秒)',
    throughput_rps  DECIMAL(10,2) NULL COMMENT '处理速率 (行/秒)',
    error_rate      DECIMAL(5,4)  NULL COMMENT '错误率 (error/total)',

    error_message   TEXT          NULL COMMENT '批次失败时的错误信息',
    worker_hostname VARCHAR(128)  NULL COMMENT '执行此批次的 Worker 主机名',
    retry_count     INT           NOT NULL DEFAULT 0 COMMENT '重试次数',

    started_at      DATETIME      NULL COMMENT '批次开始时间',
    completed_at    DATETIME      NULL COMMENT '批次完成时间',
    created_at      DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,

    INDEX idx_source (source_id),
    INDEX idx_status (status),
    INDEX idx_created (created_at),
    INDEX idx_batch_type (batch_type)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='数据拉取批次追踪';
```

### 5.2 批次生命周期

```
        创建                     开始处理
    ┌─────────┐              ┌──────────┐
    │ PENDING │─────────────→│ RUNNING  │
    └─────────┘              └────┬─────┘
                                  │
                    ┌─────────────┼─────────────┐
                    │             │             │
              全部成功       部分失败       完全失败
                    │             │             │
                    ▼             ▼             ▼
              ┌──────────┐  ┌──────────┐  ┌──────────┐
              │COMPLETED │  │ PARTIAL  │  │  FAILED  │
              └──────────┘  └──────────┘  └──────────┘
```

**状态转换规则:**

| 当前状态 | 可转换至 | 触发条件 |
|----------|----------|----------|
| `running` | `completed` | 所有行处理成功 |
| `running` | `partial` | 部分行失败但超过阈值内 |
| `running` | `failed` | 批次级错误 (数据库连接失败等) |
| `partial` | `failed` | 重试后仍失败 (见 6.2 节) |
| `failed` | `running` | 手动重试 |

### 5.3 批次创建与更新

```python
# 伪代码: 批处理生命周期管理

import uuid
from datetime import datetime

class BatchManager:
    """批次管理器 — 负责批次的创建、更新和完成"""

    @staticmethod
    async def create_batch(source_id: int, batch_type: str, **kwargs) -> str:
        """创建新批次"""
        batch_id = str(uuid.uuid4())
        stmt = insert(ingestion_batches).values(
            id=batch_id,
            source_id=source_id,
            batch_type=batch_type,
            status='running',
            started_at=datetime.utcnow(),
            **kwargs
        )
        await db.execute(stmt)
        await db.commit()
        return batch_id

    @staticmethod
    async def update_progress(batch_id: str, success: int = 0, errors: int = 0):
        """更新进度 (在批量写入后调用)"""
        stmt = (
            update(ingestion_batches)
            .where(ingestion_batches.c.id == batch_id)
            .values(
                success_rows=ingestion_batches.c.success_rows + success,
                error_rows=ingestion_batches.c.error_rows + errors,
                total_rows=ingestion_batches.c.total_rows + success + errors,
            )
        )
        await db.execute(stmt)
        await db.commit()

    @staticmethod
    async def complete_batch(batch_id: str, status: str, error_message: str = None):
        """完成批次"""
        now = datetime.utcnow()
        duration = None
        throughput = None

        # 查询批次起始时间
        row = await db.execute(
            select(ingestion_batches).where(ingestion_batches.c.id == batch_id)
        )
        batch = row.fetchone()
        if batch and batch.started_at:
            duration = (now - batch.started_at).total_seconds()
            throughput = round(batch.total_rows / duration, 2) if duration > 0 else 0

        error_rate = 0
        if batch and batch.total_rows > 0:
            error_rate = round(batch.error_rows / batch.total_rows, 4)

        stmt = (
            update(ingestion_batches)
            .where(ingestion_batches.c.id == batch_id)
            .values(
                status=status,
                completed_at=now,
                duration_sec=round(duration, 2) if duration else None,
                throughput_rps=throughput,
                error_rate=error_rate,
                error_message=error_message,
            )
        )
        await db.execute(stmt)
        await db.commit()
```

### 5.4 指标与告警

#### 5.4.1 批次级指标

| 指标 | 计算方式 | 说明 |
|------|----------|------|
| `duration_sec` | `completed_at - started_at` | 批次执行耗时 |
| `throughput_rps` | `total_rows / duration_sec` | 处理吞吐量 (行/秒) |
| `error_rate` | `error_rows / total_rows` | 错误率 |
| `parse_error_rate` | `parse_error_rows / total_rows` | 解析失败率 |
| `bytes_per_second` | `总处理字节 / duration_sec` | 数据吞吐量 (仅文件源) |

#### 5.4.2 告警规则

```python
# 伪代码: 告警规则配置

ALERT_RULES = [
    {
        "name": "high_error_rate",
        "description": "错误率过高",
        "metric": "error_rate",
        "condition": "> 0.05",   # 错误率 > 5%
        "severity": "warning",
        "channels": ["log", "webhook"],
    },
    {
        "name": "zero_rows_anomaly",
        "description": "批次零行 — 可能数据源异常",
        "metric": "total_rows",
        "condition": "== 0",
        "severity": "warning",
        "channels": ["log", "webhook"],
    },
    {
        "name": "parse_error_spike",
        "description": "解析错误率突增",
        "metric": "parse_error_rate",
        "condition": "> 0.10",   # 解析失败率 > 10%
        "severity": "critical",
        "channels": ["log", "webhook", "email"],
    },
    {
        "name": "batch_timeout",
        "description": "批次执行超时",
        "metric": "duration_sec",
        "condition": "> 3600",   # 超过 1 小时
        "severity": "info",
        "channels": ["log"],
    },
    {
        "name": "throughput_drop",
        "description": "吞吐量显著下降",
        "metric": "throughput_rps",
        "condition": "< 10 AND prev_avg > 100",
        "severity": "warning",
        "channels": ["log"],
    },
]
```

#### 5.4.3 数据源级健康状态

```python
# 伪代码: 数据源健康检查

async def check_source_health(source_id: int) -> dict:
    """检查数据源接入健康状况"""
    # 最近 10 个批次
    batches = await db.execute(
        select(ingestion_batches)
        .where(ingestion_batches.c.source_id == source_id)
        .order_by(ingestion_batches.c.created_at.desc())
        .limit(10)
    )
    rows = batches.fetchall()

    total_errors = sum(b.error_rows for b in rows)
    total_rows = sum(b.total_rows for b in rows)

    return {
        "source_id": source_id,
        "status": "healthy" if total_rows > 0 and (total_errors / max(total_rows, 1)) < 0.05 else "degraded",
        "recent_batches": len(rows),
        "avg_error_rate": round(total_errors / max(total_rows, 1), 4),
        "avg_throughput": round(
            sum(b.throughput_rps or 0 for b in rows) / max(len(rows), 1), 2
        ),
        "last_batch_status": rows[0].status if rows else None,
        "last_batch_at": rows[0].created_at if rows else None,
    }
```

---

## 6. 错误处理与韧性

### 6.1 错误分类

```
                    ┌─────────────────────────────┐
                    │       所有错误               │
                    └────────────┬────────────────┘
                                 │
              ┌──────────────────┼──────────────────┐
              │                  │                  │
         ┌────▼────┐       ┌────▼────┐       ┌────▼────┐
         │ 瞬态错误 │       │ 永久错误 │       │ 数据错误 │
         │ (Retry)  │       │ (Abort)  │       │ (Skip)   │
         └──────────┘       └──────────┘       └──────────┘
              │                  │                  │
              ▼                  ▼                  ▼
     - 连接超时          - SQL 语法错误     - 格式错误行
     - 网络抖动          - 认证失败         - 类型转换失败
     - 锁等待超时        - 表不存在         - 必需字段缺失
     - 临时 503          - 文件不存        - 编码错误
     - 死锁重试          - 配置错误
```

### 6.2 重试策略

```python
# 伪代码: 指数退避重试

from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    before_sleep_log,
    retry_if_exception_type,
)

# 重试配置
RETRY_CONFIG = {
    'max_attempts': 3,
    'min_wait_sec': 1,
    'max_wait_sec': 16,
    'multiplier': 2,  # 1s → 2s → 4s → 8s → 16s
}

RETRYABLE_EXCEPTIONS = (
    # MySQL 源错误
    OperationalError,       # 数据库操作错误
    TimeoutError,           # 超时
    DeadlockError,          # 死锁
    ConnectionError,        # 连接错误

    # 文件源错误
    IOError,                # I/O 错误
    TemporaryFileError,     # 临时文件不可读

    # 平台内部
    CeleryIntermittentError, # Celery 间歇性错误
    RedisConnectionError,   # Redis 连接错误
)


@retry(
    stop=stop_after_attempt(RETRY_CONFIG['max_attempts']),
    wait=wait_exponential(
        multiplier=RETRY_CONFIG['multiplier'],
        min=RETRY_CONFIG['min_wait_sec'],
        max=RETRY_CONFIG['max_wait_sec'],
    ),
    retry=retry_if_exception_type(RETRYABLE_EXCEPTIONS),
    before_sleep=before_sleep_log(logger, logging.WARNING),
)
async def pull_with_retry(source_id: int):
    """带重试的数据拉取"""
    try:
        return await do_pull(source_id)
    except NonRetryableError:
        # 永久错误 — 不重试
        raise
    except Exception as e:
        # 未知错误 — 记录后标记为失败
        logger.error(f"数据拉取未知错误: source_id={source_id}, error={e}")
        raise
```

**重试流程图:**

```
首次尝试
    │
    ├── 成功 → 完成
    │
    └── 瞬态错误
         │
         等待 1 秒
         │
         第 2 次尝试
         │
         ├── 成功 → 完成
         │
         └── 瞬态错误
              │
              等待 4 秒
              │
              第 3 次尝试
              │
              ├── 成功 → 完成
              │
              └── 失败
                   │
                   标记批次为 failed
                   发出告警
```

### 6.3 永久错误处理

```python
# 伪代码: 永久错误处理

class NonRetryableError(Exception):
    """永久错误 — 不应重试"""
    pass

async def handle_non_retryable_error(source_id: int, batch_id: str, error: Exception):
    """处理永久错误:
    1. 标记数据源为 'error'
    2. 更新批次状态为 'failed'
    3. 记录详细错误信息
    4. 通知管理员 (可选)
    """
    logger.error(f"永久错误 source_id={source_id}: {error}")

    # 更新数据源状态
    await db.execute(
        update(DataSource)
        .where(DataSource.id == source_id)
        .values(status='error')
    )

    # 更新批次
    await BatchManager.complete_batch(
        batch_id=batch_id,
        status='failed',
        error_message=str(error),
    )

    # 告警
    await alert_manager.send(
        alert_type='source_error',
        severity='critical',
        message=f"数据源 #{source_id} 已标记为 error: {error}",
    )
```

### 6.4 毒消息处理 (Poison Message)

```python
# 伪代码: 毒消息处理

class PoisonMessageHandler:
    """处理解析失败的消息 (毒消息)"""

    def __init__(self, max_retries_per_record: int = 3):
        self.max_retries = max_retries_per_record
        self.dead_letter_queue: list[dict] = []

    async def handle_parse_failure(
        self,
        raw_data: str,
        source_id: int,
        batch_id: str,
        error: str,
        record_id: str = None,
    ):
        """处理单条解析失败的消息"""
        # 记录到 parse_errors 表
        await db.execute(
            insert(parse_errors).values(
                source_id=source_id,
                batch_id=batch_id,
                raw_data=raw_data,
                error_type='parse_error',
                error_message=error,
            )
        )

        # 更新批次错误计数
        await BatchManager.update_progress(batch_id, success=0, errors=1)

    async def send_to_dead_letter(
        self,
        record: dict,
        reason: str,
    ):
        """发送至死信队列 (Redis List)"""
        dead_letter = {
            'record': record,
            'reason': reason,
            'failed_at': datetime.utcnow().isoformat(),
            'retry_count': record.get('_retry_count', 0) + 1,
        }
        await redis.lpush('dead_letter_queue', json.dumps(dead_letter))

    async def retry_dead_letter(self):
        """重试死信队列中的消息"""
        while True:
            dead_letter_raw = await redis.rpop('dead_letter_queue')
            if not dead_letter_raw:
                break
            dead_letter = json.loads(dead_letter_raw)

            if dead_letter['retry_count'] >= self.max_retries:
                # 超过最大重试次数，永久放弃
                logger.warning(f"毒消息已放弃 (超过 {self.max_retries} 次重试): {dead_letter}")
                continue

            # 重新入解析队列
            await parse_and_store.delay(
                source_id=dead_letter['record']['source_id'],
                log_type=dead_letter['record']['log_type'],
                raw_data=dead_letter['record']['raw_data'],
                batch_id=dead_letter['record']['batch_id'],
                _retry_count=dead_letter['retry_count'],
            )
```

### 6.5 死信队列 (Dead Letter Queue)

```
                      ┌─────────────────────────┐
                      │    Parsing Worker       │
                      │    (消费 ingestion)      │
                      └────────────┬────────────┘
                                   │
                       ┌───────────┴───────────┐
                       │    解析成功/失败?       │
                       └───────────┬───────────┘
                                   │
              ┌────────────────────┼────────────────────┐
              │ 成功               │ 失败 (永久)         │
              ▼                    ▼                     │
     ┌───────────────┐   ┌────────────────┐            │
     │ 写入 log_entry │   │ dead_letter    │            │
     │ 更新计数器      │   │ queue (Redis)  │            │
     └───────────────┘   └───────┬────────┘            │
                                 │                      │
                                 │ 定时/手动重试         │
                                 ▼                      │
                       ┌────────────────┐               │
                       │ 重新入队解析    │───────────────┘
                       │ (最多 3 次)    │
                       └────────────────┘
```

**死信队列 Redis 数据结构:**

```
# List 类型
Key: dead_letter_queue
Value: JSON 字符串

{
  "source_id": 1,
  "batch_id": "abc-123",
  "log_type": "ssai_request",
  "raw_data": "malformed log line...",
  "error": "字段数不足: 期望 >=7, 实际 3",
  "failed_at": "2026-05-28T10:05:00Z",
  "retry_count": 1
}
```

---

## 7. 性能设计

### 7.1 批大小调优 (Batch Size Tuning)

批大小是管道性能的关键参数。过小导致频繁 I/O，过大导致内存压力和延迟。

```python
# 伪代码: 动态批大小调整

BATCH_SIZE_CONFIG = {
    'default': 5000,
    'min': 1000,
    'max': 50000,
    'memory_target_mb': 256,  # 单批目标内存使用
}

class BatchSizeOptimizer:
    """根据历史表现动态调整批大小"""

    def __init__(self):
        self.history: dict[int, list[dict]] = {}  # source_id → [metrics]

    def recommend(self, source_id: int, source_type: str) -> int:
        """根据历史数据推荐批大小"""
        history = self.history.get(source_id, [])
        if not history:
            return BATCH_SIZE_CONFIG['default']

        # 取最近 5 次批次的平均吞吐量
        recent = history[-5:]
        avg_throughput = sum(h['throughput'] for h in recent) / len(recent)

        # 如果吞吐量高，尝试增大批大小
        if avg_throughput > 10000 and len(recent) >= 3:
            return min(
                history[-1]['batch_size'] * 1.5,
                BATCH_SIZE_CONFIG['max']
            )
        elif avg_throughput < 1000:
            return max(
                history[-1]['batch_size'] * 0.8,
                BATCH_SIZE_CONFIG['min']
            )
        return history[-1]['batch_size']
```

**批大小推荐值:**

| 场景 | 推荐批大小 | 说明 |
|------|-----------|------|
| MySQL 源 — 行较小 (< 1KB) | 10,000 | 网络开销小，批处理优势明显 |
| MySQL 源 — 行较大 (> 10KB) | 1,000 | 避免大数据量传输内存压力 |
| CSV 文件 — 标准 | 5,000 | 默认值 |
| JSON 文件 — 大对象 | 500 | 每条 JSON 体积大 |
| 日志文本 — 行小 | 10,000 | 行级解析快 |
| 首次全量刷新 | 1,000 | 保护源库，逐步提高 |

### 7.2 并行接入

#### 7.2.1 Celery Worker 并发模型

```
                    ┌──────────────────────────┐
                    │     Redis (Broker)        │
                    │  ingestion queue          │
                    │  [task1] [task2] [task3]  │
                    └──────────┬───────────────┘
                               │
              ┌────────────────┼────────────────┐
              │                │                │
        ┌─────▼─────┐   ┌─────▼─────┐   ┌─────▼─────┐
        │ Worker 1  │   │ Worker 2  │   │ Worker N  │
        │ (并发 4)   │   │ (并发 4)   │   │ (并发 4)   │
        └─────┬─────┘   └─────┬─────┘   └─────┬─────┘
              │                │                │
        ┌─────▼─────┐   ┌─────▼─────┐   ┌─────▼─────┐
        │ MySQL 源A │   │ MySQL 源B │   │ 文件源 C   │
        └───────────┘   └───────────┘   └───────────┘
```

```bash
# 启动命令 (示例)
celery -A app.tasks.celery_app worker \
  --queues=ingestion \
  --concurrency=4 \
  --max-tasks-per-child=100 \
  --prefetch-multiplier=1
```

**Worker 配置建议:**

| 队列 | 并发数 | 说明 |
|------|--------|------|
| `ingestion` | 4-8 | I/O 密集型，较高的并发 |
| `parsing` | 4-8 | CPU 密集型 (正则解析)，并发不宜过高 |
| `analysis` | 2-4 | CPU+内存密集型 (Pandas 计算) |
| `export` | 1-2 | I/O 密集型 (文件生成) |

#### 7.2.2 任务隔离

不同数据源的接入任务天然隔离:

- **按数据源分片**: 一个 `pull_mysql_logs` 任务只处理一个数据源
- **按队列分离**: ingestion 和 parsing 在不同队列，避免一个阶段阻塞另一阶段
- **互不干扰**: 一个数据源的失败不影响其他数据源

### 7.3 速率限制 (Rate Limiting)

保护源数据库免受过载:

```python
# 伪代码: 速率限制

from asyncio import Semaphore
from datetime import datetime, timedelta

class RateLimiter:
    """滑动窗口速率限制器"""

    def __init__(self, max_qps: int = 1000):
        self.max_qps = max_qps
        self.window_size = 1.0  # 1 秒窗口
        self.windows: dict[str, list[float]] = {}  # source_id → [timestamp]

    async def acquire(self, source_id: str):
        """获取许可，如果超限则等待"""
        now = time.monotonic()
        window = self.windows.setdefault(source_id, [])

        # 清理过期记录
        cutoff = now - self.window_size
        while window and window[0] < cutoff:
            window.pop(0)

        if len(window) >= self.max_qps:
            # 超限，计算需要等待的时间
            wait_time = window[0] + self.window_size - now
            if wait_time > 0:
                await asyncio.sleep(wait_time)
                return await self.acquire(source_id)

        window.append(now)
        return True


class PerSourceRateLimiter:
    """每个数据源的速率限制器"""

    _limiters: dict[int, RateLimiter] = {}

    @classmethod
    def get(cls, source_id: int, max_qps: int = 1000) -> RateLimiter:
        if source_id not in cls._limiters:
            cls._limiters[source_id] = RateLimiter(max_qps)
        return cls._limiters[source_id]
```

### 7.4 批量写入策略 (Bulk Insert)

采用 **批次累积 + 批量提交** 减少数据库写入次数:

```python
# 伪代码: 批量写入

import asyncio
from sqlalchemy import insert

class BulkInsertWriter:
    """批量写入器 — 累积到阈值后统一写入"""

    def __init__(self, session, batch_size: int = 5000, flush_interval_sec: int = 5):
        self.session = session
        self.batch_size = batch_size
        self.flush_interval = flush_interval_sec
        self.buffer: list[dict] = []
        self._last_flush = time.monotonic()
        self._lock = asyncio.Lock()

    async def add(self, entry_dict: dict):
        """添加一条记录到缓冲区"""
        async with self._lock:
            self.buffer.append(entry_dict)
            if len(self.buffer) >= self.batch_size:
                await self._flush()
            elif time.monotonic() - self._last_flush >= self.flush_interval:
                await self._flush()

    async def _flush(self):
        """将缓冲区的数据批量写入数据库"""
        if not self.buffer:
            return

        batch = self.buffer
        self.buffer = []
        self._last_flush = time.monotonic()

        try:
            # 批量插入 (一次 INSERT 多条)
            stmt = insert(LogEntry.__table__).values(batch)
            await self.session.execute(stmt)
            await self.session.commit()
            logger.debug(f"批量写入 {len(batch)} 条成功")
        except Exception as e:
            await self.session.rollback()
            logger.error(f"批量写入失败 ({len(batch)} 条): {e}")
            # 降级: 逐条写入以隔离错误行
            await self._flush_fallback(batch)
            raise

    async def _flush_fallback(self, batch: list[dict]):
        """降级: 逐条写入"""
        success = 0
        errors = 0
        for entry in batch:
            try:
                stmt = insert(LogEntry.__table__).values(entry)
                await self.session.execute(stmt)
                success += 1
            except Exception:
                errors += 1
        await self.session.commit()
        logger.warning(f"逐条写入完成: success={success}, errors={errors}")

    async def flush_all(self):
        """强制刷新所有剩余数据 (结束时调用)"""
        async with self._lock:
            await self._flush()
```

**批量写入性能对比 (参考数据):**

| 方式 | 10,000 条耗时 | 说明 |
|------|--------------|------|
| 逐条 INSERT | ~15-30 秒 | 每条一次网络往返 |
| 批量 INSERT (5000条/批) | ~0.5-1 秒 | 大幅减少网络开销 |
| `LOAD DATA LOCAL INFILE` | ~0.1-0.3 秒 | 最快方式，但限制较多 |

默认采用 **批量 INSERT** 方式平衡灵活性与性能。

### 7.5 端到端性能模型

```
假设:
- 单条日志平均大小: 2KB (raw_data + parsed_data)
- MySQL 源数据库: 1000 QPS 可承受
- 目标平台 MySQL: 5000 rows/batch insert

管道阶段延迟分析:

MySQL 拉取:
  查询: 1000 rows / 0.5s (索引覆盖)
  传输: 1000 rows * 2KB / 100MBps ≈ 0.02s
  每批合计: ~0.52s
  吞吐: ~2000 rows/s (单 Worker)

解析:
  单条解析: ~0.5ms (正则匹配 + JSON 组装)
  每批 5000 条: ~2.5s
  吞吐: ~2000 rows/s (单 Worker)

写入:
  批量 INSERT 5000 条: ~0.3s
  吞吐: ~16000 rows/s

整体管道吞吐瓶颈通常在 MySQL 源读取端:
  单 Worker: ~2000 rows/s
  4 个 Worker 并行: ~8000 rows/s
  每天可处理: ~6.9 亿行
```

---

## 8. 关键决策记录 (ADR)

### ADR-PL-001: 采集与解析分离为独立 Worker

- **上下文**: 数据管道需要处理 MySQL 源和文件源两种不同类型的采集，且需要灵活的解析能力
- **决策**: 将采集 (ingestion) 和解析 (parsing) 设计为两个独立的 Celery 任务，运行在不同的 Worker 队列中
- **理由**:
  - 关注点分离: 采集 Worker 专注于网络 I/O 和数据传输；解析 Worker 专注于 CPU 密集的正则匹配和 JSON 处理
  - 独立扩缩容: 可以根据负载特性独立调整两个队列的 Worker 数
  - 错误隔离: 采集阶段的错误 (连接失败) 不阻塞解析阶段
  - 可重试: 解析失败的消息可以重新入队，不需要重新采集
- **替代方案**: 采集后同步解析 (Worker 内完成所有工作) — 资源争用、不易扩展
- **影响**: 增加了消息中间件的流转延迟，但通过批量发送可抵消

### ADR-PL-002: 使用游标分页而非 OFFSET 分页

- **上下文**: MySQL 数据源拉取需要高效的分页机制，处理大规模数据集
- **决策**: 采用游标分页 (keyset pagination) 基于 `incremental_key` 字段定位
- **理由**:
  - OFFSET 在大偏移量时性能急剧下降 (需要扫描和丢弃前 N 行)
  - 游标分页利用索引直接定位，性能稳定 O(log N)
  - 天然支持增量同步 (记住上次位置即可)
  - 避免 OFFSET 在并发写入时导致的数据重复/遗漏
- **替代方案**: OFFSET 分页 (简单但性能差)；基于时间窗口的切片 (适合时间戳但非通用)
- **影响**: 需要数据源表有合适的索引 (incremental_key 上必须有索引)

### ADR-PL-003: 采用解析器注册表模式

- **上下文**: 平台需要支持多种日志格式 (SSAI 请求、展示、错误等)，且未来可能增加新的日志类型
- **决策**: 使用策略模式 + 装饰器注册的解析器注册表
- **理由**:
  - 开闭原则: 新增日志类型只需添加新 Parser 类 + `@register_parser` 装饰器，无需修改核心代码
  - 单一职责: 每个 Parser 只负责一种格式的解析逻辑
  - 可测试: Parser 类独立，易于单元测试
  - 运行时发现: 系统启动时自动扫描和注册所有 Parser
- **替代方案**: 大型 if-else/switch 分发 (维护困难)；配置文件定义解析规则 (灵活性受限)
- **影响**: 额外的抽象层，但对可扩展性的收益远大于成本

### ADR-PL-004: 批量写入 + 逐条降级策略

- **上下文**: 日志写入量大，需要高吞吐写入，同时要保证单条错误不影响整体
- **决策**: 默认批量 INSERT 写入，失败时降级为逐条写入
- **理由**:
  - 批量写入性能远超逐条 (减少 95%+ 的网络往返)
  - 降级机制确保数据不丢失: 批量失败后逐条写入，出错行记录到 parse_errors
  - 批量大小可配置，适应不同数据特征
- **替代方案**: 始终逐条写入 (性能差)；使用 `LOAD DATA INFILE` (快但不够灵活)
- **影响**: 略微增加代码复杂度，但对系统稳定性和性能至关重要

### ADR-PL-005: 增量同步使用乐观锁 + version 字段

- **上下文**: 并发同步场景下可能出现 `last_sync_value` 的竞态条件
- **决策**: 使用 `version` 乐观锁字段控制同步追踪的并发写入
- **理由**:
  - 避免使用分布式锁 (增加复杂度和延迟)
  - 同步冲突概率低 (按数据源间隔执行)
  - 冲突时立即重试，从当前实际值继续
- **替代方案**: `SELECT ... FOR UPDATE` (行锁，影响并发)；分布式锁 (Redis Redlock，复杂度高)
- **影响**: 需要在同步冲突时增加一次额外读取 + 重试

### ADR-PL-006: 毒消息与死信队列分离处理

- **上下文**: 数据来源多样，不可避免会产生格式异常、编码错误等问题数据
- **决策**: 毒消息 (解析失败) 记录到 `parse_errors` 表，永久失败进入死信队列 (Redis List)
- **理由**:
  - 毒消息不应阻塞正常数据处理 (跳过并继续)
  - 死信队列保存重试多次后仍失败的消息，供人工审查
  - `parse_errors` 表保留完整错误上下文，可追溯和重放
- **替代方案**: 直接丢弃问题数据 (不可恢复)；无限重试 (浪费资源，阻塞管道)
- **影响**: 增加存储开销，但提供了数据完整性和可排查性

### ADR-PL-007: 文件接入优先使用定时扫描而非实时 Watch

- **上下文**: 需要监控文件目录并自动接入新文件
- **决策**: 采用定时扫描 + Celery 周期性任务作为主要机制，Watchdog 事件驱动作为可选增强
- **理由**:
  - 定时扫描更简单可靠 (无需常驻进程)
  - 天然支持批量处理
  - `min_file_age_sec` 确保文件写入完毕再处理
  - 避免 Watchdog 事件丢失或重复触发的复杂处理
- **替代方案**: Watchdog 事件驱动 (实时性好，但有文件写入不完整风险，进程重启后事件丢失)
- **影响**: 文件接入有分钟级延迟 (取决于扫描间隔)，对实时性要求不高的场景可接受

---

> **文档结束** — 本文档应与 [architecture.md](architecture.md)、[database-schema.md](database-schema.md)、[api-spec.md](api-spec.md) 配合阅读，构成完整的 SSAI 数据分析平台技术规范。
