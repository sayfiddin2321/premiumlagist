from django.contrib.auth import get_user_model
from django.db.models import Q

from .models import Course

User = get_user_model()


def student_courses(user):
    """Studentga ochiq kurslar: individual + guruh orqali."""
    return Course.objects.filter(
        Q(student_links__student=user) | Q(groups__memberships__student=user, groups__is_archived=False),
        is_archived=False,
    ).distinct()


def course_students(course):
    """Kursga biriktirilgan studentlar (individual yoki guruh orqali)."""
    return User.objects.filter(
        Q(course_links__course=course) | Q(group_memberships__group__courses=course,
                                           group_memberships__group__is_archived=False),
        role="student",
    ).distinct()
