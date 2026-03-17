from __future__ import annotations

from datetime import date

from apps.analytics.services.metrics import MetricsService


class ChartDataBuilder:
    def __init__(self) -> None:
        self.metrics = MetricsService()

    def throughput_trend(self, date_from: date, date_to: date) -> dict:
        trend = self.metrics.throughput_trend(date_from, date_to).value
        return {
            "labels": [row["date"] for row in trend],
            "datasets": [
                {
                    "label": "Completed",
                    "data": [row["completed"] for row in trend],
                    "borderColor": "#0f766e",
                    "backgroundColor": "rgba(15,118,110,0.25)",
                },
                {
                    "label": "7d Rolling Avg",
                    "data": [row["rolling_avg_7d"] for row in trend],
                    "borderColor": "#0ea5e9",
                    "backgroundColor": "rgba(14,165,233,0.2)",
                },
            ],
        }

    def daily_sprint_progress(self, sprint) -> dict:
        if not sprint:
            return {"labels": [], "datasets": []}
        return self.throughput_trend(sprint.start_date, sprint.end_date)
