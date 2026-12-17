"""Multilingual i18n engine for Logistics LMS (UZ / RU / EN).

Translations are stored in JSON files under core/locales/{uz,ru,en}.json.
Language priority:
1. Authenticated user's persisted `user.language` (synced on switch & login)
2. Session `lms_lang`
3. Cookie `lms_lang`
4. Default: `uz`
"""
import json
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path

SUPPORTED_LANGUAGES = ("uz", "ru", "en")
DEFAULT_LANGUAGE = "uz"
LANGUAGE_LABELS = {
    "uz": "O'zbekcha",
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


@lru_cache(maxsize=8)
def load_catalog(lang: str) -> dict[str, str]:
    lang = normalize_lang(lang)
    path = _LOCALES_DIR / f"{lang}.json"
    if not path.is_file():
        return {}
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    return {str(k): str(v) for k, v in data.items()}


def translate(key: str, lang: str | None = None, **kwargs) -> str:
    """Look up translation key with UZ fallback and optional format params."""
    active = normalize_lang(lang) if lang else get_current_language()
    catalog = load_catalog(active)
    text = catalog.get(key)
    if text is None and active != DEFAULT_LANGUAGE:
        text = load_catalog(DEFAULT_LANGUAGE).get(key)
    if text is None:
        text = key
    if kwargs:
        try:
            return text.format(**kwargs)
        except Exception:
            return text
    return text


def js_catalog(lang: str | None = None) -> dict[str, str]:
    """Subset of translations exposed to frontend JavaScript."""
    active = normalize_lang(lang) if lang else get_current_language()
    cat = load_catalog(active)
    fallback = load_catalog(DEFAULT_LANGUAGE)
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
    ]
    return {k: cat.get(k, fallback.get(k, k)) for k in keys}
