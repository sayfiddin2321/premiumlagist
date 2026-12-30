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
        "platform_name": "Premium Logist",
        "lang": lang,
        "languages": [(code, LANGUAGE_SHORT[code], LANGUAGE_LABELS[code]) for code in SUPPORTED_LANGUAGES],
        "js_i18n": js_catalog(lang),
    }
    from accounts.models import PlatformSetting
    cfg = PlatformSetting.get()
    ctx["platform_name"] = cfg.platform_name
    ctx["allow_public_registration"] = cfg.allow_public_registration
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        from accounts.models import Notification
        ctx["home_url"] = "/panel/" if user.is_staff_role else "/student/"
        ctx["unread_count"] = Notification.objects.filter(user=user, is_read=False).count()
        ctx["url_name"] = request.resolver_match.url_name if request.resolver_match else ""
        if getattr(user, "is_manager_role", False):
            from landing.models import LandingLead
            new_qs = LandingLead.objects.filter(status="new")
            if user.is_branch_admin_role:
                new_qs = new_qs.filter(branch_id=user.branch_id or -1)
            ctx["new_leads_count"] = new_qs.count()
    return ctx
