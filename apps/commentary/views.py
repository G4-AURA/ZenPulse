from __future__ import annotations

from django.contrib.auth.mixins import LoginRequiredMixin
from django.urls import reverse_lazy
from django.views.generic import CreateView, ListView

from .forms import CommentaryForm
from .models import Commentary


class CommentaryListView(LoginRequiredMixin, ListView):
    template_name = "commentary/list.html"
    model = Commentary
    context_object_name = "notes"
    paginate_by = 50

    def get_queryset(self):
        queryset = Commentary.objects.order_by("-created_at")
        scope_type = self.request.GET.get("scope_type")
        scope_id = self.request.GET.get("scope_id")
        if scope_type:
            queryset = queryset.filter(scope_type=scope_type)
        if scope_id:
            queryset = queryset.filter(scope_id=scope_id)
        return queryset


class CommentaryCreateView(LoginRequiredMixin, CreateView):
    template_name = "commentary/create.html"
    form_class = CommentaryForm
    success_url = reverse_lazy("commentary:list")
