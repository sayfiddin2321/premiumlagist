"""O'qituvchi ko'rinish doirasi. Sozlama o'chiq bo'lsa (standart), o'qituvchi hamma narsani ko'radi."""
from django.db.models import Q

from .models import PlatformSetting, User


def scoped(user):
    return user.role == "teacher" and PlatformSetting.get().teachers_own_groups_only


def students_visible(user):
    qs = User.objects.filter(role="student")
    if scoped(user):
        qs = qs.filter(Q(group_memberships__group__teachers=user, group_memberships__group__is_archived=False)
                       | Q(created_by=user)).distinct()
    return qs


def groups_visible(user):
    from courses.models import Group
    qs = Group.objects.filter(is_archived=False)
    if scoped(user):
        qs = qs.filter(teachers=user)
    return qs
