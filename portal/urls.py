from django.urls import path

from . import views as v

app_name = "portal"

urlpatterns = [
    path("", v.dashboard, name="dashboard"),
    path("courses/", v.courses, name="courses"),
    path("courses/<int:pk>/", v.course_detail, name="course_detail"),
    path("textbooks/<int:pk>/", v.textbook_detail, name="textbook"),
    path("lessons/<int:pk>/", v.lesson, name="lesson"),
    path("lessons/<int:pk>/ping/", v.lesson_ping, name="lesson_ping"),
    path("lessons/<int:pk>/complete/", v.lesson_complete, name="lesson_complete"),
    path("tests/", v.tests, name="tests"),
    path("tests/<int:pk>/start/", v.test_start, name="test_start"),
    path("attempts/<int:pk>/take/", v.test_take, name="test_take"),
    path("attempts/<int:pk>/result/", v.test_result, name="test_result"),
    path("attempts/<int:pk>/certificate/", v.certificate, name="certificate"),
    path("tests/<int:pk>/telegram-invite/", v.final_exam_invite, name="final_exam_invite"),
    path("profile/", v.profile, name="profile"),
]
