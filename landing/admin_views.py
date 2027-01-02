from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.i18n import tr
from core.i18n import translate as _
from accounts.decorators import admin_required, manager_required
from accounts.scope import branch_filter_id
from accounts.services import log
from core.exports import export_response
from crm.models import Branch
from crm.models import LeadForm as CrmLeadForm
from crm.services import LEAD_SOURCES, month_bounds, source_label, touch_lead
from .forms import (
    LandingCourseForm,
    LandingFAQForm,
    LandingGalleryImageForm,
    LandingInstructorForm,
    LandingNewsForm,
    LandingPageSettingForm,
    LandingSlideForm,
    LandingTestimonialForm,
    LeadStatusForm,
)
from .models import (
    ContentTranslation,
    LandingCourse,
    LandingFAQ,
    LandingGalleryImage,
    LandingInstructor,
    LandingLead,
    LandingNews,
    LandingPageSetting,
    LandingSlide,
    LandingTestimonial,
    NewsletterSubscriber,
)


KINDS = {
    "courses": {
        "model": LandingCourse,
        "form": LandingCourseForm,
        "title": "Saytdagi kurslar",
        "list_name": "landing_courses",
        "create_name": "landing_course_create",
        "edit_name": "landing_course_edit",
        "delete_name": "landing_course_delete",
    },
    "instructors": {
        "model": LandingInstructor,
        "form": LandingInstructorForm,
        "title": "Saytdagi ustozlar",
        "list_name": "landing_instructors",
        "create_name": "landing_instructor_create",
        "edit_name": "landing_instructor_edit",
        "delete_name": "landing_instructor_delete",
    },
    "testimonials": {
        "model": LandingTestimonial,
        "form": LandingTestimonialForm,
        "title": "Bitiruvchilar fikri",
        "list_name": "landing_testimonials",
        "create_name": "landing_testimonial_create",
        "edit_name": "landing_testimonial_edit",
        "delete_name": "landing_testimonial_delete",
    },
    "slides": {
        "model": LandingSlide,
        "form": LandingSlideForm,
        "title": "Bosh ekran slaydlari",
        "list_name": "landing_slides",
        "create_name": "landing_slide_create",
        "edit_name": "landing_slide_edit",
        "delete_name": "landing_slide_delete",
    },
    "gallery": {
        "model": LandingGalleryImage,
        "form": LandingGalleryImageForm,
        "title": "Galereya",
        "list_name": "landing_gallery",
        "create_name": "landing_gallery_create",
        "edit_name": "landing_gallery_edit",
        "delete_name": "landing_gallery_delete",
    },
    "faqs": {
        "model": LandingFAQ,
        "form": LandingFAQForm,
        "title": "Ko'p so'raladigan savollar",
        "list_name": "landing_faqs",
        "create_name": "landing_faq_create",
        "edit_name": "landing_faq_edit",
        "delete_name": "landing_faq_delete",
    },
    "news": {
        "model": LandingNews,
        "form": LandingNewsForm,
        "title": "Yangiliklar va e'lonlar",
        "list_name": "landing_news",
        "create_name": "landing_news_create",
        "edit_name": "landing_news_edit",
        "delete_name": "landing_news_delete",
    },
}


@admin_required
def landing_readiness(request):
    """Saytni ochishdan oldingi tekshiruv ro'yxati."""
    from . import readiness
    if request.method == "POST" and request.POST.get("action") == "demo":
        n = readiness.disable_demo(request.user)
        log(request, "demo_disable", f"Sinov akkauntlari nofaol qilindi: {n} ta")
        messages.success(request, _("{n} ta sinov akkaunti nofaol qilindi.", n=n))
        return redirect("panel:landing_readiness")
    if request.method == "POST":
        n = readiness.hide_samples()
        log(request, "landing_hide_samples", f"Namuna kontent yashirildi: {n} ta")
        messages.success(request, _("{n} ta namuna saytdan yashirildi.", n=n))
        return redirect("panel:landing_readiness")
    rows = readiness.checks()
    samples = readiness.sample_teachers() or readiness.sample_testimonials() or readiness.sample_stats(LandingPageSetting.get())
    return render(request, "staff/landing_readiness.html", {
        "rows": rows, "left": sum(1 for r in rows if r["must"] and not r["ok"]), "samples": bool(samples)})


@admin_required
def landing_settings(request):
    form = LandingPageSettingForm(request.POST or None, request.FILES or None, instance=LandingPageSetting.get())
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Sayt sozlamalari saqlandi.")
        return redirect("panel:landing_settings")
    return render(request, "staff/landing_settings.html", {"form": form, "multipart": form.is_multipart()})


def _landing_list(request, kind):
    info = KINDS[kind]
    qs = info["model"].objects.all()
    page = Paginator(qs, 25).get_page(request.GET.get("page"))
    for item in page:
        item.preview_src = getattr(item, "image_src", "") or getattr(item, "photo_src", "")
        item.display_name = (
            getattr(item, "title", "")
            or getattr(item, "name", "")
            or getattr(item, "caption", "")
            or getattr(item, "question", "")
        )
        item.display_description = next(
            (v for v in (getattr(item, f, "") for f in ("card_description", "summary", "role", "description", "text", "answer")) if v), "")
        item.display_name = item.display_name or getattr(item, "alt", "") or f"#{item.pk}"
        item.edit_url = reverse("panel:" + info["edit_name"], args=[item.pk])
        item.delete_url = reverse("panel:" + info["delete_name"], args=[item.pk])
    return render(request, "staff/landing_list.html", {
        "title": info["title"],
        "items": page,
        "page": page,
        "kind": kind,
        "create_url": reverse("panel:" + info["create_name"]),
        "edit_name": info["edit_name"],
        "delete_name": info["delete_name"],
    })


@admin_required
def landing_courses(request):
    return _landing_list(request, "courses")


@admin_required
def landing_instructors(request):
    return _landing_list(request, "instructors")


@admin_required
def landing_testimonials(request):
    return _landing_list(request, "testimonials")


@admin_required
def landing_slides(request):
    return _landing_list(request, "slides")


@admin_required
def landing_gallery(request):
    return _landing_list(request, "gallery")


@admin_required
def landing_faqs(request):
    return _landing_list(request, "faqs")


@admin_required
def landing_news(request):
    return _landing_list(request, "news")


@admin_required
def landing_form(request, kind, pk=None):
    info = KINDS[kind]
    instance = get_object_or_404(info["model"], pk=pk) if pk else None
    form = info["form"](request.POST or None, request.FILES or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Saqlandi.")
        return redirect("panel:" + info["list_name"])
    return render(request, "staff/landing_form.html", {
        "form": form,
        "title": (_("Tahrirlash") if instance else _("Yangi")) + ": " + tr(info["title"]),
        "back": reverse("panel:" + info["list_name"]),
        "multipart": form.is_multipart(),
    })


@admin_required
@require_POST
def landing_delete(request, kind, pk):
    info = KINDS[kind]
    obj = get_object_or_404(info["model"], pk=pk)
    obj.delete()
    messages.success(request, "Element o'chirildi.")
    return redirect("panel:" + info["list_name"])


def _own(user, lead):
    return bool(user.branch_id) and lead.branch_id == user.branch_id


@manager_required
def landing_leads(request):
    if request.method == "POST":
        lead = get_object_or_404(LandingLead, pk=request.POST.get("pk"))
        if request.user.is_branch_admin_role and not _own(request.user, lead):
            messages.error(request, "Faqat o'z filialingiz lidlarini o'zgartira olasiz.")
            return redirect("panel:landing_leads")
        form = LeadStatusForm(request.POST, instance=lead)
        if form.is_valid():
            form.save()
            touch_lead(lead)
            lead.save(update_fields=["contacted_at"])
            messages.success(request, "Lid holati yangilandi.")
        back = request.POST.get("next", "")
        return redirect(back if back.startswith("/panel/") else "panel:landing_leads")

    bid = branch_filter_id(request.user, request.GET.get("branch"))
    base = LandingLead.objects.filter(branch_id=bid) if bid else LandingLead.objects.all()
    g = {k: request.GET.get(k, "").strip() for k in ("q", "status", "source", "form", "due", "month")}
    qs = base.select_related("branch", "subject", "converted_student", "assigned_to", "form").annotate(
        n_notes=Count("lead_notes", distinct=True))
    if g["q"]:
        q = g["q"]
        cond = Q(name__icontains=q) | Q(phone__icontains=q) | Q(course__icontains=q) | Q(utm_campaign__icontains=q)
        digits = "".join(c for c in q if c.isdigit())
        if len(digits) == 9:
            cond |= Q(phone__endswith=f"{digits[:2]} {digits[2:5]} {digits[5:7]} {digits[7:]}")
        qs = qs.filter(cond)
    if g["source"]:
        qs = qs.filter(Q(source=g["source"]) | Q(utm_source__iexact=g["source"]))
    if g["form"].isdigit():
        qs = qs.filter(form_id=g["form"])
    if g["month"]:
        start, end, g["month"] = month_bounds(g["month"])
        qs = qs.filter(created_at__date__gte=start, created_at__date__lt=end)
    now = timezone.now()
    if g["due"]:
        qs = qs.filter(next_contact_at__lte=now).exclude(status__in=["enrolled", "closed"])
    if request.GET.get("export") in ("xlsx", "pdf"):
        if g["status"] in dict(LandingLead.STATUS):
            qs = qs.filter(status=g["status"])
        rows = [[x.created_at, x.name, x.phone, x.course, x.branch.name if x.branch_id else "", tr(source_label(x)),
                 x.utm_campaign, tr(x.get_status_display())] for x in qs[:5000]]
        log(request, "leads_export", f"{len(rows)} ta lid")
        return export_response(request.GET["export"], "Lidlar", [
            "Sana", "Ism", "Telefon", "Kurs", "Filial", "Manba", "Kampaniya", "Holat"], rows, "lidlar")
    view = request.GET.get("view") or request.session.get("lead_view") or "board"
    view = view if view in ("board", "list") else "board"
    request.session["lead_view"] = view
    by_status = dict(qs.order_by().values_list("status").annotate(c=Count("id", distinct=True)))
    columns = []
    if view == "board":
        for key, label in LandingLead.STATUS:
            items = list(qs.filter(status=key).order_by("-created_at")[:40])
            for x in items:
                x.src = source_label(x)
            columns.append({"key": key, "label": label, "items": items, "n": by_status.get(key, 0)})
    if g["status"] in dict(LandingLead.STATUS):
        qs = qs.filter(status=g["status"])
    page = Paginator(qs.order_by("-created_at"), 30).get_page(request.GET.get("page"))
    for x in page:
        x.src = source_label(x)
    totals = base.aggregate(all=Count("id"), new=Count("id", filter=Q(status="new")), trial=Count("id", filter=Q(status="trial")),
                            won=Count("id", filter=Q(status="enrolled")),
                            due=Count("id", filter=Q(next_contact_at__lte=now) & ~Q(status__in=["enrolled", "closed"])))
    sources = [{"key": r["source"], "label": LEAD_SOURCES.get(r["source"], r["source"] or "Veb-sayt"), "n": r["n"], "won": r["won"],
                "pct": round(r["n"] * 100 / totals["all"]) if totals["all"] else 0}
               for r in base.values("source").annotate(n=Count("id"), won=Count("id", filter=Q(status="enrolled"))).order_by("-n")[:7]]
    return render(request, "staff/landing_leads.html", {
        "view": view, "columns": columns, "page": page, "g": g, "sel_branch": bid, "totals": totals, "sources": sources,
        "conversion": round(totals["won"] * 100 / totals["all"]) if totals["all"] else 0, "statuses": LandingLead.STATUS,
        "branches": Branch.objects.filter(is_active=True) if request.user.is_admin_role else [],
        "forms": CrmLeadForm.objects.order_by("title")})


@manager_required
@require_POST
def landing_lead_convert(request, pk):
    """1-click conversion from a CRM lead into an active LMS Student account."""
    from django.db import transaction
    from accounts.models import User
    from accounts.services import generate_usernames, strong_password
    from courses.models import Course, StudentCourse

    lead = get_object_or_404(LandingLead, pk=pk)
    if lead.converted_student_id:
        messages.info(request, "Bu lid allaqachon o'quvchiga aylantirilgan.")
        return redirect("panel:student_detail", pk=lead.converted_student_id)
    if request.user.is_branch_admin_role and not _own(request.user, lead):
        messages.error(request, "Faqat o'z filialingiz lidlarini o'quvchiga aylantira olasiz.")
        return redirect("panel:landing_leads")
    parts = (lead.name or "").strip().split(None, 1)
    first_name = (parts[0] if parts else "O'quvchi")[:150]
    last_name = (parts[1] if len(parts) > 1 else "")[:150]

    with transaction.atomic():
        username = generate_usernames("student", 1)[0]
        password = strong_password()
        student = User(
            username=username,
            first_name=first_name,
            last_name=last_name,
            phone=(lead.phone or "")[:20],
            branch=lead.branch or request.user.branch,
            role=User.ROLE_STUDENT,
            is_active=True,
            created_by=request.user,
        )
        student.set_password(password)
        student.save()

        matched_course = None
        if lead.course:
            matched_course = Course.objects.filter(is_archived=False, title__iexact=lead.course.strip()).first()
            if not matched_course:
                qs = Course.objects.filter(is_archived=False, title__icontains=lead.course.strip())
                if qs.count() == 1:
                    matched_course = qs.first()
        if matched_course:
            StudentCourse.objects.get_or_create(
                student=student,
                course=matched_course,
                defaults={"assigned_by": request.user},
            )

        touch_lead(lead, "enrolled")
        lead.converted_student = student
        lead.save(update_fields=["status", "converted_student", "contacted_at"])

    log(
        request,
        "lead_convert",
        f"Liddan o'quvchi yaratildi: {student.display_name} ({student.username})"
        + (f" → {matched_course.title}" if matched_course else ""),
    )
    request.session["_new_student_creds"] = {
        "student_id": student.pk,
        "name": student.display_name,
        "username": username,
        "password": password,
        "phone": student.phone,
        "course": matched_course.title if matched_course else lead.course,
        "linked": bool(matched_course),
    }
    messages.success(request, _("O'quvchi akkaunti yaratildi: {username}", username=username))
    return redirect("panel:student_detail", pk=student.pk)


@admin_required
def landing_subscribers(request):
    page = Paginator(NewsletterSubscriber.objects.all(), 30).get_page(request.GET.get("page"))
    return render(request, "staff/landing_subscribers.html", {"page": page})


# ------------------------------------------------------------------ kontent tarjimalari
def _translatable():
    """Saytda ko'rinadigan, bazada saqlanadigan barcha matnlar: (bo'lim, matn)."""
    from courses.models import Course
    from crm.models import Subject
    from .forms import SETTING_SECTIONS
    s = LandingPageSetting.get()
    skip = {"phone", "brand_name", "footer_copyright"}
    for _title, items in SETTING_SECTIONS:
        for name, _label in items:
            v = getattr(s, name)
            if isinstance(v, str) and name not in skip and not name.endswith("_url"):
                yield "Sayt matnlari", v
    for x in Subject.objects.filter(is_active=True):
        yield "Fanlar", x.name
        yield "Fanlar", x.description
    for c in LandingCourse.objects.filter(is_active=True):
        for v in (c.title, c.card_description, c.description, c.duration, c.format, c.price, *c.modules_list):
            yield "Kurslar", v
    for title, desc in Course.objects.filter(is_archived=False).values_list("title", "description"):
        yield "Kurslar", title
        yield "Kurslar", desc
    for b in Branch.objects.filter(is_active=True):
        for v in (b.name, b.city, b.address):
            yield "Filiallar", v
    for x in LandingInstructor.objects.filter(is_active=True):
        yield "Ustozlar", x.role
    for x in LandingTestimonial.objects.filter(is_active=True):
        yield "Fikrlar", x.role
        yield "Fikrlar", x.quote
    for x in LandingFAQ.objects.filter(is_active=True):
        yield "Savollar", x.question
        yield "Savollar", x.answer
    for x in LandingNews.objects.filter(is_active=True):
        for v in (x.title, x.summary, x.body):
            yield "Yangiliklar", v
    for f in CrmLeadForm.objects.filter(is_active=True):
        for v in (f.headline, f.text, f.price_text, f.question, f.button_label, f.success_text, f.bot_text,
                  *f.benefits_list, *f.options_list):
            yield "Lid formalar", v


@admin_required
def translations(request):
    """Bazadagi kontentning ruscha va inglizcha tarjimalarini kiritish."""
    from core.i18n import load_catalog, norm_key
    if request.method == "POST":
        n = 0
        for key, raw in request.POST.items():
            if not key.startswith("src_"):
                continue
            h = key[4:]
            for lang in ("ru", "en"):
                text = (request.POST.get(f"{lang}_{h}") or "").strip()
                if text:
                    obj, new = ContentTranslation.objects.get_or_create(source_hash=ContentTranslation.make_hash(raw), lang=lang,
                                                                        defaults={"source": raw, "text": text})
                    if not new and obj.text != text:
                        obj.text = text
                        obj.save()
                        n += 1
                    n += 1 if new else 0
                else:
                    n += ContentTranslation.objects.filter(source_hash=ContentTranslation.make_hash(raw), lang=lang).delete()[0]
        from core.i18n import reset_content_cache
        reset_content_cache()
        log(request, "translations_save", f"{n} ta tarjima")
        messages.success(request, _("{n} ta tarjima saqlandi.", n=n))
        return redirect(request.get_full_path())
    ru, en = load_catalog("ru"), load_catalog("en")
    saved = {(t.source_hash, t.lang): t.text for t in ContentTranslation.objects.all()}
    rows, seen = [], set()
    for section, text in _translatable():
        text = (text or "").strip()
        h = ContentTranslation.make_hash(text) if text else ""
        if not h or h in seen or not any(c.isalpha() for c in text):
            continue
        seen.add(h)
        k = norm_key(text)
        if k in ru and k in en:  # tizim lug'atida tayyor tarjimasi bor
            continue
        rows.append({"h": h, "section": section, "text": text, "ru": saved.get((h, "ru"), ""), "en": saved.get((h, "en"), "")})
    sections = list(dict.fromkeys(r["section"] for r in rows))
    done = sum(1 for r in rows if r["ru"] and r["en"])
    total = len(rows)
    sec, only = request.GET.get("section", ""), request.GET.get("only", "")
    if sec:
        rows = [r for r in rows if r["section"] == sec]
    if only == "missing":
        rows = [r for r in rows if not (r["ru"] and r["en"])]
    return render(request, "staff/translations.html", {
        "page": Paginator(rows, 15).get_page(request.GET.get("page")), "sections": sections, "sec": sec, "only": only,
        "total": total, "done": done, "percent": round(done * 100 / total) if total else 100})
