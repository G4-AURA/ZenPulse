import django_filters

from .models import WorkItem


class WorkItemFilter(django_filters.FilterSet):
    is_blocked = django_filters.BooleanFilter(field_name="is_blocked")
    is_unassigned = django_filters.BooleanFilter(field_name="is_unassigned")
    status = django_filters.CharFilter(field_name="current_status", lookup_expr="iexact")
    assignee = django_filters.CharFilter(field_name="assignee__github_username", lookup_expr="icontains")

    class Meta:
        model = WorkItem
        fields = ["is_blocked", "is_unassigned", "status", "assignee"]
