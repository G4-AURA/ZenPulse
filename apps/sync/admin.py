from django.contrib import admin

from .models import RawApiPayload, SyncRun


@admin.register(SyncRun)
class SyncRunAdmin(admin.ModelAdmin):
    list_display = ("id", "started_at", "finished_at", "status", "zenhub_ok", "github_ok", "excel_ok")
    list_filter = ("status", "zenhub_ok", "github_ok", "excel_ok")


@admin.register(RawApiPayload)
class RawApiPayloadAdmin(admin.ModelAdmin):
    list_display = ("sync_run", "source", "endpoint_or_query_name", "external_id", "captured_at")
    list_filter = ("source", "endpoint_or_query_name")
    search_fields = ("endpoint_or_query_name", "external_id")
