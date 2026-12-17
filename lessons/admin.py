from django.contrib import admin

from .models import Lesson, LessonMaterial, LessonProgress, Textbook


class LessonMaterialInline(admin.TabularInline):
    model = LessonMaterial
    extra = 1


@admin.register(Textbook)
class TextbookAdmin(admin.ModelAdmin):
    list_display = ("title", "course", "status", "is_archived", "created_at")
    list_filter = ("status", "is_archived", "course")
    search_fields = ("title", "description", "course__title")


@admin.register(Lesson)
class LessonAdmin(admin.ModelAdmin):
    list_display = ("title", "textbook", "kind", "order", "duration_seconds", "is_archived")
    list_filter = ("kind", "is_archived", "textbook")
    search_fields = ("title", "description", "textbook__title")
    ordering = ("textbook", "order", "id")
    inlines = [LessonMaterialInline]


@admin.register(LessonMaterial)
class LessonMaterialAdmin(admin.ModelAdmin):
    list_display = ("title", "lesson", "file", "uploaded_at")
    search_fields = ("title", "lesson__title")


@admin.register(LessonProgress)
class LessonProgressAdmin(admin.ModelAdmin):
    list_display = ("student", "lesson", "completed", "viewed_at", "completed_at")
    list_filter = ("completed",)
    search_fields = ("student__username", "student__first_name", "lesson__title")
