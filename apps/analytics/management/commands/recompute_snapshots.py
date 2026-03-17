from django.core.management.base import BaseCommand

from apps.analytics.services.snapshots import SnapshotService


class Command(BaseCommand):
    help = "Recompute today's project and developer snapshots."

    def handle(self, *args, **options):
        project_snapshot, developer_count = SnapshotService().create_or_update_today_snapshots()
        self.stdout.write(
            self.style.SUCCESS(
                f"Updated project snapshot {project_snapshot.id} and {developer_count} developer snapshots for {project_snapshot.snapshot_date}."
            )
        )
