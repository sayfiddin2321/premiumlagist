"""Tarjima kataloglarini tekshiradi: `python manage.py i18n_check`.

Shablon, view, forma va modellardagi barcha o'zbekcha matnlarni yig'adi va
ru.json / en.json da yo'qlarini ko'rsatadi. `--json fayl` ro'yxatni faylga yozadi.
"""
import ast
import json
import re
import sys
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.core.management.base import BaseCommand

from core.i18n import load_catalog, norm_key

APPS = ("accounts", "core", "courses", "crm", "landing", "lessons", "panel", "portal", "quizzes")
T_TAG = re.compile(r"""{%\s*t\s+("([^"]*)"|'([^']*)')""")
JS_TR = re.compile(r"""\btr\(\s*("([^"]*)"|'([^']*)')""")
CALLS = {"_", "tr", "translate", "gettext_lazy"}
KW = {"placeholder", "title", "subtitle", "submit", "label", "help_text", "verbose_name", "question", "text", "message", "empty_label"}
# Tarjima talab qilmaydigan texnik qiymatlar (shrift, PDF buyruqlari, namuna ismlar)
IGNORE = re.compile(r"^(LMSFont|Helvetica|[A-Z]{3,}$|GR-01|ID$|oxirgi kirish|KuchliParol1|C:/|/Library|/System)|\\.ttf$")
NAMES = {"Karimov Alisher Botirovich", "Azizova Malika", "Rahimov Jasur", "Matematika, Informatika"}
DJANGO_FIELDS = {"id", "last_login", "is_superuser", "is_staff", "is_active", "username", "email", "groups", "user_permissions", "password"}
SKIP_FILES = {"i18n.py", "i18n_check.py", "icons.py"}


def collect():
    """{matn: birinchi uchragan joy}"""
    found = {}

    def add(text, where):
        text = str(text or "").strip()
        if IGNORE.search(text) or text in NAMES:
            return
        if text and re.search(r"[A-Za-z]{2}", text) and not re.fullmatch(r"[a-z0-9_.:/#%-]+", text):
            found.setdefault(norm_key(text), where)

    base = Path(settings.BASE_DIR)
    for path in (base / "templates").rglob("*.html"):
        for m in T_TAG.finditer(path.read_text(encoding="utf-8")):
            key = m.group(2) or m.group(3)
            found.setdefault(norm_key(key), str(path.relative_to(base)))
    for path in (base / "static/js").glob("*.js"):
        for m in JS_TR.finditer(path.read_text(encoding="utf-8")):
            found.setdefault(norm_key(m.group(2) or m.group(3)), path.name)

    # Saytning standart matnlari (admin o'zgartirmagan bo'lsa, mehmon aynan shularni ko'radi)
    for field in apps.get_model("landing", "LandingPageSetting")._meta.fields:
        if isinstance(field.default, str) and "/" not in field.default and not field.default.startswith("Premium Logist"):
            add(field.default, f"landing: {field.name}")

    for app in APPS:
        for path in (base / app).rglob("*.py"):
            if "migrations" in path.parts or path.name in SKIP_FILES or "seed" in path.name or "commands" in path.parts:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            where = str(path.relative_to(base))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    fn = node.func
                    name = fn.id if isinstance(fn, ast.Name) else fn.attr if isinstance(fn, ast.Attribute) else ""
                    if name in CALLS and node.args:
                        first = node.args[0]
                        for part in ([first.body, first.orelse] if isinstance(first, ast.IfExp) else [first]):
                            if isinstance(part, ast.Constant) and isinstance(part.value, str):
                                found.setdefault(norm_key(part.value), where)
                    is_msg = isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name) and fn.value.id == "messages"
                    if is_msg or name in {"ValidationError", "PermissionDenied", "add_error", "notify", "_s", "log_event"}:
                        for sub in ast.walk(node):
                            if isinstance(sub, ast.Constant) and isinstance(sub.value, str) and " " in sub.value:
                                add(sub.value, where)
                    if name in {"_form", "form_page"}:
                        for a in node.args:
                            if isinstance(a, ast.Constant) and isinstance(a.value, str):
                                add(a.value, where)
                    for kw in node.keywords:
                        if kw.arg in KW and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                            add(kw.value.value, where)
                elif (isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict)
                      and getattr(node.targets[0], "id", "") in {"labels", "help_texts", "ITEM_LABELS"}):
                    for v in node.value.values:
                        if isinstance(v, ast.Constant):
                            add(v.value, where)
                elif isinstance(node, ast.Dict):
                    for k, v in zip(node.keys, node.values):
                        if isinstance(k, ast.Constant) and k.value in KW and isinstance(v, ast.Constant):
                            add(v.value, where)
                elif isinstance(node, (ast.List, ast.Tuple)):
                    # jadval sarlavhalari va tanlov ro'yxatlari
                    vals = [x.value for x in node.elts if isinstance(x, ast.Constant) and isinstance(x.value, str)]
                    for v in vals:
                        if v[:1].isupper() or " " in v:
                            add(v, where)

    for app in APPS:
        if app not in {c.label for c in apps.get_app_configs()}:
            continue
        for model in apps.get_app_config(app).get_models():
            for f in model._meta.get_fields():
                if f.name in DJANGO_FIELDS:
                    continue
                if hasattr(f, "verbose_name"):
                    if f.verbose_name != f.name.replace("_", " "):
                        add(f.verbose_name, f"{app}.{model.__name__}")
                    add(f.help_text, f"{app}.{model.__name__}")
                    for _value, label in f.flatchoices:
                        add(label, f"{app}.{model.__name__}")
    return found


class Command(BaseCommand):
    help = "Tarjimasi yo'q matnlarni topadi"

    def add_arguments(self, parser):
        parser.add_argument("--json", default="")

    def handle(self, *args, **options):
        if hasattr(sys.stdout, "reconfigure"):  # Windows konsoli (cp1251) emoji va yangi harflarda to'xtab qolmasin
            sys.stdout.reconfigure(errors="replace")
        found = collect()
        ru, en = load_catalog("ru"), load_catalog("en")
        missing = {k: w for k, w in sorted(found.items(), key=lambda x: x[1]) if not (k in ru and k in en)}
        if options["json"]:
            Path(options["json"]).write_text(json.dumps(missing, ensure_ascii=False, indent=0), encoding="utf-8")
        for key, where in missing.items():
            self.stdout.write(f"{where}: {key!r}")
        unused = sorted(set(ru) - set(found))
        self.stdout.write(f"Jami {len(found)} matn, tarjimasiz {len(missing)}, kontent va eski kalitlar {len(unused)}")
        if missing:
            raise SystemExit(1)
