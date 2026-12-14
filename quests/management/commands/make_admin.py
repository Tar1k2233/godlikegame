from django.core.management.base import BaseCommand, CommandError

from quests.models import User
from quests.phone import normalize_ua_phone


class Command(BaseCommand):
    help = "Робить користувача з цим номером адміном (створює, якщо ще не входив). Приклад: make_admin 0671234567"

    def add_arguments(self, parser):
        parser.add_argument("phone")
        parser.add_argument("--name", default="")

    def handle(self, phone, name, **opts):
        normalized = normalize_ua_phone(phone)
        if not normalized:
            raise CommandError("Неправильний номер")
        user, created = User.objects.get_or_create(phone=normalized)
        user.is_staff = True
        user.is_superuser = True
        if name:
            user.name = name
        user.save()
        self.stdout.write(self.style.SUCCESS(f"{'Створено' if created else 'Оновлено'} адміна {normalized}"))
