from __future__ import annotations

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.views import View
from django.views.generic import TemplateView

from apps.sync.models import SyncRun
from apps.sync.services.orchestrator import SyncOrchestrator
from apps.workitems.models import RepositoryConfig


class SyncCenterView(LoginRequiredMixin, TemplateView):
    template_name = "sync/center.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["last_sync"] = SyncRun.objects.order_by("-started_at").first()
        context["sync_runs"] = SyncRun.objects.order_by("-started_at")[:30]
        context["active_repo_config"] = RepositoryConfig.objects.filter(is_active=True).first()
        context["excel_master_path"] = settings.EXCEL_MASTER_PATH
        return context


class SyncNowView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest) -> HttpResponse:
        try:
            sync_run = SyncOrchestrator().run()
            messages.info(request, f"Sync finished with status: {sync_run.status}")
        except Exception as exc:  # pragma: no cover - defensive path
            messages.error(request, f"Sync failed unexpectedly: {exc}")

        if request.headers.get("HX-Request"):
            sync_runs = SyncRun.objects.order_by("-started_at")[:30]
            return render(request, "sync/partials/run_history.html", {"sync_runs": sync_runs})
        return redirect("sync:center")
