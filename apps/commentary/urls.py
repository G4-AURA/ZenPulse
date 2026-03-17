from django.urls import path

from .views import CommentaryCreateView, CommentaryListView

app_name = "commentary"

urlpatterns = [
    path("", CommentaryListView.as_view(), name="list"),
    path("new/", CommentaryCreateView.as_view(), name="create"),
]
