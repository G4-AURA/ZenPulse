from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd


REQUIRED_COLUMNS = [
    "Task ID",
    "Task Name",
    "Responsible",
    "Date Assigned",
    "Deadline",
    "Start Date",
    "End Date",
    "Estimated Time (h)",
    "Actual Time (h)",
    "Status",
    "Delay (days)",
    "Delayed?",
    "Notes",
]


@dataclass
class ExcelRow:
    task_id: str
    task_name: str
    responsible: str
    date_assigned: date | None
    deadline: date | None
    start_date: date | None
    end_date: date | None
    estimated_time_h: Decimal | None
    actual_time_h: Decimal | None
    status: str
    delay_days: int | None
    delayed_flag: bool | None
    notes: str


class ExcelImportError(Exception):
    pass


class ExcelImporter:
    def __init__(self, path: str) -> None:
        self.path = Path(path)

    def load_dataframe(self) -> pd.DataFrame:
        if not self.path.exists():
            raise ExcelImportError(f"Excel file not found: {self.path}")

        df = pd.read_excel(self.path)
        missing = [column for column in REQUIRED_COLUMNS if column not in df.columns]
        if missing:
            raise ExcelImportError(f"Missing required Excel columns: {', '.join(missing)}")
        return df

    def normalize_rows(self) -> tuple[list[ExcelRow], list[dict[str, Any]]]:
        df = self.load_dataframe()
        rows: list[ExcelRow] = []
        warnings: list[dict[str, Any]] = []

        for idx, raw in df.iterrows():
            try:
                rows.append(
                    ExcelRow(
                        task_id=self._to_text(raw.get("Task ID")),
                        task_name=self._to_text(raw.get("Task Name")),
                        responsible=self._to_text(raw.get("Responsible")),
                        date_assigned=self._to_date(raw.get("Date Assigned")),
                        deadline=self._to_date(raw.get("Deadline")),
                        start_date=self._to_date(raw.get("Start Date")),
                        end_date=self._to_date(raw.get("End Date")),
                        estimated_time_h=self._to_decimal(raw.get("Estimated Time (h)")),
                        actual_time_h=self._to_decimal(raw.get("Actual Time (h)")),
                        status=self._to_text(raw.get("Status")),
                        delay_days=self._to_int(raw.get("Delay (days)")),
                        delayed_flag=self._to_bool(raw.get("Delayed?")),
                        notes=self._to_text(raw.get("Notes")),
                    )
                )
            except Exception as exc:  # pragma: no cover - defensive path
                warnings.append({"row_index": idx, "warning": str(exc), "raw": raw.to_dict()})

        return rows, warnings

    @staticmethod
    def _to_text(value: Any) -> str:
        if pd.isna(value):
            return ""
        return str(value).strip()

    @staticmethod
    def _to_date(value: Any) -> date | None:
        if pd.isna(value) or value == "":
            return None
        timestamp = pd.to_datetime(value, errors="coerce")
        if pd.isna(timestamp):
            return None
        return timestamp.date()

    @staticmethod
    def _to_decimal(value: Any) -> Decimal | None:
        if pd.isna(value) or value == "":
            return None
        return Decimal(str(value))

    @staticmethod
    def _to_int(value: Any) -> int | None:
        if pd.isna(value) or value == "":
            return None
        return int(value)

    @staticmethod
    def _to_bool(value: Any) -> bool | None:
        if pd.isna(value) or value == "":
            return None
        raw = str(value).strip().lower()
        if raw in {"true", "1", "yes", "y", "si", "sí"}:
            return True
        if raw in {"false", "0", "no", "n"}:
            return False
        return None
