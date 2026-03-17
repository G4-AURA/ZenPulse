from __future__ import annotations

from django.db import models
from django.utils import timezone

from apps.core.models import TimeStampedModel


class SyncRun(TimeStampedModel):
    STATUS_RUNNING = "running"
    STATUS_SUCCESS = "success"
    STATUS_PARTIAL = "partial"
    STATUS_FAILED = "failed"
    STATUS_CHOICES = [
        (STATUS_RUNNING, "Running"),
        (STATUS_SUCCESS, "Success"),
        (STATUS_PARTIAL, "Partial"),
        (STATUS_FAILED, "Failed"),
    ]

    started_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_RUNNING)
    github_ok = models.BooleanField(default=False)
    zenhub_ok = models.BooleanField(default=False)
    excel_ok = models.BooleanField(default=False)
    counts_json = models.JSONField(default=dict, blank=True)
    notes = models.TextField(blank=True)
    error_log = models.TextField(null=True, blank=True)

    class Meta:
        ordering = ["-started_at"]

    def __str__(self) -> str:
        return f"SyncRun {self.pk} ({self.status})"


class RawApiPayload(TimeStampedModel):
    SOURCE_GITHUB = "github"
    SOURCE_ZENHUB = "zenhub"
    SOURCE_EXCEL = "excel"
    SOURCE_CHOICES = [
        (SOURCE_GITHUB, "GitHub"),
        (SOURCE_ZENHUB, "ZenHub"),
        (SOURCE_EXCEL, "Excel"),
    ]

    sync_run = models.ForeignKey("sync.SyncRun", related_name="raw_payloads", on_delete=models.CASCADE)
    source = models.CharField(max_length=20, choices=SOURCE_CHOICES)
    endpoint_or_query_name = models.CharField(max_length=255)
    external_id = models.CharField(max_length=255, null=True, blank=True)
    payload_json = models.JSONField()
    captured_at = models.DateTimeField(default=timezone.now)

    class Meta:
        indexes = [
            models.Index(fields=["source", "endpoint_or_query_name"]),
            models.Index(fields=["external_id"]),
        ]

    def __str__(self) -> str:
        return f"{self.source}:{self.endpoint_or_query_name}"
