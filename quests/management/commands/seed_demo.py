"""Тестові дані, щоб подивитися, як виглядає сайт.

    python manage.py seed_demo          # створити (попередні демо-дані перезаписуються)
    python manage.py seed_demo --clear  # лише видалити демо-дані

Демо-діти мають номери +380000000001 ... +380000000003 і PIN 1111, тож їх легко відрізнити від справжніх.
"""

import random
from io import BytesIO

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from PIL import Image, ImageDraw

from quests.models import Quest, Submission, SubmissionPhoto, Task, User

PHOTO, TEXT, ANY, AUTO = Task.PROOF_PHOTO, Task.PROOF_TEXT, Task.PROOF_ANY, Task.PROOF_AUTO

QUESTS = [
    (
        "Зимові пригоди ❄️",
        "Вийди надвір і знайди зиму! Чотири завдання на свіжому повітрі.",
        [
            ("Зліпи сніговика", "Зліпи сніговика (можна з друзями чи батьками) і сфотографуйся поруч із ним.", PHOTO, "snowman"),
            ("Знайди сліди на снігу", "Знайди сліди тварин або птахів на снігу. Сфотографуй і напиши, чиї вони, на твою думку.", ANY, "tracks"),
            ("Зроби годівничку для птахів", "Зроби годівничку з пакета з-під соку чи пляшки, повісь і насип насіння. Надішли фото.", PHOTO, "feeder"),
            ("Намалюй зимовий малюнок", "Намалюй, яка зима за твоїм вікном. Фарби, олівці, що завгодно!", PHOTO, "drawing"),
            ("Відгадай загадку", "Білий, а не цукор,\nніг немає, а йде.\nЩо це?", AUTO, None, "сніг\nсніжок"),
        ],
        ("Чашка какао з маршмелоу", "Велика чашка гарячого какао з маршмелоу і печивом 🍪", "cocoa"),
    ),
    (
        "Добрі справи 💛",
        "Зроби когось щасливим. Чотири справи для родини, виконуй у будь-якому порядку.",
        [
            ("Допоможи приготувати вечерю", "Допоможи мамі чи татові з вечерею: поміняй овочі, накрий на стіл. Фото або розповідь.", ANY, "dinner"),
            ("Прибери свою кімнату", "Наведи лад у кімнаті: іграшки на місці, ліжко застелене. Фото «після».", PHOTO, "room"),
            ("Напиши лист бабусі чи дідусеві", "Напиши або намалюй лист бабусі чи дідусеві й передай його. Надішли фото листа або його текст.", ANY, "letter"),
            ("Зроби новорічну прикрасу", "Зроби прикрасу на ялинку своїми руками: сніжинку, ангелика, гірлянду з паперу.", PHOTO, "ornament"),
        ],
        ("Похід у кіно", "Підеш у кіно на мультфільм, який сам(а) обереш 🎬", "ticket"),
    ),
    (
        "Сильний і розумний 💪",
        "Рух і книжки. Завдання для тіла й голови.",
        [
            ("Пройди 5000 кроків", "Пройди за день 5000 кроків і надішли скриншот крокоміра з телефону чи годинника.", PHOTO, "steps"),
            ("Тиждень зарядки", "Роби зарядку 7 днів поспіль. Надішли фото таблички з позначками або напиши, які вправи робив.", ANY, "exercise"),
            ("Прочитай книгу", "Прочитай книжку і коротко напиши: як вона називається і що тобі найбільше сподобалося.", TEXT, None),
            ("Вивчи вірш", "Вивчи напам'ять зимовий вірш і розкажи його батькам. Напиши назву й автора.", TEXT, None),
        ],
        ("Нова книжка", "Нова книжка на твій вибір у книгарні 📚", "book"),
    ),
]

DEMO_PIN = "1111"  # PIN демо-дітей

DEMO_PHONES = {
    "Оля": "+380000000001",
    "Петрик": "+380000000002",
    "Софійка": "+380000000003",
}

# (дитина, № квесту, № завдання, статус, текст, коментар адміна, днів тому)
SUBMISSIONS = [
    # Оля: зимовий квест на 3-му кроці (чекає перевірки), добрі справи почала.
    ("Оля", 0, 0, "approved", "", "Чудовий сніговик! ⛄", 5),
    ("Оля", 0, 1, "approved", "Думаю, це сліди зайця, бо вони парні й великі.", "Так, схоже на зайця 🐇", 4),
    ("Оля", 0, 2, "pending", "", "", 0),
    ("Оля", 1, 0, "approved", "Я мила овочі й накривала на стіл.", "Молодець!", 3),
    # Петрик: сніговика повернули, переробляє; у спорті другий крок чекає перевірки.
    ("Петрик", 0, 0, "rejected", "", "На фото не видно сніговика, сфотографуй, будь ласка, ще раз 🙂", 2),
    ("Петрик", 2, 0, "approved", "", "", 3),
    ("Петрик", 2, 1, "pending", "Понеділок-неділя: присідання 20 раз, віджимання 10, стрибки 30.", "", 0),
    # Софійка: зимовий квест пройдено повністю, у двох інших чекає перевірки.
    ("Софійка", 0, 0, "approved", "", "", 7),
    ("Софійка", 0, 1, "approved", "Це сліди пташки, маленькі й з трьома пальчиками.", "", 6),
    ("Софійка", 0, 2, "approved", "", "Птахи будуть вдячні!", 5),
    ("Софійка", 0, 3, "approved", "", "Дуже гарно!", 4),
    ("Софійка", 0, 4, "approved", "сніг", "", 4),
    ("Софійка", 1, 0, "pending", "Я різала салат і сама зробила чай для всіх.", "", 0),
    ("Софійка", 2, 0, "pending", "", "", 0),
]


def demo_image(kind: str, seed: int) -> ContentFile:
    """Проста намальована картинка замість справжнього фото."""
    rnd = random.Random(seed)
    w, h = 1200, 900
    img = Image.new("RGB", (w, h), "#dbeafe")
    d = ImageDraw.Draw(img)
    if kind == "snowman":
        d.rectangle([0, 620, w, h], fill="white")
        for cx, cy, r in [(600, 640, 170), (600, 410, 120), (600, 240, 85)]:
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill="white", outline="#94a3b8", width=4)
        d.ellipse([565, 215, 585, 235], fill="black")
        d.ellipse([615, 215, 635, 235], fill="black")
        d.polygon([(600, 250), (600, 270), (680, 262)], fill="#f97316")
        d.rectangle([540, 120, 660, 160], fill="#1e293b")
        d.rectangle([570, 40, 630, 160], fill="#1e293b")
    elif kind == "tracks":
        img.paste("white", [0, 0, w, h])
        for i in range(8):
            x, y = 150 + i * 120, 750 - i * 80
            d.ellipse([x, y, x + 40, y + 70], fill="#cbd5e1")
            d.ellipse([x + 50, y - 20, x + 90, y + 50], fill="#cbd5e1")
    elif kind == "feeder":
        d.rectangle([590, 0, 610, 300], fill="#78350f")
        d.rectangle([450, 300, 750, 600], fill="#f59e0b", outline="#78350f", width=8)
        d.rectangle([520, 380, 680, 520], fill="#1e293b")
        d.rectangle([420, 600, 780, 630], fill="#78350f")
        d.ellipse([700, 520, 780, 590], fill="#dc2626")
    elif kind == "cocoa":
        img.paste("#7c2d12", [0, 0, w, h])
        d.rounded_rectangle([380, 300, 780, 760], 40, fill="#dc2626")
        d.ellipse([740, 420, 900, 620], outline="#dc2626", width=40)
        d.ellipse([400, 260, 760, 360], fill="#78350f")
        for x in (470, 560, 650):
            d.rounded_rectangle([x, 250, x + 70, 310], 14, fill="white")
    elif kind == "ticket":
        img.paste("#1e3a8a", [0, 0, w, h])
        d.rounded_rectangle([200, 300, 1000, 600], 30, fill="#fbbf24")
        for y in range(320, 600, 40):
            d.ellipse([585, y, 615, y + 20], fill="#1e3a8a")
        d.regular_polygon((400, 450, 80), 5, fill="#dc2626")
    elif kind == "book":
        img.paste("#14532d", [0, 0, w, h])
        d.rectangle([330, 200, 870, 720], fill="#b91c1c")
        d.rectangle([350, 220, 850, 700], outline="#fbbf24", width=8)
        d.regular_polygon((600, 460, 110), 5, fill="#fbbf24")
    elif kind == "steps":
        img.paste("#0f172a", [0, 0, w, h])
        d.ellipse([400, 250, 800, 650], outline="#22c55e", width=40)
        d.rectangle([450, 720, 750, 760], fill="#22c55e")
    else:
        img.paste(rnd.choice(["#fef3c7", "#fce7f3", "#dcfce7", "#ede9fe"]), [0, 0, w, h])
        for _ in range(14):
            x, y, r = rnd.randint(0, w), rnd.randint(0, h), rnd.randint(30, 120)
            d.ellipse([x - r, y - r, x + r, y + r], fill=rnd.choice(["#f97316", "#3b82f6", "#22c55e", "#eab308", "#ec4899"]))
    buf = BytesIO()
    img.save(buf, "JPEG", quality=80)
    return ContentFile(buf.getvalue(), name="demo.jpg")


class Command(BaseCommand):
    help = "Створює тестові квести, дітей і здачі, щоб подивитися, як виглядає сайт"

    def add_arguments(self, parser):
        parser.add_argument("--clear", action="store_true", help="лише видалити демо-дані")

    def clear(self):
        for sub in SubmissionPhoto.objects.filter(submission__child__phone__in=DEMO_PHONES.values()):
            sub.delete()  # видаляє і файл фото
        User.objects.filter(phone__in=DEMO_PHONES.values()).delete()
        for q in Quest.objects.filter(title__in=[q[0] for q in QUESTS]):
            if q.reward_image:
                q.reward_image.delete(save=False)
            q.delete()

    @transaction.atomic
    def handle(self, clear, **opts):
        self.clear()
        if clear:
            self.stdout.write(self.style.SUCCESS("Демо-дані видалено"))
            return

        quests = []
        for order, (title, desc, tasks, (r_title, r_desc, r_kind)) in enumerate(QUESTS):
            q = Quest.objects.create(
                title=title, description=desc, is_published=True, order=order, reward_title=r_title,
                reward_description=r_desc,
                sequential=(order != 1),  # «Добрі справи»: усі завдання відкриті одразу
            )
            q.reward_image.save(f"demo-{r_kind}.jpg", demo_image(r_kind, order), save=True)
            created = [
                Task.objects.create(
                    quest=q, position=i, title=t, description=dsc, proof_type=pt,
                    answers=answers[0] if answers else "",
                )
                for i, (t, dsc, pt, _, *answers) in enumerate(tasks, start=1)
            ]
            quests.append((q, created, [x[3] for x in tasks]))

        kids = {name: User.objects.create_user(phone, password=DEMO_PIN, name=name) for name, phone in DEMO_PHONES.items()}

        now = timezone.now()
        for n, (kid, qi, ti, status, text, comment, days_ago) in enumerate(SUBMISSIONS):
            _, tasks, kinds = quests[qi]
            task = tasks[ti]
            sub = Submission.objects.create(task=task, child=kids[kid], text=text, status=status, admin_comment=comment)
            when = now - timezone.timedelta(days=days_ago, hours=n)
            Submission.objects.filter(pk=sub.pk).update(
                created_at=when, reviewed_at=None if status == "pending" else when + timezone.timedelta(hours=2)
            )
            if task.allows_photo and kinds[ti] and not (task.proof_type == ANY and text):
                p = SubmissionPhoto(submission=sub)
                p.image.save("demo.jpg", demo_image(kinds[ti], n), save=True)

        pending = Submission.objects.filter(status="pending").count()
        self.stdout.write(self.style.SUCCESS(
            f"Готово: {len(QUESTS)} квести, {sum(len(q[2]) for q in QUESTS)} завдань, "
            f"{len(kids)} дітей, {len(SUBMISSIONS)} здач ({pending} на перевірці)."
        ))
