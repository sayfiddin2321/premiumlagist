"""Safe, non-blocking Telegram Bot notification service for Logistics LMS."""
import html
import logging
import os
import threading

import requests
from django.utils import timezone

logger = logging.getLogger(__name__)


def get_telegram_config() -> tuple[str, str]:
    """Read bot token and chat ID from PlatformSetting with env fallback."""
    token = ""
    chat_id = ""
    try:
        from accounts.models import PlatformSetting
        cfg = PlatformSetting.get()
        token = (cfg.telegram_bot_token or "").strip()
        chat_id = (cfg.telegram_chat_id or "").strip()
    except Exception:
        pass
    if not token:
        token = (os.environ.get("LMS_TELEGRAM_BOT_TOKEN") or "").strip()
    if not chat_id:
        chat_id = (os.environ.get("LMS_TELEGRAM_CHAT_ID") or "").strip()
    return token, chat_id


def _post_telegram(token: str, chat_id: str, text: str) -> tuple[bool, str]:
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        resp = requests.post(
            url,
            json={
                "chat_id": chat_id,
                "text": text,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
            timeout=6,
        )
        if resp.ok:
            return True, "ok"
        try:
            desc = resp.json().get("description") or resp.text[:160]
        except Exception:
            desc = resp.text[:160]
        logger.warning("Telegram API error (%s): %s", resp.status_code, desc)
        return False, f"Telegram xatosi ({resp.status_code}): {desc}"
    except Exception as exc:
        logger.warning("Telegram send failed: %s", exc)
        return False, f"Ulanish xatosi: {exc}"


def send_telegram_message(text: str, *, async_send: bool = True) -> tuple[bool, str]:
    """Send a Telegram message. Returns (ok, detail). Never raises."""
    token, chat_id = get_telegram_config()
    if not token or not chat_id:
        return False, "Telegram Bot Token va Chat ID sozlamalarda kiritilmagan."
    if async_send:
        t = threading.Thread(target=_post_telegram, args=(token, chat_id, text), daemon=True)
        t.start()
        return True, "queued"
    return _post_telegram(token, chat_id, text)


def format_lead_message(lead) -> str:
    """Format a new course enrollment lead for Super Admin's Telegram."""
    when = timezone.localtime(lead.created_at).strftime("%d.%m.%Y %H:%M")
    name = html.escape(lead.name or "—")
    phone = html.escape(lead.phone or "—")
    course = html.escape(lead.course or "—")
    return (
        "📩 <b>Yangi kurs arizasi!</b>\n\n"
        f"👤 <b>Ism:</b> {name}\n"
        f"📞 <b>Telefon:</b> <code>{phone}</code>\n"
        f"📚 <b>Kurs:</b> {course}\n"
        f"🕒 <b>Vaqt:</b> {when}"
    )
