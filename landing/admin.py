from django.contrib import admin

from .models import (
    ContentTranslation,
    LandingNews,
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


@admin.register(LandingPageSetting)
class LandingPageSettingAdmin(admin.ModelAdmin):
    list_display = ("brand_name", "brand_city", "phone", "telegram_url", "instagram_url", "youtube_url")

    def has_add_permission(self, request):
        return not LandingPageSetting.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(LandingCourse)
class LandingCourseAdmin(admin.ModelAdmin):
    list_display = ("title", "order", "duration", "format", "price", "is_active")
    list_editable = ("order", "is_active")
    list_filter = ("is_active",)
    search_fields = ("title", "description")


@admin.register(LandingInstructor)
class LandingInstructorAdmin(admin.ModelAdmin):
    list_display = ("name", "role", "order", "is_active")
    list_editable = ("order", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "role")


@admin.register(LandingTestimonial)
class LandingTestimonialAdmin(admin.ModelAdmin):
    list_display = ("name", "role", "rating", "order", "is_active")
    list_editable = ("order", "is_active")
    list_filter = ("is_active", "rating")
    search_fields = ("name", "quote")


@admin.register(LandingSlide)
class LandingSlideAdmin(admin.ModelAdmin):
    list_display = ("alt", "order", "is_active")
    list_editable = ("order", "is_active")
    list_filter = ("is_active",)


@admin.register(LandingGalleryImage)
class LandingGalleryImageAdmin(admin.ModelAdmin):
    list_display = ("caption", "order", "is_active")
    list_editable = ("order", "is_active")
    list_filter = ("is_active",)


@admin.register(LandingFAQ)
class LandingFAQAdmin(admin.ModelAdmin):
    list_display = ("question", "order", "is_active")
    list_editable = ("order", "is_active")
    list_filter = ("is_active",)
    search_fields = ("question", "answer")


@admin.register(LandingLead)
class LandingLeadAdmin(admin.ModelAdmin):
    list_display = ("name", "phone", "course", "source", "status", "created_at")
    list_editable = ("status",)
    list_filter = ("status", "source", "created_at")
    search_fields = ("name", "phone", "course")


@admin.register(NewsletterSubscriber)
class NewsletterSubscriberAdmin(admin.ModelAdmin):
    list_display = ("email", "created_at")
    search_fields = ("email",)


@admin.register(LandingNews)
class LandingNewsAdmin(admin.ModelAdmin):
    list_display = ("title", "published_at", "is_active")


@admin.register(ContentTranslation)
class ContentTranslationAdmin(admin.ModelAdmin):
    list_display = [f.name for f in ContentTranslation._meta.fields if f.name != "id"]
