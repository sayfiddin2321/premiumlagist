from django.urls import path

from . import seo, views

app_name = "landing"

urlpatterns = [
    path("", views.home, name="home"),
    path("kurs/<int:pk>/", views.course_page, name="course"),
    path("yangilik/<int:pk>/", views.news_page, name="news"),
    path("f/<slug:slug>/", views.lead_form_page, name="lead_form"),
    path("f/<slug:slug>/qr.svg", views.lead_form_qr, name="lead_form_qr"),
    path("sitemap.xml", seo.sitemap, name="sitemap"),
    path("robots.txt", seo.robots, name="robots"),
    path("lead/", views.lead_submit, name="lead_submit"),
    path("newsletter/", views.newsletter_submit, name="newsletter_submit"),
]
