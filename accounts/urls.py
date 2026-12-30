from django.urls import path

from . import views

urlpatterns = [
    path("login/", views.LMSLoginView.as_view(), name="login"),
    path("register/", views.register_view, name="register"),
    path("logout/", views.logout_view, name="logout"),
    path("notifications/", views.notifications, name="notifications"),
]
