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


def remove_memberships(qs):
    """Guruhdan chiqarish. O'qigan davri saqlanadi, shuning uchun to'lanmagan qarz hisobda qoladi.

    Shu kunning o'zida qo'shilib chiqarilgan bo'lsa, bu xato qo'shilgan deb hisoblanadi va qarz yozilmaydi.
    """
    from django.db import transaction
    from django.utils import timezone

    from .models import PastMembership
    now = timezone.now()
    with transaction.atomic():
        rows = list(qs.select_related("group"))
        PastMembership.objects.bulk_create([
            PastMembership(group=m.group, student_id=m.student_id, joined_at=m.joined_at, left_at=now,
                           monthly_fee=m.group.monthly_fee)
            for m in rows if timezone.localdate(m.joined_at) != timezone.localdate(now)])
        qs.model.objects.filter(pk__in=[m.pk for m in rows]).delete()
    return len(rows)
