"""File log ingestion pipeline.

Supports CSV, JSON, JSONL, Parquet, Excel, and plain-text log files.
Provides streaming/line-by-line parsing, format detection via extension
and content sniffing, directory scanning, and auto-ingestion.
"""

import csv
import json
import logging
import os
import re
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Generator, Optional

import pandas as pd

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Format detection
# ---------------------------------------------------------------------------

EXTENSION_MAP = {
    ".csv": "csv",
    ".tsv": "csv",
    ".json": "json",
    ".jsonl": "jsonl",
    ".ndjson": "jsonl",
    ".log": "plain",
    ".txt": "plain",
    ".parquet": "parquet",
    ".xlsx": "excel",
}


def detect_format(file_path: str, content_sample: str | None = None) -> str:
    """Detect file format by extension then optionally by content sniffing.

    Returns one of: csv, json, jsonl, plain, parquet, excel
    """
    ext = Path(file_path).suffix.lower()
    fmt = EXTENSION_MAP.get(ext, "plain")

    # Content-based override for ambiguous extensions
    if fmt == "plain" and content_sample:
        sample = content_sample.strip()
        if sample.startswith("{"):
            return "jsonl"
        if sample.startswith("["):
            return "json"
        if "|" in sample[:200] or "," in sample[:200]:
            # Could be delimiter-separated
            pass

    return fmt


# ---------------------------------------------------------------------------
# Abstract stream parser
# ---------------------------------------------------------------------------

class StreamParser(ABC):
    """Base class for streaming file parsers."""

    @abstractmethod
    def parse(self, file_path: str, batch_size: int = 5000) -> Generator[list[dict], None, None]:
        """Yield batches of parsed row-dicts."""
        ...


class CSVParser(StreamParser):
    """Streaming CSV parser."""

    def __init__(self, delimiter: str = ",", encoding: str = "utf-8"):
        self.delimiter = delimiter
        self.encoding = encoding

    def parse(self, file_path: str, batch_size: int = 5000) -> Generator[list[dict], None, None]:
        buffer: list[dict] = []
        with open(file_path, "r", encoding=self.encoding) as f:
            reader = csv.DictReader(f, delimiter=self.delimiter)
            for row in reader:
                # Strip whitespace from keys and values
                cleaned = {k.strip(): v.strip() if isinstance(v, str) else v for k, v in row.items()}
                buffer.append(cleaned)
                if len(buffer) >= batch_size:
                    yield buffer
                    buffer.clear()
        if buffer:
            yield buffer


class JSONParser(StreamParser):
    """Parser for JSON array files (streaming via ijson)."""

    def __init__(self):
        try:
            import ijson
            self.ijson = ijson
        except ImportError:
            self.ijson = None

    def parse(self, file_path: str, batch_size: int = 5000) -> Generator[list[dict], None, None]:
        if self.ijson:
            yield from self._parse_streaming(file_path, batch_size)
        else:
            # Fallback: load entire file (risk of OOM on large files)
            logger.warning("ijson not available, loading full JSON array into memory.")
            yield from self._parse_in_memory(file_path, batch_size)

    def _parse_streaming(self, file_path: str, batch_size: int) -> Generator[list[dict], None, None]:
        buffer: list[dict] = []
        with open(file_path, "rb") as f:
            parser = self.ijson.parse(f)
            current: dict | None = None
            key: str | None = None
            for prefix, event, value in parser:
                if prefix == "item" and event == "start_map":
                    current = {}
                elif current is not None and event == "map_key":
                    key = value
                elif current is not None and event in ("string", "number", "boolean", "null"):
                    if key:
                        current[key] = value
                        key = None
                elif prefix == "item" and event == "end_map":
                    if current:
                        buffer.append(current)
                        current = None
                    if len(buffer) >= batch_size:
                        yield buffer
                        buffer.clear()
        if buffer:
            yield buffer

    def _parse_in_memory(self, file_path: str, batch_size: int) -> Generator[list[dict], None, None]:
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            for i in range(0, len(data), batch_size):
                yield data[i : i + batch_size]


class JSONLParser(StreamParser):
    """Line-delimited JSON parser."""

    def parse(self, file_path: str, batch_size: int = 5000) -> Generator[list[dict], None, None]:
        buffer: list[dict] = []
        with open(file_path, "r", encoding="utf-8") as f:
            for line_num, line in enumerate(f, start=1):
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                    buffer.append(record)
                except json.JSONDecodeError as e:
                    logger.warning("JSON parse error at %s line %d: %s", file_path, line_num, e)
                    continue
                if len(buffer) >= batch_size:
                    yield buffer
                    buffer.clear()
        if buffer:
            yield buffer


class PlainTextParser(StreamParser):
    """Plain text log parser with optional regex pattern."""

    def __init__(self, regex_pattern: str | None = None, delimiter: str = "|"):
        self.regex_pattern = regex_pattern
        self.delimiter = delimiter

    def parse(self, file_path: str, batch_size: int = 5000) -> Generator[list[dict], None, None]:
        buffer: list[dict] = []
        pattern = re.compile(self.regex_pattern) if self.regex_pattern else None

        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            for line_num, line in enumerate(f, start=1):
                line = line.strip()
                if not line:
                    continue

                if pattern:
                    match = pattern.match(line)
                    if match:
                        buffer.append(match.groupdict())
                    else:
                        buffer.append({"raw_line": line, "_line_num": line_num})
                else:
                    # Fall back to delimiter split
                    parts = [p.strip() for p in line.split(self.delimiter)]
                    buffer.append({
                        "raw_line": line,
                        "fields": parts,
                        "field_count": len(parts),
                        "_line_num": line_num,
                    })

                if len(buffer) >= batch_size:
                    yield buffer
                    buffer.clear()
        if buffer:
            yield buffer


class ParquetParser(StreamParser):
    """Streaming Parquet parser using pyarrow."""

    def parse(self, file_path: str, batch_size: int = 5000) -> Generator[list[dict], None, None]:
        try:
            import pyarrow.parquet as pq
        except ImportError:
            raise RuntimeError("pyarrow is required to parse Parquet files.")

        pf = pq.ParquetFile(file_path)
        for batch in pf.iter_batches(batch_size=batch_size):
            yield batch.to_pandas().to_dict(orient="records")


class ExcelParser(StreamParser):
    """Excel parser (loads all sheets, first sheet by default)."""

    def parse(self, file_path: str, batch_size: int = 5000) -> Generator[list[dict], None, None]:
        df = pd.read_excel(file_path, engine="openpyxl")
        for i in range(0, len(df), batch_size):
            yield df.iloc[i : i + batch_size].to_dict(orient="records")


# ---------------------------------------------------------------------------
# Parser factory
# ---------------------------------------------------------------------------

PARSER_MAP: dict[str, type[StreamParser]] = {
    "csv": CSVParser,
    "json": JSONParser,
    "jsonl": JSONLParser,
    "plain": PlainTextParser,
    "parquet": ParquetParser,
    "excel": ExcelParser,
}


def get_parser(
    fmt: str,
    delimiter: str = ",",
    encoding: str = "utf-8",
    regex_pattern: str | None = None,
) -> StreamParser:
    """Get a stream parser instance for the given format."""
    cls = PARSER_MAP.get(fmt)
    if not cls:
        raise ValueError(f"Unsupported format: {fmt}. Supported: {list(PARSER_MAP.keys())}")

    if fmt == "csv":
        return CSVParser(delimiter=delimiter, encoding=encoding)
    if fmt == "plain":
        return PlainTextParser(regex_pattern=regex_pattern, delimiter=delimiter)
    return cls()


# ---------------------------------------------------------------------------
# File discovery
# ---------------------------------------------------------------------------

def discover_files(
    directory: str,
    pattern: str = "*",
    recursive: bool = True,
    ignore_patterns: list[str] | None = None,
    min_age_sec: int = 60,
    processed_hashes: set[str] | None = None,
) -> list[dict]:
    """Discover eligible log files in a directory.

    Returns list of dicts with keys: path, format, size, modified_at, file_hash
    """
    base = Path(directory)
    if not base.exists():
        logger.warning("Directory does not exist: %s", directory)
        return []

    ignore = ignore_patterns or []
    candidates: list[dict] = []
    globber = base.rglob(pattern) if recursive else base.glob(pattern)

    for fp in globber:
        if not fp.is_file():
            continue
        # Skip ignored patterns
        if any(fp.match(ig) for ig in ignore):
            continue
        # Skip files modified too recently
        age = time.time() - fp.stat().st_mtime
        if age < min_age_sec:
            continue

        fmt = detect_format(str(fp))
        file_hash = str(fp.stat().st_size) + "_" + str(int(fp.stat().st_mtime))

        if processed_hashes and file_hash in processed_hashes:
            continue

        candidates.append({
            "path": str(fp),
            "format": fmt,
            "size": fp.stat().st_size,
            "modified_at": fp.stat().st_mtime,
            "file_hash": file_hash,
        })

    candidates.sort(key=lambda c: c["modified_at"])
    return candidates


# ---------------------------------------------------------------------------
# File Pipeline (main class)
# ---------------------------------------------------------------------------

class FilePipeline:
    """Parse and import log files in various formats."""

    SUPPORTED_FORMATS = {".csv", ".json", ".jsonl", ".log", ".txt", ".parquet", ".xlsx", ".tsv"}

    def __init__(self):
        self._processed_hashes: set[str] = set()

    def parse_file(
        self,
        file_path: str,
        fmt: str | None = None,
        batch_size: int = 5000,
        delimiter: str = ",",
        encoding: str = "utf-8",
        regex_pattern: str | None = None,
    ) -> Generator[list[dict], None, None]:
        """Parse a file and yield batches of row-dicts."""
        if fmt is None:
            fmt = detect_format(file_path)
        parser = get_parser(fmt, delimiter=delimiter, encoding=encoding, regex_pattern=regex_pattern)
        yield from parser.parse(file_path, batch_size=batch_size)

    def parse_to_dataframe(
        self,
        file_path: str,
        fmt: str | None = None,
        **kwargs,
    ) -> pd.DataFrame:
        """Parse an entire file into a single DataFrame (small files only)."""
        rows: list[dict] = []
        for batch in self.parse_file(file_path, fmt=fmt, **kwargs):
            rows.extend(batch)
        return pd.DataFrame(rows)

    def discover_and_classify(
        self,
        directory: str,
        pattern: str = "*",
        recursive: bool = True,
        ignore_patterns: list[str] | None = None,
        min_age_sec: int = 60,
    ) -> list[dict]:
        """Discover files and auto-classify their format."""
        files = discover_files(
            directory=directory,
            pattern=pattern,
            recursive=recursive,
            ignore_patterns=ignore_patterns,
            min_age_sec=min_age_sec,
            processed_hashes=self._processed_hashes,
        )
        for f in files:
            self._processed_hashes.add(f["file_hash"])
        return files

    def reset_tracking(self):
        """Clear processed-file tracking (e.g. after a restart)."""
        self._processed_hashes.clear()
