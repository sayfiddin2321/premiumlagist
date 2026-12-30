from django.contrib import admin
from .models import Attendance, Branch, BotUser, Expense, IntegrationLog, LeadForm, LeadNote, Payment, Subject


@admin.register(Branch)
class BranchAdmin(admin.ModelAdmin):
    list_display = ("name", "city", "phone", "is_headquarters", "is_active")
    list_filter = ("is_headquarters", "is_active", "city")
    search_fields = ("name", "city", "phone")


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "icon", "order", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name",)


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("student", "branch", "amount", "method", "status", "for_month", "paid_at")
    list_filter = ("branch", "method", "status", "for_month")
    search_fields = ("student__username", "student__first_name", "student__last_name")


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ("title", "branch", "category", "amount", "expense_date")
    list_filter = ("branch", "category", "expense_date")
    search_fields = ("title", "note")


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ("group", "student", "date", "status")
    list_filter = ("status", "date", "group")


@admin.register(LeadNote)
class LeadNoteAdmin(admin.ModelAdmin):
    list_display = ("lead", "author", "created_at")


@admin.register(LeadForm)
class LeadFormAdmin(admin.ModelAdmin):
    list_display = ("title", "slug", "branch", "views", "is_active")
    list_filter = ("is_active", "branch")


@admin.register(IntegrationLog)
class IntegrationLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "channel", "ok", "detail")
    list_filter = ("channel", "ok")


@admin.register(BotUser)
class BotUserAdmin(admin.ModelAdmin):
    list_display = ("name", "username", "chat_id", "language", "last_seen")
    search_fields = ("name", "username", "chat_id")
