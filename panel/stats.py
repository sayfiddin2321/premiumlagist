"""Barcha statistikalar haqiqiy ma'lumotlar bazasidan hisoblanadi."""
from collections import defaultdict
from datetime import datetime

from django.db.models import Q

from accounts.models import User
from core.i18n import tr
from courses.models import Course, Group, GroupStudent, StudentCourse
from lessons.models import Lesson, LessonProgress
from quizzes.models import Test, TestAttempt, TestPermission


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _date(v):
    try:
        return datetime.strptime(v, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def pct(a, b):
    return round(a * 100 / b, 1) if b else 0.0


class Filters:
    KEYS = ["date_from", "date_to", "branch", "course", "group", "student", "textbook", "lesson", "test"]

    def __init__(self, params, user=None):
        self.user = user
        from accounts.scope import groups_visible, scoped
        self.is_scoped = bool(user and scoped(user))
        self.allowed_groups = set(groups_visible(user).values_list("pk", flat=True)) if self.is_scoped else None
        self.allowed_courses = None
        if self.is_scoped:
            group_courses = set(
                Group.courses.through.objects.filter(
                    group_id__in=self.allowed_groups,
                    course__is_archived=False,
                ).values_list("course_id", flat=True)
            )
            created_students = User.objects.filter(role="student", created_by=user)
            created_courses = set(
                StudentCourse.objects.filter(
                    student__in=created_students,
                    course__is_archived=False,
                ).values_list("course_id", flat=True)
            )
            self.allowed_courses = group_courses | created_courses
        g = params.get
        self.date_from, self.date_to = _date(g("date_from")), _date(g("date_to"))
        self.course, self.group, self.student = _int(g("course")), _int(g("group")), _int(g("student"))
        self.textbook, self.lesson, self.test = _int(g("textbook")), _int(g("lesson")), _int(g("test"))
        self.branch = _int(g("branch"))
        self.raw = {k: g(k, "") or "" for k in self.KEYS}

    def students(self):
        if self.user is not None:
            from accounts.scope import students_visible
            qs = students_visible(self.user, self.branch)
        else:
            qs = User.objects.filter(role="student")
        if self.student:
            qs = qs.filter(pk=self.student)
        if self.group:
            if self.allowed_groups is not None and self.group not in self.allowed_groups:
                return qs.none()
            qs = qs.filter(group_memberships__group_id=self.group)
        if self.course:
            if self.allowed_courses is not None and self.course not in self.allowed_courses:
                return qs.none()
            qs = qs.filter(Q(course_links__course_id=self.course) |
                           Q(group_memberships__group__courses=self.course))
        return qs.distinct().order_by("first_name", "last_name", "username")

    def lessons(self):
        qs = Lesson.objects.filter(is_archived=False, textbook__is_archived=False, textbook__course__is_archived=False)
        if self.allowed_courses is not None:
            qs = qs.filter(textbook__course_id__in=self.allowed_courses)
        if self.course:
            qs = qs.filter(textbook__course_id=self.course)
        if self.textbook:
            qs = qs.filter(textbook_id=self.textbook)
        if self.lesson:
            qs = qs.filter(pk=self.lesson)
        return qs.select_related("textbook", "textbook__course")

    def tests(self):
        qs = Test.objects.filter(is_archived=False).exclude(status="draft").select_related("course")
        if self.allowed_courses is not None:
            qs = qs.filter(course_id__in=self.allowed_courses)
        if self.course:
            qs = qs.filter(course_id=self.course)
        if self.textbook:
            qs = qs.filter(textbook_id=self.textbook)
        if self.test:
            qs = qs.filter(pk=self.test)
        return qs

    def progress(self):
        qs = LessonProgress.objects.all()
        if self.date_from:
            qs = qs.filter(last_opened_at__date__gte=self.date_from)
        if self.date_to:
            qs = qs.filter(last_opened_at__date__lte=self.date_to)
        return qs

    def attempts(self):
        qs = TestAttempt.objects.exclude(status="in_progress").select_related("test", "student")
        if self.course:
            qs = qs.filter(test__course_id=self.course)
        if self.textbook:
            qs = qs.filter(test__textbook_id=self.textbook)
        if self.test:
            qs = qs.filter(test_id=self.test)
        if self.date_from:
            qs = qs.filter(started_at__date__gte=self.date_from)
        if self.date_to:
            qs = qs.filter(started_at__date__lte=self.date_to)
        return qs


class Snapshot:
    """Bitta so'rov uchun barcha asosiy sonlarni bir marta yig'adi."""

    def __init__(self, f: Filters):
        self.f = f
        self.students = list(f.students().select_related("student_profile"))
        self.sids = {u.pk for u in self.students}
        # kurs biriktirishlari
        self.s_courses = defaultdict(set)
        direct = StudentCourse.objects.filter(student_id__in=self.sids, course__is_archived=False)
        if self.f.is_scoped:
            created = User.objects.filter(role="student", created_by=self.f.user)
            direct = direct.filter(student__in=created)
        for sid, cid in direct.values_list("student_id", "course_id"):
            self.s_courses[sid].add(cid)
        self.s_groups = defaultdict(list)
        self.group_members = defaultdict(set)
        memberships = GroupStudent.objects.filter(group__is_archived=False)
        if self.f.allowed_groups is not None:
            memberships = memberships.filter(group_id__in=self.f.allowed_groups)
        for gid, sid in memberships.values_list("group_id", "student_id"):
            self.group_members[gid].add(sid)
            if sid in self.sids:
                self.s_groups[sid].append(gid)
        self.group_courses = defaultdict(set)
        group_courses = Group.courses.through.objects.filter(course__is_archived=False)
        if self.f.allowed_groups is not None:
            group_courses = group_courses.filter(group_id__in=self.f.allowed_groups)
        for gid, cid in group_courses.values_list("group_id", "course_id"):
            self.group_courses[gid].add(cid)
        for sid in self.sids:
            for gid in self.s_groups[sid]:
                self.s_courses[sid] |= self.group_courses[gid]
        groups = Group.objects.filter(is_archived=False)
        courses = Course.objects.filter(is_archived=False)
        if self.f.allowed_groups is not None:
            groups = groups.filter(pk__in=self.f.allowed_groups)
        if self.f.allowed_courses is not None:
            courses = courses.filter(pk__in=self.f.allowed_courses)
        if self.f.user is not None:
            from accounts.scope import branch_filter_id
            bid = branch_filter_id(self.f.user, self.f.branch)
            if bid:
                groups = groups.filter(branch_id=bid)
        self.group_names = dict(groups.values_list("id", "name"))
        self.course_names = dict(courses.values_list("id", "title"))
        # darslar
        self.lessons = list(f.lessons())
        self.lesson_ids = {l.pk for l in self.lessons}
        self.course_lessons = defaultdict(set)
        for l in self.lessons:
            self.course_lessons[l.textbook.course_id].add(l.pk)
        # progress
        self.progress = {}
        for p in f.progress().filter(student_id__in=self.sids, lesson_id__in=self.lesson_ids):
            self.progress[(p.student_id, p.lesson_id)] = p
        # urinishlar
        self.attempts = list(f.attempts().filter(student_id__in=self.sids))
        self.best = {}  # (student, test) -> eng yaxshi tugallangan foiz
        for a in self.attempts:
            if a.status == "graded":
                k = (a.student_id, a.test_id)
                self.best[k] = max(self.best.get(k, -1), a.percent)

    # --- yordamchilar ---
    def assigned_lessons(self, sid):
        out = set()
        for cid in self.s_courses.get(sid, ()):
            out |= self.course_lessons.get(cid, set())
        return out

    def completed_in(self, sid, lesson_ids):
        return sum(1 for lid in lesson_ids if (sid, lid) in self.progress and self.progress[(sid, lid)].completed)

    def student_percent(self, sid):
        a = self.assigned_lessons(sid)
        return pct(self.completed_in(sid, a), len(a))

    def student_test_avg(self, sid):
        vals = [v for (s, _t), v in self.best.items() if s == sid]
        return round(sum(vals) / len(vals), 1) if vals else None

    def students_of_course(self, cid):
        return [s for s in self.sids if cid in self.s_courses.get(s, ())]

    def avg_test(self, sids):
        vals = [v for (s, _t), v in self.best.items() if s in sids]
        return round(sum(vals) / len(vals), 1) if vals else None


# ---------------------------------------------------------------- umumiy
def summary(snap: Snapshot):
    S = snap.sids
    with_tests = {a.student_id for a in snap.attempts}
    viewed = {sid for (sid, _l), p in snap.progress.items() if p.viewed_at}
    completed = {sid for (sid, _l), p in snap.progress.items() if p.completed}
    all_pcts = [a.percent for a in snap.attempts if a.status == "graded"]
    total = len(S)
    return {
        "total": total,
        "active": sum(1 for u in snap.students if u.is_active),
        "inactive": sum(1 for u in snap.students if not u.is_active),
        "with_tests": len(with_tests), "without_tests": total - len(with_tests),
        "viewed": len(viewed), "not_viewed": total - len(viewed),
        "completed": len(completed),
        "avg_test": round(sum(all_pcts) / len(all_pcts), 1) if all_pcts else 0,
        "avg_progress": round(sum(snap.student_percent(s) for s in S) / total, 1) if total else 0,
    }


# ---------------------------------------------------------------- jadvallar
def lesson_rows(snap):
    rows = []
    for l in snap.lessons:
        cid = l.textbook.course_id
        assigned = set(snap.students_of_course(cid))
        started = viewed = done = 0
        for sid in assigned:
            p = snap.progress.get((sid, l.pk))
            if p:
                started += 1
                viewed += 1 if p.viewed_at else 0
                done += 1 if p.completed else 0
        rows.append({
            "lesson": l, "cells": [l.title, l.textbook.title, l.textbook.course.title, len(assigned), started,
                                   viewed, len(assigned) - viewed, done, pct(done, len(assigned))],
        })
    return rows


LESSON_HEAD = ["Dars", "Darslik", "Kurs", "Biriktirilgan", "Boshlagan", "Ko'rgan", "Ko'rmagan", "Yakunlagan",
               "O'zlashtirish %"]


def test_rows(snap):
    rows = []
    perm = defaultdict(set)
    for tid, sid in TestPermission.objects.filter(student_id__in=snap.sids).values_list("test_id", "student_id"):
        perm[tid].add(sid)
    by_test = defaultdict(list)
    for a in snap.attempts:
        by_test[a.test_id].append(a)
    for t in snap.f.tests():
        permitted = perm.get(t.pk, set())
        att = by_test.get(t.pk, [])
        did = {a.student_id for a in att}
        graded_best = {sid: snap.best[(sid, t.pk)] for sid in did if (sid, t.pk) in snap.best}
        passed = sum(1 for v in graded_best.values() if v >= t.pass_percent)
        failed = len(graded_best) - passed
        pcts = [a.percent for a in att if a.status == "graded"]
        rows.append({"test": t, "cells": [
            t.title, t.course.title, len(permitted), len(did), len(permitted - did), passed, failed,
            round(sum(pcts) / len(pcts), 1) if pcts else "—", max(pcts) if pcts else "—",
            min(pcts) if pcts else "—", len(att)]})
    return rows


TEST_HEAD = ["Test", "Kurs", "Ruxsat berilgan", "Ishlagan", "Ishlamagan", "O'tgan", "O'ta olmagan", "O'rtacha %",
             "Eng yuqori %", "Eng past %", "Urinishlar"]


def student_rows(snap):
    rows = []
    for u in snap.students:
        last = getattr(getattr(u, "student_profile", None), "last_activity", None)
        rows.append({"user": u, "cells": [
            u.display_name, u.username, u.phone or "—",
            ", ".join(snap.group_names.get(g, "") for g in snap.s_groups.get(u.pk, [])) or "—",
            ", ".join(sorted(snap.course_names.get(c, "") for c in snap.s_courses.get(u.pk, []))) or "—",
            tr("Faol") if u.is_active else tr("Nofaol"), last, snap.student_percent(u.pk)]})
    return rows


STUDENT_HEAD = ["F.I.Sh.", "Login", "Telefon", "Guruh", "Kurslar", "Holat", "Oxirgi faollik", "O'zlashtirish %"]


def result_rows(snap):
    names = {u.pk: u for u in snap.students}
    group_of = {sid: ", ".join(snap.group_names.get(g, "") for g in gl) or "—" for sid, gl in snap.s_groups.items()}
    status = {"pending": tr("Tekshiruv kutilmoqda"), "graded": tr("Yakunlangan")}
    rows = []
    for a in snap.attempts:
        u = names.get(a.student_id)
        rows.append([u.display_name if u else a.student_id, u.username if u else "", group_of.get(a.student_id, "—"),
                     a.test.title, a.attempt_no, a.score, a.max_score, a.percent, status.get(a.status, a.status),
                     a.finished_at])
    return rows


RESULT_HEAD = ["O'quvchi", "Login", "Guruh", "Test", "Urinish №", "Ball", "Maks. ball", "Foiz %", "Holat",
               "Topshirilgan vaqt"]


def course_rows(snap):
    rows = []
    cids = [snap.f.course] if snap.f.course else sorted(set(snap.course_names))
    for cid in cids:
        if cid not in snap.course_names:
            continue
        studs = set(snap.students_of_course(cid))
        lids = snap.course_lessons.get(cid, set())
        total = len(studs) * len(lids)
        done = sum(snap.completed_in(s, lids) for s in studs)
        groups = sum(1 for g, cs in snap.group_courses.items() if cid in cs and g in snap.group_names)
        tests = Test.objects.filter(course_id=cid, is_archived=False).exclude(status="draft").count()
        avg = snap.avg_test(studs)
        rows.append([snap.course_names[cid], len(studs), groups, len(lids), tests, pct(done, total),
                     avg if avg is not None else "—"])
    return rows


COURSE_HEAD = ["Kurs", "O'quvchilar", "Guruhlar", "Darslar", "Testlar", "O'zlashtirish %", "O'rtacha test %"]


def group_rows(snap):
    rows = []
    gids = [snap.f.group] if snap.f.group else sorted(snap.group_names)
    allowed = snap.f.allowed_groups
    for gid in gids:
        if gid not in snap.group_names or (allowed is not None and gid not in allowed):
            continue
        members = snap.group_members.get(gid, set()) & snap.sids
        percs = [snap.student_percent(s) for s in members]
        avg = snap.avg_test(members)
        rows.append([snap.group_names[gid], len(members),
                     ", ".join(sorted(snap.course_names.get(c, "") for c in snap.group_courses.get(gid, []))) or "—",
                     round(sum(percs) / len(percs), 1) if percs else 0, avg if avg is not None else "—"])
    return rows


GROUP_HEAD = ["Guruh", "O'quvchilar", "Kurslar", "O'zlashtirish %", "O'rtacha test %"]

REPORTS = {
    "students": ("O'quvchilar ro'yxati", STUDENT_HEAD, lambda s: [r["cells"] for r in student_rows(s)]),
    "results": ("O'quvchilar test natijalari", RESULT_HEAD, result_rows),
    "lessons": ("Darslar o'zlashtirilishi", LESSON_HEAD, lambda s: [r["cells"] for r in lesson_rows(s)]),
    "courses": ("Kurslar statistikasi", COURSE_HEAD, course_rows),
    "groups": ("Guruhlar statistikasi", GROUP_HEAD, group_rows),
    "tests": ("Testlar statistikasi", TEST_HEAD, lambda s: [r["cells"] for r in test_rows(s)]),
}


# ---------------------------------------------------------------- individual student
def student_detail(student):
    f = Filters({"student": student.pk})
    snap = Snapshot(f)
    lessons = []
    for l in sorted(snap.lessons, key=lambda x: (x.textbook.course.title, x.textbook.title, x.order)):
        if l.pk in snap.assigned_lessons(student.pk):
            p = snap.progress.get((student.pk, l.pk))
            lessons.append({"lesson": l, "p": p,
                            "state": "done" if p and p.completed else ("viewed" if p and p.viewed_at else
                                                                       ("started" if p else "none"))})
    tests = []
    attempts = TestAttempt.objects.filter(student=student).exclude(status="in_progress").select_related("test") \
        .order_by("test_id", "attempt_no")
    by_test = defaultdict(list)
    for a in attempts:
        by_test[a.test_id].append(a)
    perm = {p.test_id: p for p in TestPermission.objects.filter(student=student).select_related("test", "test__course")}
    for tid, p in perm.items():
        t = p.test
        if t.is_archived:
            continue
        att = by_test.get(tid, [])
        tests.append({"test": t, "attempts": att, "used": len(att), "limit": t.max_attempts + p.extra_attempts,
                      "best": snap.best.get((student.pk, tid))})
    open_ids = {t["test"].pk for t in tests}
    for tid, att in by_test.items():
        if tid not in open_ids:
            tests.append({"test": att[0].test, "attempts": att, "used": len(att), "limit": None,
                          "best": snap.best.get((student.pk, tid))})
    a = snap.assigned_lessons(student.pk)
    return {
        "lessons": lessons, "tests": tests,
        "assigned": len(a), "completed": snap.completed_in(student.pk, a),
        "viewed": sum(1 for lid in a if (student.pk, lid) in snap.progress and snap.progress[(student.pk, lid)].viewed_at),
        "percent": snap.student_percent(student.pk),
        "courses": [snap.course_names[c] for c in sorted(snap.s_courses.get(student.pk, [])) if c in snap.course_names],
        "groups": [snap.group_names[g] for g in snap.s_groups.get(student.pk, []) if g in snap.group_names],
        "tests_done": sum(1 for t in tests if t["attempts"]),
        "tests_todo": sum(1 for t in tests if not t["attempts"]),
    }
