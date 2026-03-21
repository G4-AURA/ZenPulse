import django_filters
from decimal import Decimal, InvalidOperation

from .models import WorkItem


class WorkItemFilter(django_filters.FilterSet):
    is_blocked = django_filters.BooleanFilter(field_name="is_blocked")
    is_unassigned = django_filters.BooleanFilter(field_name="is_unassigned")
    status = django_filters.ChoiceFilter(field_name="current_status", empty_label="Any")
    assignee = django_filters.ChoiceFilter(field_name="assignee__github_username", empty_label="Any")
    milestone = django_filters.ChoiceFilter(field_name="pipeline_name", empty_label="Any")
    points = django_filters.ChoiceFilter(method="filter_points", empty_label="Any")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        queryset = self.queryset
        status_values = (
            queryset.exclude(current_status__isnull=True)
            .exclude(current_status="")
            .values_list("current_status", flat=True)
            .distinct()
            .order_by("current_status")
        )
        assignee_values = (
            queryset.exclude(assignee__github_username__isnull=True)
            .exclude(assignee__github_username="")
            .values_list("assignee__github_username", flat=True)
            .distinct()
            .order_by("assignee__github_username")
        )
        milestone_values = (
            queryset.exclude(pipeline_name__isnull=True)
            .exclude(pipeline_name="")
            .values_list("pipeline_name", flat=True)
            .distinct()
            .order_by("pipeline_name")
        )
        points_values = (
            queryset.exclude(estimate_points__isnull=True)
            .values_list("estimate_points", flat=True)
            .distinct()
            .order_by("estimate_points")
        )

        self.filters["status"].extra["choices"] = [(value, value.replace("_", " ").title()) for value in status_values]
        self.filters["assignee"].extra["choices"] = [(value, value) for value in assignee_values]
        self.filters["milestone"].extra["choices"] = [(value, value) for value in milestone_values]
        self.filters["points"].extra["choices"] = [(self._normalize_decimal(value), self._normalize_decimal(value)) for value in points_values]

    @staticmethod
    def _normalize_decimal(value) -> str:
        text = format(Decimal(value), "f")
        if "." in text:
            text = text.rstrip("0").rstrip(".")
        return text

    @staticmethod
    def filter_points(queryset, name, value):
        if not value:
            return queryset
        try:
            return queryset.filter(estimate_points=Decimal(value))
        except (InvalidOperation, TypeError):
            return queryset.none()

    class Meta:
        model = WorkItem
        fields = ["is_blocked", "is_unassigned", "status", "assignee", "milestone", "points"]
