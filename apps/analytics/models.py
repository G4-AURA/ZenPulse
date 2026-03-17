from __future__ import annotations

from django.db import models

from apps.core.models import TimeStampedModel


class DailyProjectSnapshot(TimeStampedModel):
    snapshot_date = models.DateField()
    sprint = models.ForeignKey("workitems.Sprint", related_name="project_snapshots", on_delete=models.SET_NULL, null=True, blank=True)
    total_open_tasks = models.IntegerField(default=0)
    total_closed_tasks = models.IntegerField(default=0)
    blocked_tasks = models.IntegerField(default=0)
    overdue_tasks = models.IntegerField(default=0)
    story_points_open = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    story_points_closed = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    prs_opened = models.IntegerField(default=0)
    prs_merged = models.IntegerField(default=0)
    commits_count = models.IntegerField(default=0)
    reviews_count = models.IntegerField(default=0)
    unassigned_tasks = models.IntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["snapshot_date", "sprint"], name="uniq_project_snapshot_date_sprint")]
        indexes = [models.Index(fields=["snapshot_date"])]

    def __str__(self) -> str:
        return str(self.snapshot_date)


class DailyDeveloperSnapshot(TimeStampedModel):
    snapshot_date = models.DateField()
    sprint = models.ForeignKey("workitems.Sprint", related_name="developer_snapshots", on_delete=models.SET_NULL, null=True, blank=True)
    developer = models.ForeignKey("workitems.Developer", related_name="daily_snapshots", on_delete=models.CASCADE)
    open_tasks = models.IntegerField(default=0)
    closed_tasks = models.IntegerField(default=0)
    blocked_tasks = models.IntegerField(default=0)
    overdue_tasks = models.IntegerField(default=0)
    story_points_completed = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    estimated_hours = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    actual_hours = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    commits_count = models.IntegerField(default=0)
    prs_opened = models.IntegerField(default=0)
    prs_merged = models.IntegerField(default=0)
    reviews_count = models.IntegerField(default=0)
    avg_pr_merge_time_hours = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["snapshot_date", "sprint", "developer"], name="uniq_dev_snapshot_date_sprint_developer"
            )
        ]
        indexes = [models.Index(fields=["snapshot_date", "developer"])]

    def __str__(self) -> str:
        return f"{self.snapshot_date}:{self.developer_id}"
