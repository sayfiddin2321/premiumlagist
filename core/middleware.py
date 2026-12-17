import time

from django.utils import timezone, translation

from core.i18n import (
    COOKIE_NAME,
    DEFAULT_LANGUAGE,
    SESSION_KEY,
    SUPPORTED_LANGUAGES,
    normalize_lang,
    set_current_language,
)


class LanguageMiddleware:
    """Resolves active UI language (UZ / RU / EN) from User DB, session, or cookie.

    Priority:
    - Authenticated user's persisted `user.language` (if valid)
    - Session `lms_lang`
    - Cookie `lms_lang`
    - Default `uz`
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        lang = None
        if user is not None and user.is_authenticated:
            user_lang = getattr(user, "language", None)
            if user_lang in SUPPORTED_LANGUAGES:
                lang = user_lang
        if not lang:
            sess_lang = request.session.get(SESSION_KEY)
            if sess_lang in SUPPORTED_LANGUAGES:
                lang = sess_lang
        if not lang:
            cookie_lang = request.COOKIES.get(COOKIE_NAME)
            if cookie_lang in SUPPORTED_LANGUAGES:
                lang = cookie_lang
        lang = normalize_lang(lang or DEFAULT_LANGUAGE)
        request.lang = lang
        set_current_language(lang)
        translation.activate(lang)
        response = self.get_response(request)
        response.setdefault("Content-Language", lang)
        translation.deactivate()
        return response


class LastActivityMiddleware:
    """Student oxirgi faollik vaqtini (har 60 soniyada bir marta) yangilaydi."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated and user.role == "student":
            now = time.time()
            if now - request.session.get("_last_seen", 0) > 60:
                from accounts.models import StudentProfile
                StudentProfile.objects.filter(user_id=user.pk).update(last_activity=timezone.now())
                request.session["_last_seen"] = now
        return self.get_response(request)
