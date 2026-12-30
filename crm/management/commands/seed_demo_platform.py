"""Boshlang'ich ma'lumotlar.

    python manage.py seed_demo_platform          # bosh filial va fanlar (serverda ham xavfsiz)
    python manage.py seed_demo_platform --demo   # ko'rib chiqish uchun to'liq namuna (faqat LMS_DEBUG=1)

Namuna akkauntlar: demo_admin, demo_filial, demo_ustoz, demo_oquvchi. Paroli: DEMO_PASSWORD.
"""
import random
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from crm.models import Attendance, Branch, Expense, LeadForm, LeadNote, Payment, Subject

DEMO_PASSWORD = "namuna-parol-2026"

DEFAULT_SUBJECTS = [
    ("Logistika", "logistics", "#F97316", 1),
    ("Matematika", "math", "#2563EB", 2),
    ("Ingliz tili", "english", "#DC2626", 3),
    ("Ona tili va adabiyot", "language", "#7C3AED", 4),
    ("Kimyo", "chemistry", "#059669", 5),
    ("Fizika", "physics", "#0284C7", 6),
    ("Dasturlash (IT)", "code", "#0F2747", 7),
]
FIRST = ["Aziza", "Jasur", "Malika", "Bekzod", "Nilufar", "Sardor", "Dilnoza", "Otabek", "Kamola", "Javohir",
         "Zilola", "Sherzod", "Madina", "Ulugʻbek", "Sevara", "Doston", "Gulnoza", "Farruh", "Shahnoza", "Islom"]
LAST = ["Karimov", "Rahimov", "Aliyev", "Toʻxtayev", "Yusupov", "Nazarov", "Ergashev", "Qodirov", "Saidov", "Gʻaniyev"]


class Command(BaseCommand):
    help = "Bosh filial va fanlarni yaratadi; --demo bilan to'liq namuna ma'lumot qo'shadi."

    def add_arguments(self, parser):
        parser.add_argument("--demo", action="store_true")

    def handle(self, *args, **options):
        hq = Branch.objects.filter(is_headquarters=True).first()
        created = hq is None
        if created:
            hq = Branch.objects.create(name="Bosh filial", slug="bosh-filial", city="Andijon", is_headquarters=True)
        self.stdout.write(self.style.SUCCESS(f"Bosh filial: {hq.name} ({'yaratildi' if created else 'mavjud'})"))
        added = 0
        for name, icon, color, order in DEFAULT_SUBJECTS:
            _, c = Subject.objects.get_or_create(
                name=name, defaults={"icon": icon, "color": color, "order": order, "is_active": True})
            added += c
        self.stdout.write(self.style.SUCCESS(f"Fanlar tekshirildi (+{added} ta yangi fan qo'shildi)."))
        if options["demo"]:
            if not settings.DEBUG:
                raise CommandError("Namuna ma'lumot faqat LMS_DEBUG=1 bo'lganda qo'shiladi.")
            self.demo(hq)

    @transaction.atomic
    def demo(self, hq):
        from accounts.models import User
        from courses.models import Course, Group, GroupStudent
        from landing.models import LandingCourse, LandingLead
        from lessons.models import Lesson, LessonProgress, Textbook
        from quizzes import services as qs
        from quizzes.models import AnswerOption, Question, Test, TestAttempt, TestPermission

        if User.objects.filter(username="demo_admin").exists():
            raise CommandError("Namuna ma'lumot allaqachon qo'shilgan.")
        rnd = random.Random(7)
        now, today = timezone.now(), timezone.localdate()
        admin = User.objects.create_superuser("demo_admin", password=DEMO_PASSWORD, first_name="Bosh", last_name="Rahbar")
        branches = [hq] + [
            Branch.objects.create(name=n, slug=s, city=c, address=a, phone="+998 90 000 00 0" + str(i))
            for i, (n, s, c, a) in enumerate([
                ("Toshkent filiali", "toshkent", "Toshkent", "Chilonzor tumani"),
                ("Fargʻona filiali", "fargona", "Fargʻona", "Markaziy koʻcha"),
            ])]
        User.objects.create_user("demo_filial", password=DEMO_PASSWORD, role="branch_admin", first_name="Filial",
                                 last_name="Rahbari", branch=branches[1])
        subj = {s.name: s for s in Subject.objects.all()}
        teachers = [User.objects.create_user(u, password=DEMO_PASSWORD, role="teacher", first_name=f, last_name=ln, branch=b)
                    for u, f, ln, b in (("demo_ustoz", "Akmal", "Usmonov", branches[0]),
                                        ("demo_ustoz2", "Lola", "Hamidova", branches[1]),
                                        ("demo_ustoz3", "Rustam", "Zokirov", branches[2]))]
        courses = []
        for title, sname, price, desc in (
            ("Xalqaro logistika asoslari", "Logistika", 900000, "Tashish turlari, hujjatlar va mijoz bilan ishlash."),
            ("Matematika: abituriyentlar uchun", "Matematika", 600000, "Imtihonga tayyorgarlik va masalalar yechish."),
            ("Ingliz tili B1", "Ingliz tili", 650000, "Suhbat, grammatika va ish yozishmalari."),
        ):
            c = Course.objects.create(title=title, subject=subj[sname], price=price, description=desc, duration_text="3 oy")
            courses.append(c)
            for b_no, book in enumerate(("Asosiy darslik", "Amaliy mashgʻulotlar"), 1):
                tb = Textbook.objects.create(title=f"{book}", course=c, description=desc, created_by=teachers[0])
                for k in range(1, 5):
                    Lesson.objects.create(
                        textbook=tb, title=f"{k}-mavzu: {('Kirish', 'Asosiy tushunchalar', 'Amaliy misol', 'Takrorlash')[k - 1]}",
                        kind="text", order=k,
                        content="<h2>Mavzu maqsadi</h2><p>Ushbu darsda asosiy tushunchalar bilan tanishamiz.</p>"
                                "<ul><li>Nazariy qism</li><li>Misollar</li><li>Mustaqil topshiriq</li></ul>")
            for final in (False, True):
                t = Test.objects.create(
                    title=f"{'Yakuniy imtihon' if final else 'Oraliq test'}: {title}", course=c, status="open",
                    time_limit_minutes=20, pass_percent=60, max_attempts=3, is_final_exam=final,
                    telegram_group_title="Bitiruvchilar klubi" if final else "")
                for k in range(1, 7):
                    q = Question.objects.create(test=t, kind="single", points=2, order=k,
                                                text=f"{k}-savol. Toʻgʻri javobni tanlang.")
                    for j, lab in enumerate("ABCD"):
                        AnswerOption.objects.create(question=q, label=lab, text=f"{lab} varianti", is_correct=j == k % 4)
                Question.objects.create(test=t, kind="text", points=3, order=7,
                                        text="Mavzuni oʻz soʻzlaringiz bilan qisqacha tushuntiring.")
        groups, students = [], []
        for i in range(6):
            b, c = branches[i % 3], courses[i % 3]
            g = Group.objects.create(name=f"{c.subject.name.split()[0]} {i + 1}-guruh", branch=b, monthly_fee=c.price,
                                     schedule_text=("Du-Chor-Ju 14:00", "Se-Pay-Sha 10:00")[i % 2])
            g.courses.add(c)
            g.teachers.add(teachers[i % 3])
            groups.append(g)
        for i in range(36):
            g = groups[i % 6]
            u = User.objects.create_user(
                "demo_oquvchi" if i == 0 else f"demo_oquvchi{i + 1}", password=DEMO_PASSWORD if i < 1 else None,
                role="student", first_name=rnd.choice(FIRST), last_name=rnd.choice(LAST), branch=g.branch,
                phone=f"+998 90 000 {i // 100:02d} {i % 100:02d}")
            User.objects.filter(pk=u.pk).update(date_joined=now - timedelta(days=rnd.randint(1, 170)))
            GroupStudent.objects.create(group=g, student=u)
            students.append((u, g))
            course = g.courses.first()
            for lesson in Lesson.objects.filter(textbook__course=course)[: rnd.randint(1, 8)]:
                when = now - timedelta(days=rnd.randint(0, 13), hours=rnd.randint(0, 8))
                LessonProgress.objects.create(student=u, lesson=lesson, started_at=when, viewed_at=when,
                                              last_opened_at=when, completed=True, completed_at=when)
            for t in course.tests.all():
                TestPermission.objects.create(test=t, student=u)
                if i == 0 and t.is_final_exam or rnd.random() < 0.35:
                    continue
                a = TestAttempt.objects.create(test=t, student=u, attempt_no=1)
                data = {}
                for q in t.questions.all():
                    if q.kind == "text":
                        data[f"q_{q.pk}"] = "Namuna javob matni."
                    else:
                        opts = list(q.options.all())
                        data[f"q_{q.pk}"] = (next(o for o in opts if o.is_correct) if rnd.random() < 0.75 else rnd.choice(opts)).pk
                qs.submit_attempt(a, data)
                when = now - timedelta(days=rnd.randint(0, 13), hours=rnd.randint(0, 8))
                if rnd.random() < 0.7:
                    a.answers.filter(review_status="pending").update(points_awarded=2, review_status="reviewed")
                    a.score += 2
                    a.status = "graded"
                a.started_at, a.finished_at = when, when
                a.save()
            for back in range(6):
                day = (today.replace(day=1) - timedelta(days=30 * back)).replace(day=1)
                if rnd.random() < 0.18:
                    continue
                paid = g.monthly_fee if rnd.random() < 0.85 else g.monthly_fee // 2
                paid_day = min(day + timedelta(days=rnd.randint(0, 20)), today)
                Payment.objects.create(student=u, group=g, course=course, amount=paid, expected_amount=g.monthly_fee,
                                       status="paid" if paid == g.monthly_fee else "partial", for_month=day,
                                       method=rnd.choice(["cash", "card", "click", "payme"]), recorded_by=admin,
                                       paid_at=now - timedelta(days=(today - paid_day).days))
            for d in range(0, 14, 2):
                Attendance.objects.create(group=g, student=u, date=today - timedelta(days=d), marked_by=g.teachers.first(),
                                          status=rnd.choices(["present", "late", "absent", "excused"], [80, 8, 8, 4])[0])
        for back in range(6):
            day = (today.replace(day=1) - timedelta(days=30 * back)).replace(day=1)
            for b in branches:
                for cat, title, amount in (("rent", "Bino ijarasi", 2500000), ("salary", "Oʻqituvchilar maoshi", 3200000),
                                           ("marketing", "Instagram reklama", 700000), ("utilities", "Kommunal toʻlov", 250000)):
                    Expense.objects.create(branch=b, category=cat, title=title, recorded_by=admin,
                                           amount=int(amount * rnd.uniform(.7, 1.1) // 10000 * 10000),
                                           expense_date=min(day + timedelta(days=rnd.randint(0, 12)), today))
        site_course = LandingCourse.objects.filter(is_active=True).first()
        form = LeadForm.objects.create(
            title="Instagram: logistika kursi", slug="logistika", headline="Logistika mutaxassisi boʻling",
            text="Uch oylik amaliy kurs. Birinchi dars bepul.", price_text="Oyiga 900 000 soʻm",
            benefits="Bepul sinov darsi\nTajribali ustozlar\nBitirganda sertifikat", subject=subj["Logistika"],
            course=site_course, question="Qaysi vaqtda oʻqish qulay?", question_options="Ertalab\nKunduzi\nKechqurun", views=412)
        for i in range(28):
            st = rnd.choices(["new", "contacted", "trial", "enrolled", "closed"], [9, 6, 4, 6, 3])[0]
            when = now - timedelta(days=rnd.randint(0, 40), hours=rnd.randint(0, 20))
            lead = LandingLead.objects.create(
                name=f"{rnd.choice(FIRST)} {rnd.choice(LAST)}", phone=f"+998 90 000 10 {i:02d}",
                course=rnd.choice(courses).title, branch=rnd.choice(branches), subject=rnd.choice(courses).subject,
                source=rnd.choice(["meta_lead_ads", "landing", "telegram_bot", "form"]), status=st,
                form=form if i % 3 == 0 else None, created_at=when,
                contacted_at=when + timedelta(hours=2) if st != "new" else None,
                next_contact_at=now + timedelta(days=rnd.randint(-2, 4)) if st in ("contacted", "trial") else None)
            if st != "new":
                LeadNote.objects.create(lead=lead, author=admin, text="Qoʻngʻiroq qilindi, dars vaqti kelishildi.")
        self.stdout.write(self.style.SUCCESS(
            "Namuna tayyor. Loginlar: demo_admin, demo_filial, demo_ustoz, demo_oquvchi (parol shu fayldagi DEMO_PASSWORD)."))
