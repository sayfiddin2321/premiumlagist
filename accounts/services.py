import secrets

from django.db import transaction

from .models import ActivityLog, Notification, User


def client_ip(request):
    """Proksi (nginx) ortida haqiqiy IP: faqat LMS_TRUST_PROXY=1 bo'lsa X-Real-IP ishonchli."""
    from django.conf import settings
    if getattr(settings, "TRUST_PROXY", False):
        ip = request.META.get("HTTP_X_REAL_IP")
        if ip:
            return ip
    return request.META.get("REMOTE_ADDR") or None


def log(request, action, detail="", actor=None):
    actor = actor or (request.user if request and request.user.is_authenticated else None)
    ActivityLog.objects.create(actor=actor, actor_name=(actor.display_name if actor else ""), action=action,
                               detail=detail[:500], ip=client_ip(request) if request else None)


def notify(users, title, message="", link="", dedupe_key=""):
    ids = [u.pk if hasattr(u, "pk") else u for u in users]
    if not ids:
        return
    if dedupe_key:
        done = set(Notification.objects.filter(user_id__in=ids, dedupe_key=dedupe_key).values_list("user_id", flat=True))
        ids = [i for i in ids if i not in done]
    Notification.objects.bulk_create([Notification(user_id=i, title=title[:160], message=message[:500], link=link,
                                                   dedupe_key=dedupe_key) for i in ids])


_ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def strong_password(length=10):
    while True:
        pw = "".join(secrets.choice(_ALPHABET) for _ in range(length))
        if (any(c.islower() for c in pw) and any(c.isupper() for c in pw) and any(c.isdigit() for c in pw)):
            return pw


def generate_usernames(prefix, count):
    """Takrorlanmaydigan loginlar: prefix + ketma-ket raqam (band bo'lsa o'tkazib yuboradi)."""
    existing = set(User.objects.filter(username__startswith=prefix).values_list("username", flat=True))
    out, n = [], 1
    while len(out) < count:
        name = f"{prefix}{n:03d}"
        if name not in existing:
            out.append(name)
        n += 1
    return out


@transaction.atomic
def set_student_links(student, group, courses, actor):
    from courses.models import GroupStudent, StudentCourse
    from courses.services import remove_memberships
    current = list(GroupStudent.objects.filter(student=student).values_list("group_id", flat=True))
    new = [group.pk] if group else []
    if current != new:
        remove_memberships(GroupStudent.objects.filter(student=student).exclude(group_id__in=new))
        for gid in new:
            GroupStudent.objects.get_or_create(group_id=gid, student=student)
    wanted = {c.pk for c in courses}
    have = set(StudentCourse.objects.filter(student=student).values_list("course_id", flat=True))
    StudentCourse.objects.filter(student=student, course_id__in=have - wanted).delete()
    StudentCourse.objects.bulk_create([StudentCourse(student=student, course_id=cid, assigned_by=actor)
                                       for cid in wanted - have])


# ------------------------------------------------------------------ Excel import
_CYR = str.maketrans({
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j",
    "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "x", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "", "ь": "", "ы": "i", "э": "e", "ю": "yu",
    "я": "ya", "ў": "o", "қ": "q", "ғ": "g", "ҳ": "h",
})
_CYR_UPPER = str.maketrans({k.upper(): v.capitalize() for k, v in {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j",
    "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "x", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "", "ь": "", "ы": "i", "э": "e", "ю": "yu",
    "я": "ya", "ў": "o", "қ": "q", "ғ": "g", "ҳ": "h",
}.items()})


def latinize(text):
    """O'zbek kirill matnini lotinga o'tkazadi (login yaratish uchun)."""
    out = text.translate(_CYR_UPPER).translate(_CYR)
    return "".join(ch for ch in out.lower() if ch in "abcdefghijklmnopqrstuvwxyz0123456789")


def import_students_xlsx(fileobj, actor, branch=None):
    """Excel fayldan studentlarni import qiladi.

    Qaytaradi: (created, errors) — created: [{name, login, password}], errors: [matn].
    Ustunlar: F.I.Sh. | Ism | Familiya | Login | Parol | Telefon | Guruh | Kurslar
    """
    from openpyxl import load_workbook
    from django.contrib.auth import password_validation
    from django.core.exceptions import ValidationError
    from courses.models import Course
    from core.i18n import fold_uz
    from .scope import groups_visible

    wb = load_workbook(fileobj, read_only=True, data_only=True)
    ws = wb.active
    rows = [r for r in ws.iter_rows(values_only=True) if any(v not in (None, "") for v in r)]
    if not rows:
        return [], ["Fayl bo'sh."]
    if len(rows) > 501:
        return [], ["Bir vaqtda ko'pi bilan 500 ta qator import qilinadi."]

    header = {fold_uz(c).strip().lower().replace(" ", ""): i for i, c in enumerate(rows[0])}
    def col(*names):
        for n in names:
            if n in header:
                return header[n]
        return None

    c_name, c_first, c_last = col("f.i.sh.", "fish", "fio"), col("ism", "name"), col("familiya", "surname")
    c_login, c_pw, c_phone = col("login", "username"), col("parol", "password"), col("telefon", "phone")
    c_group, c_courses = col("guruh", "group"), col("kurslar", "kurs", "courses")

    username_validators = User._meta.get_field("username").validators
    groups = {g.name.lower(): g for g in groups_visible(actor)}
    courses = {c.title.lower(): c for c in Course.objects.filter(is_archived=False)}
    existing_logins = set(User.objects.values_list("username", flat=True))

    created, errors = [], []
    for row_no, row in enumerate(rows[1:], start=2):
        def val(c):
            v = row[c] if c is not None and c < len(row) else None
            return str(v).strip() if v not in (None, "") else ""

        if c_name is not None and val(c_name):
            parts = [p for p in val(c_name).split() if p]
            last = parts[0]
            first = " ".join(parts[1:]) or last
            if len(parts) == 1:
                last = ""
        else:
            first = val(c_first) if c_first is not None else ""
            last = val(c_last) if c_last is not None else ""
        if not (first or last):
            errors.append(f"{row_no}-qator: F.I.Sh. kiritilmagan — o'tkazib yuborildi.")
            continue

        login = val(c_login) if c_login is not None else ""
        if login:
            try:
                for v in username_validators:
                    v(login)
            except ValidationError as e:
                errors.append(f"{row_no}-qator: login noto'g'ri ({'; '.join(e.messages)}).")
                continue
            if login in existing_logins:
                errors.append(f"{row_no}-qator: «{login}» logini band — o'tkazib yuborildi.")
                continue
        else:
            base = latinize(first.split()[0] if first.split() else "student") or "student"
            n = 1
            while f"{base}{n:03d}" in existing_logins:
                n += 1
            login = f"{base}{n:03d}"
        existing_logins.add(login)

        pw = val(c_pw) if c_pw is not None else ""
        if pw:
            try:
                password_validation.validate_password(pw)
            except ValidationError as e:
                errors.append(f"{row_no}-qator: parol zaif ({'; '.join(e.messages)}).")
                continue
        else:
            pw = strong_password()

        group = None
        gname = val(c_group) if c_group is not None else ""
        if gname:
            group = groups.get(gname.lower())
            if group is None:
                errors.append(f"{row_no}-qator: «{gname}» guruhi topilmadi — o'tkazib yuborildi.")
                continue

        sel_courses = []
        cnames = val(c_courses) if c_courses is not None else ""
        if cnames:
            missing = [n for n in [x.strip() for x in cnames.replace(";", ",").split(",") if x.strip()]
                       if n.lower() not in courses]
            if missing:
                errors.append(f"{row_no}-qator: kurs topilmadi: {', '.join(missing)} — o'tkazib yuborildi.")
                continue
            sel_courses = [courses[n.strip().lower()] for n in
                           [x.strip() for x in cnames.replace(";", ",").split(",") if x.strip()]]

        u = User(username=login, first_name=first[:150], last_name=last[:150],
                 phone=val(c_phone)[:20] if c_phone is not None else "", role="student", created_by=actor,
                 branch=(group.branch if group and group.branch_id else branch))
        u.set_password(pw)
        u.save()
        set_student_links(u, group, sel_courses, actor)
        created.append({"name": u.display_name, "login": login, "password": pw})
    return created, errors


def import_template_xlsx():
    """Excel import shabloni (Shablon + Ko'rsatma varaqlari)."""
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = "Shablon"
    headers = ["F.I.Sh.", "Login", "Parol", "Telefon", "Guruh", "Kurslar"]
    ws.append(headers)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="0B1F44")
    examples = [
        ["Karimov Alisher Botirovich", "", "", "+998901234567", "GR-01", "Matematika, Informatika"],
        ["Azizova Malika", "", "", "", "GR-01", ""],
        ["Rahimov Jasur", "jasur.r", "KuchliParol1", "", "", ""],
    ]
    for r in examples:
        ws.append(r)
    for i, h in enumerate(headers, start=1):
        ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = 26

    info = wb.create_sheet("Ko'rsatma")
    lines = [
        "Excel'dan student import qilish bo'yicha ko'rsatma",
        "",
        "1. «Shablon» varag'ida sarlavhalarni o'zgartirmang — tizim ular bo'yicha ustunlarni taniydi.",
        "2. Majburiy: F.I.Sh. (Familiya Ism Otasining ismi). Qolgan ustunlar ixtiyoriy.",
        "3. Login bo'sh qolsa, tizim ismdan avtomatik login yaratadi (masalan: alisher001).",
        "4. Parol bo'sh qolsa, kuchli parol avtomatik yaratiladi. Natijalar sahifasida ko'rinadi.",
        "5. Guruh va Kurslar mavjud bo'lishi kerak, aks holda qator xatolik bilan o'tkazib yuboriladi.",
        "6. Bir nechta kurs vergul yoki nuqta-vergul bilan ajratiladi: Matematika, Fizika",
        "7. F.I.Sh. o'rniga alohida «Ism» va «Familiya» ustunlaridan ham foydalanish mumkin.",
        "8. Bir vaqtda ko'pi bilan 500 ta qator import qilinadi.",
    ]
    for i, ln in enumerate(lines, start=1):
        cell = info.cell(row=i, column=1, value=ln)
        if i == 1:
            cell.font = Font(bold=True, size=14)
    info.column_dimensions["A"].width = 100

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()

