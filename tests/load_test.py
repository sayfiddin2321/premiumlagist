"""Yuklama sinovi: N ta parallel student, berilgan miqdordagi operatsiya.
Ishlatish:  LMS_DB=/tmp/load.sqlite3 python tests/load_test.py setup
            (serverni ishga tushiring)   python tests/load_test.py run 100 1000
            LMS_DB=... python tests/load_test.py verify
"""
import os, sys, time, threading, statistics, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "lms.settings")
import django; django.setup()
BASE = os.environ.get("LMS_URL", "http://127.0.0.1:8765")
PW = "Load-Test-Pass-77"


def setup(n_students=100, n_teachers=10):
    from django.core.management import call_command
    call_command("migrate", verbosity=0)
    from accounts.models import User
    from courses.models import Course, Group, GroupStudent
    from lessons.models import Lesson, Textbook
    from quizzes.models import AnswerOption, Question, Test, TestPermission
    User.objects.create_superuser("boss", password=PW, first_name="Boss")
    for i in range(n_teachers):
        User.objects.create_user(f"teach{i}", password=PW, role="teacher", first_name="T", last_name=str(i))
    c = Course.objects.create(title="Yuklama kursi"); g = Group.objects.create(name="Yuklama guruhi"); g.courses.add(c)
    tb = Textbook.objects.create(title="Darslik", course=c, status="published")
    for k in range(5):
        Lesson.objects.create(textbook=tb, title=f"Dars {k+1}", kind="text", order=k + 1, content="<p>Matn</p>")
    t = Test.objects.create(title="Sinov testi", course=c, status="open", max_attempts=30000, pass_percent=50)
    for k in range(5):
        q = Question.objects.create(test=t, kind="single", text=f"Savol {k}", points=2, order=k + 1)
        for j, l in enumerate("ABCD"):
            AnswerOption.objects.create(question=q, label=l, text=f"v{l}", is_correct=(j == 1))
    q = Question.objects.create(test=t, kind="text", text="Matnli", points=5, order=6)
    studs = []
    for i in range(n_students):
        u = User(username=f"load{i:03d}", first_name="Load", last_name=str(i), role="student"); u.set_password(PW); studs.append(u)
    User.objects.bulk_create(studs)
    for u in User.objects.filter(username__startswith="load"):
        GroupStudent.objects.create(group=g, student=u); TestPermission.objects.create(test=t, student=u)
    print("setup ok:", User.objects.count(), "users")


def run(users, total_ops):
    import requests
    from lessons.models import Lesson
    from quizzes.models import Test
    lessons = list(Lesson.objects.values_list("pk", flat=True)); test = Test.objects.first()
    qs = list(test.questions.order_by("order").prefetch_related("options"))
    tb_pk = Lesson.objects.first().textbook_id
    per_user = total_ops // users
    lat, errs, counts, login_lat = [], [], {"ops": 0}, []
    lock = threading.Lock(); barrier = threading.Barrier(users)

    def worker(i):
        s = requests.Session(); s.headers["Referer"] = BASE
        def call(method, path, expect=(200, 302), **kw):
            t0 = time.perf_counter()
            try:
                r = s.request(method, BASE + path, allow_redirects=False, timeout=60, **kw)
                code = r.status_code
            except Exception as e:
                code, r = -1, None; err = repr(e)
            dt = time.perf_counter() - t0
            with lock:
                lat.append(dt); counts["ops"] += 1
                if code not in expect:
                    errs.append((i, method, path, code, (r.text[:200] if r is not None else err)))
            return r
        def post(path, data=None, **kw):
            return call("POST", path, data=data or {}, headers={"X-CSRFToken": s.cookies.get("csrftoken", "")}, **kw)
        barrier.wait()
        r = s.get(BASE + "/login/"); tok = s.cookies.get("csrftoken")
        t0 = time.perf_counter()
        r = s.post(BASE + "/login/", data={"username": f"load{i:03d}", "password": PW, "csrfmiddlewaretoken": tok}, allow_redirects=False)
        with lock: login_lat.append(time.perf_counter() - t0); counts["ops"] += 1
        if r.status_code != 302:
            with lock: errs.append((i, "LOGIN", r.status_code, r.text[:100])); return
        done = 1
        while done < per_user:
            steps = [
                lambda: call("GET", "/student/"), lambda: call("GET", "/student/courses/"),
                lambda: call("GET", f"/student/textbooks/{tb_pk}/"),
                lambda: call("GET", f"/student/lessons/{lessons[done % 5]}/"),
                lambda: post(f"/student/lessons/{lessons[done % 5]}/ping/", json.dumps({"event": "view", "position": 5, "duration": 0}) , ),
                lambda: post(f"/student/lessons/{lessons[done % 5]}/complete/"),
                lambda: call("GET", "/student/tests/"),
            ]
            for st in steps:
                if done >= per_user: break
                st(); done += 1
            if done >= per_user: break
            r = post(f"/student/tests/{test.pk}/start/"); done += 1
            if r is None or r.status_code != 302: continue
            loc = r.headers.get("Location")
            if not loc:
                continue
            call("GET", loc); done += 1
            data = {f"q_{q.pk}": [o for o in q.options.all() if o.label == "B"][0].pk for q in qs if q.kind == "single"}
            data[f"q_{qs[-1].pk}"] = "Javob matni"
            r = post(loc, data); done += 1
            if r is not None and r.status_code == 302:
                call("GET", r.headers["Location"]); done += 1
    t0 = time.time()
    # xodimlar fonda hisobot/statistika ochadi
    stop = threading.Event()
    def staff(k):
        s = requests.Session(); tok = (s.get(BASE + "/login/"), s.cookies.get("csrftoken"))[1]
        s.post(BASE + "/login/", data={"username": f"teach{k}", "password": PW, "csrfmiddlewaretoken": tok})
        while not stop.is_set():
            for p in ("/panel/", "/panel/stats/", "/panel/students/", "/panel/reports/?type=results", "/panel/tests/"):
                t1 = time.perf_counter(); r = s.get(BASE + p, timeout=120)
                with lock:
                    lat.append(time.perf_counter() - t1); counts["ops"] += 1
                    if r.status_code != 200: errs.append(("staff", p, r.status_code))
    n_staff = int(os.environ.get("LMS_STAFF", "10"))
    sts = [threading.Thread(target=staff, args=(k,)) for k in range(n_staff)]
    ths = [threading.Thread(target=worker, args=(i,)) for i in range(users)]
    [t.start() for t in sts + ths]; [t.join() for t in ths]; stop.set(); [t.join() for t in sts]
    el = time.time() - t0; lat.sort()
    p = lambda q: lat[min(int(len(lat) * q), len(lat) - 1)]
    print(json.dumps({"users": users, "requested_ops": total_ops, "executed_ops(incl. staff)": counts["ops"], "seconds": round(el, 1),
                      "ops_per_sec": round(counts["ops"] / el, 1), "avg_ms": round(statistics.mean(lat) * 1000), "p50_ms": round(p(.5) * 1000),
                      "p95_ms": round(p(.95) * 1000), "p99_ms": round(p(.99) * 1000), "max_ms": round(lat[-1] * 1000), "login_avg_ms": round(statistics.mean(login_lat) * 1000) if login_lat else None, "login_max_ms": round(max(login_lat) * 1000) if login_lat else None, "errors": len(errs)}, ensure_ascii=False))
    for e in errs[:8]: print("ERR", e)


def verify():
    from django.db.models import Count, Sum
    from accounts.models import User
    from lessons.models import LessonProgress
    from quizzes.models import StudentAnswer, TestAttempt
    bad = []
    n_att = TestAttempt.objects.count()
    if TestAttempt.objects.filter(status="in_progress").exists(): bad.append("yakunlanmagan urinishlar bor")
    for a in TestAttempt.objects.exclude(status="in_progress").annotate(n=Count("answers"), s=Sum("answers__points_awarded")):
        if a.n != 6: bad.append(f"attempt {a.pk}: {a.n} javob")
        if abs((a.s or 0) - a.score) > 1e-6: bad.append(f"attempt {a.pk}: ball mos emas")
        if a.score != 10 or a.status != "pending" or a.correct_count != 5: bad.append(f"attempt {a.pk}: kutilmagan natija {a.score}/{a.status}")
    dup = TestAttempt.objects.values("test", "student", "attempt_no").annotate(c=Count("id")).filter(c__gt=1).count()
    seqs = 0
    for u in User.objects.filter(role="student"):
        nums = sorted(TestAttempt.objects.filter(student=u).values_list("attempt_no", flat=True))
        if nums != list(range(1, len(nums) + 1)): seqs += 1
    dup_prog = LessonProgress.objects.values("student", "lesson").annotate(c=Count("id")).filter(c__gt=1).count()
    print(json.dumps({"attempts": n_att, "answers": StudentAnswer.objects.count(), "progress_rows": LessonProgress.objects.count(),
                      "completed_lessons": LessonProgress.objects.filter(completed=True).count(), "duplicate_attempt_numbers": dup,
                      "students_with_attempt_number_gaps": seqs, "duplicate_progress_rows": dup_prog, "integrity_problems": len(bad)}))
    for b in bad[:8]: print("BAD", b)


if __name__ == "__main__":
    cmd = sys.argv[1]
    {"setup": lambda: setup(), "run": lambda: run(int(sys.argv[2]), int(sys.argv[3])), "verify": verify}[cmd]()
