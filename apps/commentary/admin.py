from django.contrib import admin

from .models import Commentary


@admin.register(Commentary)
class CommentaryAdmin(admin.ModelAdmin):
    list_display = ("scope_type", "scope_id", "title", "created_at", "updated_at")
    list_filter = ("scope_type",)
    search_fields = ("scope_id", "title", "body")
