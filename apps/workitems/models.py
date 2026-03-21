from __future__ import annotations

from django.db import models
from django.db.models import Q

from apps.core.models import TimeStampedModel


class RepositoryConfig(TimeStampedModel):
    owner = models.CharField(max_length=255)
    repo_name = models.CharField(max_length=255)
    github_repo_id = models.BigIntegerField(null=True, blank=True)
    zenhub_workspace_id = models.CharField(max_length=255, null=True, blank=True)
    zenhub_board_id = models.CharField(max_length=255, null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["owner", "repo_name"], name="uniq_repo_owner_name"),
            models.UniqueConstraint(
                fields=["is_active"],
                condition=Q(is_active=True),
                name="uniq_single_active_repo_config",
            ),
        ]
        indexes = [models.Index(fields=["is_active"])]

    def __str__(self) -> str:
        return f"{self.owner}/{self.repo_name}"


class Developer(TimeStampedModel):
    github_username = models.CharField(max_length=255, unique=True)
    display_name = models.CharField(max_length=255, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True)

    class Meta:
        indexes = [models.Index(fields=["is_active"])]

    def __str__(self) -> str:
        return self.display_name or self.github_username


class Sprint(TimeStampedModel):
    SOURCE_MANUAL = "manual"
    SOURCE_ZENHUB = "zenhub"
    SOURCE_CHOICES = [
        (SOURCE_MANUAL, "Manual"),
        (SOURCE_ZENHUB, "ZenHub"),
    ]

    name = models.CharField(max_length=255)
    external_source = models.CharField(max_length=20, choices=SOURCE_CHOICES, default=SOURCE_MANUAL)
    external_id = models.CharField(max_length=255, null=True, blank=True)
    zenhub_milestone_id = models.CharField(max_length=255, null=True, blank=True)
    start_date = models.DateField()
    end_date = models.DateField()
    is_active = models.BooleanField(default=False)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-start_date"]
        constraints = [
            models.UniqueConstraint(
                fields=["external_source", "external_id"],
                condition=Q(external_id__isnull=False),
                name="uniq_sprint_external_source_id",
            )
        ]
        indexes = [models.Index(fields=["start_date", "end_date"]), models.Index(fields=["is_active"])]

    def __str__(self) -> str:
        return self.name


class WorkItem(TimeStampedModel):
    TYPE_ISSUE = "issue"
    TYPE_PR = "pull_request"
    TYPE_TASK = "task"
    TYPE_CHOICES = [
        (TYPE_ISSUE, "Issue"),
        (TYPE_PR, "Pull Request"),
        (TYPE_TASK, "Task"),
    ]

    STATUS_OPEN = "open"
    STATUS_CLOSED = "closed"
    STATUS_IN_PROGRESS = "in_progress"
    STATUS_UNKNOWN = "unknown"
    STATUS_CHOICES = [
        (STATUS_OPEN, "Open"),
        (STATUS_CLOSED, "Closed"),
        (STATUS_IN_PROGRESS, "In Progress"),
        (STATUS_UNKNOWN, "Unknown"),
    ]

    canonical_key = models.CharField(max_length=255, unique=True)
    github_issue_number = models.IntegerField(null=True, blank=True)
    github_node_id = models.CharField(max_length=255, null=True, blank=True)
    zenhub_issue_id = models.CharField(max_length=255, null=True, blank=True)

    external_title = models.CharField(max_length=500)
    normalized_title = models.CharField(max_length=500)
    item_type = models.CharField(max_length=32, choices=TYPE_CHOICES, default=TYPE_ISSUE)
    current_status = models.CharField(max_length=32, choices=STATUS_CHOICES, default=STATUS_UNKNOWN)
    pipeline_name = models.CharField(max_length=255, null=True, blank=True)
    estimate_points = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)

    assignee = models.ForeignKey(
        "workitems.Developer",
        related_name="work_items",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    is_unassigned = models.BooleanField(default=True)
    is_blocked = models.BooleanField(default=False)
    blocked_reason = models.CharField(max_length=255, null=True, blank=True)

    date_created = models.DateTimeField(null=True, blank=True)
    date_started = models.DateTimeField(null=True, blank=True)
    date_closed = models.DateTimeField(null=True, blank=True)
    lead_time_hours = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    cycle_time_hours = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    cycle_time_methodology = models.CharField(max_length=255, null=True, blank=True)

    excel_date_assigned = models.DateField(null=True, blank=True)
    excel_deadline = models.DateField(null=True, blank=True)
    excel_estimated_hours = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    excel_actual_hours = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    excel_delay_days = models.IntegerField(null=True, blank=True)
    excel_delayed_flag = models.BooleanField(null=True, blank=True)
    excel_notes = models.TextField(null=True, blank=True)

    source_last_synced_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["current_status"]),
            models.Index(fields=["assignee"]),
            models.Index(fields=["is_blocked"]),
            models.Index(fields=["is_unassigned"]),
            models.Index(fields=["date_closed"]),
            models.Index(fields=["github_issue_number"]),
            models.Index(fields=["zenhub_issue_id"]),
        ]

    def __str__(self) -> str:
        return f"{self.canonical_key}: {self.external_title}"


class WorkItemSprint(TimeStampedModel):
    work_item = models.ForeignKey("workitems.WorkItem", related_name="workitem_sprints", on_delete=models.CASCADE)
    sprint = models.ForeignKey("workitems.Sprint", related_name="sprint_workitems", on_delete=models.CASCADE)
    is_primary = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["work_item", "sprint"], name="uniq_workitem_sprint"),
            models.UniqueConstraint(
                fields=["work_item"],
                condition=Q(is_primary=True),
                name="uniq_primary_sprint_per_workitem",
            ),
        ]
        indexes = [models.Index(fields=["sprint", "is_primary"])]

    def __str__(self) -> str:
        return f"{self.work_item_id}-{self.sprint_id}"


class PullRequest(TimeStampedModel):
    BRANCH_MAIN = "main"
    BRANCH_DEVELOP = "develop"
    BRANCH_CHOICES = [
        (BRANCH_MAIN, "Main"),
        (BRANCH_DEVELOP, "Develop"),
    ]

    github_pr_number = models.IntegerField(unique=True)
    github_node_id = models.CharField(max_length=255, unique=True)
    title = models.CharField(max_length=500)
    base_branch = models.CharField(max_length=64, default=BRANCH_DEVELOP)
    author = models.ForeignKey(
        "workitems.Developer",
        related_name="pull_requests_authored",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    state = models.CharField(max_length=32)
    created_at_github = models.DateTimeField()
    merged_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    time_to_merge_hours = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    linked_work_item = models.ForeignKey(
        "workitems.WorkItem",
        related_name="pull_requests",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    additions = models.IntegerField(null=True, blank=True)
    deletions = models.IntegerField(null=True, blank=True)
    changed_files = models.IntegerField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["author"]),
            models.Index(fields=["created_at_github"]),
            models.Index(fields=["merged_at"]),
            models.Index(fields=["state"]),
        ]

    def __str__(self) -> str:
        return f"PR #{self.github_pr_number}"


class Commit(TimeStampedModel):
    sha = models.CharField(max_length=64, unique=True)
    is_on_main_branch = models.BooleanField(default=False)
    is_on_develop_branch = models.BooleanField(default=False)
    author = models.ForeignKey(
        "workitems.Developer",
        related_name="commits",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    message = models.TextField()
    committed_at = models.DateTimeField()
    pull_request = models.ForeignKey(
        "workitems.PullRequest",
        related_name="commits",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    linked_work_item = models.ForeignKey(
        "workitems.WorkItem",
        related_name="commits",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )

    class Meta:
        indexes = [
            models.Index(fields=["author"]),
            models.Index(fields=["committed_at"]),
            models.Index(fields=["is_on_main_branch"]),
            models.Index(fields=["is_on_develop_branch"]),
        ]

    def __str__(self) -> str:
        return self.sha


class ReviewEvent(TimeStampedModel):
    github_review_id = models.BigIntegerField(unique=True)
    pull_request = models.ForeignKey("workitems.PullRequest", related_name="reviews", on_delete=models.CASCADE)
    reviewer = models.ForeignKey(
        "workitems.Developer",
        related_name="reviews",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    state = models.CharField(max_length=64)
    submitted_at = models.DateTimeField()
    review_comment_count = models.IntegerField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["reviewer"]), models.Index(fields=["submitted_at"])]

    def __str__(self) -> str:
        return str(self.github_review_id)


class WorkItemHistory(TimeStampedModel):
    SOURCE_GITHUB = "github"
    SOURCE_ZENHUB = "zenhub"
    SOURCE_EXCEL = "excel"
    SOURCE_CHOICES = [
        (SOURCE_GITHUB, "GitHub"),
        (SOURCE_ZENHUB, "ZenHub"),
        (SOURCE_EXCEL, "Excel"),
    ]

    work_item = models.ForeignKey("workitems.WorkItem", related_name="history_entries", on_delete=models.CASCADE)
    source = models.CharField(max_length=20, choices=SOURCE_CHOICES)
    status = models.CharField(max_length=64)
    pipeline_name = models.CharField(max_length=255, null=True, blank=True)
    assignee = models.ForeignKey(
        "workitems.Developer",
        related_name="workitem_history_assignee",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    estimate_points = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    is_blocked = models.BooleanField(default=False)
    captured_at = models.DateTimeField()
    snapshot_date = models.DateField()

    class Meta:
        indexes = [
            models.Index(fields=["work_item", "snapshot_date"]),
            models.Index(fields=["source", "captured_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.work_item_id}:{self.source}:{self.snapshot_date}"


class SourceConflict(TimeStampedModel):
    STATUS_OPEN = "open"
    STATUS_RESOLVED = "resolved"
    STATUS_IGNORED = "ignored"
    STATUS_CHOICES = [
        (STATUS_OPEN, "Open"),
        (STATUS_RESOLVED, "Resolved"),
        (STATUS_IGNORED, "Ignored"),
    ]

    work_item = models.ForeignKey("workitems.WorkItem", related_name="source_conflicts", on_delete=models.CASCADE)
    field_name = models.CharField(max_length=255)
    zenhub_value = models.TextField(null=True, blank=True)
    github_value = models.TextField(null=True, blank=True)
    excel_value = models.TextField(null=True, blank=True)
    resolution_status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_OPEN)
    notes = models.TextField(blank=True)
    detected_at = models.DateTimeField()

    class Meta:
        indexes = [models.Index(fields=["resolution_status"]), models.Index(fields=["field_name"])]

    def __str__(self) -> str:
        return f"{self.work_item_id}:{self.field_name}"


class ExcelImportRow(TimeStampedModel):
    STATUS_MATCHED = "matched"
    STATUS_WARNING = "warning"
    STATUS_UNMATCHED = "unmatched"
    STATUS_ERROR = "error"

    STATUS_CHOICES = [
        (STATUS_MATCHED, "Matched"),
        (STATUS_WARNING, "Warning"),
        (STATUS_UNMATCHED, "Unmatched"),
        (STATUS_ERROR, "Error"),
    ]

    sync_run = models.ForeignKey("sync.SyncRun", related_name="excel_rows", on_delete=models.CASCADE)
    task_id_raw = models.CharField(max_length=255, blank=True)
    task_name_raw = models.CharField(max_length=500, blank=True)
    responsible_raw = models.CharField(max_length=255, blank=True)
    matched_work_item = models.ForeignKey(
        "workitems.WorkItem",
        related_name="excel_import_rows",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    import_status = models.CharField(max_length=20, choices=STATUS_CHOICES)
    warning_message = models.TextField(blank=True)
    normalized_payload_json = models.JSONField(default=dict, blank=True)

    class Meta:
        indexes = [models.Index(fields=["import_status"]), models.Index(fields=["task_id_raw"])]

    def __str__(self) -> str:
        return f"{self.task_id_raw}:{self.import_status}"
