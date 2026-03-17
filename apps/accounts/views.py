from django.contrib.auth.views import LoginView, LogoutView


class ZenpulseLoginView(LoginView):
    template_name = "accounts/login.html"
    redirect_authenticated_user = True


class ZenpulseLogoutView(LogoutView):
    pass
