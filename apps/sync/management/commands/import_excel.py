from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Deprecated: Excel ingestion has been removed. Use sync_all_sources for GitHub-only sync."

    def handle(self, *args, **options):
        self.stderr.write(self.style.ERROR("Excel ingestion is no longer supported. Data now comes exclusively from GitHub."))
