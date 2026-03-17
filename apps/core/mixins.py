from django.contrib.auth.mixins import LoginRequiredMixin


class AdminLoginRequiredMixin(LoginRequiredMixin):
    """Central mixin for login-protected views."""

    login_url = "accounts:login"
