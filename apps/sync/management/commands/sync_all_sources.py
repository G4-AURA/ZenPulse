from django.core.management.base import BaseCommand

from apps.sync.services.orchestrator import SyncOrchestrator


class Command(BaseCommand):
    help = "Run manual sync across ZenHub, GitHub, and Excel sources."

    def handle(self, *args, **options):
        sync_run = SyncOrchestrator().run()
        self.stdout.write(self.style.SUCCESS(f"Sync run {sync_run.id} finished with status={sync_run.status}"))
        self.stdout.write(f"counts={sync_run.counts_json}")
        if sync_run.error_log:
            self.stdout.write(self.style.WARNING(sync_run.error_log))
