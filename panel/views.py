from datetime import timedelta

from django.contrib import messages
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, Q, Sum
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.i18n import translate as _
from accounts.decorators import admin_required, manager_required, staff_required
from accounts.forms import (BotSettingsForm, BroadcastForm, BulkStudentForm, ImportStudentsForm, IntegrationForm, SettingsForm,
                            StaffProfileForm, StudentForm, TeacherForm)
from accounts.models import ActivityLog, PlatformSetting, User
from accounts.scope import branch_filter_id, branches_for, groups_visible, scoped, students_visible
from accounts.services import generate_usernames, log, notify, set_student_links, strong_password
from core.certificates import certificate_response
from core.exports import export_response
from core.validators import FileValidator
from crm.models import Attendance, Branch, IntegrationLog, Payment, Subject
from crm.services import branch_metrics, debtors, finance_trend, month_bounds
from courses.forms import CourseForm, GroupForm
from courses.models import Course, Group, GroupStudent, StudentCourse
from courses.services import remove_memberships
from courses.services import course_students
from lessons.forms import LessonForm, MaterialForm, TextbookForm
from lessons.models import Lesson, LessonMaterial, LessonProgress, Textbook
from quizzes import services as qsvc
from quizzes.forms import LABELS, QuestionForm, TestForm
from quizzes.models import AnswerOption, Question, StudentAnswer, Test, TestAttempt, TestPermission
from . import stats as st


# ------------------------------------------------------------------ yordamchilar
def paginate(request, qs, n=25, param="page"):
    return Paginator(qs, n).get_page(request.GET.get(param))


def form_page(request, form, *, title, back, subtitle="", submit="Saqlash", template="staff/form.html"):
    return render(request, template, {"form": form, "title": title, "back": back, "subtitle": subtitle,
                                      "submit": submit, "multipart": form.is_multipart()})


def student_or_404(request, pk):
    return get_object_or_404(students_visible(request.user), pk=pk)


# ------------------------------------------------------------------ dashboard
@staff_required
def dashboard(request):
    u = request.user
    is_teacher = u.is_teacher_role
    snap = st.Snapshot(st.Filters({"branch": request.GET.get("branch")}, user=u))
    s = st.summary(snap)
    course_bars = [{"label": r[0], "value": r[5]} for r in st.course_rows(snap)]
    test_bars = [{"label": r["cells"][0], "value": r["cells"][7] if r["cells"][7] != "—" else 0}
                 for r in st.test_rows(snap)][:8]
    today = timezone.localdate()
    days = [today - timedelta(days=i) for i in range(13, -1, -1)]

    # --- o'qituvchi uchun shaxsiy ish maydoni ---
    my_groups, my_textbooks, my_tests, group_chart = [], [], [], None
    if is_teacher:
        domain = User.objects.filter(role="student").filter(
            Q(group_memberships__group__teachers=u, group_memberships__group__is_archived=False)
            | Q(created_by=u)).distinct()
        my_groups = list(Group.objects.filter(teachers=u, is_archived=False)
                         .annotate(n=Count("memberships", distinct=True)))
        if not my_groups and not domain.exists():  # hali biriktirilmagan o'qituvchi
            domain = students_visible(u)
        vis = list(domain.values_list("pk", flat=True))
        att_all = TestAttempt.objects.filter(student_id__in=vis)
        prog_all = LessonProgress.objects.filter(student_id__in=vis)
        my_textbooks = Textbook.objects.filter(is_archived=False, created_by=u).select_related("course").annotate(
            n=Count("lessons", filter=Q(lessons__is_archived=False)))
        my_tests = Test.objects.filter(is_archived=False, created_by=u).select_related("course").annotate(
            n_q=Count("questions", filter=Q(questions__is_archived=False), distinct=True))
        if not my_groups and not domain.exists():
            my_groups = list(groups_visible(u).annotate(n=Count("memberships", distinct=True)))
        rows = []
        for g in my_groups:
            mids = list(GroupStudent.objects.filter(group=g).values_list("student_id", flat=True))
            percs = [snap.student_percent(m) for m in mids if m in snap.sids]
            avgs = [v for v in (snap.student_test_avg(m) for m in mids if m in snap.sids) if v is not None]
            rows.append({"label": g.name, "progress": round(sum(percs) / len(percs), 1) if percs else 0,
                         "test": round(sum(avgs) / len(avgs), 1) if avgs else None, "n": len(mids)})
        group_chart = {"labels": [r["label"] for r in rows],
                       "series": [{"label": _("O'zlashtirish %"), "data": [r["progress"] for r in rows]},
                                  {"label": _("Test %"), "data": [r["test"] or 0 for r in rows]}]}
        my_courses = Course.objects.filter(is_archived=False).filter(
            Q(created_by=u) | Q(groups__teachers=u)).distinct().count()
    else:
        att_all, prog_all = TestAttempt.objects.all(), LessonProgress.objects.all()
        if not u.is_admin_role:  # filial admini faqat o'z filiali natijalarini ko'radi
            vis = students_visible(u)
            att_all, prog_all = att_all.filter(student__in=vis), prog_all.filter(student__in=vis)
        my_courses = Course.objects.filter(is_archived=False).count()

    att = dict(att_all.filter(finished_at__date__gte=days[0]).exclude(status="in_progress")
               .values_list("finished_at__date").annotate(c=Count("id")))
    comp = dict(prog_all.filter(completed_at__date__gte=days[0]).values_list("completed_at__date")
                .annotate(c=Count("id")))
    activity = [{"label": d.strftime("%d.%m"), "tests": att.get(d, 0), "lessons": comp.get(d, 0)} for d in days]
    activity_chart = {"labels": [a["label"] for a in activity],
                      "series": [{"label": _("Yakunlangan darslar"), "data": [a["lessons"] for a in activity], "color": "--c1"},
                                 {"label": _("Topshirilgan testlar"), "data": [a["tests"] for a in activity], "color": "--c2"}]}

    pending = att_all.filter(status="pending").count()
    recent = (att_all.exclude(status="in_progress").select_related("student", "test")
              .order_by("-finished_at")[:6])
    graded = att_all.exclude(status="in_progress").filter(status="graded")
    passed = 0
    for score, mx, tsnap in graded.values_list("score", "max_score", "test_snapshot"):
        pp = tsnap.get("pass_percent") or 60
        if mx and score / mx * 100 >= pp:
            passed += 1
    graded_n = graded.count()
    result_chart = {"labels": [_("O'tganlar"), _("O'ta olmaganlar"), _("Tekshiruv kutilmoqda")],
                    "values": [passed, graded_n - passed, pending], "colors": ["--ok", "--bad", "--warn"]}

    # --- Filiallar, moliya va lidlar (Super Admin va Filial admini) ---
    crm_summary = None
    if u.is_manager_role:
        from landing.models import LandingLead
        bid = branch_filter_id(u, request.GET.get("branch"))
        start, end, _ym = month_bounds()
        rows = branch_metrics(start, end, Branch.objects.filter(pk=bid) if bid else Branch.objects.filter(is_active=True))
        trend = finance_trend(bid, 6)
        leads = LandingLead.objects.select_related("branch")
        if bid:
            leads = leads.filter(branch_id=bid)
        debts = debtors(start, end, branch_id=bid)
        cur, prev = trend[-1], trend[-2]
        crm_summary = {
            "branches": Branch.objects.filter(is_active=True) if u.is_admin_role else [], "selected_branch": bid,
            "income": cur["income"], "expense": cur["expense"], "profit": cur["profit"], "prev": prev,
            "new_leads": leads.filter(status="new").count(), "total_leads": leads.count(),
            "overdue": leads.filter(next_contact_at__lt=timezone.now()).exclude(status__in=["enrolled", "closed"]).count(),
            "latest": leads.order_by("-created_at")[:5], "branch_cards": rows[:6], "n_branches": len(rows),
            "debt": sum(d["debt"] for d in debts), "n_debts": len(debts),
            "chart": {"labels": [t["label"] for t in trend], "series": [
                {"label": _("Kirim"), "data": [t["income"] for t in trend], "color": "--c1"},
                {"label": _("Xarajat"), "data": [t["expense"] for t in trend], "color": "--c2"}]},
        }

    return render(request, "staff/dashboard.html", {
        "s": s, "course_bars": course_bars, "test_bars": test_bars, "activity": activity, "pending": pending,
        "recent": recent, "activity_chart": activity_chart, "result_chart": result_chart,
        "is_teacher": is_teacher, "my_groups": my_groups, "my_textbooks": my_textbooks, "my_tests": my_tests,
        "my_courses": my_courses, "group_chart": group_chart, "n_students_domain": len(snap.sids),
        "crm_summary": crm_summary})



# ------------------------------------------------------------------ studentlar
@staff_required
def students(request):
    bid = branch_filter_id(request.user, request.GET.get("branch"))
    qs = students_visible(request.user, bid).select_related("student_profile", "branch")
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(username__icontains=q) |
                       Q(phone__icontains=q))
    g, c, state = request.GET.get("group"), request.GET.get("course"), request.GET.get("state")
    if g and g.isdigit():
        qs = qs.filter(group_memberships__group_id=g)
    if c and c.isdigit():
        qs = qs.filter(Q(course_links__course_id=c) | Q(group_memberships__group__courses=c))
    if request.GET.get("branch") == "none" and request.user.is_admin_role:
        qs = qs.filter(branch__isnull=True)
    if state == "active":
        qs = qs.filter(is_active=True)
    elif state == "inactive":
        qs = qs.filter(is_active=False)
    qs = qs.distinct().order_by("first_name", "last_name", "username")
    page = paginate(request, qs)
    ids = [u.pk for u in page]
    groups = {}
    for gs in GroupStudent.objects.filter(student_id__in=ids).select_related("group"):
        groups.setdefault(gs.student_id, []).append(gs.group.name)
    for u in page:
        u.group_names = ", ".join(groups.get(u.pk, [])) or "—"
    return render(request, "staff/students.html", {
        "page": page, "q": q, "sel_group": g or "", "sel_course": c or "", "state": state or "",
        "branches": branches_for(request.user) if request.user.is_admin_role else [], "sel_branch": request.GET.get("branch", ""),
        "groups": groups_visible(request.user), "courses": Course.objects.filter(is_archived=False),
        "total": qs.count()})


@staff_required
def student_create(request):
    form = StudentForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            user = form.save()
            user.created_by = request.user
            group = form.cleaned_data["group"]
            if request.user.is_branch_admin_role:
                user.branch_id = request.user.branch_id
            elif not user.branch_id:
                user.branch_id = (group.branch_id if group else None) or request.user.branch_id
            user.save(update_fields=["created_by", "branch"])
            set_student_links(user, form.cleaned_data["group"], form.cleaned_data["courses"], request.user)
        log(request, "student_create", f"O'quvchi yaratildi: {user.username}")
        raw_pw = form.generated_password or form.cleaned_data.get("password") or ""
        if raw_pw:
            request.session["_new_student_creds"] = {
                "student_id": user.pk,
                "name": user.display_name,
                "username": user.username,
                "password": raw_pw,
                "phone": user.phone,
                "course": group.name if group else "",
                "linked": bool(group),
            }
        messages.success(request, _("{name} akkaunti yaratildi.", name=user.display_name))
        return redirect("panel:student_detail", pk=user.pk)
    g_map = {
        str(g.pk): {"branch_id": str(g.branch_id or ""), "course_ids": [str(cid) for cid in g.courses.values_list("pk", flat=True)]}
        for g in groups_visible(request.user).prefetch_related("courses")
    }
    return render(request, "staff/form.html", {
        "form": form,
        "title": "Yangi o'quvchi",
        "subtitle": "Login va parolni bo'sh qoldirsangiz avtomatik yaratiladi. Filialni tanlasangiz guruhlar avtomatik saralanadi.",
        "back": reverse("panel:students"),
        "submit": "O'quvchini saqlash",
        "multipart": form.is_multipart(),
        "group_map": g_map,
    })


@staff_required
def global_search(request):
    """Aqlli global qidiruv (Ctrl+K) — barcha bo'limlar bo'yicha real-vaqt JSON."""
    from crm.models import Branch
    from landing.models import LandingLead

    q = (request.GET.get("q") or "").strip()
    if len(q) < 1:
        return JsonResponse({"groups": []})

    u = request.user
    out = []

    stus = students_visible(u).filter(
        Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(username__icontains=q) | Q(phone__icontains=q)
    ).select_related("branch").order_by("first_name", "username")[:6]
    if stus:
        out.append({
            "title": _("O'quvchilar"),
            "items": [{
                "title": s.display_name,
                "sub": " · ".join(x for x in (s.phone, s.username, s.branch.name if s.branch_id else "") if x),
                "url": reverse("panel:student_detail", args=[s.pk]),
            } for s in stus],
        })

    grps = groups_visible(u).filter(
        Q(name__icontains=q) | Q(branch__name__icontains=q) | Q(schedule_text__icontains=q)
    ).select_related("branch")[:5]
    if grps:
        out.append({
            "title": _("Guruhlar"),
            "items": [{
                "title": g.name,
                "sub": " · ".join(x for x in (g.branch.name if g.branch_id else "", g.schedule_text) if x),
                "url": reverse("panel:group_detail", args=[g.pk]),
            } for g in grps],
        })

    crss = Course.objects.filter(is_archived=False).filter(
        Q(title__icontains=q) | Q(subject__name__icontains=q)
    ).select_related("subject")[:5]
    if crss:
        out.append({
            "title": _("Kurslar"),
            "items": [{
                "title": c.title,
                "sub": c.subject.name if c.subject_id else "",
                "url": reverse("panel:course_detail", args=[c.pk]),
            } for c in crss],
        })

    tbs = Textbook.objects.filter(is_archived=False, title__icontains=q).select_related("course")[:4]
    if tbs:
        out.append({
            "title": _("Darsliklar"),
            "items": [{"title": tb.title, "sub": tb.course.title, "url": reverse("panel:textbook_detail", args=[tb.pk])} for tb in tbs],
        })

    tsts = Test.objects.filter(is_archived=False, title__icontains=q).select_related("course")[:4]
    if tsts:
        out.append({
            "title": _("Testlar"),
            "items": [{"title": t.title, "sub": t.course.title, "url": reverse("panel:test_detail", args=[t.pk])} for t in tsts],
        })

    if u.is_manager_role:
        lqs = LandingLead.objects.filter(
            Q(name__icontains=q) | Q(phone__icontains=q) | Q(course__icontains=q)
        ).select_related("branch")
        bid = branch_filter_id(u)  # filiali yo'q menejer hech narsa ko'rmaydi
        if bid:
            lqs = lqs.filter(branch_id=bid)
        lds = list(lqs[:5])
        if lds:
            out.append({
                "title": _("Lidlar"),
                "items": [{
                    "title": ld.name,
                    "sub": f"{ld.phone} · {ld.course}",
                    "url": f"{reverse('panel:landing_leads')}?q={ld.phone}",
                } for ld in lds],
            })

    if u.is_admin_role:
        brs = Branch.objects.filter(Q(name__icontains=q) | Q(city__icontains=q) | Q(address__icontains=q))[:4]
        if brs:
            out.append({
                "title": _("Filiallar"),
                "items": [{"title": b.name, "sub": f"{b.city} · {b.phone}", "url": reverse("panel:crm_branch_edit", args=[b.pk])} for b in brs],
            })
        tchs = User.objects.filter(role=User.ROLE_TEACHER).filter(
            Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(phone__icontains=q) | Q(username__icontains=q)
        )[:4]
        if tchs:
            out.append({
                "title": _("O'qituvchilar"),
                "items": [{"title": tc.display_name, "sub": tc.phone or tc.username, "url": reverse("panel:teacher_edit", args=[tc.pk])} for tc in tchs],
            })

    return JsonResponse({"groups": out})


@staff_required
def student_edit(request, pk):
    user = student_or_404(request, pk)
    form = StudentForm(request.POST or None, instance=user, user=request.user)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            user = form.save()
            if request.user.is_branch_admin_role and user.branch_id != request.user.branch_id:
                user.branch_id = request.user.branch_id
                user.save(update_fields=["branch"])
            set_student_links(user, form.cleaned_data["group"], form.cleaned_data["courses"], request.user)
        log(request, "student_edit", f"O'quvchi tahrirlandi: {user.username}")
        messages.success(request, "O'zgarishlar saqlandi.")
        return redirect("panel:student_detail", pk=user.pk)
    return form_page(request, form, title=_("Tahrirlash: {name}", name=user.display_name),
                     back=reverse("panel:student_detail", args=[pk]))


@staff_required
@require_POST
def student_toggle(request, pk):
    user = student_or_404(request, pk)
    user.is_active = not user.is_active
    user.save(update_fields=["is_active"])
    log(request, "student_toggle", f"{user.username}: {'faollashtirildi' if user.is_active else 'nofaol qilindi'}")
    messages.success(request, "Akkaunt faollashtirildi." if user.is_active else
                     "Akkaunt nofaol qilindi. Tarixiy natijalar saqlanadi.")
    return redirect(request.POST.get("next") or "panel:students")


@staff_required
@require_POST
def student_password(request, pk):
    user = student_or_404(request, pk)
    pw = strong_password()
    user.set_password(pw)
    user.save(update_fields=["password"])
    log(request, "student_password_reset", f"{user.username} paroli yangilandi")
    request.session["bulk_accounts"] = [{"name": user.display_name, "login": user.username, "password": pw}]
    messages.success(request, "Yangi parol yaratildi. Uni faqat hozir ko'rish mumkin — saqlab qo'ying.")
    return redirect("panel:student_bulk_result")


@staff_required
def student_bulk(request):
    form = BulkStudentForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        names = generate_usernames(d["prefix"], d["count"])
        created = []
        try:
            with transaction.atomic():
                for n in names:
                    pw = strong_password()
                    u = User(username=n, first_name="O'quvchi", last_name=n[len(d["prefix"]):].lstrip("0") or n,
                             role="student", created_by=request.user,
                             branch_id=(d["group"].branch_id if d["group"] else None)
                             or (d["branch"].pk if d["branch"] else request.user.branch_id))
                    u.set_password(pw)
                    u.save()
                    set_student_links(u, d["group"], d["courses"], request.user)
                    created.append({"name": u.display_name, "login": n, "password": pw})
        except IntegrityError:
            messages.error(request, "Loginlar yaratishda to'qnashuv yuz berdi. Qayta urinib ko'ring.")
            return render(request, "staff/student_bulk.html", {"form": form})
        request.session["bulk_accounts"] = created
        log(request, "student_bulk_create", f"{len(created)} ta o'quvchi avtomatik yaratildi")
        messages.success(request, _("{n} ta akkaunt yaratildi.", n=len(created)))
        return redirect("panel:student_bulk_result")
    return render(request, "staff/student_bulk.html", {"form": form})


@staff_required
def student_bulk_result(request):
    if request.GET.get("clear"):
        request.session.pop("bulk_accounts", None)
        request.session.pop("import_errors", None)
        return redirect("panel:students")
    return render(request, "staff/student_bulk_result.html", {
        "accounts": request.session.get("bulk_accounts", []), "errors": request.session.get("import_errors", [])})


@staff_required
def student_bulk_export(request, fmt):
    acc = request.session.get("bulk_accounts")
    if not acc:
        messages.error(request, "Yuklab olish uchun akkauntlar ro'yxati topilmadi.")
        return redirect("panel:students")
    rows = [[i, a["name"], a["login"], a["password"]] for i, a in enumerate(acc, 1)]
    log(request, "student_credentials_export", f"{len(rows)} ta akkaunt ma'lumoti yuklab olindi ({fmt})")
    return export_response("pdf" if fmt == "pdf" else "xlsx", "O'quvchi akkauntlari",
                           ["№", "F.I.Sh.", "Login", "Parol"], rows, "oquvchi_akkauntlari")


@staff_required
def student_detail(request, pk):
    user = student_or_404(request, pk)
    d = st.student_detail(user)
    last = getattr(getattr(user, "student_profile", None), "last_activity", None)
    scores = [t["best"] for t in d["tests"] if t["best"] is not None]
    d["avg_test"] = round(sum(scores) / len(scores), 1) if scores else None
    att = dict(Attendance.objects.filter(student=user).values_list("status").annotate(c=Count("id")).order_by())
    finance = None
    if request.user.is_manager_role:
        start, end, _ym = month_bounds()
        pays = Payment.objects.filter(student=user).select_related("group", "branch")
        finance = {"pays": pays[:12], "total": pays.aggregate(s=Sum("amount"))["s"] or 0,
                   "debts": debtors(start, end, student_id=user.pk)}
    new_creds = request.session.get("_new_student_creds")
    if new_creds and new_creds.get("student_id") == user.pk:
        request.session.pop("_new_student_creds", None)
    else:
        new_creds = None
    return render(request, "staff/student_detail.html", {
        "u": user, "d": d, "last": last, "new_creds": new_creds, "att": att, "att_total": sum(att.values()),
        "att_rate": round((att.get("present", 0) + att.get("late", 0)) * 100 / sum(att.values())) if att else None,
        "finance": finance})


# ------------------------------------------------------------------ o'qituvchilar / tizim
@staff_required
def profile(request):
    from django.contrib.auth import update_session_auth_hash
    from django.contrib.auth.forms import PasswordChangeForm
    u = request.user
    info_form = StaffProfileForm(
        request.POST if request.POST.get("form_kind") == "info" else None,
        instance=u,
    )
    pw_form = PasswordChangeForm(
        u,
        request.POST if request.POST.get("form_kind") == "password" else None,
    )
    for f in pw_form.fields.values():
        f.widget.attrs["class"] = "input"

    if request.method == "POST":
        kind = request.POST.get("form_kind")
        if kind == "info" and info_form.is_valid():
            info_form.save()
            log(request, "profile_update", "Profil ma'lumotlari yangilandi")
            messages.success(request, "Profil ma'lumotlari saqlandi.")
            return redirect("panel:profile")
        if kind == "password" and pw_form.is_valid():
            user = pw_form.save()
            update_session_auth_hash(request, user)
            log(request, "password_change", "Parol o'zgartirildi")
            messages.success(request, "Parol yangilandi.")
            return redirect("panel:profile")

    my_groups = list(
        Group.objects.filter(is_archived=False)
        .filter(teachers=u) if u.is_teacher_role else Group.objects.filter(is_archived=False)
    )[:12]
    n_students = students_visible(u).count()
    n_textbooks = Textbook.objects.filter(is_archived=False, created_by=u).count() if u.is_teacher_role else Textbook.objects.filter(is_archived=False).count()
    n_tests = Test.objects.filter(is_archived=False, created_by=u).count() if u.is_teacher_role else Test.objects.filter(is_archived=False).count()
    recent_logs = ActivityLog.objects.filter(actor=u)[:8]
    bio = getattr(getattr(u, "teacher_profile", None), "bio", "") if u.is_teacher_role else ""
    return render(request, "staff/profile.html", {
        "info_form": info_form,
        "pw_form": pw_form,
        "my_groups": my_groups,
        "n_groups": len(my_groups),
        "n_students": n_students,
        "n_textbooks": n_textbooks,
        "n_tests": n_tests,
        "recent_logs": recent_logs,
        "bio": bio,
    })


@admin_required
def teachers(request):
    qs = User.objects.filter(role="teacher").select_related("branch", "teacher_profile").annotate(
        n_groups=Count("teaching_groups", filter=Q(teaching_groups__is_archived=False), distinct=True),
        n_students=Count("teaching_groups__memberships__student",
                         filter=Q(teaching_groups__is_archived=False), distinct=True)).order_by("first_name", "username")
    bid = request.GET.get("branch", "")
    if bid.isdigit():
        qs = qs.filter(branch_id=bid)
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(username__icontains=q))
    return render(request, "staff/teachers.html", {"page": paginate(request, qs, 24), "q": q, "sel_branch": bid,
                                                   "branches": Branch.objects.filter(is_active=True)})


@manager_required
def teacher_detail(request, pk):
    """O'qituvchi sahifasi: guruhlari, o'quvchilar natijasi, yaratgan materiallari."""
    qs = User.objects.filter(role="teacher")
    if request.user.is_branch_admin_role:
        qs = qs.filter(Q(branch_id=request.user.branch_id or -1)
                       | Q(teaching_groups__branch_id=request.user.branch_id or -1)).distinct()
    t = get_object_or_404(qs, pk=pk)
    groups = list(Group.objects.filter(teachers=t, is_archived=False).select_related("branch").prefetch_related("courses"))
    snap = st.Snapshot(st.Filters({}, user=request.user))
    rows, everyone = [], set()
    for g in groups:
        ids = snap.group_members.get(g.pk, set()) & snap.sids
        everyone |= ids
        percs = [snap.student_percent(s) for s in ids]
        rows.append({"g": g, "n": len(ids), "progress": round(sum(percs) / len(percs), 1) if percs else 0,
                     "test": snap.avg_test(ids)})
    names = {u.pk: u for u in snap.students}
    top = sorted(((names[s], snap.student_test_avg(s), snap.student_percent(s)) for s in everyone),
                 key=lambda x: (-(x[1] or 0), -x[2]))[:10]
    marks = Attendance.objects.filter(group__in=groups)
    n_marks = marks.count()
    percs = [snap.student_percent(s) for s in everyone]
    return render(request, "staff/teacher_detail.html", {
        "t": t, "bio": getattr(getattr(t, "teacher_profile", None), "bio", ""), "rows": rows, "top": top,
        "n_students": len(everyone), "avg_progress": round(sum(percs) / len(percs), 1) if percs else 0,
        "avg_test": snap.avg_test(everyone),
        "att_rate": round(marks.filter(status__in=["present", "late"]).count() * 100 / n_marks) if n_marks else None,
        "textbooks": Textbook.objects.filter(created_by=t, is_archived=False).select_related("course"),
        "tests": Test.objects.filter(created_by=t, is_archived=False).select_related("course"),
        "chart": {"labels": [r["g"].name for r in rows], "series": [
            {"label": _("O'zlashtirish %"), "data": [r["progress"] for r in rows], "color": "--c1"},
            {"label": _("Test %"), "data": [r["test"] or 0 for r in rows], "color": "--c2"}]}})


@admin_required
@require_POST
def teacher_delete(request, pk):
    t = get_object_or_404(User, pk=pk, role=User.ROLE_TEACHER)
    name = t.display_name
    try:
        t.delete()
        log(request, "teacher_delete", f"O'qituvchi o'chirildi: {name}")
        messages.success(request, _("«{name}» o'qituvchi o'chirildi.", name=name))
    except Exception:
        t.is_active = False
        t.save(update_fields=["is_active"])
        log(request, "teacher_deactivate", f"O'qituvchi nofaol qilindi: {name}")
        messages.info(request, _("«{name}» ning tarixiy ma'lumotlari borligi uchun akkaunti nofaol qilindi.", name=name))
    return redirect("panel:teachers")


@admin_required
def teacher_create(request):
    form = TeacherForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        u = form.save()
        u.created_by = request.user
        u.save(update_fields=["created_by"])
        log(request, "teacher_create", f"O'qituvchi yaratildi: {u.username}")
        messages.success(request, "O'qituvchi akkaunti yaratildi.")
        return redirect("panel:teachers")
    return form_page(request, form, title="Yangi o'qituvchi", back=reverse("panel:teachers"))


@admin_required
def teacher_edit(request, pk):
    u = get_object_or_404(User, pk=pk, role="teacher")
    form = TeacherForm(request.POST or None, instance=u)
    if request.method == "POST" and form.is_valid():
        form.save()
        log(request, "teacher_edit", f"O'qituvchi tahrirlandi: {u.username}")
        messages.success(request, "O'zgarishlar saqlandi.")
        return redirect("panel:teachers")
    return form_page(request, form, title=_("Tahrirlash: {name}", name=u.display_name), back=reverse("panel:teachers"))


@admin_required
def platform_settings(request):
    form = SettingsForm(request.POST or None, instance=PlatformSetting.get())
    if request.method == "POST" and form.is_valid():
        form.save()
        log(request, "settings_update", "Platforma sozlamalari yangilandi")
        messages.success(request, "Sozlamalar saqlandi.")
        return redirect("panel:settings")
    from django.conf import settings as dj_settings
    is_sqlite = "sqlite" in dj_settings.DATABASES["default"]["ENGINE"]
    return render(request, "staff/settings.html", {
        "form": form,
        "is_sqlite": is_sqlite,
        "db_name": "SQLite" if is_sqlite else "PostgreSQL",
    })


@admin_required
def bot_settings(request):
    """Telegram bot: ulanish, matnlar, bildirishnomalar va yopiq guruhlar."""
    from core.telegram import check_chat_admin, get_bot_info, get_telegram_config
    from crm.models import BotUser
    cfg = PlatformSetting.get()
    form = BotSettingsForm(request.POST or None, instance=cfg)
    action = request.POST.get("action")
    if request.method == "POST" and action == "check_group":
        ok, detail = check_chat_admin(request.POST.get("group_id", "").strip())
        (messages.success if ok else messages.error)(
            request, _("Bot «{name}» guruhida admin — hammasi tayyor.", name=detail) if ok else detail)
        return redirect("panel:bot_settings")
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        log(request, "bot_settings_update", "Telegram bot sozlamalari yangilandi")
        if obj.telegram_bot_token and ("telegram_bot_token" in form.changed_data or not obj.telegram_bot_username):
            ok, info = get_bot_info(obj.telegram_bot_token)
            if ok:
                obj.telegram_bot_username = info.get("username") or obj.telegram_bot_username
                obj.save(update_fields=["telegram_bot_username"])
                messages.success(request, _("Bot topildi: @{username}", username=obj.telegram_bot_username))
            else:
                messages.warning(request, _("Sozlama saqlandi, lekin Telegram tokenni tasdiqlamadi: {error}", error=info))
                return redirect("panel:bot_settings")
        messages.success(request, "Sozlamalar saqlandi.")
        return redirect("panel:bot_settings")
    token, chat = get_telegram_config()
    finals = Test.objects.filter(is_archived=False, is_final_exam=True).select_related("course").annotate(
        n_in=Count("telegram_invites", filter=Q(telegram_invites__status="approved")))
    from core.schedule import parse_schedule
    unread = [g for g in Group.objects.filter(is_archived=False).order_by("name") if not parse_schedule(g.schedule_text)]
    return render(request, "staff/bot_settings.html", {
        "unread_groups": unread,
        "form": form, "cfg": cfg, "has_token": bool(token), "has_chat": bool(chat), "finals": finals,
        "bot_users": BotUser.objects.count(), "bound": User.objects.filter(role="student", telegram_id__isnull=False).count(),
        "branches": Branch.objects.filter(is_active=True)})


@admin_required
def broadcasts(request):
    """Bot orqali ommaviy xabar: yozish, ko'rib chiqish, tasdiqlash va natija."""
    from core.outbox import broadcast_chats, cancel_broadcast, start_broadcast
    from crm.models import BotMessage, Broadcast
    draft = Broadcast.objects.filter(pk=request.GET.get("draft") or 0, status=Broadcast.DRAFT).first() \
        if (request.GET.get("draft") or "").isdigit() else None
    action = request.POST.get("action")
    if action in ("send", "cancel", "delete"):
        b = get_object_or_404(Broadcast, pk=request.POST.get("id"))
        if action == "send":
            n = start_broadcast(b)
            if n:
                log(request, "broadcast_send", f"Ommaviy xabar #{b.pk}: {n} kishiga")
                messages.success(request, _("Xabar {n} kishiga yuborilmoqda.", n=n))
            else:
                messages.warning(request, "Bu xabar allaqachon yuborilgan yoki oluvchisi yo'q.")
        elif action == "cancel":
            n = cancel_broadcast(b)
            log(request, "broadcast_cancel", f"Ommaviy xabar #{b.pk} to'xtatildi: {n} ta")
            messages.success(request, _("To'xtatildi: {n} kishiga yuborilmadi.", n=n))
        elif b.status == Broadcast.DRAFT:
            b.delete()
            messages.success(request, "Qoralama o'chirildi.")
        return redirect("panel:broadcasts")
    form = BroadcastForm(request.POST or None, instance=draft)
    if request.method == "POST" and form.is_valid():
        b = form.save(commit=False)
        b.created_by = request.user
        b.save()
        return redirect(f"{reverse('panel:broadcasts')}?draft={b.pk}")

    def n(*status):
        return Count("messages", filter=Q(messages__status__in=status))
    rows = Broadcast.objects.exclude(status=Broadcast.DRAFT).select_related("created_by", "branch", "group").annotate(
        total=Count("messages"), n_sent=n(BotMessage.SENT), n_wait=n(BotMessage.QUEUED, BotMessage.SENDING),
        n_bad=n(BotMessage.FAILED, BotMessage.BLOCKED)).order_by("-queued_at", "-id")
    return render(request, "staff/broadcasts.html", {
        "form": form, "draft": draft, "n_to": len(broadcast_chats(draft)) if draft else 0,
        "page": paginate(request, rows, 15), "cfg": PlatformSetting.get()})


@admin_required
def integrations(request):
    """Instagram / Meta Lead Ads, Yuboraman va Pixel ulanishlari."""
    from core.telegram import public_base_url
    cfg = PlatformSetting.get()
    form = IntegrationForm(request.POST or None, instance=cfg)
    if request.method == "POST" and form.is_valid():
        form.save()
        log(request, "integrations_update", "Integratsiya sozlamalari yangilandi")
        messages.success(request, "Sozlamalar saqlandi.")
        return redirect("panel:integrations")
    base = public_base_url(request)
    return render(request, "staff/integrations.html", {
        "form": form, "cfg": cfg, "base": base, "logs": IntegrationLog.objects.select_related("lead")[:12],
        "meta_url": base + reverse("meta_webhook"), "yub_url": base + reverse("yuboraman_webhook"),
        "meta_ready": bool(cfg.meta_app_secret and cfg.meta_page_token)})


@staff_required
def student_import(request):
    """Excel fayldan o'quvchilarni ommaviy qo'shish."""
    from accounts.services import import_students_xlsx
    form = ImportStudentsForm(request.POST or None, request.FILES or None, user=request.user)
    errors = []
    if request.method == "POST" and form.is_valid():
        branch = form.cleaned_data["branch"] or request.user.branch
        if request.user.is_branch_admin_role:
            branch = request.user.branch
        try:
            with transaction.atomic():
                created, errors = import_students_xlsx(form.cleaned_data["file"], request.user, branch)
        except Exception:
            created, errors = [], [_("Faylni o'qib bo'lmadi. Shablonni yuklab olib, shu ko'rinishda to'ldiring.")]
        if created:
            request.session["bulk_accounts"] = created
            request.session["import_errors"] = errors[:50]
            log(request, "student_import", f"Excel: {len(created)} ta o'quvchi, {len(errors)} ta xato")
            messages.success(request, _("{n} ta o'quvchi import qilindi.", n=len(created)))
            return redirect("panel:student_bulk_result")
    return render(request, "staff/student_import.html", {"form": form, "errors": errors})


@staff_required
def student_import_template(request):
    from django.http import HttpResponse
    from accounts.services import import_template_xlsx
    resp = HttpResponse(import_template_xlsx(),
                        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = 'attachment; filename="oquvchilar_shablon.xlsx"'
    return resp


@admin_required
@require_POST
def telegram_test(request):
    from core.telegram import send_telegram_message
    ok, detail = send_telegram_message(
        "✅ <b>Premium Logist</b>\nTelegram bildirishnomasi ulandi. Yangi lidlar shu yerga keladi.",
        async_send=False,
    )
    if ok:
        log(request, "telegram_test", "Telegram test xabari yuborildi")
        messages.success(request, "Test xabari Telegramga muvaffaqiyatli yuborildi!")
    else:
        messages.error(request, detail)
    return redirect("panel:bot_settings")


@admin_required
@require_POST
def db_backup(request):
    import sqlite3
    import tempfile
    from django.conf import settings as dj_settings
    from django.http import FileResponse
    db_cfg = dj_settings.DATABASES["default"]
    if "sqlite" not in db_cfg["ENGINE"]:
        messages.error(request, "PostgreSQL zaxira nusxasi serverda pg_dump orqali olinadi.")
        return redirect("panel:settings")
    src_path = str(db_cfg["NAME"])
    if src_path == ":memory:" or not src_path:
        messages.error(request, "In-memory bazadan zaxira nusxa olib bo'lmaydi.")
        return redirect("panel:settings")
    tmp = tempfile.NamedTemporaryFile(prefix="lms_backup_", suffix=".sqlite3", delete=False)
    tmp_path = tmp.name
    tmp.close()
    src = sqlite3.connect(src_path)
    dst = sqlite3.connect(tmp_path)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    log(request, "db_backup", "Ma'lumotlar bazasi zaxira nusxasi yuklab olindi")
    stamp = timezone.localtime().strftime("%Y%m%d_%H%M%S")
    fh = open(tmp_path, "rb")
    resp = FileResponse(fh, as_attachment=True, filename=f"logistics_lms_backup_{stamp}.sqlite3")
    orig_close = resp.close
    def _cleanup():
        orig_close()
        try:
            import os
            os.remove(tmp_path)
        except OSError:
            pass
    resp.close = _cleanup
    return resp


@admin_required
def activity(request):
    qs = ActivityLog.objects.all()
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(actor_name__icontains=q) | Q(action__icontains=q) | Q(detail__icontains=q))
    return render(request, "staff/activity.html", {"page": paginate(request, qs, 40), "q": q})


# ------------------------------------------------------------------ kurslar
@staff_required
def courses(request):
    qs = Course.objects.filter(is_archived=False).annotate(
        n_textbooks=Count("textbooks", filter=Q(textbooks__is_archived=False), distinct=True),
        n_groups=Count("groups", filter=Q(groups__is_archived=False), distinct=True),
        n_tests=Count("tests", filter=Q(tests__is_archived=False), distinct=True))
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(description__icontains=q))
    subj = request.GET.get("subject", "")
    if subj.isdigit():
        qs = qs.filter(subject_id=subj)
    qs = qs.select_related("subject", "branch").order_by("title")
    page = paginate(request, qs, 24)
    for c in page:
        c.n_students = course_students(c).count()
    return render(request, "staff/courses.html", {"page": page, "q": q, "sel_subject": subj,
                                                  "subjects": Subject.objects.filter(is_active=True)})


@staff_required
def course_create(request):
    form = CourseForm(request.POST or None, request.FILES or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        c = form.save(commit=False)
        c.created_by = request.user
        c.save()
        log(request, "course_create", f"Kurs yaratildi: {c.title}")
        messages.success(request, "Kurs yaratildi.")
        return redirect("panel:course_detail", pk=c.pk)
    return form_page(request, form, title="Yangi kurs", back=reverse("panel:courses"))


@staff_required
def course_edit(request, pk):
    c = get_object_or_404(Course, pk=pk, is_archived=False)
    form = CourseForm(request.POST or None, request.FILES or None, instance=c, user=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        log(request, "course_edit", f"Kurs tahrirlandi: {c.title}")
        messages.success(request, "Kurs yangilandi.")
        return redirect("panel:course_detail", pk=c.pk)
    return form_page(request, form, title=_("Kursni tahrirlash"), back=reverse("panel:course_detail", args=[pk]))


@staff_required
@require_POST
def course_archive(request, pk):
    c = get_object_or_404(Course, pk=pk)
    c.is_archived = True
    c.save(update_fields=["is_archived"])
    log(request, "course_archive", f"Kurs arxivlandi: {c.title}")
    messages.success(request, "Kurs o'chirildi (arxivga olindi). O'quvchilarning tarixiy natijalari saqlanadi.")
    return redirect("panel:courses")


@staff_required
def course_detail(request, pk):
    c = get_object_or_404(Course, pk=pk, is_archived=False)
    individual = StudentCourse.objects.filter(student__in=students_visible(request.user), course=c).select_related("student")
    taken = individual.values_list("student_id", flat=True)
    return render(request, "staff/course_detail.html", {
        "c": c, "individual": individual,
        "groups": c.groups.filter(is_archived=False).annotate(n=Count("memberships")),
        "textbooks": c.textbooks.filter(is_archived=False).annotate(
            n=Count("lessons", filter=Q(lessons__is_archived=False))),
        "tests": c.tests.filter(is_archived=False),
        "n_students": course_students(c).count(),
        "candidates": students_visible(request.user).filter(is_active=True).exclude(pk__in=taken)
        .order_by("first_name", "last_name")[:500]})


@staff_required
@require_POST
def course_students_update(request, pk):
    c = get_object_or_404(Course, pk=pk, is_archived=False)
    action = request.POST.get("action")
    if action == "add":
        ids = [i for i in request.POST.getlist("students") if i.isdigit()]
        valid = students_visible(request.user).filter(pk__in=ids)
        StudentCourse.objects.bulk_create([StudentCourse(student=u, course=c, assigned_by=request.user)
                                           for u in valid], ignore_conflicts=True)
        notify(valid, "Sizga yangi kurs biriktirildi", c.title, reverse("portal:course_detail", args=[c.pk]))
        log(request, "course_assign", f"{c.title}: {valid.count()} ta o'quvchi biriktirildi")
        messages.success(request, _("{n} ta o'quvchi kursga biriktirildi.", n=valid.count()))
    elif action == "remove":
        sid = request.POST.get("student", "")
        if sid.isdigit() and students_visible(request.user).filter(pk=sid).exists():
            StudentCourse.objects.filter(course=c, student_id=sid).delete()
            log(request, "course_unassign", f"{c.title}: o'quvchi #{sid} chiqarildi")
            messages.success(request, "O'quvchi kursdan chiqarildi.")
    return redirect("panel:course_detail", pk=pk)


# ------------------------------------------------------------------ guruhlar
@staff_required
def groups(request):
    bid = branch_filter_id(request.user, request.GET.get("branch"))
    qs = groups_visible(request.user, bid).select_related("branch").annotate(
        n=Count("memberships", distinct=True)).prefetch_related("courses", "teachers")
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(description__icontains=q) | Q(courses__title__icontains=q)).distinct()
    return render(request, "staff/groups.html", {
        "page": paginate(request, qs.order_by("name"), 24), "q": q, "sel_branch": bid,
        "branches": branches_for(request.user) if request.user.is_admin_role else []})


@staff_required
def group_create(request):
    form = GroupForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        g = form.save()
        if not g.branch_id and request.user.branch_id:
            g.branch_id = request.user.branch_id
            g.save(update_fields=["branch"])
        if request.user.role == "teacher":
            g.teachers.add(request.user)
        log(request, "group_create", f"Guruh yaratildi: {g.name}")
        messages.success(request, "Guruh yaratildi. Endi o'quvchilarni qo'shing.")
        return redirect("panel:group_detail", pk=g.pk)
    return form_page(request, form, title="Yangi guruh", back=reverse("panel:groups"))


@staff_required
def group_edit(request, pk):
    g = get_object_or_404(groups_visible(request.user), pk=pk)
    form = GroupForm(request.POST or None, instance=g, user=request.user)
    if request.method == "POST" and form.is_valid():
        before = set(g.courses.values_list("pk", flat=True))
        g = form.save()
        added = set(g.courses.values_list("pk", flat=True)) - before
        if added:
            notify(g.students.filter(is_active=True), "Sizga yangi kurs biriktirildi",
                   ", ".join(Course.objects.filter(pk__in=added).values_list("title", flat=True)), "/student/courses/")
        log(request, "group_edit", f"Guruh tahrirlandi: {g.name}")
        messages.success(request, "Guruh yangilandi.")
        return redirect("panel:group_detail", pk=g.pk)
    return form_page(request, form, title="Guruhni tahrirlash", back=reverse("panel:group_detail", args=[pk]))


@staff_required
@require_POST
def group_archive(request, pk):
    g = get_object_or_404(groups_visible(request.user), pk=pk)
    g.is_archived, g.archived_at = True, timezone.now()
    g.save(update_fields=["is_archived", "archived_at"])
    log(request, "group_archive", f"Guruh arxivlandi: {g.name}")
    messages.success(request, "Guruh o'chirildi (arxivga olindi).")
    return redirect("panel:groups")


@staff_required
def group_detail(request, pk):
    g = get_object_or_404(groups_visible(request.user), pk=pk)
    members = GroupStudent.objects.filter(group=g).select_related("student").order_by("student__first_name")
    taken = members.values_list("student_id", flat=True)
    snap = st.Snapshot(st.Filters({"group": pk}, user=request.user))
    for m in members:
        m.percent = snap.student_percent(m.student_id)
    return render(request, "staff/group_detail.html", {
        "g": g, "members": members, "courses": g.courses.filter(is_archived=False),
        "candidates": students_visible(request.user).filter(is_active=True).exclude(pk__in=taken)
        .order_by("first_name", "last_name")[:500],
        "other_groups": groups_visible(request.user).exclude(pk=pk)})


@staff_required
@require_POST
def group_members_update(request, pk):
    g = get_object_or_404(groups_visible(request.user), pk=pk)
    action = request.POST.get("action")
    if action == "add":
        ids = [i for i in request.POST.getlist("students") if i.isdigit()]
        valid = list(students_visible(request.user).filter(pk__in=ids))
        GroupStudent.objects.bulk_create([GroupStudent(group=g, student=u) for u in valid], ignore_conflicts=True)
        notify(valid, "Siz guruhga qo'shildingiz", g.name, "/student/courses/")
        log(request, "group_add", f"{g.name}: {len(valid)} ta o'quvchi qo'shildi")
        messages.success(request, _("{n} ta o'quvchi guruhga qo'shildi.", n=len(valid)))
    elif action == "remove":
        sid = request.POST.get("student", "")
        if sid.isdigit() and students_visible(request.user).filter(pk=sid).exists():
            remove_memberships(GroupStudent.objects.filter(group=g, student_id=sid))
            log(request, "group_remove", f"{g.name}: o'quvchi #{sid} chiqarildi")
            messages.success(request, "O'quvchi guruhdan chiqarildi.")
    elif action == "move":
        sid, to = request.POST.get("student", ""), request.POST.get("to", "")
        target = groups_visible(request.user).filter(pk=to).first() if to.isdigit() else None
        if sid.isdigit() and target and students_visible(request.user).filter(pk=sid).exists():
            with transaction.atomic():
                remove_memberships(GroupStudent.objects.filter(group=g, student_id=sid))
                GroupStudent.objects.get_or_create(group=target, student_id=sid)
            log(request, "group_move", f"o'quvchi #{sid}: {g.name} → {target.name}")
            messages.success(request, _("O'quvchi «{name}» guruhiga o'tkazildi.", name=target.name))
        else:
            messages.error(request, "O'tkazish uchun guruhni tanlang.")
    return redirect("panel:group_detail", pk=pk)


# ------------------------------------------------------------------ darsliklar va darslar
@staff_required
def textbooks(request):
    qs = Textbook.objects.filter(is_archived=False, course__is_archived=False).select_related("course").annotate(
        n=Count("lessons", filter=Q(lessons__is_archived=False)))
    c = request.GET.get("course")
    if c and c.isdigit():
        qs = qs.filter(course_id=c)
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(description__icontains=q) | Q(course__title__icontains=q))
    return render(request, "staff/textbooks.html", {"page": paginate(request, qs.order_by("course__title", "title"), 12),
                                                    "courses": Course.objects.filter(is_archived=False),
                                                    "sel_course": c or "", "q": q})


@staff_required
def textbook_create(request):
    form = TextbookForm(request.POST or None, request.FILES or None, initial={"course": request.GET.get("course")})
    if request.method == "POST" and form.is_valid():
        t = form.save(commit=False)
        t.created_by = request.user
        t.save()
        log(request, "textbook_create", f"Darslik yaratildi: {t.title}")
        messages.success(request, "Darslik yaratildi. Endi darslar qo'shing.")
        return redirect("panel:textbook_detail", pk=t.pk)
    return form_page(request, form, title="Yangi darslik", back=reverse("panel:textbooks"))


@staff_required
def textbook_edit(request, pk):
    t = get_object_or_404(Textbook, pk=pk, is_archived=False)
    form = TextbookForm(request.POST or None, request.FILES or None, instance=t)
    if request.method == "POST" and form.is_valid():
        form.save()
        log(request, "textbook_edit", f"Darslik tahrirlandi: {t.title}")
        messages.success(request, "Darslik yangilandi.")
        return redirect("panel:textbook_detail", pk=pk)
    return form_page(request, form, title="Darslikni tahrirlash", back=reverse("panel:textbook_detail", args=[pk]))


@staff_required
@require_POST
def textbook_archive(request, pk):
    t = get_object_or_404(Textbook, pk=pk)
    t.is_archived = True
    t.save(update_fields=["is_archived"])
    log(request, "textbook_archive", f"Darslik arxivlandi: {t.title}")
    messages.success(request, "Darslik o'chirildi (arxivga olindi).")
    return redirect("panel:textbooks")


@staff_required
def textbook_detail(request, pk):
    t = get_object_or_404(Textbook.objects.select_related("course"), pk=pk, is_archived=False)
    lessons = list(t.lessons.filter(is_archived=False))
    n_students = course_students(t.course).count()
    counts = dict(LessonProgress.objects.filter(lesson__in=lessons, completed=True, student__role="student")
                  .values_list("lesson_id").annotate(c=Count("id")))
    for l in lessons:
        l.done = counts.get(l.pk, 0)
        l.percent = st.pct(l.done, n_students)
    return render(request, "staff/textbook_detail.html", {"t": t, "lessons": lessons, "n_students": n_students,
                                                          "tests": t.tests.filter(is_archived=False)})


@staff_required
def lesson_create(request, pk):
    t = get_object_or_404(Textbook, pk=pk, is_archived=False)
    nxt = (t.lessons.order_by("-order").values_list("order", flat=True).first() or 0) + 1
    form = LessonForm(request.POST or None, request.FILES or None, initial={"order": nxt, "kind": request.GET.get("kind", "text")})
    if request.method == "POST" and form.is_valid():
        l = form.save(commit=False)
        l.textbook = t
        l.save()
        doc = form.cleaned_data.get("document_file")
        if doc:
            doc_title = (form.cleaned_data.get("document_title") or "").strip() or doc.name[:180]
            LessonMaterial.objects.create(lesson=l, title=doc_title, file=doc)
        log(request, "lesson_create", f"Dars qo'shildi: {l.title} ({t.title})")
        if t.status == "published":
            notify(course_students(t.course).filter(is_active=True), "Yangi dars qo'shildi",
                   f"{t.title}: {l.title}", reverse("portal:lesson", args=[l.pk]))
        messages.success(request, "Dars qo'shildi. Endi PDF yoki Word faylni yuklang." if l.kind == "file" and not doc else "Dars qo'shildi.")
        return redirect("panel:lesson_detail", pk=l.pk)
    return render(request, "staff/lesson_form.html", {"form": form, "t": t, "title": "Yangi dars",
                                                       "back": reverse("panel:textbook_detail", args=[pk])})


@staff_required
def lesson_edit(request, pk):
    l = get_object_or_404(Lesson.objects.select_related("textbook"), pk=pk, is_archived=False)
    form = LessonForm(request.POST or None, request.FILES or None, instance=l)
    if request.method == "POST" and form.is_valid():
        form.save()
        doc = form.cleaned_data.get("document_file")
        if doc:
            doc_title = (form.cleaned_data.get("document_title") or "").strip() or doc.name[:180]
            LessonMaterial.objects.create(lesson=l, title=doc_title, file=doc)
        log(request, "lesson_edit", f"Dars tahrirlandi: {l.title}")
        messages.success(request, "Dars yangilandi.")
        return redirect("panel:lesson_detail", pk=pk)
    return render(request, "staff/lesson_form.html", {"form": form, "t": l.textbook, "title": "Darsni tahrirlash",
                                                       "back": reverse("panel:lesson_detail", args=[pk]), "lesson": l})


@staff_required
@require_POST
def lesson_archive(request, pk):
    l = get_object_or_404(Lesson, pk=pk)
    l.is_archived = True
    l.save(update_fields=["is_archived"])
    log(request, "lesson_archive", f"Dars arxivlandi: {l.title}")
    messages.success(request, "Dars o'chirildi (arxivga olindi). O'zlashtirish tarixi saqlanadi.")
    return redirect("panel:textbook_detail", pk=l.textbook_id)


@staff_required
@require_POST
def lesson_move(request, pk, direction):
    l = get_object_or_404(Lesson, pk=pk, is_archived=False)
    items = list(l.textbook.lessons.filter(is_archived=False).order_by("order", "id"))
    i = next((k for k, x in enumerate(items) if x.pk == l.pk), None)
    if i is not None:
        j = i - 1 if direction == "up" else i + 1
        if 0 <= j < len(items):
            items[i], items[j] = items[j], items[i]
        for n, x in enumerate(items, 1):
            if x.order != n:
                Lesson.objects.filter(pk=x.pk).update(order=n)
    return redirect("panel:textbook_detail", pk=l.textbook_id)


@staff_required
def lesson_detail(request, pk):
    l = get_object_or_404(Lesson.objects.select_related("textbook", "textbook__course"), pk=pk, is_archived=False)
    studs = list(course_students(l.textbook.course).filter(is_active=True, pk__in=students_visible(request.user))
                 .order_by("first_name", "last_name"))
    prog = {p.student_id: p for p in LessonProgress.objects.filter(lesson=l)}
    rows = []
    for u in studs:
        p = prog.get(u.pk)
        rows.append({"u": u, "p": p, "state": "done" if p and p.completed else "viewed" if p and p.viewed_at
                     else "started" if p else "none"})
    done = sum(1 for r in rows if r["state"] == "done")
    viewed = sum(1 for r in rows if r["state"] in ("done", "viewed") or (r["p"] and r["p"].viewed_at))
    return render(request, "staff/lesson_detail.html", {
        "l": l, "rows": rows, "done": done, "viewed": viewed, "total": len(rows), "percent": st.pct(done, len(rows)),
        "material_form": MaterialForm()})


@staff_required
@require_POST
def material_add(request, pk):
    l = get_object_or_404(Lesson, pk=pk, is_archived=False)
    form = MaterialForm(request.POST, request.FILES)
    if form.is_valid():
        m = form.save(commit=False)
        m.lesson = l
        if not m.title:
            m.title = request.FILES["file"].name[:180]
        m.save()
        log(request, "material_add", f"Fayl yuklandi: {m.title} ({l.title})")
        messages.success(request, "Fayl yuklandi.")
    else:
        messages.error(request, " ".join(e for errs in form.errors.values() for e in errs))
    return redirect("panel:lesson_detail", pk=pk)


@staff_required
@require_POST
def material_delete(request, pk):
    m = get_object_or_404(LessonMaterial, pk=pk)
    lid = m.lesson_id
    m.file.delete(save=False)
    m.delete()
    log(request, "material_delete", f"Fayl o'chirildi: {m.title}")
    messages.success(request, "Fayl o'chirildi.")
    return redirect("panel:lesson_detail", pk=lid)


@staff_required
@require_POST
def editor_upload_image(request):
    f = request.FILES.get("image")
    if not f:
        return JsonResponse({"error": "Rasm tanlanmadi."}, status=400)
    from django.core.exceptions import ValidationError
    from django.core.files.storage import default_storage
    from PIL import Image
    import uuid, os
    try:
        FileValidator("image")(f)
        Image.open(f).verify()
        f.seek(0)
    except (ValidationError, Exception) as e:
        msg = e.messages[0] if isinstance(e, ValidationError) else "Rasm fayli yaroqsiz."
        return JsonResponse({"error": msg}, status=400)
    name = default_storage.save(f"lesson_images/{uuid.uuid4().hex}{os.path.splitext(f.name)[1].lower()}", f)
    return JsonResponse({"url": "/media/" + name})


# ------------------------------------------------------------------ testlar
@staff_required
def tests(request):
    qs = Test.objects.filter(is_archived=False, course__is_archived=False).select_related("course").annotate(
        n_q=Count("questions", filter=Q(questions__is_archived=False), distinct=True),
        n_att=Count("attempts", filter=~Q(attempts__status="in_progress"), distinct=True),
        n_pending=Count("attempts", filter=Q(attempts__status="pending"), distinct=True))
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(description__icontains=q) | Q(course__title__icontains=q))
    c = request.GET.get("course")
    if c and c.isdigit():
        qs = qs.filter(course_id=c)
    status = request.GET.get("status")
    if status in ("draft", "open", "closed"):
        qs = qs.filter(status=status)
    return render(request, "staff/tests.html", {"page": paginate(request, qs.order_by("-created_at"), 20),
                                                "courses": Course.objects.filter(is_archived=False),
                                                "q": q, "sel_course": c or "", "status": status or ""})


@staff_required
def test_create(request):
    s = PlatformSetting.get()
    form = TestForm(request.POST or None, initial={"pass_percent": s.default_pass_percent,
                                                   "max_attempts": s.default_max_attempts,
                                                   "course": request.GET.get("course")})
    if request.method == "POST" and form.is_valid():
        t = form.save(commit=False)
        t.created_by = request.user
        t.save()
        log(request, "test_create", f"Test yaratildi: {t.title}")
        messages.success(request, "Test yaratildi. Endi savollar qo'shing.")
        return redirect("panel:test_detail", pk=t.pk)
    return form_page(request, form, title="Yangi test", back=reverse("panel:tests"),
                     subtitle="Test sozlamalarini kiriting. Saqlagandan keyin savollarni qo'shishingiz mumkin.",
                     submit="Test yaratish", template="staff/test_form.html")


@staff_required
def test_edit(request, pk):
    t = get_object_or_404(Test, pk=pk, is_archived=False)
    was = t.status
    form = TestForm(request.POST or None, instance=t)
    if request.method == "POST" and form.is_valid():
        t = form.save()
        if was != "open" and t.status == "open":
            _notify_test_open(t, t.permissions.values_list("student_id", flat=True))
        log(request, "test_edit", f"Test tahrirlandi: {t.title}")
        messages.success(request, "Test yangilandi.")
        return redirect("panel:test_detail", pk=pk)
    return form_page(request, form, title="Testni tahrirlash", back=reverse("panel:test_detail", args=[pk]),
                     subtitle="Test tartibini, vaqtini va ruxsat sozlamalarini yangilang.",
                     template="staff/test_form.html")


def _notify_test_open(test, student_ids):
    notify(list(student_ids), "Yangi test ochildi", test.title, reverse("portal:tests"),
           dedupe_key=f"testopen:{test.pk}")


@staff_required
@require_POST
def test_archive(request, pk):
    t = get_object_or_404(Test, pk=pk)
    t.is_archived = True
    t.save(update_fields=["is_archived"])
    log(request, "test_archive", f"Test arxivlandi: {t.title}")
    messages.success(request, "Test o'chirildi (arxivga olindi). Natijalar saqlanadi.")
    return redirect("panel:tests")


@staff_required
def test_detail(request, pk):
    t = get_object_or_404(Test.objects.select_related("course", "textbook"), pk=pk, is_archived=False)
    questions = t.questions.filter(is_archived=False).prefetch_related("options")
    used = dict(TestAttempt.objects.filter(test=t).values_list("student_id").annotate(c=Count("id")))
    perms = list(t.permissions.filter(student__in=students_visible(request.user)).select_related("student")
                 .order_by("student__first_name", "student__last_name"))
    for p in perms:
        p.used = used.get(p.student_id, 0)
        p.limit = t.max_attempts + p.extra_attempts
    taken = [p.student_id for p in perms]
    candidates = (course_students(t.course).filter(is_active=True, pk__in=students_visible(request.user))
                  .exclude(pk__in=taken).order_by("first_name"))
    return render(request, "staff/test_detail.html", {
        "t": t, "questions": questions, "perms": perms, "candidates": candidates,
        "groups": groups_visible(request.user).filter(courses=t.course),
        "pending": TestAttempt.objects.filter(
            test=t, status="pending", student__in=students_visible(request.user)).count()})


@staff_required
@require_POST
def test_permissions(request, pk):
    t = get_object_or_404(Test, pk=pk, is_archived=False)
    action = request.POST.get("action")
    if action == "grant":
        ids = set()
        if request.POST.get("group", "").isdigit() and groups_visible(request.user).filter(pk=request.POST["group"]).exists():
            ids |= set(GroupStudent.objects.filter(group_id=request.POST["group"]).values_list("student_id", flat=True))
        if request.POST.get("all") == "1":
            ids |= set(course_students(t.course).filter(is_active=True).values_list("pk", flat=True))
        ids |= {int(i) for i in request.POST.getlist("students") if i.isdigit()}
        valid = list(students_visible(request.user).filter(pk__in=ids, is_active=True).values_list("pk", flat=True))
        existing = set(t.permissions.filter(student_id__in=valid).values_list("student_id", flat=True))
        TestPermission.objects.bulk_create([TestPermission(test=t, student_id=i, granted_by=request.user)
                                            for i in valid if i not in existing])
        if t.status == "open":
            _notify_test_open(t, [i for i in valid if i not in existing])
        log(request, "test_grant", f"{t.title}: {len(valid) - len(existing)} ta o'quvchiga ruxsat berildi")
        messages.success(request, _("{n} ta o'quvchiga test ishlash ruxsati berildi.", n=len(valid) - len(existing)))
    elif action == "extra":
        sid, n = request.POST.get("student", ""), request.POST.get("extra", "")
        if sid.isdigit() and n.isdigit() and int(n) <= 50 and students_visible(request.user).filter(pk=sid).exists():
            t.permissions.filter(student_id=sid).update(extra_attempts=int(n))
            log(request, "test_extra_attempts", f"{t.title}: o'quvchi #{sid} uchun +{n} urinish")
            messages.success(request, "Qo'shimcha urinishlar saqlandi.")
    elif action == "revoke":
        sid = request.POST.get("student", "")
        if sid.isdigit() and students_visible(request.user).filter(pk=sid).exists():
            t.permissions.filter(student_id=sid).delete()
            log(request, "test_revoke", f"{t.title}: o'quvchi #{sid} ruxsati olib tashlandi")
            messages.success(request, "Ruxsat olib tashlandi.")
    return redirect("panel:test_detail", pk=pk)


def _save_options(q, d):
    if q.kind == "text":
        q.options.all().delete()
        return
    existing = {o.label: o for o in q.options.all()}
    for l in LABELS:
        text = d[f"option_{l.lower()}"].strip()
        correct = d["correct"] == l
        o = existing.get(l)
        if o:
            o.text, o.is_correct = text, correct
            o.save(update_fields=["text", "is_correct"])
        else:
            AnswerOption.objects.create(question=q, label=l, text=text, is_correct=correct)


@staff_required
def question_create(request, pk):
    t = get_object_or_404(Test, pk=pk, is_archived=False)
    form = QuestionForm(request.POST or None, request.FILES or None, initial={"points": 1})
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            q = form.save(commit=False)
            q.test = t
            q.order = (t.questions.order_by("-order").values_list("order", flat=True).first() or 0) + 1
            if q.kind == "text":
                q.image = q.image if q.image else ""
            q.save()
            _save_options(q, form.cleaned_data)
        log(request, "question_create", f"{t.title}: savol qo'shildi")
        messages.success(request, "Savol qo'shildi.")
        if request.POST.get("another"):
            return redirect("panel:question_create", pk=pk)
        return redirect("panel:test_detail", pk=pk)
    return render(request, "staff/question_form.html", {"form": form, "t": t, "title": "Yangi savol"})


@staff_required
def question_edit(request, pk):
    q = get_object_or_404(Question.objects.select_related("test"), pk=pk, is_archived=False)
    form = QuestionForm(request.POST or None, request.FILES or None, instance=q)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            active = TestAttempt.objects.filter(test=q.test, status="in_progress").exists()
            if active:
                old = q
                d = form.cleaned_data
                q = Question.objects.create(
                    test=old.test,
                    kind=d["kind"],
                    text=d["text"],
                    image=d.get("image") or old.image,
                    points=d["points"],
                    order=old.order,
                )
                old.is_archived = True
                old.save(update_fields=["is_archived"])
            else:
                q = form.save()
            _save_options(q, form.cleaned_data)
        log(request, "question_edit", f"{q.test.title}: savol #{q.pk} tahrirlandi")
        messages.success(request, "Savol yangilandi.")
        return redirect("panel:test_detail", pk=q.test_id)
    return render(request, "staff/question_form.html", {"form": form, "t": q.test, "title": "Savolni tahrirlash"})


@staff_required
@require_POST
def question_delete(request, pk):
    q = get_object_or_404(Question, pk=pk)
    tid = q.test_id
    if (StudentAnswer.objects.filter(question=q).exists()
            or TestAttempt.objects.filter(test=q.test, status="in_progress").exists()):
        q.is_archived = True
        q.save(update_fields=["is_archived"])
        messages.success(request, "Savol testdan olib tashlandi. Oldingi natijalar saqlanib qoldi.")
    else:
        q.delete()
        messages.success(request, "Savol o'chirildi.")
    log(request, "question_delete", f"Savol #{pk} o'chirildi (test #{tid})")
    return redirect("panel:test_detail", pk=tid)


@staff_required
@require_POST
def question_move(request, pk, direction):
    q = get_object_or_404(Question, pk=pk, is_archived=False)
    items = list(q.test.questions.filter(is_archived=False).order_by("order", "id"))
    i = next(k for k, x in enumerate(items) if x.pk == q.pk)
    j = i - 1 if direction == "up" else i + 1
    if 0 <= j < len(items):
        items[i], items[j] = items[j], items[i]
    for n, x in enumerate(items, 1):
        if x.order != n:
            Question.objects.filter(pk=x.pk).update(order=n)
    return redirect("panel:test_detail", pk=q.test_id)


@staff_required
def test_attempts(request, pk):
    t = get_object_or_404(Test, pk=pk)
    qs = (TestAttempt.objects.filter(test=t, student__in=students_visible(request.user))
          .exclude(status="in_progress").select_related("student"))
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(student__first_name__icontains=q) | Q(student__last_name__icontains=q) |
                       Q(student__username__icontains=q))
    if request.GET.get("status") == "pending":
        qs = qs.filter(status="pending")
    return render(request, "staff/test_attempts.html", {"t": t, "page": paginate(request, qs.order_by("-finished_at")),
                                                        "only_pending": request.GET.get("status") == "pending",
                                                        "q": q})


@staff_required
def attempt_review(request, pk):
    a = get_object_or_404(TestAttempt.objects.filter(student__in=students_visible(request.user))
                          .select_related("test", "student"), pk=pk)
    if a.status == "in_progress":
        raise Http404
    answers = list(a.answers.select_related("question", "selected_option").prefetch_related("question__options")
                   .order_by("question__order", "question_id"))
    snapshot = qsvc.question_map(a)
    for answer in answers:
        answer.q = snapshot.get(answer.question_id)
    if request.method == "POST":
        changed = 0
        with transaction.atomic():
            for ans in answers:
                if ans.q.is_auto:
                    continue
                raw = request.POST.get(f"pts_{ans.pk}")
                if raw is None or raw == "":
                    continue
                try:
                    pts = float(raw.replace(",", "."))
                except ValueError:
                    messages.error(request, "Ball raqam bo'lishi kerak.")
                    return redirect("panel:attempt_review", pk=pk)
                if not 0 <= pts <= ans.q.points:
                    messages.error(request, _("Ball 0 dan {points} gacha bo'lishi kerak.", points=ans.q.points))
                    return redirect("panel:attempt_review", pk=pk)
                ans.points_awarded = pts
                ans.is_correct = pts >= ans.q.points
                ans.review_status = "reviewed"
                ans.reviewed_by, ans.reviewed_at = request.user, timezone.now()
                ans.teacher_comment = request.POST.get(f"cmt_{ans.pk}", "")[:500]
                ans.save()
                changed += 1
            qsvc.recalc(a)
        if changed:
            log(request, "attempt_review", f"Urinish #{a.pk} tekshirildi ({a.student.username})")
            if a.status == "graded":
                qsvc.notify_graded(a, reviewed_text=True)
            messages.success(request, "Baholar saqlandi." if a.status == "graded" else
                             "Baholar saqlandi. Hali tekshirilmagan javoblar bor.")
        return redirect("panel:attempt_review", pk=pk)
    return render(request, "staff/attempt_review.html", {"a": a, "t": qsvc.test_for_attempt(a), "answers": answers,
                                                          "has_text": any(not x.q.is_auto for x in answers)})


@staff_required
def attempt_certificate(request, pk):
    a = get_object_or_404(TestAttempt.objects.filter(student__in=students_visible(request.user))
                          .select_related("test", "test__course", "student"), pk=pk)
    if not a.passed:
        raise Http404
    log(request, "certificate", f"Sertifikat yuklab olindi: {a.student.username} — {a.test.title}")
    return certificate_response(a)


# ------------------------------------------------------------------ statistika / hisobotlar
def _filter_ctx(request):
    f = st.Filters(request.GET, user=request.user)
    textbooks = Textbook.objects.filter(is_archived=False)
    lessons = Lesson.objects.filter(is_archived=False, textbook__is_archived=False)
    tests_qs = Test.objects.filter(is_archived=False)
    if f.allowed_courses is not None:
        textbooks = textbooks.filter(course_id__in=f.allowed_courses)
        lessons = lessons.filter(textbook__course_id__in=f.allowed_courses)
        tests_qs = tests_qs.filter(course_id__in=f.allowed_courses)
    if f.course:
        textbooks, lessons = textbooks.filter(course_id=f.course), lessons.filter(textbook__course_id=f.course)
        tests_qs = tests_qs.filter(course_id=f.course)
    if f.textbook:
        lessons = lessons.filter(textbook_id=f.textbook)
    courses = Course.objects.filter(is_archived=False)
    if f.allowed_courses is not None:
        courses = courses.filter(pk__in=f.allowed_courses)
    return f, {
        "f": f.raw, "courses": courses, "groups": groups_visible(request.user),
        "branches": branches_for(request.user) if request.user.is_admin_role else [],
        "students_opt": students_visible(request.user).order_by("first_name", "last_name")[:500],
        "textbooks": textbooks, "lessons_opt": lessons.order_by("textbook_id", "order")[:500], "tests_opt": tests_qs,
    }


@staff_required
def stats(request):
    f, ctx = _filter_ctx(request)
    snap = st.Snapshot(f)
    lessons_pg = paginate(request, st.lesson_rows(snap), 25, param="lpage")
    tests_pg = paginate(request, st.test_rows(snap), 25, param="tpage")
    students_pg = paginate(request, [(u, snap.student_percent(u.pk), snap.student_test_avg(u.pk),
                                      ", ".join(snap.group_names.get(g, "") for g in snap.s_groups.get(u.pk, [])) or "—")
                                     for u in snap.students], 25, param="spage")
    ctx.update({
        "s": st.summary(snap),
        "lesson_head": st.LESSON_HEAD, "lesson_rows": lessons_pg,
        "test_head": st.TEST_HEAD, "test_rows": tests_pg,
        "student_head": ["F.I.Sh.", "Guruh", "O'zlashtirish %", "O'rtacha test %"],
        "student_rows": students_pg,
        "n_students": len(snap.students),
        "lesson_count": lessons_pg.paginator.count, "test_count": tests_pg.paginator.count,
        "student_count": students_pg.paginator.count,
    })
    return render(request, "staff/stats.html", ctx)


@staff_required
def reports(request):
    f, ctx = _filter_ctx(request)
    kind = request.GET.get("type", "students")
    if kind not in st.REPORTS:
        kind = "students"
    title, head, builder = st.REPORTS[kind]
    snap = st.Snapshot(f)
    rows = builder(snap)
    fmt = request.GET.get("export")
    if fmt in ("xlsx", "pdf"):
        log(request, "report_export", f"{title} ({fmt}, {len(rows)} qator)")
        sub = ""
        return export_response(fmt, title, head, rows, f"hisobot_{kind}", sub)
    page = paginate(request, rows, 50)
    ctx.update({"types": [(k, v[0]) for k, v in st.REPORTS.items()], "kind": kind, "title": title, "head": head,
                "page": page, "total_rows": len(rows),
                "query": request.GET.urlencode()})
    return render(request, "staff/reports.html", ctx)
