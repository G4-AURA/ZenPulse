from __future__ import annotations

import logging
import threading

from django.db import close_old_connections
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.views import View
from django.views.generic import TemplateView

from apps.sync.models import SyncRun
from apps.sync.services.orchestrator import SyncOrchestrator
from apps.workitems.models import RepositoryConfig

logger = logging.getLogger(__name__)


class SyncCenterView(LoginRequiredMixin, TemplateView):
    template_name = "sync/center.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["last_sync"] = SyncRun.objects.order_by("-started_at").first()
        context["sync_runs"] = SyncRun.objects.order_by("-started_at")[:30]
        context["active_repo_config"] = RepositoryConfig.objects.filter(is_active=True).first()
        return context


class SyncNowView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest) -> HttpResponse:
        try:
            worker = threading.Thread(target=self._run_sync_job, daemon=True)
            worker.start()
            messages.info(request, "Sync started. Run history updates automatically.")
        except Exception as exc:  # pragma: no cover - defensive path
            logger.exception("Failed to start sync worker")
            messages.error(request, f"Sync could not be started: {exc}")

        if request.headers.get("HX-Request"):
            sync_runs = SyncRun.objects.order_by("-started_at")[:30]
            return render(request, "sync/partials/run_history.html", {"sync_runs": sync_runs})
        return redirect("sync:center")

    @staticmethod
    def _run_sync_job() -> None:
        close_old_connections()
        try:
            SyncOrchestrator().run()
        except Exception:  # pragma: no cover - defensive path
            logger.exception("Background sync failed")
        finally:
            close_old_connections()


class SyncHistoryView(LoginRequiredMixin, View):
    def get(self, request: HttpRequest) -> HttpResponse:
        sync_runs = SyncRun.objects.order_by("-started_at")[:30]
        return render(request, "sync/partials/run_history.html", {"sync_runs": sync_runs})
