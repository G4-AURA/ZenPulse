from django.contrib import admin

from .models import (
    Commit,
    Developer,
    ExcelImportRow,
    PullRequest,
    RepositoryConfig,
    ReviewEvent,
    SourceConflict,
    Sprint,
    WorkItem,
    WorkItemHistory,
    WorkItemSprint,
)


@admin.register(RepositoryConfig)
class RepositoryConfigAdmin(admin.ModelAdmin):
    list_display = ("owner", "repo_name", "github_repo_id", "zenhub_workspace_id", "is_active", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("owner", "repo_name")


@admin.register(Developer)
class DeveloperAdmin(admin.ModelAdmin):
    list_display = ("github_username", "display_name", "is_active", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("github_username", "display_name")


@admin.register(Sprint)
class SprintAdmin(admin.ModelAdmin):
    list_display = ("name", "external_source", "start_date", "end_date", "is_active")
    list_filter = ("external_source", "is_active")
    search_fields = ("name", "external_id", "zenhub_milestone_id")


@admin.register(WorkItem)
class WorkItemAdmin(admin.ModelAdmin):
    list_display = (
        "canonical_key",
        "github_issue_number",
        "external_title",
        "current_status",
        "pipeline_name",
        "assignee",
        "is_blocked",
        "is_unassigned",
    )
    list_filter = ("current_status", "is_blocked", "is_unassigned", "item_type")
    search_fields = ("canonical_key", "external_title", "github_issue_number", "zenhub_issue_id")


@admin.register(WorkItemSprint)
class WorkItemSprintAdmin(admin.ModelAdmin):
    list_display = ("work_item", "sprint", "is_primary", "updated_at")
    list_filter = ("is_primary",)


@admin.register(PullRequest)
class PullRequestAdmin(admin.ModelAdmin):
    list_display = ("github_pr_number", "author", "state", "created_at_github", "merged_at", "time_to_merge_hours")
    list_filter = ("state",)
    search_fields = ("github_pr_number", "title", "github_node_id")


@admin.register(Commit)
class CommitAdmin(admin.ModelAdmin):
    list_display = ("sha", "author", "committed_at", "pull_request")
    list_filter = ("committed_at",)
    search_fields = ("sha", "message")


@admin.register(ReviewEvent)
class ReviewEventAdmin(admin.ModelAdmin):
    list_display = ("github_review_id", "pull_request", "reviewer", "state", "submitted_at")
    list_filter = ("state",)
    search_fields = ("github_review_id",)


@admin.register(WorkItemHistory)
class WorkItemHistoryAdmin(admin.ModelAdmin):
    list_display = ("work_item", "source", "status", "pipeline_name", "assignee", "is_blocked", "snapshot_date")
    list_filter = ("source", "snapshot_date", "is_blocked")


@admin.register(SourceConflict)
class SourceConflictAdmin(admin.ModelAdmin):
    list_display = ("work_item", "field_name", "resolution_status", "detected_at")
    list_filter = ("resolution_status", "field_name")


@admin.register(ExcelImportRow)
class ExcelImportRowAdmin(admin.ModelAdmin):
    list_display = ("sync_run", "task_id_raw", "matched_work_item", "import_status", "warning_message")
    list_filter = ("import_status",)
    search_fields = ("task_id_raw", "task_name_raw", "responsible_raw")
