from django import forms

from core.forms import StyledMixin
from .models import Course, Group


class CourseForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Course
        fields = ["title", "description"]
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}


class GroupForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Group
        fields = ["name", "description", "courses", "teachers"]
        widgets = {"courses": forms.CheckboxSelectMultiple, "teachers": forms.CheckboxSelectMultiple}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["courses"].queryset = Course.objects.filter(is_archived=False)
        self.fields["teachers"].queryset = self.fields["teachers"].queryset.filter(is_active=True)
        self.fields["teachers"].help_text = "Faqat Super Admin belgilaydi."
        if user is not None and user.role != "admin":
            del self.fields["teachers"]
