"""Uch tilli i18n (UZ / RU / EN).

Tarjimalar core/locales/{uz,ru,en}.json fayllarida. Kalit ikki xil bo'lishi mumkin:
- nuqtali kalit: "nav.students"
- o'zbekcha matnning o'zi: "Yangi filial" (yangi sahifalar shu usulda yozilgan)
Yangi matn qo'shilganda: `python manage.py i18n_check` yetishmayotgan tarjimalarni ko'rsatadi.

Bazadagi kontent (kurs nomi, tavsif, yangilik...) `|tr` filtri orqali ContentTranslation
jadvalidan tarjima qilinadi (Panel -> Veb-sayt -> Tarjimalar).

Language priority:
1. Authenticated user's persisted `user.language` (synced on switch & login)
2. Session `lms_lang`
3. Cookie `lms_lang`
4. Default: `uz`
"""
import json
import os
import re
import time
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path

SUPPORTED_LANGUAGES = ("uz", "ru", "en")
DEFAULT_LANGUAGE = "uz"
LANGUAGE_LABELS = {
    "uz": "Özbekça",
    "ru": "Русский",
    "en": "English",
}
LANGUAGE_SHORT = {
    "uz": "UZ",
    "ru": "RU",
    "en": "EN",
}
COOKIE_NAME = "lms_lang"
SESSION_KEY = "lms_lang"

_LOCALES_DIR = Path(__file__).resolve().parent / "locales"
_current_lang: ContextVar[str] = ContextVar("lms_current_lang", default=DEFAULT_LANGUAGE)


def normalize_lang(code: str | None) -> str:
    if not code:
        return DEFAULT_LANGUAGE
    short = str(code).strip().lower().split("-")[0].split("_")[0]
    return short if short in SUPPORTED_LANGUAGES else DEFAULT_LANGUAGE


def set_current_language(code: str) -> str:
    lang = normalize_lang(code)
    _current_lang.set(lang)
    return lang


def get_current_language() -> str:
    return _current_lang.get()


_APOS = re.compile(r"['‘’`´ʻʼ]")
_TUTUQ = re.compile(r"(?<=[^\W\d_])['‘’`´ʻ](?=[^\W\d_])")
# 2026-yil qonuni bo'yicha alifbo: o' -> ö, g' -> ğ, sh -> ş, ch -> ç.
# LMS_UZ_ALPHABET=1995 qo'yilsa, avvalgi yozuv (oʻ, gʻ, sh, ch) ko'rsatiladi.
NEW_ALPHABET = os.environ.get("LMS_UZ_ALPHABET", "2026") != "1995"
# Teg, {o'rinbosar}, havola, login, fayl nomi va chet so'zlar o'zgarmaydi
_KEEP = re.compile(
    r"<[^<>]+>|\{[^{}]*\}|https?://\S+|[^\s<>{}]*[@_][^\s<>{}]*|[\w/-]{2,}\.[A-Za-z]{2,4}\b[^\s<>]*"
    r"|\b(?:English|Supply Chain|Dashboard|Cambridge|Push|Flash|Cash)\b")
_LETTERS = (
    (re.compile(r"([oOgG])['‘’`´ʻʼ](?=\w)|(?<=\w)([oOgG])['‘’`´ʻʼ](?!\w)"), {"o": "ö", "O": "Ö", "g": "ğ", "G": "Ğ"}),
    (re.compile(r"([sScC])[hH]"), {"s": "ş", "S": "Ş", "c": "ç", "C": "Ç"}),
)
_OLD_OG = re.compile(r"(?<=[oOgG])['‘’`´ʼ](?=\w)|(?<=\w[gG])['‘’`´ʼ](?!\w)")


def norm_key(text: str) -> str:
    """Turli apostroflarni bitta ko'rinishga keltiradi (qidiruv kaliti uchun)."""
    return _APOS.sub("'", str(text))


def _new_letters(part: str) -> str:
    for rx, table in _LETTERS:
        part = rx.sub(lambda x: table[next(g for g in x.groups() if g)], part)
    return part


@lru_cache(maxsize=4096)
def uz_typography(text: str) -> str:
    """O'zbekcha matnni yangi alifboda yozadi: o'quvchi -> öquvçi, ma'no -> maʼno."""
    if NEW_ALPHABET:
        out, pos = [], 0
        for m in _KEEP.finditer(text):
            out += [_new_letters(text[pos:m.start()]), m.group()]
            pos = m.end()
        text = "".join(out) + _new_letters(text[pos:])
    else:
        text = _OLD_OG.sub("ʻ", text)
    return _TUTUQ.sub(lambda m: m.group() if m.group() == "ʻ" else "ʼ", text)


_FOLD = str.maketrans({"ö": "o'", "Ö": "O'", "ğ": "g'", "Ğ": "G'", "ş": "sh", "Ş": "Sh", "ç": "ch", "Ç": "Ch"})


def fold_uz(text: str) -> str:
    """Yangi va eski yozuvni bitta ko'rinishga keltiradi (qidirish va solishtirish uchun)."""
    return norm_key(str(text).translate(_FOLD))


@lru_cache(maxsize=8)
def load_catalog(lang: str) -> dict[str, str]:
    lang = normalize_lang(lang)
    path = _LOCALES_DIR / f"{lang}.json"
    if not path.is_file():
        return {}
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if lang == "uz":
        return {norm_key(k): uz_typography(str(v)) for k, v in data.items()}
    return {norm_key(k): str(v) for k, v in data.items()}


def _format(text: str, kwargs: dict) -> str:
    if not kwargs:
        return text
    try:
        return text.format(**kwargs)
    except Exception:
        return text


def translate(key: str, lang: str | None = None, **kwargs) -> str:
    """Katalogdan tarjima; topilmasa o'zbekcha matn qaytadi."""
    active = normalize_lang(lang) if lang else get_current_language()
    nkey = norm_key(key)
    text = load_catalog(active).get(nkey)
    if text is None and active != DEFAULT_LANGUAGE:
        text = load_catalog(DEFAULT_LANGUAGE).get(nkey)
    if text is None:
        text = uz_typography(str(key))
    return _format(text, kwargs)


# ------------------------------------------------------------ bazadagi kontent tarjimasi
_content_cache: dict = {"at": 0.0, "data": {}}
CONTENT_TTL = 30


def reset_content_cache() -> None:
    _content_cache["at"] = 0.0


def _content_map() -> dict:
    now = time.monotonic()
    if not _content_cache["at"] or now - _content_cache["at"] > CONTENT_TTL:
        try:
            from landing.models import ContentTranslation
            data = {(lang, norm_key(src).strip()): text for lang, src, text in
                    ContentTranslation.objects.exclude(text="").values_list("lang", "source", "text")}
        except Exception:
            data = {}
        _content_cache.update(at=now, data=data)
    return _content_cache["data"]


def tr(text, lang: str | None = None) -> str:
    """Istalgan matn (interfeys yoki bazadagi kontent) uchun tarjima."""
    if text is None:
        return ""
    text = str(text)
    if not text.strip():
        return text
    active = normalize_lang(lang) if lang else get_current_language()
    nkey = norm_key(text)
    hit = load_catalog(active).get(nkey)
    if hit is not None:
        return hit
    if active == DEFAULT_LANGUAGE:
        return uz_typography(text) if len(text) < 2000 else uz_typography.__wrapped__(text)
    return _content_map().get((active, nkey.strip()), text)


def js_catalog(lang: str | None = None) -> dict[str, str]:
    """Subset of translations exposed to frontend JavaScript."""
    active = normalize_lang(lang) if lang else get_current_language()
    keys = [
        "theme.light",
        "theme.dark",
        "theme.to_light",
        "theme.to_dark",
        "auth.show_pw",
        "auth.hide_pw",
        "confirm.title",
        "confirm.cancel",
        "confirm.ok",
        "editor.link_prompt",
        "editor.rows_prompt",
        "editor.cols_prompt",
        "editor.img_error",
        "editor.img_upload_error",
        "quiz.help_text",
        "quiz.help_image",
        "quiz.help_single",
        "quiz.time_up",
        "quiz.unanswered_warn",
        "common.loading",
        "Nusxalandi",
        "Nusxalab bo'lmadi",
        "Login va parol nusxalandi",
        "Saqlandi",
        "Saqlab bo'lmadi. Qayta urinib ko'ring.",
        "Fayl yuklanmoqda...",
        "Server saqlamoqda...",
        "Yuklash bekor qilindi.",
        "Tarmoq xatoligi. Internet aloqasini tekshiring.",
        "Yuklashda xatolik. Qayta urinib ko'ring.",
        "Tanlangan: {n}",
        "Hech narsa topilmadi",
        "Javobsiz savollar: {n}. Baribir yakunlaysizmi?",
        "Jami",
        "mlrd",
        "mln",
        "ming",
    ]
    return {k: translate(k, active) for k in keys}
