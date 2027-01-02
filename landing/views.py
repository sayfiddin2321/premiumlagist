from django.contrib import messages
from django.core.cache import cache
from django.db import IntegrityError
from django.db.models import F
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.models import PlatformSetting
from accounts.services import client_ip
from core.telegram import get_bot_username, public_base_url
from crm.models import Branch, Subject
from crm.models import LeadForm as LeadFormPage
from crm.services import create_lead, match_branch, normalize_phone
from . import seo
from .forms import LeadForm, NewsletterForm
from .models import (
    LandingCourse,
    LandingFAQ,
    LandingGalleryImage,
    LandingInstructor,
    LandingLead,
    LandingNews,
    LandingPageSetting,
    LandingSlide,
    LandingTestimonial,
)

UTM_KEYS = ("source", "medium", "campaign", "content")


def _utm(data):
    return {k: (data.get(f"utm_{k}") or "").strip()[:120] for k in UTM_KEYS}


def _too_many(request, limit=12, window=600):
    """Bitta IP'dan ketma-ket ariza yuborilishini cheklaydi."""
    key = f"leadrate:{client_ip(request)}"
    n = cache.get(key, 0)
    cache.set(key, n + 1, window)
    return n >= limit


def _bot_link(request):
    """Ariza qoldirgan mijozni botga olib boradigan shaxsiy havola."""
    bot, pk = get_bot_username(), request.session.get("_last_lead_id")
    lead = LandingLead.objects.filter(pk=pk).first() if (bot and pk) else None
    return f"https://t.me/{bot}?start=lead_{lead.public_token}" if lead else ""


def _base(request):
    return {
        "setting": LandingPageSetting.get(), "cfg": PlatformSetting.get(), "bot_username": get_bot_username(),
        "subjects": list(Subject.objects.filter(is_active=True).order_by("order", "name")),
        "branches": list(Branch.objects.filter(is_active=True).order_by("-is_headquarters", "name")),
        "utm": {**_utm(request.GET), "branch": request.GET.get("branch", "")},
    }


def _context(request, *, lead_form=None, newsletter_form=None):
    courses = list(LandingCourse.objects.select_related("subject", "branch").filter(is_active=True).order_by("order", "id"))
    used = {c.subject_id for c in courses}
    ctx = _base(request)
    ctx.update({
        "seo": seo.home(request), "courses": courses, "filter_subjects": [s for s in ctx["subjects"] if s.pk in used],
        "news": list(LandingNews.objects.filter(is_active=True).order_by("-published_at", "-id")[:6]),
        "slides": LandingSlide.objects.filter(is_active=True), "instructors": LandingInstructor.objects.filter(is_active=True),
        "testimonials": LandingTestimonial.objects.filter(is_active=True),
        "gallery": LandingGalleryImage.objects.filter(is_active=True), "faqs": LandingFAQ.objects.filter(is_active=True),
        "lead_form": lead_form or LeadForm(courses=courses), "newsletter_form": newsletter_form or NewsletterForm(),
        "lead_ok": request.GET.get("lead") == "ok", "bot_lead_url": _bot_link(request),
        "newsletter_ok": request.GET.get("newsletter") == "ok",
    })
    return ctx


def home(request):
    return render(request, "landing/home.html", _context(request))


def course_page(request, pk):
    c = get_object_or_404(LandingCourse.objects.select_related("subject", "branch"), pk=pk, is_active=True)
    ctx = _base(request)
    ctx.update({"c": c, "seo": seo.course(request, c), "lead_form": LeadForm(courses=[c], initial={"course": c.title}),
                "others": LandingCourse.objects.filter(is_active=True).exclude(pk=pk).select_related("subject")[:3]})
    return render(request, "landing/course.html", ctx)


def news_page(request, pk):
    n = get_object_or_404(LandingNews, pk=pk, is_active=True)
    ctx = _base(request)
    ctx.update({"n": n, "seo": seo.news(request, n), "others": LandingNews.objects.filter(is_active=True).exclude(pk=pk)[:3]})
    return render(request, "landing/news.html", ctx)


@require_POST
def lead_submit(request):
    courses = list(LandingCourse.objects.select_related("subject", "branch").filter(is_active=True).order_by("order", "id"))
    form = LeadForm(request.POST, courses=courses)
    ok_url = f"{reverse('landing:home')}?lead=ok#enroll"
    if request.POST.get("website"):  # tuzoq to'ldirilgan — bu spam-bot
        return redirect(ok_url)
    if form.is_valid():
        if _too_many(request):
            messages.error(request, "Juda ko'p ariza yuborildi. Birozdan keyin qayta urinib ko'ring yoki qo'ng'iroq qiling.")
            return redirect(f"{reverse('landing:home')}#enroll")
        d = form.cleaned_data
        matched = next((c for c in courses if c.title == d["course"]), None)
        utm = _utm(request.POST)
        lead, _created = create_lead(
            name=d["name"], phone=d["phone"], course=d["course"], branch=match_branch(request.POST.get("branch")),
            subject=matched.subject if matched else None,
            source=(request.POST.get("source") or "").strip() or utm["source"] or "landing",
            utm=utm, request=request, dedupe_minutes=1, language=request.lang)
        request.session["_last_lead_id"] = lead.pk
        messages.success(request, "Arizangiz qabul qilindi. Tez orada bog'lanamiz.")
        return redirect(ok_url)
    messages.error(request, "Ma'lumotlarni tekshirib, qayta yuboring.")
    ctx = _context(request, lead_form=form)
    ctx["utm"] = {**_utm(request.POST), "branch": request.POST.get("branch", "")}
    ctx["scroll_to"] = "enroll"
    return render(request, "landing/home.html", ctx)


def lead_form_page(request, slug):
    """Tahrirlanadigan lid forma: reklama, Instagram bio va QR kod shu sahifaga olib keladi."""
    f = get_object_or_404(LeadFormPage.objects.select_related("branch", "subject", "course"), slug=slug, is_active=True)
    ctx = _base(request)
    courses = LandingCourse.objects.filter(is_active=True)
    if f.subject_id:
        courses = courses.filter(subject=f.subject)
    # Reklama sahifasi: ulashilganda chiroyli ko'rinadi, lekin qidiruvda asosiy sahifa bilan raqobatlashmaydi
    ctx["seo"] = seo.build(request, title=f.headline, description=f.text, index=False)
    ctx.update({"f": f, "courses": courses if not f.course_id else [], "errors": {}, "data": {}, "ok": request.GET.get("ok") == "1"})
    if request.method == "POST":
        if request.POST.get("website"):
            return redirect(f"{request.path}?ok=1")
        data = {k: (request.POST.get(k) or "").strip() for k in ("name", "phone", "branch", "course", "answer")}
        errors, phone = {}, normalize_phone(data["phone"])
        if len(data["name"]) < 2:
            errors["name"] = "Ismingizni kiriting."
        if not phone:
            errors["phone"] = "Telefon raqamini +998 90 123 45 67 ko'rinishida kiriting."
        if not errors and _too_many(request):
            errors["name"] = "Juda ko'p ariza yuborildi. Birozdan keyin qayta urinib ko'ring yoki qo'ng'iroq qiling."
        if errors:
            ctx.update({"errors": errors, "data": data, "utm": _utm(request.POST)})
            return render(request, "landing/form.html", ctx)
        utm = _utm(request.POST)
        course = f.course or courses.filter(pk=data["course"] if data["course"].isdigit() else 0).first()
        lead, _created = create_lead(
            name=data["name"], phone=phone, course=course.title if course else "", branch=f.branch or match_branch(data["branch"]),
            subject=f.subject or (course.subject if course else None), source="form", form=f,
            answers={f.question: data["answer"][:300]} if f.question and data["answer"] else {},
            utm=utm, request=request, language=request.lang)
        request.session["_last_lead_id"] = lead.pk
        return redirect(f"{request.path}?ok=1")
    if ctx["ok"]:
        ctx["bot_lead_url"] = _bot_link(request)
    else:
        LeadFormPage.objects.filter(pk=f.pk).update(views=F("views") + 1)
    return render(request, "landing/form.html", ctx)


def lead_form_qr(request, slug):
    from core.qr import qr_svg
    f = get_object_or_404(LeadFormPage, slug=slug)
    url = f"{public_base_url(request)}/f/{f.slug}/?utm_source=qr"
    resp = HttpResponse(qr_svg(url), content_type="image/svg+xml")
    if request.GET.get("download"):
        resp["Content-Disposition"] = f'attachment; filename="qr_{f.slug}.svg"'
    return resp


@require_POST
def newsletter_submit(request):
    form = NewsletterForm(request.POST)
    if form.is_valid():
        try:
            form.save()
        except IntegrityError:
            messages.info(request, "Bu email allaqachon obuna qilingan.")
        else:
            messages.success(request, "Obuna bo'ldingiz!")
        return redirect(f"{reverse('landing:home')}?newsletter=ok#footer")
    messages.error(request, "Email manzilini tekshirib, qayta yuboring.")
    return redirect(f"{reverse('landing:home')}?newsletter=error#footer")
