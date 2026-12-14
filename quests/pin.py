"""Вхід за номером телефону і PIN з 4 цифр.

PIN зберігається лише як хеш (стандартний пароль Django, PBKDF2).
4 цифри — це лише 10 000 варіантів, тому спроби обмежені:
- після LOGIN_MAX_FAILS_PER_PHONE невдалих спроб номер блокується на LOGIN_LOCK_MINUTES;
- з однієї IP-адреси не більше LOGIN_MAX_FAILS_PER_IP_PER_HOUR невдалих спроб на годину.
"""

import re
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from .models import LoginAttempt


def valid_pin(pin: str) -> bool:
    return bool(re.fullmatch(rf"\d{{{settings.PIN_LENGTH}}}", pin or ""))


def lock_message(phone: str, ip: str | None) -> str | None:
    """Текст для користувача, якщо вхід зараз заблоковано, інакше None."""
    now = timezone.now()
    window_start = now - timedelta(minutes=settings.LOGIN_LOCK_MINUTES)
    last_success = (
        LoginAttempt.objects.filter(phone=phone, kind=LoginAttempt.LOGIN, success=True)
        .order_by("-created_at")
        .values_list("created_at", flat=True)
        .first()
    )
    since = max(window_start, last_success) if last_success else window_start
    fails = LoginAttempt.objects.filter(
        phone=phone, kind=LoginAttempt.LOGIN, success=False, created_at__gt=since
    ).count()
    if fails >= settings.LOGIN_MAX_FAILS_PER_PHONE:
        return (
            f"Забагато неправильних спроб. Спробуй через {settings.LOGIN_LOCK_MINUTES} хвилин "
            "або попроси дорослого скинути PIN."
        )
    if ip:
        ip_fails = LoginAttempt.objects.filter(
            ip=ip, kind=LoginAttempt.LOGIN, success=False, created_at__gte=now - timedelta(hours=1)
        ).count()
        if ip_fails >= settings.LOGIN_MAX_FAILS_PER_IP_PER_HOUR:
            return "Забагато неправильних спроб. Спробуй пізніше."
    return None


def signup_blocked(ip: str | None) -> bool:
    if not ip:
        return False
    hour_ago = timezone.now() - timedelta(hours=1)
    return (
        LoginAttempt.objects.filter(ip=ip, kind=LoginAttempt.SIGNUP, created_at__gte=hour_ago).count()
        >= settings.LOGIN_MAX_SIGNUPS_PER_IP_PER_HOUR
    )


def record(phone: str, ip: str | None, success: bool, kind: str = LoginAttempt.LOGIN) -> None:
    LoginAttempt.objects.create(phone=phone, ip=ip, success=success, kind=kind)
