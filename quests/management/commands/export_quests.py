"""Експорт квестів, завдань і нагород (з фото) в один zip-архів, щоб перенести на інший сервер.

    python manage.py export_quests --output /tmp/quests-export.zip

Діти, здачі й фото дітей НЕ експортуються.
"""

import json
import zipfile
from pathlib import PurePosixPath

from django.core.management.base import BaseCommand

from quests.models import Quest

FIELDS_QUEST = ["title", "description", "is_published", "sequential", "order", "reward_title", "reward_description"]
FIELDS_TASK = ["position", "title", "description", "proof_type", "answers"]


class Command(BaseCommand):
    help = "Експортує квести, завдання і нагороди з фото в zip-архів"

    def add_arguments(self, parser):
        parser.add_argument("--output", default="/tmp/quests-export.zip")

    def handle(self, output, **opts):
        data = []
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as zf:
            for q in Quest.objects.prefetch_related("tasks"):
                item = {f: getattr(q, f) for f in FIELDS_QUEST}
                item["tasks"] = [{f: getattr(t, f) for f in FIELDS_TASK} for t in q.tasks.order_by("position", "id")]
                item["reward_image"] = None
                if q.reward_image:
                    try:
                        with q.reward_image.open("rb") as fh:
                            arcname = f"rewards/{q.pk}-{PurePosixPath(q.reward_image.name).name}"
                            zf.writestr(arcname, fh.read())
                            item["reward_image"] = arcname
                    except FileNotFoundError:
                        self.stderr.write(f"Фото нагороди для «{q.title}» не знайдено, пропускаю фото.")
                data.append(item)
                self.stdout.write(f"  • {q.title} ({len(item['tasks'])} завд.)")
            zf.writestr("quests.json", json.dumps({"version": 1, "quests": data}, ensure_ascii=False, indent=2))
        self.stdout.write(self.style.SUCCESS(f"Експортовано квестів: {len(data)} → {output}"))
