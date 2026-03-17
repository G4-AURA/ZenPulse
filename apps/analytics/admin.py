from django.contrib import admin

from .models import DailyDeveloperSnapshot, DailyProjectSnapshot


@admin.register(DailyProjectSnapshot)
class DailyProjectSnapshotAdmin(admin.ModelAdmin):
    list_display = (
        "snapshot_date",
        "sprint",
        "total_open_tasks",
        "total_closed_tasks",
        "blocked_tasks",
        "overdue_tasks",
        "prs_merged",
    )
    list_filter = ("snapshot_date", "sprint")


@admin.register(DailyDeveloperSnapshot)
class DailyDeveloperSnapshotAdmin(admin.ModelAdmin):
    list_display = (
        "snapshot_date",
        "developer",
        "sprint",
        "open_tasks",
        "closed_tasks",
        "blocked_tasks",
        "overdue_tasks",
        "commits_count",
        "prs_merged",
    )
    list_filter = ("snapshot_date", "sprint", "developer")
