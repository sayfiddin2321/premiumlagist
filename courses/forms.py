from django import forms

from accounts.scope import limit_branch_field
from core.forms import StyledMixin
from .models import Course, Group


class CourseForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Course
        fields = ["title", "subject", "branch", "price", "duration_text", "cover", "description"]
        widgets = {"description": forms.Textarea(attrs={"rows": 4}), "cover": forms.FileInput}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["price"].required = False
        self.fields["subject"].queryset = self.fields["subject"].queryset.filter(is_active=True)
        if user is not None and user.role != "admin":
            from accounts.scope import branches_for
            self.fields["branch"].queryset = branches_for(user)

    def clean_price(self):
        return self.cleaned_data.get("price") or 0


class GroupForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Group
        fields = ["name", "branch", "schedule_text", "monthly_fee", "description", "courses", "teachers"]
        widgets = {"courses": forms.CheckboxSelectMultiple, "teachers": forms.CheckboxSelectMultiple}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["monthly_fee"].required = False
        self.fields["courses"].queryset = Course.objects.filter(is_archived=False)
        self.fields["teachers"].queryset = self.fields["teachers"].queryset.filter(is_active=True)
        if user is not None:
            limit_branch_field(self, user)
        if user is not None and user.role == "teacher":
            del self.fields["teachers"]

    def clean_monthly_fee(self):
        return self.cleaned_data.get("monthly_fee") or 0
