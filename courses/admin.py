from django.contrib import admin

from .models import Course, Group, GroupStudent, StudentCourse


class GroupStudentInline(admin.TabularInline):
    model = GroupStudent
    extra = 1
    autocomplete_fields = ("student",)


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ("title", "is_archived", "created_by", "created_at")
    list_filter = ("is_archived",)
    search_fields = ("title", "description")


@admin.register(Group)
class GroupAdmin(admin.ModelAdmin):
    list_display = ("name", "is_archived", "created_at")
    list_filter = ("is_archived",)
    search_fields = ("name", "description")
    filter_horizontal = ("courses", "teachers")
    inlines = [GroupStudentInline]


@admin.register(GroupStudent)
class GroupStudentAdmin(admin.ModelAdmin):
    list_display = ("group", "student", "joined_at")
    list_filter = ("group",)
    search_fields = ("group__name", "student__username", "student__first_name", "student__last_name")


@admin.register(StudentCourse)
class StudentCourseAdmin(admin.ModelAdmin):
    list_display = ("student", "course", "assigned_by", "assigned_at")
    list_filter = ("course",)
    search_fields = ("student__username", "student__first_name", "course__title")
