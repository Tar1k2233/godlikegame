import re


def normalize_ua_phone(raw: str) -> str | None:
    """Приводить український номер до +380XXXXXXXXX. Повертає None для неправильного номера."""
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 12 and digits.startswith("380"):
        full = digits
    elif len(digits) == 10 and digits.startswith("0"):
        full = "38" + digits
    elif len(digits) == 9:
        full = "380" + digits
    else:
        return None
    return "+" + full
