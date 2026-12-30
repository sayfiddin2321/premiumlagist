import json
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm
from django.db import IntegrityError, transaction
from django.db.models import Count
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.utils.http import url_has_allowed_host_and_scheme

from accounts.decorators import student_required
from accounts.models import Notification
from accounts.services import log, notify
from core.certificates import certificate_response
from core.i18n import translate
from core.sanitize import clean_html
from core.telegram import get_bot_username
from courses.services import student_courses
from crm.models import Attendance, Payment
from lessons.models import Lesson, LessonProgress, Textbook
from panel import stats as st
from quizzes import services as qsvc
from quizzes.models import Test, TestAttempt, TestPermission

GRACE_SECONDS = 120


# ------------------------------------------------------------------ ruxsat yordamchilari
def _textbook_or_404(user, pk):
    return get_object_or_404(Textbook.objects.select_related("course"), pk=pk, is_archived=False, status="published",
                             course__in=student_courses(user))


def _lesson_or_404(user, pk):
    return get_object_or_404(Lesson.objects.select_related("textbook", "textbook__course"), pk=pk, is_archived=False,
                             textbook__is_archived=False, textbook__status="published",
                             textbook__course__in=student_courses(user))


def _test_for(user, pk):
    perm = get_object_or_404(TestPermission.objects.select_related("test", "test__course"), test_id=pk, student=user)
    t = perm.test
    if t.is_archived or t.course_id not in set(student_courses(user).values_list("pk", flat=True)):
        raise Http404
    return t, perm


def _snap(user):
    return st.Snapshot(st.Filters({"student": user.pk}))


def _deadline_reminders(user):
    soon = timezone.now() + timedelta(hours=48)
    perms = TestPermission.objects.filter(student=user, test__status="open", test__is_archived=False,
                                          test__deadline__gt=timezone.now(), test__deadline__lte=soon) \
        .select_related("test")
    used = dict(TestAttempt.objects.filter(student=user).values_list("test_id").annotate(c=Count("id")))
    for p in perms:
        if used.get(p.test_id, 0) < p.test.max_attempts + p.extra_attempts:
            notify([user], "Test muddati yaqinlashmoqda", f"{p.test.title} — {timezone.localtime(p.test.deadline):%d.%m.%Y %H:%M}",
                   reverse("portal:tests"), dedupe_key=f"deadline:{p.test_id}")


# ------------------------------------------------------------------ sahifalar
@student_required
def dashboard(request):
    u = request.user
    _deadline_reminders(u)
    snap = _snap(u)
    cards = []
    for c in student_courses(u):
        lids = snap.course_lessons.get(c.pk, set())
        done = snap.completed_in(u.pk, lids)
        cards.append({"c": c, "total": len(lids), "done": done, "percent": st.pct(done, len(lids))})
    a = snap.assigned_lessons(u.pk)
    last = LessonProgress.objects.filter(student=u, completed=False, lesson__is_archived=False) \
        .select_related("lesson", "lesson__textbook").order_by("-last_opened_at").first()
    attempts = TestAttempt.objects.filter(student=u).exclude(status="in_progress").select_related("test")[:5]
    open_tests = _available_tests(u)
    # test natijalari dinamikasi: oxirgi 12 ta yakunlangan urinish
    trend_rows = list(reversed(list(TestAttempt.objects.filter(student=u, status="graded")
                                    .select_related("test").order_by("-finished_at")[:12])))
    trend_chart = {"labels": [f"{a.test.title[:18]} №{a.attempt_no}" for a in trend_rows],
                   "values": [a.percent for a in trend_rows]}
    # darslar holati
    done = snap.completed_in(u.pk, a)
    started = sum(1 for lid in a if (u.pk, lid) in snap.progress and not snap.progress[(u.pk, lid)].completed)
    lesson_chart = {"labels": [translate("student.status_done"), translate("student.status_started"), translate("student.status_not_started")],
                    "values": [done, started, len(a) - done - started], "colors": ["--ok", "--warn", "--line-2"]}
    soon = timezone.now() + timedelta(days=7)
    upcoming = sorted([x for x in open_tests if x["can_start"] and x["t"].deadline
                       and timezone.now() < x["t"].deadline <= soon], key=lambda x: x["t"].deadline)
    return render(request, "student/dashboard.html", {
        "cards": cards, "percent": snap.student_percent(u.pk), "assigned": len(a), "completed": done,
        "last": last, "attempts": attempts, "n_tests": sum(1 for t in open_tests if t["can_start"]),
        "avg": snap.student_test_avg(u.pk),
        "notes": Notification.objects.filter(user=u, is_read=False)[:4],
        "trend_chart": trend_chart, "lesson_chart": lesson_chart, "upcoming": upcoming})


@student_required
def courses(request):
    snap = _snap(request.user)
    cards = []
    for c in student_courses(request.user):
        lids = snap.course_lessons.get(c.pk, set())
        done = snap.completed_in(request.user.pk, lids)
        cards.append({"c": c, "total": len(lids), "done": done, "percent": st.pct(done, len(lids)),
                      "books": c.textbooks.filter(is_archived=False, status="published").count()})
    return render(request, "student/courses.html", {"cards": cards})


@student_required
def course_detail(request, pk):
    c = get_object_or_404(student_courses(request.user), pk=pk)
    snap = _snap(request.user)
    books = []
    for t in c.textbooks.filter(is_archived=False, status="published"):
        lids = {l.pk for l in snap.lessons if l.textbook_id == t.pk}
        done = snap.completed_in(request.user.pk, lids)
        books.append({"t": t, "total": len(lids), "done": done, "percent": st.pct(done, len(lids))})
    return render(request, "student/course_detail.html", {"c": c, "books": books})


@student_required
def textbook_detail(request, pk):
    t = _textbook_or_404(request.user, pk)
    prog = {p.lesson_id: p for p in LessonProgress.objects.filter(student=request.user, lesson__textbook=t)}
    lessons = []
    for l in t.lessons.filter(is_archived=False):
        p = prog.get(l.pk)
        lessons.append({"l": l, "state": "done" if p and p.completed else "viewed" if p and p.viewed_at
                        else "started" if p else "none"})
    done = sum(1 for x in lessons if x["state"] == "done")
    return render(request, "student/textbook_detail.html", {"t": t, "lessons": lessons, "done": done,
                                                            "percent": st.pct(done, len(lessons))})


@student_required
def lesson(request, pk):
    l = _lesson_or_404(request.user, pk)
    now = timezone.now()
    p, created = LessonProgress.objects.get_or_create(student=request.user, lesson=l)
    if not created:
        LessonProgress.objects.filter(pk=p.pk).update(last_opened_at=now)
    sibling_objs = list(
        l.textbook.lessons.filter(is_archived=False)
        .only("id", "title", "kind", "order", "duration_seconds")
        .order_by("order", "id")
    )
    prog_map = {
        lp.lesson_id: lp
        for lp in LessonProgress.objects.filter(student=request.user, lesson__textbook_id=l.textbook_id)
    }
    playlist = []
    pl_done = 0
    for item in sibling_objs:
        lp = prog_map.get(item.pk)
        if lp and lp.completed:
            state = "done"
            pl_done += 1
        elif lp and lp.viewed_at:
            state = "viewed"
        elif lp:
            state = "started"
        else:
            state = "none"
        playlist.append({"l": item, "state": state, "is_current": item.pk == l.pk})
    siblings = [(x.pk, x.title) for x in sibling_objs]
    idx = next((i for i, (lid, _t) in enumerate(siblings) if lid == l.pk), 0)
    ctx = {
        "l": l,
        "p": p,
        "materials": list(l.materials.all()),
        "prev": siblings[idx - 1] if idx > 0 else None,
        "next": siblings[idx + 1] if idx + 1 < len(siblings) else None,
        "playlist": playlist,
        "pl_done": pl_done,
        "pl_total": len(playlist),
        "pl_percent": st.pct(pl_done, len(playlist)),
    }
    doc_id = request.GET.get("doc", "")
    if doc_id.isdigit():
        m = next((m for m in ctx["materials"] if m.pk == int(doc_id)), None)
        if m and m.ext == "docx" and m.file.size < 8 * 1024 * 1024:
            try:
                import mammoth
                with m.file.open("rb") as fh:
                    ctx["doc_html"] = clean_html(mammoth.convert_to_html(fh).value)
                ctx["doc_title"] = m.title
            except Exception:
                messages.error(request, translate("student.docx_error"))
    return render(request, "student/lesson.html", ctx)


@student_required
@require_POST
def lesson_ping(request, pk):
    l = _lesson_or_404(request.user, pk)
    try:
        data = json.loads(request.body or b"{}")
        pos, dur = max(int(data.get("position", 0)), 0), max(int(data.get("duration", 0)), 0)
    except (ValueError, TypeError):
        return JsonResponse({"ok": False}, status=400)
    p, _ = LessonProgress.objects.get_or_create(student=request.user, lesson=l)
    upd = {"last_position": min(pos, 10 ** 6), "last_opened_at": timezone.now()}
    if data.get("event") == "view" and not p.viewed_at:
        upd["viewed_at"] = timezone.now()
    LessonProgress.objects.filter(pk=p.pk).update(**upd)
    if l.kind == "video" and not l.duration_seconds and 0 < dur < 10 ** 5:
        Lesson.objects.filter(pk=l.pk, duration_seconds=0).update(duration_seconds=dur)
    return JsonResponse({"ok": True})


@student_required
@require_POST
def lesson_complete(request, pk):
    l = _lesson_or_404(request.user, pk)
    now = timezone.now()
    p, _ = LessonProgress.objects.get_or_create(student=request.user, lesson=l)
    if not p.completed:
        LessonProgress.objects.filter(pk=p.pk).update(completed=True, completed_at=now, last_opened_at=now,
                                                      viewed_at=p.viewed_at or now)
        log(request, "lesson_complete", f"Dars yakunlandi: {l.title}")
    messages.success(request, translate("student.lesson_marked_done"))
    nxt = l.textbook.lessons.filter(is_archived=False, order__gt=l.order).first()
    return redirect("portal:lesson", pk=nxt.pk) if nxt and request.POST.get("next") else redirect("portal:textbook",
                                                                                                    pk=l.textbook_id)


# ------------------------------------------------------------------ testlar
def _available_tests(user):
    allowed = set(student_courses(user).values_list("pk", flat=True))
    perms = TestPermission.objects.filter(student=user, test__is_archived=False, test__course_id__in=allowed) \
        .exclude(test__status="draft").select_related("test", "test__course")
    att = {}
    for a in TestAttempt.objects.filter(student=user):
        att.setdefault(a.test_id, []).append(a)
    out = []
    for p in perms:
        t, mine = p.test, att.get(p.test_id, [])
        finished = [a for a in mine if a.status != "in_progress"]
        open_attempt = next((a for a in mine if a.status == "in_progress"), None)
        limit = t.max_attempts + p.extra_attempts
        reason = ""
        if t.status == "closed":
            reason = translate("quiz.reason_closed")
        elif t.is_deadline_passed:
            reason = translate("quiz.reason_expired")
        elif not open_attempt and len(mine) >= limit:
            reason = translate("quiz.reason_no_attempts")
        elif not t.questions.filter(is_archived=False).exists():
            reason = translate("quiz.reason_no_questions")
        best = max([a.percent for a in finished if a.status == "graded"], default=None)
        out.append({"t": t, "used": len(mine), "limit": limit, "open_attempt": open_attempt, "finished": finished,
                    "reason": reason, "can_start": not reason, "best": best,
                    "remaining": max(0, limit - len(mine))})
    out.sort(key=lambda x: (not x["can_start"], x["t"].title))
    return out


@student_required
def tests(request):
    _deadline_reminders(request.user)
    items = _available_tests(request.user)
    return render(request, "student/tests.html", {
        "items": items, "n_open": sum(1 for x in items if x["can_start"]),
        "n_done": sum(1 for x in items if x["finished"])})


@student_required
@require_POST
def test_start(request, pk):
    t, perm = _test_for(request.user, pk)
    existing = TestAttempt.objects.filter(test=t, student=request.user, status="in_progress").first()
    if existing:
        return redirect("portal:test_take", pk=existing.pk)
    info = next((x for x in _available_tests(request.user) if x["t"].pk == t.pk), None)
    if not info or not info["can_start"]:
        messages.error(request, (info or {}).get("reason") or translate("quiz.cannot_start"))
        return redirect("portal:tests")
    try:
        with transaction.atomic():
            n = TestAttempt.objects.filter(test=t, student=request.user).count() + 1
            a = TestAttempt.objects.create(test=t, student=request.user, attempt_no=n, max_score=t.max_score,
                                           test_snapshot=qsvc.snapshot_test(t))
    except IntegrityError:
        a = TestAttempt.objects.filter(test=t, student=request.user, status="in_progress").first()
        if not a:
            messages.error(request, translate("quiz.start_error"))
            return redirect("portal:tests")
    log(request, "test_start", f"Test boshlandi: {t.title} (urinish {a.attempt_no})")
    return redirect("portal:test_take", pk=a.pk)


@student_required
def test_take(request, pk):
    a = get_object_or_404(TestAttempt.objects.select_related("test"), pk=pk, student=request.user)
    if a.status != "in_progress":
        return redirect("portal:test_result", pk=a.pk)
    t = qsvc.test_for_attempt(a)
    deadline = a.started_at + timedelta(minutes=t.time_limit_minutes) if t.time_limit_minutes else None
    if request.method == "POST":
        late = bool(deadline and timezone.now() > deadline + timedelta(seconds=GRACE_SECONDS))
        with transaction.atomic():
            claimed = TestAttempt.objects.filter(pk=a.pk, status="in_progress").update(status="pending")
            if not claimed:
                return redirect("portal:test_result", pk=a.pk)
            a.refresh_from_db()
            qsvc.submit_attempt(a, {} if late else request.POST)
        if late:
            messages.error(request, translate("quiz.late_error"))
        log(request, "test_submit", f"Test topshirildi: {t.title} (urinish {a.attempt_no})")
        if a.status == "graded":
            qsvc.notify_graded(a)
        return redirect("portal:test_result", pk=a.pk)
    import random
    rng = random.Random(a.pk)
    questions = qsvc.questions_for_attempt(a)
    if t.shuffle_questions:
        rng.shuffle(questions)
    for q in questions:
        q.opts = list(q.opts) if hasattr(q, "opts") else list(q.options.all())
        if t.shuffle_options and q.is_auto:
            rng.shuffle(q.opts)
    seconds_left = max(int((deadline - timezone.now()).total_seconds()), 0) if deadline else None
    return render(request, "student/test_take.html", {"a": a, "t": t, "questions": questions,
                                                      "seconds_left": seconds_left})


@student_required
def test_result(request, pk):
    from quizzes.telegram_invites import invite_status_for_student
    a = get_object_or_404(TestAttempt.objects.select_related("test"), pk=pk, student=request.user)
    if a.status == "in_progress":
        return redirect("portal:test_take", pk=a.pk)
    answers = a.answers.select_related("question", "selected_option").prefetch_related("question__options") \
        .order_by("question__order", "question_id")
    snapshot = qsvc.question_map(a)
    for answer in answers:
        answer.q = snapshot.get(answer.question_id)
    tg_invite = invite_status_for_student(a.test, request.user)
    return render(request, "student/test_result.html", {
        "a": a, "t": qsvc.test_for_attempt(a), "answers": answers,
        "pending": a.status == "pending", "tg_invite": tg_invite,
    })


@student_required
@require_POST
def final_exam_invite(request, pk):
    from quizzes.telegram_invites import issue_invite_for_student
    t = get_object_or_404(Test, pk=pk, is_archived=False)
    ok, msg, _invite = issue_invite_for_student(t, request.user)
    (messages.success if ok else messages.error)(request, msg)
    next_url = request.POST.get("next") or ""
    if url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()},
                                       require_https=request.is_secure()):
        return redirect(next_url)
    last_att = TestAttempt.objects.filter(test=t, student=request.user, status=TestAttempt.GRADED).order_by("-finished_at").first()
    if last_att:
        return redirect("portal:test_result", pk=last_att.pk)
    return redirect("portal:tests")


@student_required
def certificate(request, pk):
    a = get_object_or_404(TestAttempt.objects.select_related("test", "test__course", "student"),
                          pk=pk, student=request.user)
    if not a.passed:
        raise Http404
    log(request, "certificate", f"Sertifikat yuklab olindi: {a.test.title}")
    return certificate_response(a)


@student_required
def profile(request):
    form = PasswordChangeForm(request.user, request.POST or None)
    for f in form.fields.values():
        f.widget.attrs["class"] = "input"
    if request.method == "POST" and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)
        log(request, "password_change", "Parol o'zgartirildi")
        messages.success(request, translate("student.password_updated"))
        return redirect("portal:profile")
    d = st.student_detail(request.user)
    certs = [x for x in TestAttempt.objects.filter(student=request.user, status=TestAttempt.GRADED)
             .select_related("test", "test__course").order_by("-finished_at") if x.passed]
    att = dict(Attendance.objects.filter(student=request.user).values_list("status").annotate(c=Count("id")).order_by())
    pays = Payment.objects.filter(student=request.user).select_related("group", "course")[:12]
    bot = get_bot_username()
    bind_url = f"https://t.me/{bot}?start=bind_{request.user.ensure_telegram_bind_token()}" if bot else ""
    return render(request, "student/profile.html", {"d": d, "att": att, "att_total": sum(att.values()), "pays": pays, "bind_url": bind_url, "form": form, "certs": certs,
                                                    "last": getattr(request.user.student_profile, "last_activity", None)})
