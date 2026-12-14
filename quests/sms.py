"""Надсилання й перевірка SMS-кодів.

Код генерує й перевіряє наш сервер (у базі зберігається лише хеш коду).
SMS_BACKEND=console: код друкується в лог (для тестів без витрат).
SMS_BACKEND=turbosms: код надсилається через HTTP API TurboSMS (https://turbosms.ua/api.html).
SMS_BACKEND=twilio: код генерує, надсилає й перевіряє Twilio Verify
  (https://www.twilio.com/docs/verify/api); довжину коду (4) задають у налаштуваннях Verify Service.
"""

import base64
import urllib.parse

import json
import logging
import secrets
import urllib.error
import urllib.request
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.utils import timezone

from .models import PhoneCode

log = logging.getLogger(__name__)

TURBOSMS_URL = "https://api.turbosms.ua/message/send.json"
TWILIO_VERIFY_URL = "https://verify.twilio.com/v2/Services/{sid}/{action}"


class SmsError(Exception):
    """Помилка з текстом, який можна показати користувачу."""


def _mask(phone: str) -> str:
    return phone[:-4] + "****"


def _check_rate_limits(phone: str, ip: str | None):
    now = timezone.now()
    last = PhoneCode.objects.filter(phone=phone).order_by("-created_at").first()
    if last and (now - last.created_at).total_seconds() < settings.SMS_RESEND_SECONDS:
        raise SmsError("Код уже надіслано. Зачекай хвилинку перед повторною спробою.")
    hour_ago = now - timedelta(hours=1)
    if PhoneCode.objects.filter(phone=phone, created_at__gte=hour_ago).count() >= settings.SMS_MAX_PER_PHONE_PER_HOUR:
        raise SmsError("Забагато спроб. Спробуй пізніше.")
    if ip and PhoneCode.objects.filter(ip=ip, created_at__gte=hour_ago).count() >= settings.SMS_MAX_PER_IP_PER_HOUR:
        raise SmsError("Забагато спроб. Спробуй пізніше.")


def _send_turbosms(phone: str, text: str) -> None:
    if not settings.TURBOSMS_TOKEN or not settings.TURBOSMS_SENDER:
        log.error("TurboSMS: не задано TURBOSMS_TOKEN або TURBOSMS_SENDER у .env")
        raise SmsError("Не вдалося надіслати SMS. Спробуй трохи пізніше.")
    payload = {
        "recipients": [phone.lstrip("+")],
        "sms": {"sender": settings.TURBOSMS_SENDER, "text": text},
    }
    req = urllib.request.Request(
        TURBOSMS_URL,
        data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {settings.TURBOSMS_TOKEN}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.load(resp)
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        log.error("TurboSMS недоступний для %s: %s", _mask(phone), e)
        raise SmsError("Не вдалося надіслати SMS. Спробуй трохи пізніше.")

    results = data.get("response_result") or []
    ok = data.get("response_code") == 0 and results and all(r.get("response_code") == 0 for r in results)
    if not ok:
        log.error(
            "TurboSMS відхилив SMS для %s: %s %s %s",
            _mask(phone),
            data.get("response_code"),
            data.get("response_status"),
            [(r.get("response_code"), r.get("response_status")) for r in results],
        )
        raise SmsError("Не вдалося надіслати SMS. Перевір номер або спробуй пізніше.")


def _twilio(action: str, params: dict) -> dict | None:
    """Запит до Twilio Verify. Повертає JSON відповіді або None, якщо запит не вдався."""
    if not (settings.TWILIO_ACCOUNT_SID and settings.TWILIO_AUTH_TOKEN and settings.TWILIO_VERIFY_SERVICE_SID):
        log.error("Twilio: не задано TWILIO_ACCOUNT_SID / TWILIO_AUTH_TOKEN / TWILIO_VERIFY_SERVICE_SID у .env")
        return None
    auth = base64.b64encode(f"{settings.TWILIO_ACCOUNT_SID}:{settings.TWILIO_AUTH_TOKEN}".encode()).decode()
    req = urllib.request.Request(
        TWILIO_VERIFY_URL.format(sid=settings.TWILIO_VERIFY_SERVICE_SID, action=action),
        data=urllib.parse.urlencode(params).encode(),
        headers={"Authorization": f"Basic {auth}", "Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        try:
            detail = json.load(e)
        except ValueError:
            detail = {}
        # 404 при перевірці означає, що код уже використано або він застарів — це не помилка сервера.
        if not (action == "VerificationCheck" and e.code == 404):
            log.error("Twilio %s: HTTP %s %s %s", action, e.code, detail.get("code"), detail.get("message"))
        return None
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        log.error("Twilio %s недоступний: %s", action, e)
        return None


def send_code(phone: str, ip: str | None = None) -> None:
    _check_rate_limits(phone, ip)
    if settings.SMS_BACKEND == "twilio":
        data = _twilio("Verifications", {"To": phone, "Channel": "sms", "Locale": "uk"})
        if not data or data.get("status") != "pending":
            log.error("Twilio не надіслав код на %s: %s", _mask(phone), data and data.get("status"))
            raise SmsError("Не вдалося надіслати SMS. Перевір номер або спробуй пізніше.")
        PhoneCode.objects.create(phone=phone, ip=ip)
        return
    code = f"{secrets.randbelow(10 ** settings.OTP_LENGTH):0{settings.OTP_LENGTH}d}"
    if settings.SMS_BACKEND == "turbosms":
        _send_turbosms(phone, settings.SMS_TEXT.format(code=code))
    else:
        log.warning("SMS-КОД (тестовий режим) для %s: %s", phone, code)
    PhoneCode.objects.create(phone=phone, ip=ip, code_hash=make_password(code))


def verify_code(phone: str, code: str) -> bool:
    code = (code or "").strip()
    if not code.isdigit():
        return False
    entry = (
        PhoneCode.objects.filter(
            phone=phone,
            used=False,
            created_at__gte=timezone.now() - timedelta(seconds=settings.OTP_TTL_SECONDS),
        )
        .order_by("-created_at")
        .first()
    )
    if not entry or entry.attempts >= settings.OTP_MAX_ATTEMPTS:
        return False
    entry.attempts += 1
    entry.save(update_fields=["attempts"])
    if settings.SMS_BACKEND == "twilio":
        data = _twilio("VerificationCheck", {"To": phone, "Code": code})
        ok = bool(data) and data.get("status") == "approved"
    else:
        ok = bool(entry.code_hash) and check_password(code, entry.code_hash)
    if ok:
        entry.used = True
        entry.save(update_fields=["used"])
        return True
    return False
