from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import ActivityLog, Notification, PlatformSetting, StudentProfile, TeacherProfile, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "first_name", "last_name", "role", "phone", "language", "is_active", "is_staff")
    list_filter = ("role", "language", "is_active", "is_staff", "is_superuser")
    search_fields = ("username", "first_name", "last_name", "phone", "email")
    fieldsets = BaseUserAdmin.fieldsets + (
        ("LMS Ma'lumotlari", {"fields": ("role", "phone", "language", "created_by")}),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        ("LMS Ma'lumotlari", {"fields": ("first_name", "last_name", "role", "phone", "language")}),
    )


@admin.register(PlatformSetting)
class PlatformSettingAdmin(admin.ModelAdmin):
    list_display = (
        "platform_name",
        "telegram_chat_id",
        "has_telegram_token",
        "default_pass_percent",
        "default_max_attempts",
        "teachers_own_groups_only",
    )
    fieldsets = (
        ("Asosiy sozlamalar", {
            "fields": ("platform_name", "default_pass_percent", "default_max_attempts", "teachers_own_groups_only"),
        }),
        ("Telegram Bot sozlamalari", {
            "fields": ("telegram_bot_token", "telegram_chat_id"),
            "description": "BotFather bergan token va Super Admin Telegram Chat ID raqami.",
        }),
    )

    @admin.display(boolean=True, description="Bot token ulangan")
    def has_telegram_token(self, obj):
        return bool(obj.telegram_bot_token)

    def has_add_permission(self, request):
        return not PlatformSetting.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "last_activity", "note")
    search_fields = ("user__username", "user__first_name", "user__last_name", "note")


@admin.register(TeacherProfile)
class TeacherProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "bio")
    search_fields = ("user__username", "user__first_name", "user__last_name", "bio")


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("user", "title", "is_read", "created_at")
    list_filter = ("is_read", "created_at")
    search_fields = ("user__username", "title", "message")


@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "actor_name", "action", "detail", "ip")
    list_filter = ("action", "created_at")
    search_fields = ("actor_name", "action", "detail", "ip")
    readonly_fields = ("actor", "actor_name", "action", "detail", "ip", "created_at")
