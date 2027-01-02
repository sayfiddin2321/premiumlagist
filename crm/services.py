"""CRM umumiy xizmatlari: lid yaratish, filial ko'rsatkichlari, qarzdorlik."""
import re
from collections import defaultdict
from datetime import date, timedelta

from django.db.models import Count, Q, Sum
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from accounts.services import log, notify


# ------------------------------------------------------------------ yordamchilar
def normalize_phone(raw, strict=True):
    """+998 90 123 45 67 ko'rinishiga keltiradi. strict bo'lsa noto'g'ri raqamga '' qaytadi."""
    digits = re.sub(r"\D", "", (raw or "").strip())
    if len(digits) == 9:
        digits = "998" + digits
    if len(digits) == 12 and digits.startswith("998"):
        return f"+{digits[:3]} {digits[3:5]} {digits[5:8]} {digits[8:10]} {digits[10:12]}"
    if strict or len(digits) < 7:
        return ""
    return (raw or "").strip()[:30]


def add_months(d, n):
    m = d.month - 1 + n
    return date(d.year + m // 12, m % 12 + 1, 1)


def month_bounds(raw=None):
    """'YYYY-MM' -> (oy boshi, keyingi oy boshi, 'YYYY-MM')."""
    start = timezone.localdate().replace(day=1)
    if raw and re.fullmatch(r"\d{4}-\d{2}", raw):
        try:
            start = date(int(raw[:4]), int(raw[5:7]), 1)
        except ValueError:
            pass
    return start, add_months(start, 1), start.strftime("%Y-%m")


def match_branch(raw):
    from .models import Branch
    active = Branch.objects.filter(is_active=True)
    hq = active.filter(is_headquarters=True).first() or active.first()
    raw = str(raw or "").strip()
    if not raw:
        return hq
    if raw.isdigit():
        return active.filter(pk=int(raw)).first() or hq
    low = raw.lower()
    for b in active:
        if b.slug.lower() == low or low in b.name.lower() or b.name.lower() in low or \
                (b.city and (low in b.city.lower() or b.city.lower() in low)):
            return b
    return hq


def match_subject(raw):
    from .models import Subject
    low = str(raw or "").strip().lower()
    if not low:
        return None
    for s in Subject.objects.filter(is_active=True):
        if s.slug.lower() == low or low in s.name.lower() or s.name.lower() in low:
            return s
    return None


# ------------------------------------------------------------------ lidlar
LEAD_SOURCES = {
    "landing": "Veb-sayt",
    "form": "Lid forma",
    "yuboraman": "Yuboraman.uz",
    "meta_lead_ads": "Instagram Lead Ads",
    "telegram_bot": "Telegram bot",
    "instagram": "Instagram",
    "instagram_dm": "Instagram Direct",
    "instagram_target": "Instagram target",
    "facebook": "Facebook",
    "phone_call": "Telefon qo'ng'iroq",
    "walk_in": "Ofisga kelgan",
    "telegram": "Telegram",
    "referral": "Tavsiya",
}


def source_label(lead):
    return LEAD_SOURCES.get(lead.source, lead.source or lead.utm_source or "Veb-sayt")


def lead_recipients(branch):
    cond = Q(role=User.ROLE_ADMIN)
    if branch:
        cond |= Q(role=User.ROLE_BRANCH_ADMIN, branch=branch)
    return list(User.objects.filter(cond, is_active=True).distinct())


def create_lead(*, name, phone, course="", branch=None, subject=None, source="landing", form=None, dedupe_minutes=2,
                external_id="", notes="", telegram_chat_id=None, answers=None, language="uz", utm=None,
                request=None, telegram_sender=None):
    """Barcha kanallar uchun yagona kirish nuqtasi. Qaytaradi: (lead, created)."""
    from core.telegram import notify_lead_telegram
    from landing.models import LandingLead

    course = (course or (subject.name if subject else "") or "Umumiy ariza")[:180]
    existing = None
    if external_id:
        existing = LandingLead.objects.filter(external_id=external_id).first()
    if existing is None:
        cutoff = timezone.now() - timedelta(minutes=dedupe_minutes)
        existing = LandingLead.objects.filter(phone=phone, course=course, created_at__gte=cutoff).first()
    if existing is not None:
        return existing, False

    utm = utm or {}
    lead = LandingLead.objects.create(
        name=name[:120], phone=phone[:30], course=course, branch=branch, subject=subject, form=form,
        source=source[:80], external_id=external_id[:120], notes=notes, telegram_chat_id=telegram_chat_id,
        answers=answers or {}, language=language if language in ("uz", "ru", "en") else "uz",
        utm_source=str(utm.get("source") or "")[:80], utm_medium=str(utm.get("medium") or "")[:80],
        utm_campaign=str(utm.get("campaign") or "")[:120], utm_content=str(utm.get("content") or "")[:120],
    )
    notify(lead_recipients(branch), "Yangi kurs arizasi",
           " · ".join(x for x in (lead.name, lead.phone, lead.course, branch.name if branch else "") if x),
           reverse("panel:crm_lead_detail", args=[lead.pk]))
    notify_lead_telegram(lead, sender=telegram_sender)
    log(request, "lead_new", f"{LEAD_SOURCES.get(source, source)}: {lead.name} ({lead.phone}) — {lead.course}")
    return lead, True


def touch_lead(lead, status=None):
    """Holat o'zgarganda birinchi aloqa vaqtini yozib qo'yadi."""
    if status:
        lead.status = status
    if lead.status != "new" and not lead.contacted_at:
        lead.contacted_at = timezone.now()


# ------------------------------------------------------------------ filial ko'rsatkichlari
def _by_branch(qs, field="branch_id", **agg):
    return {r[field]: r for r in qs.values(field).annotate(**agg).order_by()}


def branch_metrics(start, end, branches=None):
    """Filiallar bo'yicha ko'rsatkichlar — filiallar soni qancha bo'lmasin, so'rovlar soni o'zgarmaydi."""
    from courses.models import Group
    from landing.models import LandingLead
    from .models import Branch, Expense, Payment

    branches = list(branches if branches is not None else Branch.objects.all())
    students = _by_branch(User.objects.filter(role=User.ROLE_STUDENT, is_active=True), n=Count("id"))
    teachers = _by_branch(User.objects.filter(role=User.ROLE_TEACHER, is_active=True), n=Count("id"))
    groups = _by_branch(Group.objects.filter(is_archived=False), n=Count("id"))
    leads = _by_branch(LandingLead.objects.filter(created_at__date__gte=start, created_at__date__lt=end),
                       n=Count("id"), won=Count("id", filter=Q(status="enrolled")))
    fresh = _by_branch(LandingLead.objects.filter(status="new"), n=Count("id"))
    income = _by_branch(Payment.objects.filter(paid_at__date__gte=start, paid_at__date__lt=end), s=Sum("amount"))
    expense = _by_branch(Expense.objects.filter(expense_date__gte=start, expense_date__lt=end), s=Sum("amount"))
    rows = []
    for b in branches:
        inc, exp = income.get(b.pk, {}).get("s") or 0, expense.get(b.pk, {}).get("s") or 0
        n_leads, won = leads.get(b.pk, {}).get("n", 0), leads.get(b.pk, {}).get("won", 0)
        rows.append({
            "b": b, "students": students.get(b.pk, {}).get("n", 0), "teachers": teachers.get(b.pk, {}).get("n", 0),
            "groups": groups.get(b.pk, {}).get("n", 0), "leads": n_leads, "won": won,
            "conversion": round(won * 100 / n_leads) if n_leads else 0,
            "new_leads": fresh.get(b.pk, {}).get("n", 0), "income": inc, "expense": exp, "profit": inc - exp,
            "margin": round((inc - exp) * 100 / inc) if inc else 0,
        })
    return rows


def finance_trend(branch_id=None, months=6, until=None):
    """Oxirgi N oy kirim / chiqim / foyda (ikkita guruhlangan so'rov)."""
    from django.db.models.functions import TruncMonth
    from .models import Expense, Payment
    last = until or timezone.localdate().replace(day=1)
    first, end = add_months(last, -(months - 1)), add_months(last, 1)
    pay = Payment.objects.filter(paid_at__date__gte=first, paid_at__date__lt=end)
    exp = Expense.objects.filter(expense_date__gte=first, expense_date__lt=end)
    if branch_id:
        pay, exp = pay.filter(branch_id=branch_id), exp.filter(branch_id=branch_id)

    def key(d):
        return (d.year, d.month)

    inc = {key(m): s for m, s in pay.annotate(m=TruncMonth("paid_at")).values_list("m").annotate(s=Sum("amount")).order_by()}
    out = {key(m): s for m, s in exp.annotate(m=TruncMonth("expense_date")).values_list("m").annotate(s=Sum("amount")).order_by()}
    rows = []
    for i in range(months):
        m = add_months(first, i)
        a, b = inc.get(key(m)) or 0, out.get(key(m)) or 0
        rows.append({"date": m, "ym": m.strftime("%Y-%m"), "label": m.strftime("%m.%Y"), "income": a, "expense": b,
                     "profit": a - b})
    return rows


def debtors(start, end, branch_id=None, group_id=None, student_id=None):
    """Tanlangan oy uchun guruh oylik to'lovi bo'yicha qarzdorlar.

    Qarz = guruhning oylik to'lovi - (shu oy uchun to'langan summa + chegirma).
    Shu oyda o'qigan, keyin guruhdan chiqqan, nofaol qilingan yoki guruhi arxivlangan o'quvchi ham hisobda qoladi.
    Oy ichida boshqa pullik guruhga o'tgan o'quvchiga o'sha oy uchun faqat yangi guruh hisoblanadi.
    """
    from courses.models import GroupStudent, PastMembership
    from .models import Payment
    scope = {"student_id": student_id} if student_id else {}
    alive = Q(student__is_active=True) | Q(student__deactivated_at__date__gte=start)
    running = Q(group__is_archived=False) | Q(group__archived_at__date__gte=start)
    related = ("group", "group__branch", "student", "student__branch")
    now = list(GroupStudent.objects.filter(running, alive, group__monthly_fee__gt=0, joined_at__date__lt=end, **scope)
               .select_related(*related))
    past = list(PastMembership.objects.filter(running, alive, monthly_fee__gt=0, joined_at__date__lt=end,
                                              left_at__date__gte=start, **scope).select_related(*related))
    joined = defaultdict(list)
    for m in (*now, *past):
        joined[m.student_id].append(m.joined_at)

    ms, seen = [], set()
    for m in now:
        seen.add((m.student_id, m.group_id))
        ms.append((m, m.group.monthly_fee, None))
    for m in past:
        moved = timezone.localdate(m.left_at) < end and any(
            timezone.localdate(j) >= timezone.localdate(m.left_at) for j in joined[m.student_id])
        if moved or (m.student_id, m.group_id) in seen:
            continue
        seen.add((m.student_id, m.group_id))
        ms.append((m, m.monthly_fee, m.left_at))

    paid, loose = defaultdict(int), defaultdict(int)
    for p in Payment.objects.filter(for_month__gte=start, for_month__lt=end, **scope).values(
            "student_id", "group_id", "amount", "discount"):
        total = (p["amount"] or 0) + (p["discount"] or 0)
        if (p["student_id"], p["group_id"]) in seen:
            paid[(p["student_id"], p["group_id"])] += total
        else:  # guruhi ko'rsatilmagan yoki avvalgi guruhga to'langan summa shu oyning qolgan qarzini yopadi
            loose[p["student_id"]] += total
    rows = []
    for m, fee, left_at in ms:
        have = paid[(m.student_id, m.group_id)]
        need = max(0, fee - have)
        if need and loose[m.student_id]:
            used = min(need, loose[m.student_id])
            loose[m.student_id] -= used
            have, need = have + used, need - used
        branch = m.group.branch or m.student.branch
        if need <= 0 or (group_id and m.group_id != int(group_id)) or (
                branch_id and (branch.pk if branch else None) != int(branch_id)):
            continue
        rows.append({"student": m.student, "group": m.group, "branch": branch, "fee": fee, "paid": have, "debt": need,
                     "left_at": left_at, "gone": bool(left_at or m.group.is_archived or not m.student.is_active)})
    rows.sort(key=lambda r: -r["debt"])
    return rows
