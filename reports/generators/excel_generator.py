"""Excel report generator with multiple sheets."""

from pathlib import Path
from datetime import datetime

import pandas as pd

from app.core.config import settings


class ExcelReportGenerator:
    """Generate multi-sheet Excel reports."""

    def generate(self, title: str, sheets: dict[str, pd.DataFrame]) -> str:
        """Generate an Excel file with multiple sheets.

        Args:
            title: Report title (used as filename)
            sheets: Dict of sheet_name -> DataFrame

        Returns:
            File path of generated Excel file
        """
        filename = f"{title}_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
        output_path = Path(settings.export_dir) / filename

        with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
            for sheet_name, df in sheets.items():
                df.to_excel(writer, sheet_name=sheet_name[:31], index=False)

        return str(output_path)
