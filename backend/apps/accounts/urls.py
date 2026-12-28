from django.urls import path

from . import views

urlpatterns = [
    path("csrf", views.csrf),
    path("login", views.login_view),
    path("logout", views.logout_view),
    path("me", views.me),
    path("password", views.change_password),
    path("mfa/setup", views.mfa_setup),
    path("mfa/enable", views.mfa_enable),
    path("mfa/disable", views.mfa_disable),
]
