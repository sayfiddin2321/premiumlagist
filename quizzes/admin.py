from django.contrib import admin

from .models import AnswerOption, FinalExamInvite, Question, StudentAnswer, Test, TestAttempt, TestPermission


class AnswerOptionInline(admin.TabularInline):
    model = AnswerOption
    extra = 4


@admin.register(Test)
class TestAdmin(admin.ModelAdmin):
    list_display = ("title", "course", "status", "pass_percent", "max_attempts", "deadline", "is_archived")
    list_filter = ("status", "is_archived", "course")
    search_fields = ("title", "description", "course__title")


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ("order", "test", "kind", "points", "is_archived")
    list_filter = ("kind", "is_archived", "test")
    search_fields = ("text", "test__title")
    inlines = [AnswerOptionInline]


@admin.register(AnswerOption)
class AnswerOptionAdmin(admin.ModelAdmin):
    list_display = ("question", "label", "text", "is_correct")
    list_filter = ("is_correct",)


@admin.register(TestPermission)
class TestPermissionAdmin(admin.ModelAdmin):
    list_display = ("test", "student", "extra_attempts", "granted_by", "granted_at")
    list_filter = ("test",)
    search_fields = ("test__title", "student__username", "student__first_name")


@admin.register(TestAttempt)
class TestAttemptAdmin(admin.ModelAdmin):
    list_display = ("test", "student", "attempt_no", "status", "score", "max_score", "started_at", "finished_at")
    list_filter = ("status", "test")
    search_fields = ("test__title", "student__username", "student__first_name")


@admin.register(StudentAnswer)
class StudentAnswerAdmin(admin.ModelAdmin):
    list_display = ("attempt", "question", "is_correct", "points_awarded", "review_status")
    list_filter = ("review_status", "is_correct")


@admin.register(FinalExamInvite)
class FinalExamInviteAdmin(admin.ModelAdmin):
    list_display = ("student", "test", "attempt_number", "status", "blocked_attempts", "expires_at")
    list_filter = ("status",)
