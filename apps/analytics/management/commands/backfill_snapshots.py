from datetime import date

from django.core.management.base import BaseCommand, CommandError

from apps.analytics.services.snapshots import SnapshotService


class Command(BaseCommand):
    help = "Backfill daily snapshots for a date range (inclusive)."

    def add_arguments(self, parser):
        parser.add_argument("--start-date", required=True, help="YYYY-MM-DD")
        parser.add_argument("--end-date", required=True, help="YYYY-MM-DD")

    def handle(self, *args, **options):
        try:
            start_date = date.fromisoformat(options["start_date"])
            end_date = date.fromisoformat(options["end_date"])
        except ValueError as exc:
            raise CommandError(f"Invalid date format: {exc}") from exc

        if end_date < start_date:
            raise CommandError("end-date must be >= start-date")

        count = SnapshotService().backfill(start_date, end_date)
        self.stdout.write(self.style.SUCCESS(f"Backfilled {count} days of snapshots."))
