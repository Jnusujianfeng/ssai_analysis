"""Report generation and export service.

Generates reports in PDF (via WeasyPrint/Jinja2), Excel (via openpyxl),
and CSV formats using analysis engine data.
"""

import io
import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd
from jinja2 import Environment, FileSystemLoader

from app.core.config import settings
from app.models.report import Report

logger = logging.getLogger(__name__)

# Load Jinja2 templates
TEMPLATE_DIR = Path(settings.data_dir).parent / "reports" / "templates"
if TEMPLATE_DIR.exists():
    jinja_env = Environment(loader=FileSystemLoader(str(TEMPLATE_DIR)))
else:
    jinja_env = None

EXPORT_DIR = Path(settings.export_dir)


class ReportService:
    """Generate and export reports in various formats."""

    # ------------------------------------------------------------------
    # Template adapters
    # ------------------------------------------------------------------

    @staticmethod
    def adapt_summary(analysis_result: dict) -> dict:
        """Convert analysis result to summary template format."""
        series = analysis_result.get("series", [])
        summary = analysis_result.get("summary", {})
        columns = list(summary.keys()) if summary else []
        rows = []
        for item in series:
            row = {}
            row.update(item.get("dimensions", {}))
            row.update(item.get("metrics", {}))
            rows.append(row)
            if not columns:
                columns = list(row.keys())
        return {
            "summary_cards": [{"label": k, "value": v} for k, v in summary.items()],
            "table": {"columns": columns, "rows": rows},
        }

    @staticmethod
    def adapt_trend(analysis_result: dict) -> dict:
        """Convert analysis result to trend template format."""
        series = analysis_result.get("series", [])
        return {
            "labels": [s.get("dimensions", {}).get("time", "") for s in series],
            "datasets": [
                {
                    "name": k,
                    "data": [s.get("metrics", {}).get(k, 0) for s in series],
                }
                for k in (analysis_result.get("summary", {}).keys())
            ],
        }

    # ------------------------------------------------------------------
    # Export methods
    # ------------------------------------------------------------------

    async def generate_from_engine(
        self,
        report: Report,
        analysis_data: dict,
        template_id: Optional[str] = None,
    ) -> dict:
        """Generate report from analysis result data.

        Returns paths to generated files keyed by format.
        """
        tid = template_id or report.template or "summary"
        adapted = self._adapt(tid, analysis_data)

        report_dir = EXPORT_DIR / f"report_{report.id}"
        report_dir.mkdir(parents=True, exist_ok=True)

        results = {}

        # Generate all formats
        pdf_path = await self.generate_pdf(report.id, adapted, tid)
        if pdf_path:
            results["pdf"] = pdf_path

        excel_path = await self.generate_excel(report.id, adapted)
        if excel_path:
            results["excel"] = excel_path

        csv_path = await self.generate_csv(report.id, adapted)
        if csv_path:
            results["csv"] = csv_path

        return results

    async def generate_pdf(self, report_id: int, data: dict, template_id: str = "summary") -> Optional[str]:
        """Generate PDF report from template and data."""
        try:
            from weasyprint import HTML

            html_content = self._render_html(template_id, data)
            if not html_content:
                logger.warning("No HTML template for %s, generating basic HTML", template_id)
                html_content = self._basic_html(data)

            report_dir = EXPORT_DIR / f"report_{report_id}"
            report_dir.mkdir(parents=True, exist_ok=True)
            output_path = report_dir / f"report_{report_id}_{datetime.now():%Y%m%d_%H%M%S}.pdf"

            HTML(string=html_content).write_pdf(str(output_path))
            logger.info("PDF generated: %s", output_path)
            return str(output_path)
        except ImportError:
            logger.warning("WeasyPrint not installed, falling back to basic HTML")
            return await self._fallback_pdf(report_id, data)
        except Exception as e:
            logger.error("PDF generation failed: %s", e)
            return None

    async def generate_excel(self, report_id: int, data: dict) -> Optional[str]:
        """Generate Excel report with multiple sheets."""
        try:
            report_dir = EXPORT_DIR / f"report_{report_id}"
            report_dir.mkdir(parents=True, exist_ok=True)
            output_path = report_dir / f"report_{report_id}_{datetime.now():%Y%m%d_%H%M%S}.xlsx"

            with pd.ExcelWriter(str(output_path), engine="openpyxl") as writer:
                # Sheet 1: Summary
                if "summary_cards" in data:
                    summary_df = pd.DataFrame(data["summary_cards"])
                    summary_df.to_excel(writer, sheet_name="Summary", index=False)

                # Sheet 2: Data table
                table = data.get("table", {})
                if table and table.get("rows"):
                    df = pd.DataFrame(table["rows"])
                    df.to_excel(writer, sheet_name="Data", index=False)

                # Sheet 3: Trend data
                if "labels" in data:
                    trend_rows = []
                    for i, label in enumerate(data.get("labels", [])):
                        row = {"time": label}
                        for ds in data.get("datasets", []):
                            if i < len(ds.get("data", [])):
                                row[ds["name"]] = ds["data"][i]
                        trend_rows.append(row)
                    if trend_rows:
                        trend_df = pd.DataFrame(trend_rows)
                        trend_df.to_excel(writer, sheet_name="Trend", index=False)

            logger.info("Excel generated: %s", output_path)
            return str(output_path)
        except Exception as e:
            logger.error("Excel generation failed: %s", e)
            return None

    async def generate_csv(self, report_id: int, data: dict) -> Optional[str]:
        """Generate CSV report."""
        try:
            report_dir = EXPORT_DIR / f"report_{report_id}"
            report_dir.mkdir(parents=True, exist_ok=True)
            output_path = report_dir / f"report_{report_id}_{datetime.now():%Y%m%d_%H%M%S}.csv"

            # Use table data or summary
            table = data.get("table", {})
            if table and table.get("rows"):
                df = pd.DataFrame(table["rows"])
            elif "summary_cards" in data:
                df = pd.DataFrame(data["summary_cards"])
            elif "labels" in data:
                rows = []
                for i, label in enumerate(data.get("labels", [])):
                    row = {"time": label}
                    for ds in data.get("datasets", []):
                        if i < len(ds.get("data", [])):
                            row[ds["name"]] = ds["data"][i]
                    rows.append(row)
                df = pd.DataFrame(rows)
            else:
                df = pd.DataFrame()

            if not df.empty:
                df.to_csv(str(output_path), index=False, encoding="utf-8-sig")
                logger.info("CSV generated: %s", output_path)
                return str(output_path)
            return None
        except Exception as e:
            logger.error("CSV generation failed: %s", e)
            return None

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _adapt(self, template_id: str, analysis_result: dict) -> dict:
        """Route to the correct adapter based on template ID."""
        if template_id == "trend":
            return self.adapt_trend(analysis_result)
        return self.adapt_summary(analysis_result)

    def _render_html(self, template_id: str, data: dict) -> Optional[str]:
        """Render a Jinja2 HTML template with data."""
        if not jinja_env:
            return None
        try:
            template = jinja_env.get_template(f"{template_id}.html")
            return template.render(**data)
        except Exception:
            try:
                template = jinja_env.get_template("default_report.html")
                return template.render(data=data)
            except Exception:
                return None

    def _basic_html(self, data: dict) -> str:
        """Generate a basic HTML representation of the data."""
        parts = ["<html><head><meta charset='utf-8'><title>Report</title></head><body>"]
        parts.append("<h1>SSAI Analysis Report</h1>")
        parts.append(f"<p>Generated: {datetime.now().isoformat()}</p>")

        if "summary_cards" in data:
            parts.append("<h2>Summary</h2><table border='1'>")
            for card in data["summary_cards"]:
                parts.append(f"<tr><td>{card.get('label', '')}</td><td>{card.get('value', '')}</td></tr>")
            parts.append("</table>")

        table = data.get("table", {})
        if table and table.get("rows"):
            parts.append("<h2>Data</h2><table border='1'><tr>")
            for col in table.get("columns", []):
                parts.append(f"<th>{col}</th>")
            parts.append("</tr>")
            for row in table["rows"]:
                parts.append("<tr>")
                for col in table.get("columns", []):
                    parts.append(f"<td>{row.get(col, '')}</td>")
                parts.append("</tr>")
            parts.append("</table>")

        parts.append("</body></html>")
        return "\n".join(parts)

    async def _fallback_pdf(self, report_id: int, data: dict) -> Optional[str]:
        """Fallback PDF generation using basic HTML."""
        try:
            from weasyprint import HTML
            html = self._basic_html(data)
            report_dir = EXPORT_DIR / f"report_{report_id}"
            report_dir.mkdir(parents=True, exist_ok=True)
            output_path = report_dir / f"report_{report_id}_{datetime.now():%Y%m%d_%H%M%S}_fallback.pdf"
            HTML(string=html).write_pdf(str(output_path))
            return str(output_path)
        except Exception as e:
            logger.error("Fallback PDF also failed: %s", e)
            return None

    async def get_file_size(self, file_path: str) -> Optional[int]:
        """Get file size in bytes."""
        try:
            return os.path.getsize(file_path)
        except Exception:
            return None
