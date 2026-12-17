from django.contrib import messages
from django.db import IntegrityError
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .forms import LeadForm, NewsletterForm
from .models import (
    LandingCourse,
    LandingFAQ,
    LandingGalleryImage,
    LandingInstructor,
    LandingLead,
    LandingPageSetting,
    LandingSlide,
    LandingTestimonial,
    NewsletterSubscriber,
)


def _context(request, *, lead_form=None, newsletter_form=None):
    setting = LandingPageSetting.get()
    courses = list(LandingCourse.objects.filter(is_active=True).order_by("order", "id"))
    return {
        "setting": setting,
        "courses": courses,
        "slides": LandingSlide.objects.filter(is_active=True).order_by("order", "id"),
        "instructors": LandingInstructor.objects.filter(is_active=True).order_by("order", "id"),
        "testimonials": LandingTestimonial.objects.filter(is_active=True).order_by("order", "id"),
        "gallery": LandingGalleryImage.objects.filter(is_active=True).order_by("order", "id"),
        "faqs": LandingFAQ.objects.filter(is_active=True).order_by("order", "id"),
        "lead_form": lead_form or LeadForm(courses=courses),
        "newsletter_form": newsletter_form or NewsletterForm(),
        "course_data": [
            {
                "title": c.title,
                "desc": c.description,
                "image": c.image_src,
                "duration": c.duration,
                "format": c.format,
                "price": c.price,
                "modules": c.modules_list,
            }
            for c in courses
        ],
        "lead_ok": request.GET.get("lead") == "ok",
        "newsletter_ok": request.GET.get("newsletter") == "ok",
    }


def home(request):
    return render(request, "landing.html", _context(request))


@require_POST
def lead_submit(request):
    courses = LandingCourse.objects.filter(is_active=True).order_by("order", "id")
    form = LeadForm(request.POST, courses=courses)
    if form.is_valid():
        from datetime import timedelta
        from django.utils import timezone
        recent_cutoff = timezone.now() - timedelta(seconds=15)
        existing = LandingLead.objects.filter(
            phone=form.cleaned_data["phone"],
            course=form.cleaned_data["course"],
            created_at__gte=recent_cutoff,
        ).first()
        if existing is None:
            lead = LandingLead.objects.create(
                name=form.cleaned_data["name"],
                phone=form.cleaned_data["phone"],
                course=form.cleaned_data["course"],
                source=request.POST.get("source", "landing"),
            )
            from accounts.models import User
            from accounts.services import log, notify
            from core.telegram import format_lead_message, send_telegram_message
            admins = list(User.objects.filter(role=User.ROLE_ADMIN, is_active=True))
            if admins:
                notify(
                    admins,
                    f"Yangi kurs arizasi: {lead.course}",
                    f"{lead.name} · {lead.phone}",
                    reverse("panel:landing_leads"),
                )
            send_telegram_message(format_lead_message(lead), async_send=True)
            log(request, "lead_submit", f"Yangi kurs arizasi: {lead.name} ({lead.phone}) — {lead.course}")
        messages.success(request, "Arizangiz qabul qilindi. Tez orada bog'lanamiz.")
        return redirect(f"{reverse('landing:home')}?lead=ok#enroll")
    messages.error(request, "Ma'lumotlarni tekshirib, qayta yuboring.")
    return redirect(f"{reverse('landing:home')}?lead=error#enroll")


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
