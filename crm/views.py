from datetime import date

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, F, Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import admin_required, manager_required, staff_required
from accounts.forms import BranchAdminForm
from accounts.models import PlatformSetting, User
from accounts.scope import branch_filter_id, groups_visible, students_visible
from accounts.services import log
from core.exports import export_response
from core.i18n import tr
from core.i18n import translate as _
from core.telegram import get_bot_username, public_base_url, revoke_invite_link
from courses.models import Group
from landing.models import LandingLead
from quizzes.models import FinalExamInvite, Test, TestPermission
from .forms import (BranchForm, ExpenseForm, LeadFormForm, LeadUpdateForm, ManualLeadForm, PaymentForm, SubjectForm)
from .models import Attendance, Branch, Expense, LeadForm, LeadNote, Payment, Subject
from .services import (add_months, branch_metrics, debtors, finance_trend, month_bounds,
                       source_label, touch_lead)


def _form(request, form, title, back, **extra):
    return render(request, "staff/form.html", {
        "title": title, "form": form, "back": back, "multipart": form.is_multipart(), **extra})


def _branches_for_filter(user):
    return Branch.objects.filter(is_active=True) if user.is_admin_role else []


def _own_branch_or_404(user, model, pk, field="branch_id"):
    """Filial admini boshqa filial yozuvini ko'ra ham, o'zgartira ham olmaydi."""
    qs = model.objects.all()
    if user.is_branch_admin_role:
        qs = qs.filter(**{field: user.branch_id or -1})
    return get_object_or_404(qs, pk=pk)


# ===================================================================== FILIALLAR
@admin_required
def branches(request):
    start, end, ym = month_bounds(request.GET.get("month"))
    rows = branch_metrics(start, end)
    active = [r for r in rows if r["b"].is_active]
    totals = {k: sum(r[k] for r in rows) for k in ("students", "groups", "teachers", "leads", "income", "expense", "profit")}
    unassigned = User.objects.filter(role=User.ROLE_STUDENT, branch__isnull=True).count()
    return render(request, "staff/crm_branches.html", {
        "rows": rows, "totals": totals, "ym": ym, "n_active": len(active), "unassigned": unassigned,
        "chart": {"labels": [r["b"].name for r in active], "series": [
            {"label": _("Kirim"), "data": [r["income"] for r in active], "color": "--c1"},
            {"label": _("Xarajat"), "data": [r["expense"] for r in active], "color": "--c2"}]}})


@manager_required
def branch_detail(request, pk):
    """Filialning to'liq hisoboti: o'quvchi, guruh, o'qituvchi, lid, moliya va qarzdorlik."""
    if request.user.is_branch_admin_role and request.user.branch_id != pk:
        messages.error(request, "Siz faqat o'z filialingiz hisobotini ko'ra olasiz.")
        return redirect("panel:dashboard")
    b = get_object_or_404(Branch, pk=pk)
    start, end, ym = month_bounds(request.GET.get("month"))
    row = branch_metrics(start, end, [b])[0]
    debts = debtors(start, end, branch_id=b.pk)
    trend = finance_trend(b.pk, 6, start)
    students = User.objects.filter(role=User.ROLE_STUDENT, branch=b)
    groups = Group.objects.filter(branch=b, is_archived=False).annotate(
        n=Count("memberships", distinct=True)).prefetch_related("teachers", "courses").order_by("name")
    pays = Payment.objects.filter(branch=b, paid_at__date__gte=start, paid_at__date__lt=end).select_related("student", "group")
    exps = Expense.objects.filter(branch=b, expense_date__gte=start, expense_date__lt=end)
    leads = LandingLead.objects.filter(branch=b, created_at__date__gte=start, created_at__date__lt=end)
    if request.GET.get("export") in ("xlsx", "pdf"):
        rows = [[tr("Ko'rsatkich"), tr("Faol o'quvchilar"), row["students"]], ["", tr("O'qituvchilar"), row["teachers"]],
                ["", tr("Guruhlar"), row["groups"]], ["", tr("Lidlar"), row["leads"]], ["", tr("Kirim"), row["income"]],
                ["", tr("Xarajat"), row["expense"]], ["", tr("Sof foyda"), row["profit"]],
                ["", tr("Qarzdorlik"), sum(d["debt"] for d in debts)]]
        rows += [[tr("Guruh"), g.name, g.n] for g in groups]
        rows += [[tr("To'lov"), f"{p.student.display_name} ({p.paid_at:%d.%m.%Y})", p.amount] for p in pays]
        rows += [[tr("Xarajat"), f"{e.title} ({e.expense_date:%d.%m.%Y})", e.amount] for e in exps]
        rows += [[tr("Qarzdor"), f"{d['student'].display_name} — {d['group'].name}", d["debt"]] for d in debts]
        log(request, "branch_report_export", f"{b.name} {ym}")
        return export_response(request.GET["export"], f"{b.name} — {ym}", ["Bo'lim", "Nomi", "Qiymat"], rows,
                               f"filial_{b.slug}_{ym}")
    status_counts = dict(leads.values_list("status").annotate(c=Count("id")).order_by())
    return render(request, "staff/crm_branch_detail.html", {
        "b": b, "row": row, "ym": ym, "debts": debts[:8], "debt_total": sum(d["debt"] for d in debts), "n_debts": len(debts),
        "groups": groups, "managers": User.objects.filter(role=User.ROLE_BRANCH_ADMIN, branch=b),
        "teachers": User.objects.filter(role=User.ROLE_TEACHER, branch=b, is_active=True).annotate(
            n_groups=Count("teaching_groups", filter=Q(teaching_groups__is_archived=False), distinct=True)),
        "students": students.filter(is_active=True).order_by("-date_joined")[:8], "n_inactive": students.filter(is_active=False).count(),
        "pays": pays[:6], "exps": exps[:6], "candidates_count": User.objects.filter(role=User.ROLE_STUDENT).exclude(branch=b).count(),
        "lead_steps": [(k, v, status_counts.get(k, 0)) for k, v in LandingLead.STATUS],
        "chart": {"labels": [t["label"] for t in trend], "series": [
            {"label": _("Kirim"), "data": [t["income"] for t in trend], "color": "--c1"},
            {"label": _("Xarajat"), "data": [t["expense"] for t in trend], "color": "--c2"}]}})


@admin_required
def branch_assign(request, pk):
    """O'quvchilarni filialga biriktirish (ko'plab tanlash bilan)."""
    b = get_object_or_404(Branch, pk=pk, is_active=True)
    if request.method == "POST":
        ids = [i for i in request.POST.getlist("students") if i.isdigit()]
        n = User.objects.filter(role=User.ROLE_STUDENT, pk__in=ids).exclude(branch=b).update(branch=b)
        log(request, "branch_assign", f"{b.name}: {n} ta o'quvchi biriktirildi")
        messages.success(request, _("{n} ta o'quvchi «{name}» filialiga biriktirildi.", n=n, name=b.name))
        return redirect("panel:crm_branch_assign", pk=pk)
    qs = User.objects.filter(role=User.ROLE_STUDENT).exclude(branch=b).select_related("branch").order_by(
        F("branch").asc(nulls_first=True), "first_name", "last_name")
    q, src = request.GET.get("q", "").strip(), request.GET.get("from", "")
    if q:
        qs = qs.filter(Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(username__icontains=q) | Q(phone__icontains=q))
    if src == "none":
        qs = qs.filter(branch__isnull=True)
    elif src.isdigit():
        qs = qs.filter(branch_id=src)
    return render(request, "staff/crm_branch_assign.html", {
        "b": b, "page": Paginator(qs, 50).get_page(request.GET.get("page")), "q": q, "src": src,
        "others": Branch.objects.exclude(pk=b.pk)})


@admin_required
def branch_create(request):
    form = BranchForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        b = form.save()
        log(request, "branch_create", f"Yangi filial: {b.name}")
        messages.success(request, _("«{name}» filiali yaratildi.", name=b.name))
        return redirect("panel:crm_branch_detail", pk=b.pk)
    return _form(request, form, "Yangi filial qo'shish", reverse("panel:crm_branches"))


@admin_required
def branch_edit(request, pk):
    b = get_object_or_404(Branch, pk=pk)
    form = BranchForm(request.POST or None, instance=b)
    if request.method == "POST" and form.is_valid():
        b = form.save()
        log(request, "branch_edit", f"Filial tahrirlandi: {b.name}")
        messages.success(request, _("«{name}» filiali saqlandi.", name=b.name))
        return redirect("panel:crm_branch_detail", pk=b.pk)
    return _form(request, form, _("Filialni tahrirlash: {name}", name=b.name), reverse("panel:crm_branches"))


def _has_records(obj):
    """Obyektga bog'langan yozuv bormi (to'lov, o'quvchi, guruh, lid...)."""
    return any(rel.related_model._base_manager.filter(**{rel.field.name: obj}).exists() for rel in obj._meta.related_objects)


@admin_required
@require_POST
def branch_delete(request, pk):
    """Tarixi bor filial arxivlanadi: to'lov va hisobotlar filial nomi bilan qoladi. Bo'sh filial o'chiriladi."""
    b = get_object_or_404(Branch, pk=pk)
    if b.is_headquarters:
        messages.error(request, "Bosh filialni o'chirib bo'lmaydi. Avval boshqa filialni bosh filial qiling.")
    elif _has_records(b):
        b.is_active = False
        b.save(update_fields=["is_active"])
        log(request, "branch_archive", f"Filial arxivlandi: {b.name}")
        messages.success(request, _("«{name}» filiali arxivlandi. To'lovlar va hisobotlar saqlandi.", name=b.name))
    else:
        log(request, "branch_delete", f"Filial o'chirildi: {b.name}")
        messages.success(request, _("«{name}» filiali o'chirildi.", name=b.name))
        b.delete()
    return redirect("panel:crm_branches")


@admin_required
@require_POST
def branch_restore(request, pk):
    b = get_object_or_404(Branch, pk=pk)
    b.is_active = True
    b.save(update_fields=["is_active"])
    log(request, "branch_restore", f"Filial qayta ochildi: {b.name}")
    messages.success(request, _("«{name}» filiali qayta ochildi.", name=b.name))
    return redirect("panel:crm_branches")


# ===================================================================== FANLAR
@admin_required
def subjects(request):
    items = Subject.objects.annotate(
        courses_count=Count("courses", filter=Q(courses__is_archived=False), distinct=True),
        leads_count=Count("leads", distinct=True),
    )
    return render(request, "staff/crm_subjects.html", {"items": items})


@admin_required
def subject_create(request):
    form = SubjectForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        s = form.save()
        log(request, "subject_create", f"Yangi fan: {s.name}")
        messages.success(request, _("«{name}» fani qo'shildi.", name=s.name))
        return redirect("panel:crm_subjects")
    return _form(request, form, "Yangi fan / yo'nalish qo'shish", reverse("panel:crm_subjects"))


@admin_required
def subject_edit(request, pk):
    s = get_object_or_404(Subject, pk=pk)
    form = SubjectForm(request.POST or None, request.FILES or None, instance=s)
    if request.method == "POST" and form.is_valid():
        s = form.save()
        log(request, "subject_edit", f"Fan tahrirlandi: {s.name}")
        messages.success(request, _("«{name}» fani saqlandi.", name=s.name))
        return redirect("panel:crm_subjects")
    return _form(request, form, _("Fanni tahrirlash: {name}", name=s.name), reverse("panel:crm_subjects"))


@admin_required
@require_POST
def subject_delete(request, pk):
    s = get_object_or_404(Subject, pk=pk)
    if _has_records(s):
        s.is_active = False
        s.save(update_fields=["is_active"])
        log(request, "subject_archive", f"Fan arxivlandi: {s.name}")
        messages.success(request, _("«{name}» fani arxivlandi. Kurslar va lidlar saqlandi.", name=s.name))
    else:
        log(request, "subject_delete", f"Fan o'chirildi: {s.name}")
        messages.success(request, _("«{name}» fani o'chirildi.", name=s.name))
        s.delete()
    return redirect("panel:crm_subjects")


# ===================================================================== FILIAL ADMINLARI
@admin_required
def branch_admins(request):
    items = User.objects.filter(role=User.ROLE_BRANCH_ADMIN).select_related("branch").order_by("first_name", "username")
    return render(request, "staff/crm_branch_admins.html", {"items": items})


@admin_required
def branch_admin_create(request):
    form = BranchAdminForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        u = form.save()
        log(request, "branch_admin_create", f"Filial admini yaratildi: {u.display_name}")
        messages.success(request, _("Filial admini «{name}» qo'shildi.", name=u.display_name))
        return redirect("panel:crm_branch_admins")
    return _form(request, form, "Yangi filial admini (menejer)", reverse("panel:crm_branch_admins"))


@admin_required
def branch_admin_edit(request, pk):
    u = get_object_or_404(User, pk=pk, role=User.ROLE_BRANCH_ADMIN)
    form = BranchAdminForm(request.POST or None, instance=u)
    if request.method == "POST" and form.is_valid():
        u = form.save()
        log(request, "branch_admin_edit", f"Filial admini tahrirlandi: {u.display_name}")
        messages.success(request, "Saqlandi.")
        return redirect("panel:crm_branch_admins")
    return _form(request, form, _("Filial adminini tahrirlash: {name}", name=u.display_name), reverse("panel:crm_branch_admins"))


@admin_required
@require_POST
def branch_admin_delete(request, pk):
    u = get_object_or_404(User, pk=pk, role=User.ROLE_BRANCH_ADMIN)
    name = u.display_name
    if Payment.objects.filter(recorded_by=u).exists() or Expense.objects.filter(recorded_by=u).exists():
        u.is_active = False  # pulni kim qabul qilgani tarixda qolishi kerak
        u.save(update_fields=["is_active"])
        log(request, "branch_admin_deactivate", f"Filial admini nofaol qilindi: {name}")
        messages.success(request, _("«{name}» nofaol qilindi: u kiritgan to'lov va xarajatlar tarixi saqlandi.", name=name))
    else:
        u.delete()
        log(request, "branch_admin_delete", f"Filial admini o'chirildi: {name}")
        messages.success(request, _("«{name}» filial admini o'chirildi.", name=name))
    return redirect("panel:crm_branch_admins")


@manager_required
@require_POST
def lead_delete(request, pk):
    lead = _own_branch_or_404(request.user, LandingLead, pk)
    name = lead.name
    lead.delete()
    log(request, "lead_delete", f"Lid o'chirildi: {name}")
    messages.success(request, _("«{name}» lidi o'chirildi.", name=name))
    return redirect("panel:landing_leads")


# ===================================================================== TO'LOVLAR (KIRIM)
def _payment_qs(request):
    bid = branch_filter_id(request.user, request.GET.get("branch"))
    f = {"branch": bid, "month": request.GET.get("month", ""), "status": request.GET.get("status", ""),
         "method": request.GET.get("method", ""), "q": (request.GET.get("q") or "").strip()}
    qs = Payment.objects.select_related("student", "branch", "group", "course", "recorded_by")
    if bid:
        qs = qs.filter(branch_id=bid)
    if f["month"]:
        start, end, f["month"] = month_bounds(f["month"])
        qs = qs.filter(paid_at__date__gte=start, paid_at__date__lt=end)
    if f["status"] in dict(Payment.STATUS):
        qs = qs.filter(status=f["status"])
    if f["method"] in dict(Payment.METHODS):
        qs = qs.filter(method=f["method"])
    if f["q"]:
        q = f["q"]
        qs = qs.filter(Q(student__first_name__icontains=q) | Q(student__last_name__icontains=q)
                       | Q(student__username__icontains=q) | Q(student__phone__icontains=q) | Q(note__icontains=q))
    return qs, f


@manager_required
def payments(request):
    qs, f = _payment_qs(request)
    if request.GET.get("export") in ("xlsx", "pdf"):
        rows = [[p.paid_at, p.student.display_name, p.branch.name if p.branch_id else "", p.group.name if p.group_id else "",
                 p.amount, p.discount, p.debt_amount, tr(p.get_method_display()), tr(p.get_status_display()), p.note]
                for p in qs[:5000]]
        log(request, "payments_export", f"{len(rows)} ta to'lov")
        return export_response(request.GET["export"], "To'lovlar", [
            "Sana", "O'quvchi", "Filial", "Guruh", "Summa", "Chegirma", "Qarz", "To'lov turi", "Holat", "Izoh"], rows, "tolovlar")
    t = qs.aggregate(paid=Sum("amount"), discount=Sum("discount"), n=Count("id"))
    start, end, ym = month_bounds(f["month"])
    debts = debtors(start, end, branch_id=f["branch"])
    return render(request, "staff/crm_payments.html", {
        "page": Paginator(qs, 25).get_page(request.GET.get("page")), "f": f,
        "branches": _branches_for_filter(request.user), "total_paid": t["paid"] or 0, "total_discount": t["discount"] or 0,
        "n": t["n"], "total_debt": sum(d["debt"] for d in debts), "n_debts": len(debts), "debt_ym": ym,
        "methods": Payment.METHODS, "statuses": Payment.STATUS})


@manager_required
def debtors_list(request):
    bid = branch_filter_id(request.user, request.GET.get("branch"))
    start, end, ym = month_bounds(request.GET.get("month"))
    gid = request.GET.get("group", "")
    rows = debtors(start, end, branch_id=bid, group_id=int(gid) if gid.isdigit() else None)
    if request.GET.get("export") in ("xlsx", "pdf"):
        data = [[r["student"].display_name, r["student"].phone, r["group"].name, r["branch"].name if r["branch"] else "",
                 r["fee"], r["paid"], r["debt"]] for r in rows]
        log(request, "debtors_export", f"{ym}: {len(data)} ta")
        return export_response(request.GET["export"], f"{tr('Qarzdorlar')} — {ym}", [
            "O'quvchi", "Telefon", "Guruh", "Filial", "Oylik to'lov", "To'langan", "Qarz"], data, f"qarzdorlar_{ym}")
    return render(request, "staff/crm_debtors.html", {
        "page": Paginator(rows, 30).get_page(request.GET.get("page")), "ym": ym, "prev_ym": add_months(start, -1).strftime("%Y-%m"),
        "next_ym": end.strftime("%Y-%m"), "total": sum(r["debt"] for r in rows), "n": len({r["student"].pk for r in rows}),
        "branches": _branches_for_filter(request.user), "selected_branch": bid, "sel_group": gid,
        "groups": groups_visible(request.user, bid).filter(monthly_fee__gt=0)})


@manager_required
def payment_create(request):
    initial = {}
    stu = request.GET.get("student", "")
    if stu.isdigit():
        u = students_visible(request.user).filter(pk=stu).first()
        if u:
            gm = u.group_memberships.select_related("group").filter(group__is_archived=False).first()
            initial = {"student": u.pk, "branch": u.branch_id, "group": gm.group_id if gm else None,
                       "expected_amount": gm.group.monthly_fee if gm else 0}
    if request.GET.get("group", "").isdigit():
        g = groups_visible(request.user).filter(pk=request.GET["group"]).first()
        if g:
            initial.update({"group": g.pk, "expected_amount": g.monthly_fee, "branch": g.branch_id or initial.get("branch")})
    for key in ("amount", "month"):
        raw = request.GET.get(key, "")
        if key == "amount" and raw.isdigit():
            initial["amount"] = int(raw)
        elif key == "month" and raw:
            initial["for_month"] = month_bounds(raw)[0]
    form = PaymentForm(request.POST or None, user=request.user, initial=initial)
    if request.method == "POST" and form.is_valid():
        p = form.save(commit=False)
        p.recorded_by = request.user
        if request.user.is_branch_admin_role and request.user.branch_id:
            p.branch_id = request.user.branch_id
        p.save()
        log(request, "payment_create", f"To'lov qabul qilindi: {p.student.display_name} — {p.amount:,} so'm")
        messages.success(request, "To'lov muvaffaqiyatli saqlandi.")
        return redirect("panel:crm_payments")
    return _form(request, form, "Yangi to'lov kiritish", reverse("panel:crm_payments"))


@manager_required
def payment_edit(request, pk):
    p = _own_branch_or_404(request.user, Payment, pk)
    form = PaymentForm(request.POST or None, instance=p, user=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        log(request, "payment_edit", f"To'lov tahrirlandi #{p.pk}")
        messages.success(request, "To'lov yangilandi.")
        return redirect("panel:crm_payments")
    return _form(request, form, _("To'lovni tahrirlash #{pk}", pk=p.pk), reverse("panel:crm_payments"))


@manager_required
@require_POST
def payment_delete(request, pk):
    p = _own_branch_or_404(request.user, Payment, pk)
    log(request, "payment_delete", f"To'lov o'chirildi: {p.student.display_name} — {p.amount:,} so'm")
    p.delete()
    messages.success(request, "To'lov o'chirildi.")
    return redirect("panel:crm_payments")


# ===================================================================== XARAJATLAR (CHIQIM)
@manager_required
def expenses(request):
    bid = branch_filter_id(request.user, request.GET.get("branch"))
    f = {"branch": bid, "month": request.GET.get("month", ""), "category": request.GET.get("category", ""),
         "q": (request.GET.get("q") or "").strip()}
    qs = Expense.objects.select_related("branch", "recorded_by")
    if bid:
        qs = qs.filter(branch_id=bid)
    if f["month"]:
        start, end, f["month"] = month_bounds(f["month"])
        qs = qs.filter(expense_date__gte=start, expense_date__lt=end)
    if f["category"] in dict(Expense.CATEGORIES):
        qs = qs.filter(category=f["category"])
    if f["q"]:
        qs = qs.filter(Q(title__icontains=f["q"]) | Q(note__icontains=f["q"]))
    if request.GET.get("export") in ("xlsx", "pdf"):
        rows = [[e.expense_date, e.title, tr(e.get_category_display()), e.branch.name if e.branch_id else "", e.amount, e.note]
                for e in qs[:5000]]
        log(request, "expenses_export", f"{len(rows)} ta xarajat")
        return export_response(request.GET["export"], "Xarajatlar",
                               ["Sana", "Xarajat nomi", "Kategoriya", "Filial", "Summa", "Izoh"], rows, "xarajatlar")
    labels = dict(Expense.CATEGORIES)
    total = qs.aggregate(s=Sum("amount"))["s"] or 0
    cats = [{"label": labels.get(r["category"], r["category"]), "total": r["s"], "pct": round(r["s"] * 100 / total) if total else 0}
            for r in qs.values("category").annotate(s=Sum("amount")).order_by("-s")]
    return render(request, "staff/crm_expenses.html", {
        "page": Paginator(qs, 25).get_page(request.GET.get("page")), "branches": _branches_for_filter(request.user), "f": f,
        "total_expense": total, "categories": Expense.CATEGORIES, "cats": cats})


@manager_required
def expense_create(request):
    form = ExpenseForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        e = form.save(commit=False)
        e.recorded_by = request.user
        if request.user.is_branch_admin_role and request.user.branch_id:
            e.branch_id = request.user.branch_id
        e.save()
        log(request, "expense_create", f"Xarajat kiritildi: {e.title} — {e.amount:,} so'm")
        messages.success(request, "Xarajat saqlandi.")
        return redirect("panel:crm_expenses")
    return _form(request, form, "Yangi xarajat kiritish", reverse("panel:crm_expenses"))


@manager_required
def expense_edit(request, pk):
    e = _own_branch_or_404(request.user, Expense, pk)
    form = ExpenseForm(request.POST or None, instance=e, user=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        log(request, "expense_edit", f"Xarajat tahrirlandi: {e.title}")
        messages.success(request, "Xarajat yangilandi.")
        return redirect("panel:crm_expenses")
    return _form(request, form, _("Xarajatni tahrirlash: {title}", title=e.title), reverse("panel:crm_expenses"))


@manager_required
@require_POST
def expense_delete(request, pk):
    e = _own_branch_or_404(request.user, Expense, pk)
    log(request, "expense_delete", f"Xarajat o'chirildi: {e.title} — {e.amount:,} so'm")
    e.delete()
    messages.success(request, "Xarajat o'chirildi.")
    return redirect("panel:crm_expenses")


# ===================================================================== FOYDA VA ZARAR (P&L)
@manager_required
def finance_pnl(request):
    bid = branch_filter_id(request.user, request.GET.get("branch"))
    start, end, ym = month_bounds(request.GET.get("month"))
    target = Branch.objects.filter(pk=bid) if bid else Branch.objects.all()
    rows = branch_metrics(start, end, target)
    rows = [r for r in rows if r["b"].is_active or r["income"] or r["expense"]]
    pay = Payment.objects.filter(paid_at__date__gte=start, paid_at__date__lt=end)
    exp = Expense.objects.filter(expense_date__gte=start, expense_date__lt=end)
    if bid:
        pay, exp = pay.filter(branch_id=bid), exp.filter(branch_id=bid)
    income, expense = pay.aggregate(s=Sum("amount"))["s"] or 0, exp.aggregate(s=Sum("amount"))["s"] or 0
    profit = income - expense
    trend = finance_trend(bid, 6, start)
    prev = trend[-2] if len(trend) > 1 else None
    if request.GET.get("export") in ("xlsx", "pdf"):
        data = [[r["b"].name, r["students"], r["leads"], r["income"], r["expense"], r["profit"], r["margin"]] for r in rows]
        data.append([tr("Jami"), sum(r["students"] for r in rows), sum(r["leads"] for r in rows), income, expense, profit,
                     round(profit * 100 / income) if income else 0])
        log(request, "pnl_export", ym)
        return export_response(request.GET["export"], f"{tr('Foyda va zarar')} — {ym}", [
            "Filial", "O'quvchilar", "Lidlar", "Kirim", "Xarajat", "Sof foyda", "Marja %"], data, f"foyda_zarar_{ym}")
    labels = dict(Expense.CATEGORIES)
    methods = dict(Payment.METHODS)
    share = lambda part, whole: round((part or 0) * 100 / whole, 1) if whole else 0  # noqa: E731
    return render(request, "staff/crm_pnl.html", {
        "ym": ym, "prev_ym": add_months(start, -1).strftime("%Y-%m"), "next_ym": end.strftime("%Y-%m"),
        "branches": _branches_for_filter(request.user), "selected_branch": bid, "total_income": income,
        "total_expense": expense, "net_profit": profit, "margin_pct": round(profit * 100 / income, 1) if income else 0,
        "prev": prev, "debt_total": sum(d["debt"] for d in debtors(start, end, branch_id=bid)),
        "exp_by_cat": [{"label": labels.get(r["category"], r["category"]), "total": r["s"], "pct": share(r["s"], expense)}
                       for r in exp.values("category").annotate(s=Sum("amount")).order_by("-s")],
        "inc_by_method": [{"label": methods.get(r["method"], r["method"]), "total": r["s"], "pct": share(r["s"], income)}
                          for r in pay.values("method").annotate(s=Sum("amount")).order_by("-s")],
        "branch_rows": rows, "trend": trend,
        "chart": {"labels": [t["label"] for t in trend], "series": [
            {"label": _("Kirim"), "data": [t["income"] for t in trend], "color": "--c1"},
            {"label": _("Xarajat"), "data": [t["expense"] for t in trend], "color": "--c2"}]}})


# ===================================================================== DAVOMAT (ATTENDANCE)
@staff_required
def group_attendance(request, pk):
    g = get_object_or_404(groups_visible(request.user), pk=pk)
    date_str = request.GET.get("date") or request.POST.get("date") or timezone.localdate().isoformat()
    try:
        att_date = date.fromisoformat(date_str)
    except ValueError:
        att_date = timezone.localdate()

    members = list(g.students.filter(is_active=True).order_by("first_name", "last_name", "username"))
    if request.method == "POST":
        for stu in members:
            st_val = request.POST.get(f"status_{stu.pk}", "present")
            if st_val not in ("present", "absent", "late", "excused"):
                st_val = "present"
            note_val = (request.POST.get(f"note_{stu.pk}") or "")[:200]
            Attendance.objects.update_or_create(
                group=g, student=stu, date=att_date,
                defaults={"status": st_val, "note": note_val, "marked_by": request.user},
            )
        log(request, "attendance_mark", f"Davomat belgilandi: {g.name} ({att_date.isoformat()})")
        messages.success(request, _("{date} sanasi uchun davomat saqlandi.", date=att_date.strftime('%d.%m.%Y')))
        return redirect(f"{reverse('panel:group_attendance', args=[g.pk])}?date={att_date.isoformat()}")

    existing = {a.student_id: a for a in Attendance.objects.filter(group=g, date=att_date)}
    totals = {}
    for sid, st_val, c in Attendance.objects.filter(group=g).values_list("student_id", "status").annotate(c=Count("id")).order_by():
        t = totals.setdefault(sid, {"all": 0, "ok": 0})
        t["all"] += c
        t["ok"] += c if st_val in ("present", "late") else 0
    rows = []
    for s in members:
        t = totals.get(s.pk)
        rows.append({"student": s, "att": existing.get(s.pk), "rate": round(t["ok"] * 100 / t["all"]) if t else None})
    recent = list(Attendance.objects.filter(group=g).values("date").annotate(
        came=Count("id", filter=Q(status__in=["present", "late"])), n=Count("id")).order_by("-date")[:8])
    return render(request, "staff/crm_attendance.html", {
        "g": g, "att_date": att_date, "rows": rows, "statuses": Attendance.STATUS, "recent": recent, "saved": bool(existing)})


# ===================================================================== YAKUNIY TEST TELEGRAM LINKLARI
@manager_required
def telegram_invites(request):
    test_id = request.GET.get("test", "")
    qs = FinalExamInvite.objects.select_related("test", "student", "student__branch").order_by("-created_at")
    if request.user.is_branch_admin_role:
        qs = qs.filter(student__branch_id=request.user.branch_id or -1)
    if test_id.isdigit():
        qs = qs.filter(test_id=int(test_id))
    final_tests = Test.objects.filter(is_archived=False, is_final_exam=True)
    page = Paginator(qs, 25).get_page(request.GET.get("page"))
    return render(request, "staff/crm_telegram_invites.html", {
        "page": page, "final_tests": final_tests, "selected_test": test_id, "bot_username": get_bot_username(),
        "counts": {"all": qs.count(), "approved": qs.filter(status="approved").count(),
                   "blocked": qs.aggregate(s=Sum("blocked_attempts"))["s"] or 0}
    })


@manager_required
@require_POST
def telegram_invite_revoke(request, pk):
    inv = _own_branch_or_404(request.user, FinalExamInvite, pk, "student__branch_id")
    if inv.status == FinalExamInvite.ACTIVE:
        if inv.test.telegram_group_id:
            revoke_invite_link(inv.test.telegram_group_id, inv.invite_link)
        inv.status = FinalExamInvite.REVOKED
        inv.save(update_fields=["status"])
        log(request, "invite_revoke", f"Yopiq guruh linki bekor qilindi: {inv.student.display_name}")
        messages.success(request, "Havola bekor qilindi.")
    return redirect("panel:crm_telegram_invites")


@admin_required
@require_POST
def telegram_invite_grant(request, test_pk, student_pk):
    t = get_object_or_404(Test, pk=test_pk)
    s = get_object_or_404(User, pk=student_pk, role=User.ROLE_STUDENT)
    perm, _new = TestPermission.objects.get_or_create(test=t, student=s, defaults={"granted_by": request.user})
    perm.extra_invite_uses = (perm.extra_invite_uses or 0) + 1
    perm.save(update_fields=["extra_invite_uses"])
    log(request, "invite_grant_extra", f"+1 yopiq guruh link limiti berildi: {s.display_name} ({t.title})")
    messages.success(request, _("{name} uchun +1 ta qo'shimcha yopiq guruh linki berildi.", name=s.display_name))
    return redirect("panel:crm_telegram_invites")


# ===================================================================== LIDLAR
@manager_required
def lead_create(request):
    form = ManualLeadForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        lead = form.save(commit=False)
        if request.user.is_branch_admin_role:
            lead.branch_id = request.user.branch_id
        lead.utm_source = lead.source
        lead.assigned_to = request.user
        touch_lead(lead)
        lead.save()
        log(request, "lead_manual_create", f"CRM lid qo'shildi: {lead.name} ({lead.phone}) — {lead.course}")
        messages.success(request, _("«{name}» lidlar ro'yxatiga qo'shildi.", name=lead.name))
        return redirect("panel:landing_leads")
    return _form(request, form, _("Yangi lid qo'shish"), reverse("panel:landing_leads"),
                 subtitle="Qo'ng'iroq, Instagram Direct yoki ofisga kelgan mijozni qo'lda kiriting.")


@manager_required
def lead_detail(request, pk):
    lead = _own_branch_or_404(request.user, LandingLead, pk)
    form = LeadUpdateForm(request.POST if request.POST.get("form_kind") == "update" else None, instance=lead, user=request.user)
    if request.method == "POST":
        kind = request.POST.get("form_kind")
        if kind == "note":
            text = (request.POST.get("text") or "").strip()[:2000]
            if text:
                LeadNote.objects.create(lead=lead, author=request.user, text=text)
                if lead.status == "new":
                    touch_lead(lead, "contacted")
                    lead.save(update_fields=["status", "contacted_at"])
                messages.success(request, "Izoh qo'shildi.")
            return redirect("panel:crm_lead_detail", pk=pk)
        if kind == "update" and form.is_valid():
            lead = form.save(commit=False)
            touch_lead(lead)
            lead.save()
            log(request, "lead_update", f"{lead.name}: {lead.get_status_display()}")
            messages.success(request, "O'zgarishlar saqlandi.")
            return redirect("panel:crm_lead_detail", pk=pk)
    same = LandingLead.objects.filter(phone=lead.phone).exclude(pk=lead.pk)
    if request.user.is_branch_admin_role:
        same = same.filter(branch_id=request.user.branch_id)
    bot = get_bot_username()
    return render(request, "staff/crm_lead_detail.html", {
        "lead": lead, "form": form, "notes": lead.lead_notes.select_related("author"), "source": source_label(lead),
        "same": same[:5], "phone_digits": "".join(c for c in lead.phone if c.isdigit()),
        "bot_url": f"https://t.me/{bot}?start=lead_{lead.public_token}" if bot else ""})


@manager_required
@require_POST
def lead_status(request, pk):
    """Kanban doskasida kartani surganda chaqiriladi (JSON)."""
    lead = _own_branch_or_404(request.user, LandingLead, pk)
    status = request.POST.get("status", "")
    if status not in dict(LandingLead.STATUS):
        return JsonResponse({"ok": False}, status=400)
    touch_lead(lead, status)
    lead.save(update_fields=["status", "contacted_at"])
    log(request, "lead_status", f"{lead.name}: {lead.get_status_display()}")
    return JsonResponse({"ok": True, "status": status})


# ===================================================================== LID FORMALAR (reklama / Instagram bio / QR)
@manager_required
def lead_forms(request):
    qs = LeadForm.objects.select_related("branch", "subject", "course").annotate(
        n=Count("leads", distinct=True), won=Count("leads", filter=Q(leads__status="enrolled"), distinct=True))
    if request.user.is_branch_admin_role:
        qs = qs.filter(Q(branch_id=request.user.branch_id) | Q(branch__isnull=True))
    base = public_base_url(request)
    items = list(qs)
    for f in items:
        f.url = f"{base}/f/{f.slug}/"
        f.can_edit = request.user.is_admin_role or f.branch_id == request.user.branch_id
        f.conv = round(f.n * 100 / f.views) if f.views else 0
    return render(request, "staff/crm_lead_forms.html", {"items": items, "bot_username": get_bot_username()})


@manager_required
def lead_form_edit(request, pk=None):
    inst = _own_branch_or_404(request.user, LeadForm, pk) if pk else None
    initial = {}
    if inst is None:
        initial = {
            "headline": _("Bepul sinov darsiga yoziling"),
            "text": _("Ism va telefon raqamingizni qoldiring. Kurs dasturi, narxi va dars jadvali haqida to'liq ma'lumot beramiz."),
            "benefits": "\n".join(_(x) for x in ("Bepul sinov darsi", "Tajribali ustozlar", "Bitirganda sertifikat")),
            "question": _("Qaysi vaqtda o'qish qulay?"),
            "question_options": "\n".join(_(x) for x in ("Ertalab", "Kunduzi", "Kechqurun")),
        }
    form = LeadFormForm(request.POST or None, request.FILES or None, instance=inst, user=request.user, initial=initial)
    if request.method == "POST" and form.is_valid():
        f = form.save()
        log(request, "lead_form_save", f.title)
        messages.success(request, "Lid forma saqlandi. Havolani nusxalab, reklama yoki Instagram profilingizga qo'ying.")
        return redirect("panel:crm_lead_forms")
    return render(request, "staff/crm_lead_form_edit.html", {
        "form": form, "inst": inst, "base": public_base_url(request), "multipart": True,
        "title": _("Lid formani tahrirlash") if inst else _("Yangi lid forma"), "back": reverse("panel:crm_lead_forms")})


@manager_required
@require_POST
def lead_form_toggle(request, pk):
    f = _own_branch_or_404(request.user, LeadForm, pk)
    f.is_active = not f.is_active
    f.save(update_fields=["is_active"])
    log(request, "lead_form_toggle", f"{f.title}: {'faol' if f.is_active else 'nofaol'}")
    messages.success(request, "Forma yoqildi." if f.is_active else "Forma o'chirildi. Yig'ilgan lidlar saqlanadi.")
    return redirect("panel:crm_lead_forms")


# ===================================================================== YO'RIQNOMA
@staff_required
def guide(request):
    from .guide import sections_for
    return render(request, "staff/crm_guide.html", {
        "cfg": PlatformSetting.get(), "sections": sections_for(request.user), "base": public_base_url(request)})
