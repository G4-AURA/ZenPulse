from __future__ import annotations

from django.template.loader import render_to_string

from apps.analytics.services.metrics import MetricsService
from apps.analytics.services.rankings import RankingService
from apps.commentary.models import Commentary
from apps.workitems.models import Sprint, WorkItem


class SprintReportContextBuilder:
    def build(self, sprint: Sprint) -> dict:
        metrics = MetricsService()
        rankings = RankingService().build_rankings(sprint.start_date, sprint.end_date, sprint=sprint)

        return {
            "sprint": sprint,
            "closed_tasks": WorkItem.objects.filter(
                date_closed__date__gte=sprint.start_date,
                date_closed__date__lte=sprint.end_date,
                current_status=WorkItem.STATUS_CLOSED,
            ).count(),
            "story_points": metrics.story_points_completed(sprint.start_date, sprint.end_date).value,
            "overdue_tasks": metrics.overdue_tasks().value,
            "blocked_tasks": WorkItem.objects.filter(is_blocked=True).count(),
            "rankings": rankings,
            "commentary": Commentary.objects.filter(scope_type="sprint", scope_id=str(sprint.id)).order_by("-created_at"),
        }


class SprintPdfRenderer:
    def render_html(self, context: dict) -> str:
        return render_to_string("reports/sprint_pdf.html", context)
