from django import template
from django.utils import timezone

from core.i18n import get_current_language, translate
from core.i18n import tr as _tr
from core.icons import render_icon

register = template.Library()


@register.simple_tag
def t(key, **kwargs):
    return translate(key, **kwargs)


@register.filter(name="tr")
def tr_filter(value):
    return _tr(value)


@register.simple_tag
def icon(name, size=20):
    return render_icon(name, size)


@register.inclusion_tag("partials/field.html")
def field(f, label=None, wide=False):
    w = f.field.widget
    kind = "text"
    cls = w.attrs.get("class", "")
    if "check-list" in cls:
        kind = "list"
    elif "check" in cls:
        kind = "check"
    elif "file" in cls:
        kind = "file"
    itype = getattr(w, "input_type", "")
    is_area = w.__class__.__name__ == "Textarea"
    return {"f": f, "kind": kind, "is_pw": itype == "password", "label": label or f.label,
            "wide": wide or kind in ("list", "file") or is_area}


@register.filter
def get(d, key):
    try:
        return d.get(key)
    except AttributeError:
        return None


@register.filter
def money(val):
    """1250000 -> 1 250 000 (ajralmas bo'shliq bilan)."""
    try:
        n = int(val or 0)
    except (TypeError, ValueError):
        return "0"
    return f"{n:,}".replace(",", "\u00a0")


@register.filter
def compact(val):
    """Katta summalar uchun qisqa ko'rinish: 12,5 mln."""
    try:
        n = int(val or 0)
    except (TypeError, ValueError):
        return "0"
    a = abs(n)
    for size, key in ((10 ** 9, "mlrd"), (10 ** 6, "mln")):
        if a >= size:
            x = f"{n / size:.1f}".rstrip("0").rstrip(".").replace(".", ",")
            return f"{x}\u00a0{translate(key)}"
    return f"{n:,}".replace(",", "\u00a0")


@register.simple_tag(takes_context=True)
def qs(context, **kwargs):
    """Joriy GET parametrlarini saqlab, berilganlarini almashtiradi."""
    params = context["request"].GET.copy()
    for k, v in kwargs.items():
        if v in (None, ""):
            params.pop(k, None)
        else:
            params[k] = v
    out = params.urlencode()
    return f"?{out}" if out else "?"


@register.filter
def role_label(user):
    role = getattr(user, "role", "")
    if role in ("admin", "branch_admin", "teacher", "student"):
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


@register.filter
def uzs(val):
    """Format integer as 1 250 000 so'm."""
    try:
        n = int(val or 0)
    except (TypeError, ValueError):
        return "0"
    return f"{n:,}".replace(",", "\u00a0")


# Rasm yuklanmagan kurs va fan uchun static/img/photo dagi fotosurat
_PHOTOS = {"logistics", "math", "english", "language", "chemistry", "physics", "code", "book", "network", "plane", "warehouse"}


@register.simple_tag
def cover(kind="book", seed=0, sizes="(max-width:700px) 92vw, 420px"):
    """Fanga mos fotosurat (900 va 1800 px: retina ekranda ham tiniq)."""
    from django.templatetags.static import static
    from django.utils.html import format_html
    if kind in ("truck", "network") and isinstance(seed, int):  # yonma-yon kurslarda bir xil rasm takrorlanmasin
        kind = ("logistics", "network")[seed % 2]
    kind = kind if kind in _PHOTOS else "book"
    small, big = static(f"img/photo/{kind}-900.webp"), static(f"img/photo/{kind}-1800.webp")
    return format_html('<img src="{}" srcset="{} 900w, {} 1800w" sizes="{}" alt="" loading="lazy" decoding="async">',
                       small, small, big, sizes)


@register.inclusion_tag("partials/kpi.html")
def kpi(label, value, ic="chart", tone="", sub="", url="", unit=""):
    return {"label": label, "value": value, "ic": ic, "tone": tone, "sub": sub, "url": url, "unit": unit}


@register.inclusion_tag("partials/empty.html")
def empty(title, text="", ic="search", url="", action=""):
    return {"title": title, "text": text, "ic": ic, "url": url, "action": action}


@register.inclusion_tag("partials/bar.html")
def bar(value, tone=""):
    try:
        v = max(0, min(100, float(value or 0)))
    except (TypeError, ValueError):
        v = 0
    return {"v": f"{v:.0f}", "label": f"{v:g}", "tone": tone}


@register.filter
def split_lines(v):
    return [x.strip() for x in str(v or "").splitlines() if x.strip()]


@register.filter
def month_label(ym):
    """2026-12 -> Dekabr 2026"""
    names = ("Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun", "Iyul", "Avgust", "Sentabr", "Oktabr", "Noyabr", "Dekabr")
    try:
        y, m = str(ym).split("-")[:2]
        return f"{translate(names[int(m) - 1])} {y}"
    except (ValueError, IndexError):
        return ym


@register.filter
def page_list(page):
    return page.paginator.get_elided_page_range(page.number, on_each_side=1, on_ends=1)
