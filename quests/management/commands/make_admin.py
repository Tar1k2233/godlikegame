from django.core.management.base import BaseCommand, CommandError

from quests.models import User
from quests.phone import normalize_ua_phone
from quests.pin import valid_pin


class Command(BaseCommand):
    help = "Робить користувача з цим номером адміном. Приклад: make_admin 0671234567 --name Тарас --pin 4827"

    def add_arguments(self, parser):
        parser.add_argument("phone")
        parser.add_argument("--name", default="")
        parser.add_argument("--pin", default="", help="PIN з 4 цифр для входу (рекомендовано)")

    def handle(self, phone, name, pin, **opts):
        normalized = normalize_ua_phone(phone)
        if not normalized:
            raise CommandError("Неправильний номер")
        if pin and not valid_pin(pin):
            raise CommandError("PIN має складатися з 4 цифр")
        user, created = User.objects.get_or_create(phone=normalized)
        user.is_staff = True
        user.is_superuser = True
        if name:
            user.name = name
        if pin:
            user.set_password(pin)
        user.save()
        self.stdout.write(self.style.SUCCESS(f"{'Створено' if created else 'Оновлено'} адміна {normalized}"))
        if not user.has_usable_password():
            self.stdout.write(self.style.WARNING(
                "PIN ще не задано: той, хто першим увійде з цим номером, сам його придумає. "
                "Краще одразу задай --pin."
            ))
