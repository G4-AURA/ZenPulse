from dataclasses import asdict

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.analytics.services.snapshots import SnapshotService
from apps.core.json_utils import to_jsonable
from apps.integrations.excel.importer import ExcelImporter
from apps.sync.models import RawApiPayload, SyncRun
from apps.workitems.models import ExcelImportRow
from apps.workitems.services.merge import WorkItemMergeService


class Command(BaseCommand):
    help = "Import only Excel source and merge canonical Excel-owned fields."

    def handle(self, *args, **options):
        if not settings.EXCEL_MASTER_PATH:
            self.stderr.write(self.style.ERROR("EXCEL_MASTER_PATH is not configured."))
            return

        sync_run = SyncRun.objects.create(status=SyncRun.STATUS_RUNNING, started_at=timezone.now(), counts_json={})
        merge_service = WorkItemMergeService()
        importer = ExcelImporter(settings.EXCEL_MASTER_PATH)

        rows, warnings = importer.normalize_rows()
        for row in rows:
            payload = asdict(row)
            item = merge_service.merge_work_item(excel_data=payload)
            RawApiPayload.objects.create(
                sync_run=sync_run,
                source=RawApiPayload.SOURCE_EXCEL,
                endpoint_or_query_name="excel_row",
                external_id=str(payload.get("task_id") or ""),
                payload_json=to_jsonable(payload),
            )
            ExcelImportRow.objects.create(
                sync_run=sync_run,
                task_id_raw=str(payload.get("task_id") or ""),
                task_name_raw=str(payload.get("task_name") or ""),
                responsible_raw=str(payload.get("responsible") or ""),
                matched_work_item=item,
                import_status=ExcelImportRow.STATUS_MATCHED,
                normalized_payload_json=to_jsonable(payload),
            )

        for warning in warnings:
            RawApiPayload.objects.create(
                sync_run=sync_run,
                source=RawApiPayload.SOURCE_EXCEL,
                endpoint_or_query_name="excel_warning",
                external_id=str(warning.get("row_index")),
                payload_json=to_jsonable(warning),
            )

        SnapshotService().create_or_update_today_snapshots()

        sync_run.finished_at = timezone.now()
        sync_run.status = SyncRun.STATUS_SUCCESS if not warnings else SyncRun.STATUS_PARTIAL
        sync_run.excel_ok = True
        sync_run.counts_json = {"excel_rows": len(rows), "excel_warnings": len(warnings)}
        sync_run.error_log = ""
        sync_run.notes = "Excel-only import command."
        sync_run.save(update_fields=[
            "finished_at",
            "status",
            "excel_ok",
            "counts_json",
            "error_log",
            "notes",
            "updated_at",
        ])

        self.stdout.write(self.style.SUCCESS(f"Imported {len(rows)} rows (warnings={len(warnings)})."))
