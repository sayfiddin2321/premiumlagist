import mimetypes
import os
import posixpath

from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.http import FileResponse, Http404, HttpResponse, StreamingHttpResponse
from django.shortcuts import redirect, render
from django.utils._os import safe_join
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from core.i18n import (
    COOKIE_NAME,
    SESSION_KEY,
    SUPPORTED_LANGUAGES,
    normalize_lang,
    translate,
)


@require_POST
def set_language(request):
    lang = request.POST.get("lang", "")
    if lang not in SUPPORTED_LANGUAGES:
        lang = normalize_lang(lang)
    request.session[SESSION_KEY] = lang
    if request.user.is_authenticated and getattr(request.user, "language", None) != lang:
        from django.contrib.auth import get_user_model
        get_user_model().objects.filter(pk=request.user.pk).update(language=lang)
        request.user.language = lang
    nxt = request.POST.get("next") or request.META.get("HTTP_REFERER") or "/"
    if not url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        nxt = "/"
    resp = redirect(nxt)
    resp.set_cookie(
        COOKIE_NAME,
        lang,
        max_age=60 * 60 * 24 * 365,
        samesite="Lax",
        secure=not settings.DEBUG and getattr(settings, "SESSION_COOKIE_SECURE", False),
        httponly=True,
    )
    return resp


def error_403(request, exception=None):
    return render(
        request,
        "errors.html",
        {"code": 403, "title": translate("err.403.title"), "text": translate("err.403.text")},
        status=403,
    )


def error_404(request, exception=None):
    return render(
        request,
        "errors.html",
        {"code": 404, "title": translate("err.404.title"), "text": translate("err.404.text")},
        status=404,
    )


def error_500(request):
    return render(
        request,
        "errors.html",
        {"code": 500, "title": translate("err.500.title"), "text": translate("err.500.text")},
        status=500,
    )


def _iter_file(f, length, chunk=64 * 1024):
    try:
        remaining = length
        while remaining > 0:
            data = f.read(min(chunk, remaining))
            if not data:
                break
            remaining -= len(data)
            yield data
    finally:
        f.close()


def _student_can_access(user, rel):
    """Student faqat o'ziga ochiq kurslarga tegishli fayllarni ko'ra oladi."""
    from courses.services import student_courses
    from lessons.models import Lesson, LessonMaterial, Textbook
    from quizzes.models import Question
    courses = student_courses(user)
    if rel.startswith("lesson_images/"):
        return Lesson.objects.filter(
            content__contains=rel,
            textbook__course__in=courses,
            is_archived=False,
            textbook__is_archived=False,
            textbook__status="published",
        ).exists()
    if courses.filter(cover=rel).exists():
        return True
    if Textbook.objects.filter(cover=rel, course__in=courses, is_archived=False).exists():
        return True
    if Lesson.objects.filter(video_file=rel, textbook__course__in=courses, is_archived=False,
                             textbook__status="published").exists():
        return True
    if LessonMaterial.objects.filter(file=rel, lesson__textbook__course__in=courses, lesson__is_archived=False,
                                     lesson__textbook__status="published").exists():
        return True
    if Question.objects.filter(image=rel, test__course__in=courses, test__is_archived=False,
                               test__permissions__student=user).exists():
        return True
    return False


def protected_media(request, path):
    normalized_path = posixpath.normpath(path.replace("\\", "/"))
    is_public_landing = normalized_path.startswith(("landing/", "subjects/", "course_covers/"))
    if not is_public_landing and not request.user.is_authenticated:
        return redirect_to_login(request.get_full_path())
    try:
        full = safe_join(settings.MEDIA_ROOT, normalized_path)
    except Exception:
        raise Http404
    if not os.path.isfile(full):
        raise Http404
    if (
        not is_public_landing
        and request.user.is_authenticated
        and request.user.role == "student"
        and not _student_can_access(request.user, normalized_path)
    ):
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
    ext = os.path.splitext(full)[1].lower()
    force_download = ext in (".doc", ".docx") or request.GET.get("download") == "1"
    if settings.X_ACCEL:
        resp = HttpResponse(content_type=ctype)
        resp["X-Accel-Redirect"] = "/_protected_media/" + path.replace("\\", "/")
        if force_download:
            resp["Content-Disposition"] = f'attachment; filename="{os.path.basename(full)}"'
        resp["X-Content-Type-Options"] = "nosniff"
        resp["Cache-Control"] = (
            "public, max-age=3600" if is_public_landing else "private, max-age=3600"
        )
        return resp
    size = os.path.getsize(full)
    rng = request.headers.get("Range", "")
    if rng.startswith("bytes=") and not force_download:
        try:
            s, e = rng[6:].split(",")[0].split("-", 1)
            if s == "":
                start, end = max(size - int(e), 0), size - 1
            else:
                start, end = int(s), (int(e) if e else size - 1)
        except ValueError:
            return HttpResponse(status=416)
        end = min(end, size - 1)
        if start > end or start >= size:
            resp = HttpResponse(status=416)
            resp["Content-Range"] = f"bytes */{size}"
            return resp
        f = open(full, "rb")
        f.seek(start)
        resp = StreamingHttpResponse(_iter_file(f, end - start + 1), status=206, content_type=ctype)
        resp["Content-Range"] = f"bytes {start}-{end}/{size}"
        resp["Content-Length"] = str(end - start + 1)
    else:
        resp = FileResponse(open(full, "rb"), content_type=ctype, as_attachment=force_download,
                            filename=os.path.basename(full))
    resp["Accept-Ranges"] = "bytes"
    resp["X-Content-Type-Options"] = "nosniff"
    resp["Cache-Control"] = (
        "public, max-age=3600" if is_public_landing else "private, max-age=3600"
    )
    return resp
