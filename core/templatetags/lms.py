from django import template
from django.utils import timezone

from core.i18n import get_current_language, translate

register = template.Library()


@register.simple_tag
def t(key, **kwargs):
    return translate(key, **kwargs)


@register.filter
def role_label(user):
    role = getattr(user, "role", "")
    if role in ("admin", "teacher", "student"):
        return translate(f"role.{role}")
    return getattr(user, "get_role_display", lambda: role)()


@register.filter
def fmt_dt(dt, mode="datetime"):
    """Locale-aware date/time formatting for UZ, RU, EN."""
    if not dt:
        return "—"
    if timezone.is_aware(dt):
        dt = timezone.localtime(dt)
    lang = get_current_language()
    if mode == "date":
        if lang == "en":
            return dt.strftime("%b %d, %Y")
        return dt.strftime("%d.%m.%Y")
    if lang == "en":
        return dt.strftime("%b %d, %Y %H:%M")
    return dt.strftime("%d.%m.%Y %H:%M")


@register.filter
def initials(user):
    n = (user.get_full_name() or user.username).split()
    return "".join(p[0] for p in n[:2]).upper() or "?"


@register.filter
def duration(sec):
    try:
        sec = int(sec)
    except (TypeError, ValueError):
        return "—"
    if sec <= 0:
        return "—"
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


@register.filter
def num(v):
    """5.0 -> 5, 5.25 -> 5.25"""
    if isinstance(v, float):
        return f"{v:g}"
    return v


@register.filter
def letter(i):
    return "ABCD"[i] if 0 <= i < 4 else ""
