"""Надсилання й перевірка SMS-кодів.

SMS_BACKEND=console: код генерується тут і друкується в лог (для тестів без витрат).
SMS_BACKEND=twilio: код генерує й перевіряє Twilio Verify (він сам обмежує спроби).
"""

import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.utils import timezone

from .models import PhoneCode

log = logging.getLogger(__name__)


class SmsError(Exception):
    """Помилка з текстом, який можна показати користувачу."""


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


def _twilio_verify():
    from twilio.rest import Client

    client = Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)
    return client.verify.v2.services(settings.TWILIO_VERIFY_SERVICE_SID)


def send_code(phone: str, ip: str | None = None) -> None:
    _check_rate_limits(phone, ip)
    if settings.SMS_BACKEND == "twilio":
        try:
            _twilio_verify().verifications.create(to=phone, channel="sms", locale="uk")
        except Exception:
            log.exception("Twilio send failed for %s", phone[:-4] + "****")
            raise SmsError("Не вдалося надіслати SMS. Спробуй трохи пізніше.")
        PhoneCode.objects.create(phone=phone, ip=ip)
    else:
        code = f"{secrets.randbelow(10 ** settings.OTP_LENGTH):0{settings.OTP_LENGTH}d}"
        PhoneCode.objects.create(phone=phone, ip=ip, code_hash=make_password(code))
        log.warning("SMS-КОД (тестовий режим) для %s: %s", phone, code)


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
        try:
            ok = _twilio_verify().verification_checks.create(to=phone, code=code).status == "approved"
        except Exception:
            log.exception("Twilio check failed")
            ok = False
    else:
        ok = check_password(code, entry.code_hash)

    if ok:
        entry.used = True
        entry.save(update_fields=["used"])
    return ok
