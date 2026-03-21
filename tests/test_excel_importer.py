from io import StringIO

from django.core.management import call_command
from django.test import TestCase


class ImportExcelCommandTests(TestCase):
    def test_import_excel_is_deprecated(self):
        stderr = StringIO()
        call_command("import_excel", stderr=stderr)
        self.assertIn("no longer supported", stderr.getvalue().lower())
