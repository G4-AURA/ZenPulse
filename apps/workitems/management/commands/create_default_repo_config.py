from django.conf import settings
from django.core.management.base import BaseCommand

from apps.workitems.models import RepositoryConfig


class Command(BaseCommand):
    help = "Create default RepositoryConfig from environment values."

    def handle(self, *args, **options):
        owner = settings.GITHUB_OWNER
        repo_name = settings.GITHUB_REPO

        RepositoryConfig.objects.filter(is_active=True).update(is_active=False)
        config, created = RepositoryConfig.objects.update_or_create(
            owner=owner,
            repo_name=repo_name,
            defaults={"is_active": True},
        )

        label = "Created" if created else "Updated"
        self.stdout.write(self.style.SUCCESS(f"{label} default repository config: {config}"))
