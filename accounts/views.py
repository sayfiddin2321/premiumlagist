from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core.cache import cache
from django.core.paginator import Paginator
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from .forms import LoginForm, PublicRegisterForm
from .models import Notification, PlatformSetting, User
from .services import client_ip, log
from core.i18n import COOKIE_NAME, SESSION_KEY, normalize_lang, translate

MAX_FAILS, LOCK_SECONDS = 8, 600


class LMSLoginView(LoginView):
    template_name = "registration/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def _key(self, request):
        return f"loginfail:{client_ip(request)}:{(request.POST.get('username') or '').lower()[:60]}"

    def post(self, request, *args, **kwargs):
        if cache.get(self._key(request), 0) >= MAX_FAILS:
            messages.error(request, translate("auth.too_many"))
            return self.render_to_response(self.get_context_data(form=self.get_form()))
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        cache.delete(self._key(self.request))
        resp = super().form_valid(form)
        user = form.get_user()
        lang = normalize_lang(getattr(user, "language", "uz"))
        self.request.session[SESSION_KEY] = lang
        resp.set_cookie(COOKIE_NAME, lang, max_age=60 * 60 * 24 * 365, samesite="Lax", httponly=True)
        log(self.request, "login", "Tizimga kirdi", actor=user)
        return resp

    def form_invalid(self, form):
        k = self._key(self.request)
        cache.set(k, cache.get(k, 0) + 1, LOCK_SECONDS)
        return super().form_invalid(form)

    def get_success_url(self):
        return self.get_redirect_url() or ("/panel/" if self.request.user.is_staff_role else "/student/")


def register_view(request):
    if request.user.is_authenticated:
        return redirect("panel:dashboard" if request.user.is_staff_role else "portal:dashboard")
    if not PlatformSetting.get().allow_public_registration:
        messages.info(request, "Ochiq ro'yxatdan o'tish vaqtincha yopiq. Administrator bilan bog'laning.")
        return redirect("login")
    form = PublicRegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        u = User.objects.create_user(
            username=d["username"],
            password=d["password"],
            first_name=d["first_name"],
            last_name=d["last_name"],
            phone=d["phone"],
            branch=d.get("branch"),
            role=User.ROLE_STUDENT,
            is_active=True,
        )
        login(request, u)
        log(request, "public_register", f"Yangi o'quvchi ro'yxatdan o'tdi: {u.display_name}", actor=u)
        messages.success(request, "Tabriklaymiz! Platformada ro'yxatdan o'tdingiz.")
        return redirect("portal:dashboard")
    return render(request, "registration/register.html", {"form": form})


@login_required
def home(request):
    return redirect("panel:dashboard" if request.user.is_staff_role else "portal:dashboard")


@require_POST
def logout_view(request):
    if request.user.is_authenticated:
        log(request, "logout", "Tizimdan chiqdi")
    logout(request)
    return redirect("login")


@login_required
def notifications(request):
    if request.method == "POST":
        if request.POST.get("mark") == "all":
            Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
        elif request.POST.get("id", "").isdigit():
            Notification.objects.filter(user=request.user, pk=request.POST["id"]).update(is_read=True)
            link = request.POST.get("go")
            if link and link.startswith("/") and not link.startswith("//"):
                return redirect(link)
        return redirect("notifications")
    page = Paginator(Notification.objects.filter(user=request.user), 20).get_page(request.GET.get("page"))
    base = "staff/base.html" if request.user.is_staff_role else "student/base.html"
    return render(request, "notifications.html", {"page": page, "base": base})
