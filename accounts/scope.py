"""Filial va o'qituvchi ko'rinish doirasi."""
from django.db.models import Q

from .models import PlatformSetting, User


NO_BRANCH = -1


def scoped(user):
    return user.role == "teacher" and PlatformSetting.get().teachers_own_groups_only


def branch_filter_id(user, requested_branch_id=None):
    """Super Admin ixtiyoriy filialni tanlashi mumkin; Filial Admin faqat o'z filialini ko'radi."""
    if user.is_branch_admin_role:
        # Filiali belgilanmagan menejer hech narsani ko'rmasligi kerak (None = "hammasi" degani).
        return user.branch_id or NO_BRANCH
    if requested_branch_id:
        try:
            return int(requested_branch_id)
        except (TypeError, ValueError):
            return None
    return None


def students_visible(user, branch_id=None):
    qs = User.objects.filter(role="student")
    bid = branch_filter_id(user, branch_id)
    if bid:
        qs = qs.filter(branch_id=bid)
    if user.is_teacher_role and user.branch_id:
        qs = qs.filter(Q(branch_id=user.branch_id) | Q(branch__isnull=True) | Q(created_by=user)
                       | Q(group_memberships__group__teachers=user)).distinct()
    if scoped(user):
        qs = qs.filter(Q(group_memberships__group__teachers=user, group_memberships__group__is_archived=False)
                       | Q(created_by=user)).distinct()
    return qs


def groups_visible(user, branch_id=None):
    from courses.models import Group
    qs = Group.objects.filter(is_archived=False)
    bid = branch_filter_id(user, branch_id)
    if bid:
        qs = qs.filter(branch_id=bid)
    if user.is_teacher_role and user.branch_id:
        qs = qs.filter(Q(branch_id=user.branch_id) | Q(branch__isnull=True) | Q(teachers=user)).distinct()
    if scoped(user):
        qs = qs.filter(teachers=user)
    return qs


def branches_for(user):
    """Formalarda tanlash mumkin bo'lgan filiallar."""
    from crm.models import Branch
    qs = Branch.objects.filter(is_active=True)
    if user is not None and user.role != User.ROLE_ADMIN:
        if user.is_branch_admin_role or user.branch_id:
            qs = qs.filter(pk=user.branch_id or NO_BRANCH)
    return qs


def limit_branch_field(form, user):
    """Super Admin'dan boshqalar formada faqat o'z filialini tanlay oladi."""
    field = form.fields.get("branch")
    if field is None:
        return
    field.queryset = branches_for(user)
    if user is not None and user.role != User.ROLE_ADMIN and user.branch_id:
        if not getattr(getattr(form, "instance", None), "pk", None):
            field.initial = user.branch_id
        if user.is_branch_admin_role:
            field.required = True
            field.empty_label = None
