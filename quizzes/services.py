from dataclasses import dataclass
from types import SimpleNamespace

from django.utils import timezone

from accounts.services import notify
from .models import Question, StudentAnswer, TestAttempt


@dataclass(frozen=True)
class SnapshotOption:
    pk: int
    label: str
    text: str
    is_correct: bool


@dataclass
class SnapshotQuestion:
    pk: int
    kind: str
    text: str
    image_url: str
    points: int
    order: int
    options: tuple
    opts: tuple = ()

    def __post_init__(self):
        self.opts = self.options

    @property
    def is_auto(self):
        return self.kind in ("single", "image")

    @property
    def image(self):
        return SimpleNamespace(url=self.image_url) if self.image_url else None

    @property
    def snapshot_options(self):
        return self.options


@dataclass(frozen=True)
class SnapshotTest:
    pk: int
    title: str
    pass_percent: int
    max_attempts: int
    time_limit_minutes: int | None
    shuffle_questions: bool
    shuffle_options: bool
    deadline: str | None


def snapshot_test(test):
    questions = []
    for q in test.questions.filter(is_archived=False).prefetch_related("options").order_by("order", "id"):
        questions.append({
            "pk": q.pk,
            "kind": q.kind,
            "text": q.text,
            "image_url": q.image.url if q.image else "",
            "points": q.points,
            "order": q.order,
            "options": [
                {"pk": o.pk, "label": o.label, "text": o.text, "is_correct": o.is_correct}
                for o in q.options.all()
            ],
        })
    return {
        "title": test.title,
        "pass_percent": test.pass_percent,
        "max_attempts": test.max_attempts,
        "time_limit_minutes": test.time_limit_minutes,
        "shuffle_questions": test.shuffle_questions,
        "shuffle_options": test.shuffle_options,
        "deadline": test.deadline.isoformat() if test.deadline else None,
        "questions": questions,
    }


def test_for_attempt(attempt):
    data = attempt.test_snapshot
    if not data or "title" not in data:
        return attempt.test
    return SnapshotTest(
        pk=attempt.test_id,
        title=data["title"],
        pass_percent=data["pass_percent"],
        max_attempts=data["max_attempts"],
        time_limit_minutes=data.get("time_limit_minutes"),
        shuffle_questions=data.get("shuffle_questions", False),
        shuffle_options=data.get("shuffle_options", False),
        deadline=data.get("deadline"),
    )


def questions_for_attempt(attempt):
    data = attempt.test_snapshot
    if not data:
        return list(attempt.test.questions.filter(is_archived=False).prefetch_related("options").order_by("order", "id"))
    return [
        SnapshotQuestion(
            pk=q["pk"],
            kind=q["kind"],
            text=q["text"],
            image_url=q.get("image_url", ""),
            points=q["points"],
            order=q["order"],
            options=tuple(SnapshotOption(**o) for o in q.get("options", [])),
        )
        for q in data.get("questions", [])
    ]


def question_map(attempt):
    questions = questions_for_attempt(attempt)
    for q in questions:
        if not hasattr(q, "snapshot_options"):
            q.snapshot_options = list(q.options.all())
    return {q.pk: q for q in questions}


def snapshot_points(attempt, question_id):
    data = attempt.test_snapshot
    if not data:
        return None
    q = next((q for q in data.get("questions", []) if q["pk"] == question_id), None)
    return q["points"] if q else None


def attempts_limit(test, permission):
    return test.max_attempts + (permission.extra_attempts if permission else 0)


def recalc(attempt):
    """Urinish ballari va holatini javoblar asosida qayta hisoblaydi."""
    answers = list(attempt.answers.select_related("question"))
    attempt.score = round(sum(a.points_awarded for a in answers), 2)
    attempt.correct_count = sum(1 for a in answers if a.is_correct is True)
    attempt.wrong_count = sum(1 for a in answers if a.is_correct is False)
    pending = any(a.review_status == "pending" for a in answers)
    points = {}
    for a in answers:
        snapshot = snapshot_points(attempt, a.question_id)
        points[a.question_id] = snapshot if snapshot is not None else a.question.points
    attempt.max_score = sum(points.values())
    attempt.status = TestAttempt.PENDING if pending else TestAttempt.GRADED
    attempt.save(update_fields=["score", "correct_count", "wrong_count", "max_score", "status"])
    return attempt


def submit_attempt(attempt, post, files=None):
    """POST ma'lumotlaridan javoblarni saqlaydi, avtomatik tekshiradi va natijani hisoblaydi."""
    questions = questions_for_attempt(attempt)
    live_questions = {
        q.pk: q for q in Question.objects.filter(pk__in=[q.pk for q in questions]).prefetch_related("options")
    }
    ans = []
    for q in questions:
        live_q = live_questions.get(q.pk)
        if live_q is None:
            raise Question.DoesNotExist(f"Snapshot question {q.pk} no longer exists")
        a = StudentAnswer(attempt=attempt, question=live_q)
        if q.is_auto:
            oid = post.get(f"q_{q.pk}", "")
            options = q.options if isinstance(q, SnapshotQuestion) else q.options.all()
            opt = next((o for o in options if str(o.pk) == oid), None)
            a.selected_option = live_q.options.filter(pk=opt.pk).first() if opt else None
            a.is_correct = bool(opt and opt.is_correct)
            a.points_awarded = q.points if a.is_correct else 0
            a.review_status = "auto"
        else:
            txt = (post.get(f"q_{q.pk}", "") or "").strip()[:5000]
            a.text_answer = txt
            if txt:
                a.review_status = "pending"
                a.is_correct = None
            else:
                a.review_status, a.is_correct = "reviewed", False
        ans.append(a)
    StudentAnswer.objects.bulk_create(ans)
    attempt.finished_at = timezone.now()
    attempt.save(update_fields=["finished_at"])  # recalc() bu maydonni yozmaydi
    recalc(attempt)
    return attempt


def notify_graded(attempt, reviewed_text=False):
    t = attempt.test
    from django.urls import reverse
    link = reverse("portal:test_result", args=[attempt.pk])
    if reviewed_text:
        notify([attempt.student_id], "Matnli javobingiz tekshirildi", t.title, link,
               dedupe_key=f"reviewed:{attempt.pk}")
    notify([attempt.student_id], "Test natijasi e'lon qilindi", f"{t.title}: {attempt.percent}%", link,
           dedupe_key=f"result:{attempt.pk}")
