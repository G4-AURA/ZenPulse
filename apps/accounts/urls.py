from django.urls import path

from .views import ZenpulseLoginView, ZenpulseLogoutView

app_name = "accounts"

urlpatterns = [
    path("login/", ZenpulseLoginView.as_view(), name="login"),
    path("logout/", ZenpulseLogoutView.as_view(), name="logout"),
]
