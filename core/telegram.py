"""Safe, non-blocking Telegram Bot API service for Multi-Branch LMS & CRM."""
import html
import logging
import os
import threading

import requests
from django.utils import timezone

logger = logging.getLogger(__name__)


def get_telegram_config() -> tuple[str, str]:
    """Read bot token and Super Admin chat ID from PlatformSetting with env fallback."""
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


def get_bot_username() -> str:
    """Return configured Telegram bot username (without leading @)."""
    try:
        from accounts.models import PlatformSetting
        u = (PlatformSetting.get().telegram_bot_username or "").strip().lstrip("@")
        if u:
            return u
    except Exception:
        pass
    return (os.environ.get("LMS_TELEGRAM_BOT_USERNAME") or "").strip().lstrip("@")


def _api_call(method: str, payload: dict, *, token: str | None = None, timeout: int = 8) -> tuple[bool, dict | str]:
    tok = (token or get_telegram_config()[0] or "").strip()
    if not tok:
        return False, "Telegram Bot Token sozlamalarda kiritilmagan."
    url = f"https://api.telegram.org/bot{tok}/{method}"
    try:
        resp = requests.post(url, json=payload, timeout=timeout)
        data = {}
        try:
            data = resp.json()
        except Exception:
            pass
        if resp.ok and data.get("ok"):
            return True, data.get("result")
        desc = data.get("description") or resp.text[:180]
        logger.warning("Telegram %s error (%s): %s", method, resp.status_code, desc)
        return False, f"Telegram xatosi ({resp.status_code}): {desc}"
    except Exception as exc:
        logger.warning("Telegram %s failed: %s", method, str(exc).replace(tok, "***"))
        return False, "Telegram serveriga ulanib bo'lmadi. Internet aloqasini tekshiring."


def _post_telegram(token: str, chat_id: str | int, text: str) -> tuple[bool, str]:
    ok, res = _api_call(
        "sendMessage",
        {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        },
        token=token,
        timeout=6,
    )
    return (True, "ok") if ok else (False, str(res))


def send_telegram_to_chat(chat_id: str | int, text: str, *, async_send: bool = True) -> tuple[bool, str]:
    token, _ = get_telegram_config()
    if not token or not chat_id:
        return False, "Telegram Bot Token yoki Chat ID kiritilmagan."
    if async_send:
        t = threading.Thread(target=_post_telegram, args=(token, chat_id, text), daemon=True)
        t.start()
        return True, "queued"
    return _post_telegram(token, chat_id, text)


def send_telegram_message(text: str, *, async_send: bool = True) -> tuple[bool, str]:
    """Send a Telegram message to Super Admin. Returns (ok, detail). Never raises."""
    token, chat_id = get_telegram_config()
    if not token or not chat_id:
        return False, "Telegram Bot Token va Chat ID sozlamalarda kiritilmagan."
    if async_send:
        t = threading.Thread(target=_post_telegram, args=(token, chat_id, text), daemon=True)
        t.start()
        return True, "queued"
    return _post_telegram(token, chat_id, text)


def get_bot_info(token: str | None = None) -> tuple[bool, dict | str]:
    return _api_call("getMe", {}, token=token)


def check_chat_admin(chat_id: str | int) -> tuple[bool, str]:
    """Bot yopiq guruhda admin ekanini va havola yarata olishini tekshiradi."""
    ok, me = get_bot_info()
    if not ok:
        return False, str(me)
    ok, chat = _api_call("getChat", {"chat_id": chat_id})
    if not ok:
        return False, str(chat)
    ok, member = _api_call("getChatMember", {"chat_id": chat_id, "user_id": me["id"]})
    if not ok:
        return False, str(member)
    if member.get("status") != "administrator" or not member.get("can_invite_users"):
        return False, "Bot bu guruhda admin emas yoki unga «Foydalanuvchilarni taklif qilish» huquqi berilmagan."
    return True, str(chat.get("title") or chat_id)


def public_base_url(request=None) -> str:
    """Tashqi havolalar uchun sayt manzili."""
    try:
        from accounts.models import PlatformSetting
        url = (PlatformSetting.get().site_url or "").strip().rstrip("/")
        if url:
            return url
    except Exception:
        pass
    return request.build_absolute_uri("/").rstrip("/") if request is not None else ""


def create_protected_invite_link(
    chat_id: str | int, *, name: str = "", expire_timestamp: int | None = None, token: str | None = None
) -> tuple[bool, str]:
    """Create a join-request protected invite link (cannot be auto-joined by forwarded users)."""
    payload = {
        "chat_id": chat_id,
        "creates_join_request": True,
    }
    if name:
        payload["name"] = name[:32]
    if expire_timestamp:
        payload["expire_date"] = int(expire_timestamp)
    ok, res = _api_call("createChatInviteLink", payload, token=token)
    if ok and isinstance(res, dict) and res.get("invite_link"):
        return True, res["invite_link"]
    return False, str(res)


def approve_join_request(chat_id: str | int, user_id: int, *, token: str | None = None) -> tuple[bool, str]:
    ok, res = _api_call("approveChatJoinRequest", {"chat_id": chat_id, "user_id": int(user_id)}, token=token)
    return (True, "approved") if ok else (False, str(res))


def decline_join_request(chat_id: str | int, user_id: int, *, token: str | None = None) -> tuple[bool, str]:
    ok, res = _api_call("declineChatJoinRequest", {"chat_id": chat_id, "user_id": int(user_id)}, token=token)
    return (True, "declined") if ok else (False, str(res))


def revoke_invite_link(chat_id: str | int, invite_link: str, *, token: str | None = None) -> tuple[bool, str]:
    ok, res = _api_call(
        "revokeChatInviteLink", {"chat_id": chat_id, "invite_link": invite_link}, token=token
    )
    return (True, "revoked") if ok else (False, str(res))


def format_lead_message(lead) -> str:
    """Format a new CRM lead for Super Admin & Branch Admin Telegram alerts."""
    when = timezone.localtime(lead.created_at).strftime("%d.%m.%Y %H:%M")
    name = html.escape(lead.name or "—")
    phone = html.escape(lead.phone or "—")
    course = html.escape(lead.course or "—")
    lines = [
        "📩 <b>Yangi lid (CRM)!</b>\n",
        f"👤 <b>Ism:</b> {name}",
        f"📞 <b>Telefon:</b> <code>{phone}</code>",
        f"📚 <b>Kurs / Fan:</b> {course}",
    ]
    if getattr(lead, "branch_id", None):
        lines.append(f"🏢 <b>Filial:</b> {html.escape(lead.branch.name)}")
    if getattr(lead, "answers", None):
        for q, a in list(lead.answers.items())[:5]:
            lines.append(f"💬 <b>{html.escape(str(q))}:</b> {html.escape(str(a))}")
    from crm.services import source_label
    src = source_label(lead)
    if lead.utm_campaign:
        src = f"{src} ({lead.utm_campaign})"
    lines.append(f"📡 <b>Manba:</b> {html.escape(src)}")
    lines.append(f"🕒 <b>Vaqt:</b> {when}")
    return "\n".join(lines)


def notify_lead_telegram(lead, sender=None) -> None:
    """Super Admin va filial chatiga xabar. sender berilsa (bot jarayoni) o'sha orqali yuboriladi."""
    send = sender or (lambda chat, text: send_telegram_to_chat(chat, text, async_send=True))
    msg = format_lead_message(lead)
    _, admin_chat_id = get_telegram_config()
    sent_to = set()
    if admin_chat_id:
        send(admin_chat_id, msg)
        sent_to.add(str(admin_chat_id))
    branch = getattr(lead, "branch", None)
    if branch and branch.telegram_chat_id and str(branch.telegram_chat_id) not in sent_to:
        send(branch.telegram_chat_id, msg)
