from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.decorators import admin_required
from .forms import (
    LandingCourseForm,
    LandingFAQForm,
    LandingGalleryImageForm,
    LandingInstructorForm,
    LandingPageSettingForm,
    LandingSlideForm,
    LandingTestimonialForm,
    LeadStatusForm,
)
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


KINDS = {
    "courses": {
        "model": LandingCourse,
        "form": LandingCourseForm,
        "title": "Landing kurslari",
        "list_name": "landing_courses",
        "create_name": "landing_course_create",
        "edit_name": "landing_course_edit",
        "delete_name": "landing_course_delete",
    },
    "instructors": {
        "model": LandingInstructor,
        "form": LandingInstructorForm,
        "title": "Landing ustozlari",
        "list_name": "landing_instructors",
        "create_name": "landing_instructor_create",
        "edit_name": "landing_instructor_edit",
        "delete_name": "landing_instructor_delete",
    },
    "testimonials": {
        "model": LandingTestimonial,
        "form": LandingTestimonialForm,
        "title": "Landing bitiruvchilar fikri",
        "list_name": "landing_testimonials",
        "create_name": "landing_testimonial_create",
        "edit_name": "landing_testimonial_edit",
        "delete_name": "landing_testimonial_delete",
    },
    "slides": {
        "model": LandingSlide,
        "form": LandingSlideForm,
        "title": "Hero slaydlar",
        "list_name": "landing_slides",
        "create_name": "landing_slide_create",
        "edit_name": "landing_slide_edit",
        "delete_name": "landing_slide_delete",
    },
    "gallery": {
        "model": LandingGalleryImage,
        "form": LandingGalleryImageForm,
        "title": "Landing galereya",
        "list_name": "landing_gallery",
        "create_name": "landing_gallery_create",
        "edit_name": "landing_gallery_edit",
        "delete_name": "landing_gallery_delete",
    },
    "faqs": {
        "model": LandingFAQ,
        "form": LandingFAQForm,
        "title": "Landing savollari",
        "list_name": "landing_faqs",
        "create_name": "landing_faq_create",
        "edit_name": "landing_faq_edit",
        "delete_name": "landing_faq_delete",
    },
}


@admin_required
def landing_settings(request):
    form = LandingPageSettingForm(request.POST or None, request.FILES or None, instance=LandingPageSetting.get())
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Landing sahifa sozlamalari saqlandi.")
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
        item.display_description = getattr(item, "description", "")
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
def landing_form(request, kind, pk=None):
    info = KINDS[kind]
    instance = get_object_or_404(info["model"], pk=pk) if pk else None
    form = info["form"](request.POST or None, request.FILES or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Landing sahifa elementi saqlandi.")
        return redirect("panel:" + info["list_name"])
    return render(request, "staff/landing_form.html", {
        "form": form,
        "title": ("Tahrirlash" if instance else "Yangi") + ": " + info["title"],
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


@admin_required
def landing_leads(request):
    if request.method == "POST":
        lead = get_object_or_404(LandingLead, pk=request.POST.get("pk"))
        form = LeadStatusForm(request.POST, instance=lead)
        if form.is_valid():
            form.save()
            messages.success(request, "Ariza holati yangilandi.")
        return redirect("panel:landing_leads")
    from django.db.models import Q
    qs = LandingLead.objects.all()
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "").strip()
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(phone__icontains=q) | Q(course__icontains=q))
    if status in dict(LandingLead.STATUS):
        qs = qs.filter(status=status)
    page = Paginator(qs, 30).get_page(request.GET.get("page"))
    return render(
        request,
        "staff/landing_leads.html",
        {
            "page": page,
            "q": q,
            "sel_status": status,
            "statuses": LandingLead.STATUS,
            "new_count": LandingLead.objects.filter(status="new").count(),
        },
    )


@admin_required
@require_POST
def landing_lead_convert(request, pk):
    """1-click conversion from a landing lead into an active LMS Student account."""
    from django.db import transaction
    from accounts.models import User
    from accounts.services import generate_usernames, log, strong_password
    from courses.models import Course, StudentCourse

    lead = get_object_or_404(LandingLead, pk=pk)
    parts = (lead.name or "").strip().split(None, 1)
    first_name = (parts[0] if parts else "Student")[:150]
    last_name = (parts[1] if len(parts) > 1 else "")[:150]

    with transaction.atomic():
        username = generate_usernames("student", 1)[0]
        password = strong_password()
        student = User(
            username=username,
            first_name=first_name,
            last_name=last_name,
            phone=(lead.phone or "")[:20],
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

        lead.status = "enrolled"
        lead.save(update_fields=["status"])

    log(
        request,
        "lead_convert",
        f"Arizadan student yaratildi: {student.display_name} ({student.username})"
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
    messages.success(request, f"Student akkaunti yaratildi: {username}")
    return redirect("panel:student_detail", pk=student.pk)


@admin_required
def landing_subscribers(request):
    page = Paginator(NewsletterSubscriber.objects.all(), 30).get_page(request.GET.get("page"))
    return render(request, "staff/landing_subscribers.html", {"page": page})
