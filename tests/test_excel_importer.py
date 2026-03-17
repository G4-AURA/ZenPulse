from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
from django.test import SimpleTestCase

from apps.integrations.excel.importer import ExcelImporter


class ExcelImporterTests(SimpleTestCase):
    def test_normalize_rows_success(self):
        with TemporaryDirectory() as tmp_dir:
            file_path = Path(tmp_dir) / "data.xlsx"
            df = pd.DataFrame(
                [
                    {
                        "Task ID": "101",
                        "Task Name": "Task A",
                        "Responsible": "alice",
                        "Date Assigned": "2026-03-01",
                        "Deadline": "2026-03-10",
                        "Start Date": "2026-03-02",
                        "End Date": "2026-03-09",
                        "Estimated Time (h)": 5,
                        "Actual Time (h)": 6,
                        "Status": "Done",
                        "Delay (days)": 1,
                        "Delayed?": "Yes",
                        "Notes": "note",
                    }
                ]
            )
            df.to_excel(file_path, index=False)

            rows, warnings = ExcelImporter(str(file_path)).normalize_rows()

            self.assertEqual(len(rows), 1)
            self.assertEqual(len(warnings), 0)
            self.assertEqual(rows[0].task_id, "101")
