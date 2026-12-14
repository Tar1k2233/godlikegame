"""Імпорт квестів з архіву, створеного export_quests.

    python manage.py import_quests /tmp/quests-export.zip --dry-run   # лише показати, що буде
    python manage.py import_quests /tmp/quests-export.zip             # імпортувати

Квест, назва якого вже є в базі, пропускається (нічого не перезаписується).
"""

import json
import zipfile
from pathlib import PurePosixPath

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from quests.models import Quest, Task

from .export_quests import FIELDS_QUEST, FIELDS_TASK


class Command(BaseCommand):
    help = "Імпортує квести з zip-архіву export_quests (існуючі за назвою пропускає)"

    def add_arguments(self, parser):
        parser.add_argument("archive")
        parser.add_argument("--dry-run", action="store_true", help="нічого не змінювати, лише показати")

    def handle(self, archive, dry_run, **opts):
        try:
            zf = zipfile.ZipFile(archive)
            payload = json.loads(zf.read("quests.json"))
        except (OSError, KeyError, zipfile.BadZipFile, ValueError) as e:
            raise CommandError(f"Не вдалося прочитати архів: {e}")

        existing = set(Quest.objects.values_list("title", flat=True))
        created = skipped = 0
        with transaction.atomic():
            for item in payload.get("quests", []):
                title = item["title"]
                if title in existing:
                    skipped += 1
                    self.stdout.write(self.style.WARNING(f"  ↷ «{title}» уже є, пропускаю"))
                    continue
                created += 1
                self.stdout.write(f"  + «{title}» ({len(item.get('tasks', []))} завд.)")
                if dry_run:
                    continue
                q = Quest.objects.create(**{f: item[f] for f in FIELDS_QUEST if f in item})
                for t in item.get("tasks", []):
                    Task.objects.create(quest=q, **{f: t[f] for f in FIELDS_TASK if f in t})
                img = item.get("reward_image")
                if img:
                    q.reward_image.save(PurePosixPath(img).name, ContentFile(zf.read(img)), save=True)
                existing.add(title)
        verb = "Буде імпортовано" if dry_run else "Імпортовано"
        self.stdout.write(self.style.SUCCESS(f"{verb}: {created}, пропущено (вже є): {skipped}"))
