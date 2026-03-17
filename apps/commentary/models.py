from __future__ import annotations

from django.db import models

from apps.core.constants import COMMENTARY_SCOPE_CHOICES
from apps.core.models import TimeStampedModel


class Commentary(TimeStampedModel):
    scope_type = models.CharField(max_length=20, choices=COMMENTARY_SCOPE_CHOICES)
    scope_id = models.CharField(max_length=255)
    title = models.CharField(max_length=255)
    body = models.TextField()

    class Meta:
        indexes = [models.Index(fields=["scope_type", "scope_id"]), models.Index(fields=["created_at"])]

    def __str__(self) -> str:
        return f"{self.scope_type}:{self.scope_id}:{self.title}"
