from core.i18n import (
    LANGUAGE_LABELS,
    LANGUAGE_SHORT,
    SUPPORTED_LANGUAGES,
    get_current_language,
    js_catalog,
)


def lms(request):
    lang = getattr(request, "lang", None) or get_current_language()
    ctx = {
        "platform_name": "Logistika LMS",
        "lang": lang,
        "languages": [(code, LANGUAGE_SHORT[code], LANGUAGE_LABELS[code]) for code in SUPPORTED_LANGUAGES],
        "js_i18n": js_catalog(lang),
    }
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        from accounts.models import Notification, PlatformSetting
        ctx["platform_name"] = PlatformSetting.get().platform_name
        ctx["unread_count"] = Notification.objects.filter(user=user, is_read=False).count()
        ctx["url_name"] = request.resolver_match.url_name if request.resolver_match else ""
        if getattr(user, "is_admin_role", False):
            from landing.models import LandingLead
            new_qs = LandingLead.objects.filter(status="new")
            ctx["new_leads_count"] = new_qs.count()
            ctx["latest_lead"] = new_qs.first()
    return ctx
