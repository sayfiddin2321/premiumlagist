from django.urls import path

from . import views

app_name = "landing"

urlpatterns = [
    path("", views.home, name="home"),
    path("lead/", views.lead_submit, name="lead_submit"),
    path("newsletter/", views.newsletter_submit, name="newsletter_submit"),
]
