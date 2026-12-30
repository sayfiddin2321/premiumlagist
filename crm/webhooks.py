"""Tashqi tizimlardan lid qabul qilish.

- /api/webhooks/meta/       — Instagram / Facebook Lead Ads (Meta Graph API) to'g'ridan-to'g'ri
- /api/webhooks/yuboraman/  — Yuboraman.uz, Make, Zapier, Albato va boshqa xizmatlar uchun umumiy webhook
"""
import hashlib
import hmac
import json
import logging
import threading

import requests
from django.db import close_old_connections
from django.http import HttpResponse, JsonResponse
from django.utils.crypto import constant_time_compare
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods, require_POST

from accounts.models import PlatformSetting
from .models import IntegrationLog
from .services import create_lead, match_branch, match_subject, normalize_phone

logger = logging.getLogger(__name__)
GRAPH_URL = "https://graph.facebook.com/v23.0"


def _journal(channel, ok, detail="", lead=None):
    IntegrationLog.objects.create(channel=channel, ok=ok, detail=str(detail)[:300], lead=lead)
    # Jurnal cheksiz o'smasligi uchun oxirgi 1000 yozuv qoladi.
    old = IntegrationLog.objects.order_by("-id").values_list("id", flat=True)[1000:1001]
    if old:
        IntegrationLog.objects.filter(id__lte=old[0]).delete()


def _extract_payload(request) -> dict:
    ct = (request.content_type or "").lower()
    if "json" in ct:
        try:
            data = json.loads(request.body.decode("utf-8") or "{}")
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}
    return {k: v for k, v in request.POST.items()}


def _pick(data: dict, *keys: str, default: str = "") -> str:
    # Support nested dicts like {"lead": {...}} or {"data": {...}}
    sources = [data]
    for nested_key in ("lead", "data", "fields", "payload"):
        if isinstance(data.get(nested_key), dict):
            sources.append(data[nested_key])
    for src in sources:
        for k in keys:
            val = src.get(k)
            if val is not None and str(val).strip():
                return str(val).strip()
    return default


@csrf_exempt
@require_POST
def yuboraman_webhook(request):
    """Umumiy webhook: maydon nomlari turlicha bo'lsa ham ism, telefon va kursni topib oladi."""
    cfg = PlatformSetting.get()
    expected = (cfg.yuboraman_webhook_secret or "").strip()
    data = _extract_payload(request)
    provided = (request.headers.get("X-Webhook-Secret") or request.headers.get("X-Yuboraman-Secret")
                or request.GET.get("secret") or _pick(data, "secret", "token", "api_key"))
    bearer = (request.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
    if not expected or not (constant_time_compare(provided or "", expected) or constant_time_compare(bearer, expected)):
        _journal("yuboraman", False, "Maxfiy kalit noto'g'ri")
        return JsonResponse({"ok": False, "error": "invalid_secret"}, status=403)

    phone = normalize_phone(_pick(data, "phone", "phone_number", "telefon", "tel", "mobile"), strict=False)
    if not phone:
        _journal("yuboraman", False, "Telefon raqami yo'q yoki noto'g'ri")
        return JsonResponse({"ok": False, "error": "phone_required"}, status=400)
    lead, created = create_lead(
        name=_pick(data, "name", "full_name", "ism", "client_name", "first_name", default="Instagram mijoz"),
        phone=phone,
        course=_pick(data, "course", "fan", "subject", "form_name", "campaign_name", "ad_name", default="Instagram target kursi"),
        branch=match_branch(_pick(data, "branch", "filial", "city", "shahar")),
        subject=match_subject(_pick(data, "subject", "fan", "course")),
        source="yuboraman", external_id=_pick(data, "lead_id", "external_id", "id"),
        notes=_pick(data, "note", "comment", "izoh", "message")[:500],
        utm={"source": _pick(data, "utm_source", "source", "platform", default="instagram"),
             "medium": _pick(data, "utm_medium", "medium", default="yuboraman"),
             "campaign": _pick(data, "utm_campaign", "campaign_name", "campaign", "form_name"),
             "content": _pick(data, "utm_content", "ad_name", "adset_name")},
    )
    _journal("yuboraman", True, lead.name if created else "Takroriy so'rov", lead)
    return JsonResponse({"ok": True, "lead_id": lead.pk, "created": created}, status=201 if created else 200)


# ------------------------------------------------------------------ Meta (Instagram / Facebook) Lead Ads
NAME_KEYS = ("full_name", "name", "first_name", "ism", "ism_familiya", "имя")
PHONE_KEYS = ("phone_number", "phone", "telefon", "telefon_raqam", "tel", "телефон")
COURSE_KEYS = ("kurs", "course", "fan", "yonalish", "курс")
BRANCH_KEYS = ("filial", "branch", "shahar", "city", "филиал")


def _first(fields, keys):
    for k in keys:
        if fields.get(k):
            return fields[k]
    for name, value in fields.items():
        if value and any(k in name for k in keys):
            return value
    return ""


def process_meta_lead(leadgen_id, token, fetch=None):
    """Graph API'dan lidning to'liq ma'lumotini olib, CRM'ga yozadi."""
    if fetch is None:
        def fetch(pk):
            r = requests.get(f"{GRAPH_URL}/{pk}", timeout=15, params={
                "access_token": token, "fields": "id,created_time,field_data,form_id,ad_name,adset_name,campaign_name,platform"})
            body = r.json()
            if not r.ok:
                raise ValueError(body.get("error", {}).get("message", f"HTTP {r.status_code}"))
            return body
    try:
        data = fetch(leadgen_id)
    except Exception as exc:
        # Xato matnida token ko'rinib qolmasligi kerak
        msg = str(exc).replace(token, "***") if token else str(exc)
        logger.warning("Meta lead %s olinmadi: %s", leadgen_id, msg)
        _journal("meta", False, f"#{leadgen_id}: {msg}")
        return None
    fields = {str(f.get("name", "")).lower().strip(): ", ".join(map(str, f.get("values") or []))
              for f in data.get("field_data", [])}
    phone = normalize_phone(_first(fields, PHONE_KEYS), strict=False)
    if not phone:
        _journal("meta", False, f"#{leadgen_id}: formada telefon raqami yo'q")
        return None
    known = set(NAME_KEYS + PHONE_KEYS)
    platform = {"ig": "instagram", "fb": "facebook"}.get(data.get("platform"), "instagram")
    lead, created = create_lead(
        name=_first(fields, NAME_KEYS) or "Instagram mijoz", phone=phone,
        course=_first(fields, COURSE_KEYS) or data.get("campaign_name") or "Instagram target kursi",
        branch=match_branch(_first(fields, BRANCH_KEYS)), subject=match_subject(_first(fields, COURSE_KEYS)),
        source="meta_lead_ads", external_id=f"meta_{leadgen_id}",
        answers={k: v[:300] for k, v in fields.items() if v and k not in known},
        utm={"source": platform, "medium": "lead_ads", "campaign": data.get("campaign_name"), "content": data.get("ad_name")},
    )
    _journal("meta", True, lead.name if created else "Takroriy so'rov", lead)
    return lead


def _process_many(ids, token):
    try:
        for pk in ids:
            process_meta_lead(pk, token)
    finally:
        close_old_connections()


@csrf_exempt
@require_http_methods(["GET", "POST"])
def meta_webhook(request):
    cfg = PlatformSetting.get()
    if request.method == "GET":  # Meta webhook manzilini tasdiqlash
        if request.GET.get("hub.mode") == "subscribe" and constant_time_compare(
                request.GET.get("hub.verify_token", ""), cfg.meta_verify_token):
            _journal("meta", True, "Webhook manzili tasdiqlandi")
            return HttpResponse(request.GET.get("hub.challenge", ""), content_type="text/plain")
        return HttpResponse("forbidden", status=403)
    secret = (cfg.meta_app_secret or "").strip()
    signature = request.headers.get("X-Hub-Signature-256", "")
    good = "sha256=" + hmac.new(secret.encode(), request.body, hashlib.sha256).hexdigest()
    if not secret or not constant_time_compare(signature, good):
        _journal("meta", False, "Imzo noto'g'ri yoki App Secret kiritilmagan")
        return HttpResponse("bad signature", status=403)
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except ValueError:
        return HttpResponse("bad json", status=400)
    ids = [str(ch["value"]["leadgen_id"]) for e in payload.get("entry", []) for ch in e.get("changes", [])
           if ch.get("field") == "leadgen" and (ch.get("value") or {}).get("leadgen_id")]
    if ids and not cfg.meta_page_token:
        _journal("meta", False, "Page Access Token kiritilmagan")
    elif ids:
        # Meta tez javob kutadi, shuning uchun Graph API so'rovi alohida oqimda bajariladi.
        threading.Thread(target=_process_many, args=(ids, cfg.meta_page_token.strip()), daemon=True).start()
    return HttpResponse("EVENT_RECEIVED")
