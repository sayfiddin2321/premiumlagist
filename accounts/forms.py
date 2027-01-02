from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm

from core.forms import StyledMixin
from core.i18n import tr, translate
from courses.models import Course, Group
from .models import PlatformSetting, User
from .scope import groups_visible, limit_branch_field


class LoginForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.error_messages = {
            "invalid_login": translate("auth.invalid_login"),
            "inactive": translate("auth.inactive"),
        }
        self.fields["username"].widget = forms.TextInput(attrs={"class": "input", "autofocus": True,
                                                                 "autocomplete": "username", "placeholder": translate("auth.username")})
        self.fields["password"].widget = forms.PasswordInput(attrs={"class": "input", "autocomplete": "current-password",
                                                                     "placeholder": translate("auth.password")})
        self.fields["username"].label = translate("auth.username")
        self.fields["password"].label = translate("auth.password")


class _AccountBase(StyledMixin, forms.ModelForm):
    password = forms.CharField(label="Parol", required=False, widget=forms.PasswordInput(render_value=False),
                               help_text="Kamida 8 belgi. Tahrirlashda bo'sh qoldirsangiz, parol o'zgarmaydi.")
    role = None

    class Meta:
        model = User
        fields = ["first_name", "last_name", "username", "phone", "branch", "is_active"]
        labels = {"first_name": "Ism", "last_name": "Familiya", "username": "Login", "phone": "Telefon (ixtiyoriy)",
                  "branch": "Filial", "is_active": "Akkaunt faol"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = True
        self.fields["last_name"].required = True
        self.fields["username"].help_text = tr("Harflar, raqamlar va @/./+/-/_ belgilari.")
        if not self.instance.pk:
            self.fields["password"].required = True
            self.fields["is_active"].initial = True

    def clean_password(self):
        pw = self.cleaned_data.get("password")
        if pw:
            password_validation.validate_password(pw, self.instance if self.instance.pk else None)
        return pw

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = self.role
        if self.cleaned_data.get("password"):
            user.set_password(self.cleaned_data["password"])
        if commit:
            user.save()
        return user


class StudentForm(_AccountBase):
    role = User.ROLE_STUDENT
    group = forms.ModelChoiceField(label="Guruh", queryset=Group.objects.none(), required=False,
                                   empty_label="— guruhsiz —")
    courses = forms.ModelMultipleChoiceField(label="Individual kurslar", queryset=Course.objects.none(),
                                             required=False, widget=forms.CheckboxSelectMultiple)

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.generated_password = ""
        self.fields["group"].queryset = groups_visible(user) if user else Group.objects.filter(is_archived=False)
        self.fields["courses"].queryset = Course.objects.filter(is_archived=False)
        limit_branch_field(self, user)
        if not self.instance.pk:
            self.fields["username"].required = False
            self.fields["username"].help_text = tr("Bo'sh qoldirsangiz ism-familiyadan avtomatik yaratiladi.")
            self.fields["password"].required = False
            self.fields["password"].help_text = tr("Bo'sh qoldirsangiz tayyor parol avtomatik yaratiladi.")
        if self.instance.pk:
            m = self.instance.group_memberships.first()
            self.fields["group"].initial = m.group_id if m else None
            self.fields["courses"].initial = list(self.instance.course_links.values_list("course_id", flat=True))
        self.order_fields(["first_name", "last_name", "phone", "branch", "group", "courses",
                           "username", "password", "is_active"])

    def clean_username(self):
        import re
        from django.utils.text import slugify
        raw = (self.cleaned_data.get("username") or "").strip()
        if raw:
            return raw
        if self.instance.pk:
            return self.instance.username
        fn = slugify(self.data.get("first_name") or "") or "student"
        ln = slugify(self.data.get("last_name") or "")
        base = re.sub(r"[^a-z0-9_]", "", f"{fn}_{ln}".strip("_").replace("-", "_"))[:20] or "student"
        cand = base
        i = 1
        while User.objects.filter(username__iexact=cand).exists():
            cand = f"{base}{i}"
            i += 1
        return cand

    def save(self, commit=True):
        from .services import strong_password
        user = super().save(commit=False)
        if not self.instance.pk and not self.cleaned_data.get("password"):
            pw = strong_password()
            user.set_password(pw)
            self.generated_password = pw
        if commit:
            user.save()
        return user


class TeacherForm(_AccountBase):
    role = User.ROLE_TEACHER
    bio = forms.CharField(label="Qisqacha ma'lumot", required=False, max_length=255,
                          widget=forms.Textarea(attrs={"rows": 2}))
    groups = forms.ModelMultipleChoiceField(label="Mas'ul guruhlari", queryset=Group.objects.none(), required=False,
                                            widget=forms.CheckboxSelectMultiple)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["groups"].queryset = Group.objects.filter(is_archived=False).order_by("name")
        if self.instance.pk:
            self.fields["groups"].initial = list(self.instance.teaching_groups.values_list("pk", flat=True))
            self.fields["bio"].initial = getattr(getattr(self.instance, "teacher_profile", None), "bio", "")

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            from .models import TeacherProfile
            TeacherProfile.objects.update_or_create(user=user, defaults={"bio": self.cleaned_data.get("bio", "")})
            archived = list(user.teaching_groups.filter(is_archived=True))
            user.teaching_groups.set(list(self.cleaned_data.get("groups") or []) + archived)
        return user


class BranchAdminForm(_AccountBase):
    role = User.ROLE_BRANCH_ADMIN

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from crm.models import Branch
        self.fields["branch"].queryset = Branch.objects.filter(is_active=True)
        self.fields["branch"].required = True


class PublicRegisterForm(StyledMixin, forms.Form):
    first_name = forms.CharField(label="Ismingiz", max_length=80)
    last_name = forms.CharField(label="Familiyangiz", max_length=80)
    phone = forms.CharField(label="Telefon raqamingiz", max_length=30)
    branch = forms.ModelChoiceField(label="Filial", queryset=None, required=False, empty_label="— Filialni tanlang —")
    username = forms.RegexField(
        label="Login (kirish uchun)", regex=r"^[a-zA-Z0-9_.-]{3,30}$",
        error_messages={"invalid": "3-30 belgi: lotin harflari, raqamlar va _ . -"},
    )
    password = forms.CharField(label="Parol (kamida 8 belgi)", widget=forms.PasswordInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from crm.models import Branch
        self.fields["branch"].queryset = Branch.objects.filter(is_active=True)

    def clean_username(self):
        u = self.cleaned_data["username"].strip().lower()
        if User.objects.filter(username__iexact=u).exists():
            raise forms.ValidationError("Bu login band, boshqa login tanlang.")
        return u

    def clean_password(self):
        pw = self.cleaned_data["password"]
        password_validation.validate_password(pw)
        return pw


class StaffProfileForm(StyledMixin, forms.ModelForm):
    bio = forms.CharField(
        label="Qisqacha ma'lumot (Bio)",
        max_length=255,
        required=False,
        widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Tajriba, mutaxassislik yoki qisqacha izoh..."}),
    )

    class Meta:
        model = User
        fields = ["first_name", "last_name", "phone"]
        labels = {"first_name": "Ism", "last_name": "Familiya", "phone": "Telefon"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = True
        self.fields["last_name"].required = True
        if self.instance.pk and self.instance.is_teacher_role:
            tp = getattr(self.instance, "teacher_profile", None)
            if tp:
                self.fields["bio"].initial = tp.bio
        else:
            self.fields.pop("bio", None)

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit and user.is_teacher_role and "bio" in self.cleaned_data:
            from .models import TeacherProfile
            TeacherProfile.objects.update_or_create(user=user, defaults={"bio": self.cleaned_data["bio"]})
        return user


class BulkStudentForm(StyledMixin, forms.Form):
    count = forms.IntegerField(label="O'quvchilar soni", min_value=1, max_value=300, initial=10)
    prefix = forms.RegexField(label="Login boshlanishi", regex=r"^[a-z][a-z0-9_]{1,19}$", initial="student",
                              error_messages={"invalid": "Faqat kichik lotin harflari, raqam va _ (2–20 belgi)."},
                              help_text="Masalan: student → student001, student002 …")
    branch = forms.ModelChoiceField(label="Filial", queryset=None, required=False, empty_label="— filialsiz —")
    group = forms.ModelChoiceField(label="Guruh", queryset=Group.objects.none(), required=False,
                                   empty_label="— guruhsiz —")
    courses = forms.ModelMultipleChoiceField(label="Individual kurslar", queryset=Course.objects.none(),
                                             required=False, widget=forms.CheckboxSelectMultiple)

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["group"].queryset = groups_visible(user) if user else Group.objects.filter(is_archived=False)
        self.fields["courses"].queryset = Course.objects.filter(is_archived=False)
        limit_branch_field(self, user)


class ImportStudentsForm(StyledMixin, forms.Form):
    file = forms.FileField(label="Excel fayl (.xlsx)", widget=forms.FileInput(attrs={"accept": ".xlsx"}))
    branch = forms.ModelChoiceField(label="Filial", queryset=None, required=False, empty_label="— filialsiz —")

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        limit_branch_field(self, user)

    def clean_file(self):
        f = self.cleaned_data["file"]
        if not f.name.lower().endswith(".xlsx"):
            raise forms.ValidationError("Faqat .xlsx fayl yuklang.")
        if f.size > 5 * 1024 * 1024:
            raise forms.ValidationError("Fayl hajmi 5 MB dan oshmasligi kerak.")
        return f


class SecretInput(forms.PasswordInput):
    """Maxfiy kalit: saqlangan qiymat sahifaga chiqarilmaydi, bo'sh qoldirilsa o'zgarmaydi."""

    def __init__(self, attrs=None):
        super().__init__(attrs={"autocomplete": "new-password", **(attrs or {})}, render_value=False)


class _SecretMixin:
    secrets = ()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in self.secrets:
            f = self.fields[name]
            if getattr(self.instance, name):
                f.widget.attrs["placeholder"] = tr("Saqlangan. O'zgartirish uchun yangisini kiriting")
                f.is_saved = True

    def _keep(self, name):
        return (self.cleaned_data.get(name) or "").strip() or getattr(type(self.instance).objects.get(pk=self.instance.pk), name)


class BotSettingsForm(_SecretMixin, StyledMixin, forms.ModelForm):
    secrets = ("telegram_bot_token",)

    class Meta:
        model = PlatformSetting
        fields = ["telegram_bot_token", "telegram_bot_username", "telegram_chat_id", "site_url",
                  "bot_welcome_text", "bot_after_enroll_text", "bot_info_text", "payment_reminder_on",
                  "payment_reminder_days", "reminder_hour", "lesson_reminder_on", "lesson_reminder_minutes"]
        widgets = {
            "telegram_bot_token": SecretInput(attrs={"placeholder": "123456789:AAH..."}),
            "telegram_bot_username": forms.TextInput(attrs={"placeholder": "PremiumLogistBot"}),
            "telegram_chat_id": forms.TextInput(attrs={"placeholder": "123456789 / -1001234567890"}),
            "site_url": forms.URLInput(attrs={"placeholder": "https://"}),
            "bot_welcome_text": forms.Textarea(attrs={"rows": 4}),
            "bot_after_enroll_text": forms.Textarea(attrs={"rows": 3}),
            "bot_info_text": forms.Textarea(attrs={"rows": 3}),
        }

    def clean_telegram_bot_token(self):
        import re
        v = self._keep("telegram_bot_token")
        if v and not re.fullmatch(r"\d+:[A-Za-z0-9_-]+", v):
            raise forms.ValidationError("Token ko'rinishi noto'g'ri. BotFather bergan tokenni to'liq nusxalang.")
        return v

    def clean_payment_reminder_days(self):
        from core.outbox import reminder_days
        days = reminder_days(self.cleaned_data.get("payment_reminder_days") or "")
        if not days:
            raise forms.ValidationError("1 dan 31 gacha kun raqamlarini vergul bilan yozing. Masalan: 5, 15, 25")
        return ", ".join(map(str, days))

    def clean_reminder_hour(self):
        v = self.cleaned_data["reminder_hour"]
        if not 8 <= v <= 20:
            raise forms.ValidationError("Soatni 8 dan 20 gacha tanlang, kechasi xabar yuborilmaydi.")
        return v

    def clean_lesson_reminder_minutes(self):
        v = self.cleaned_data["lesson_reminder_minutes"]
        if not 10 <= v <= 1440:
            raise forms.ValidationError("10 daqiqadan 1440 daqiqagacha (1 kun) kiriting.")
        return v

    def clean_telegram_bot_username(self):
        v = (self.cleaned_data.get("telegram_bot_username") or "").strip()
        return v.rstrip("/").split("/")[-1].lstrip("@")

    def clean_telegram_chat_id(self):
        import re
        v = (self.cleaned_data.get("telegram_chat_id") or "").strip()
        if v and not re.fullmatch(r"-?\d+", v):
            raise forms.ValidationError("Chat ID faqat raqamlardan iborat bo'ladi. Botga /myid deb yozib bilib oling.")
        return v


class BroadcastForm(StyledMixin, forms.ModelForm):
    class Meta:
        from crm.models import Broadcast
        model = Broadcast
        fields = ["text", "audience", "branch", "group"]
        widgets = {"text": forms.Textarea(attrs={"rows": 7, "maxlength": 3500})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["branch"].queryset = self.fields["branch"].queryset.filter(is_active=True)
        self.fields["group"].queryset = Group.objects.filter(is_archived=False).order_by("name")
        self.fields["branch"].help_text = tr("Bo'sh qoldirsangiz, barcha filiallar.")
        self.fields["group"].help_text = tr("Faqat o'quvchilar va qarzdorlar uchun ishlaydi.")

    def clean(self):
        d = super().clean()
        if d.get("group") and d.get("audience") not in ("students", "debtors"):
            self.add_error("group", "Guruh faqat o'quvchilar yoki qarzdorlar uchun tanlanadi.")
        if d.get("branch") and d.get("audience") == "all":
            self.add_error("branch", "«Hamma» tanlanganda filial bo'yicha ajratib bo'lmaydi.")
        return d


class IntegrationForm(_SecretMixin, StyledMixin, forms.ModelForm):
    secrets = ("meta_app_secret", "meta_page_token")

    class Meta:
        model = PlatformSetting
        fields = ["meta_verify_token", "meta_app_secret", "meta_page_token", "meta_pixel_id", "yuboraman_webhook_secret"]
        widgets = {
            "meta_verify_token": forms.TextInput(attrs={"autocomplete": "off"}),
            "meta_app_secret": SecretInput(), "meta_page_token": SecretInput(),
            "meta_pixel_id": forms.TextInput(attrs={"placeholder": "123456789012345", "inputmode": "numeric"}),
            "yuboraman_webhook_secret": forms.TextInput(attrs={"autocomplete": "off"}),
        }

    def clean_meta_app_secret(self):
        return self._keep("meta_app_secret")

    def clean_meta_page_token(self):
        return self._keep("meta_page_token")

    def clean_meta_pixel_id(self):
        v = (self.cleaned_data.get("meta_pixel_id") or "").strip()
        if v and not v.isdigit():
            raise forms.ValidationError("Pixel ID faqat raqamlardan iborat.")
        return v


class SettingsForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = PlatformSetting
        fields = [
            "platform_name",
            "default_pass_percent",
            "default_max_attempts",
            "teachers_own_groups_only",
            "allow_public_registration",
            "site_url",
        ]
        widgets = {"site_url": forms.URLInput(attrs={"placeholder": "https://"})}

    def clean_default_pass_percent(self):
        v = self.cleaned_data["default_pass_percent"]
        if not 1 <= v <= 100:
            raise forms.ValidationError("1 dan 100 gacha bo'lishi kerak.")
        return v

    def clean_default_max_attempts(self):
        v = self.cleaned_data["default_max_attempts"]
        if v < 1:
            raise forms.ValidationError("Kamida 1 ta urinish bo'lishi kerak.")
        return v
