import re
import shutil
from datetime import timedelta
import tempfile
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from .models import LoginAttempt, Quest, Submission, Task, User
from .phone import normalize_ua_phone

TMP_MEDIA = tempfile.mkdtemp()


def jpeg(name="p.jpg"):
    buf = BytesIO()
    Image.new("RGB", (3000, 2000), "white").save(buf, "JPEG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/jpeg")


class PhoneTests(TestCase):
    def test_normalize(self):
        self.assertEqual(normalize_ua_phone("067 123 45 67"), "+380671234567")
        self.assertEqual(normalize_ua_phone("+38 (067) 123-45-67"), "+380671234567")
        self.assertIsNone(normalize_ua_phone("12345"))


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class QuestFlowTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP_MEDIA, ignore_errors=True)

    def setUp(self):
        self.child = User.objects.create_user("+380670000001", name="Оля")
        self.other = User.objects.create_user("+380670000002", name="Петро")
        self.admin = User.objects.create_user("+380670000009", name="Тарас", is_staff=True)
        self.quest = Quest.objects.create(title="Зима", is_published=True)
        self.t1 = Task.objects.create(quest=self.quest, position=1, title="Сніговик")
        self.t2 = Task.objects.create(quest=self.quest, position=2, title="Книга", proof_type=Task.PROOF_TEXT)
        self.client.force_login(self.child)

    def test_second_task_locked_until_first_approved(self):
        r = self.client.get(reverse("task_detail", args=[self.t2.pk]))
        self.assertRedirects(r, reverse("quest_detail", args=[self.quest.pk]))
        r = self.client.post(reverse("task_detail", args=[self.t2.pk]), {"text": "прочитав"})
        self.assertEqual(Submission.objects.count(), 0)

        r = self.client.post(reverse("task_detail", args=[self.t1.pk]), {"photos": [jpeg(), jpeg()]})
        self.assertRedirects(r, reverse("quest_detail", args=[self.quest.pk]))
        sub = Submission.objects.get()
        self.assertEqual(sub.photos.count(), 2)
        with Image.open(sub.photos.first().image.path) as img:
            self.assertLessEqual(max(img.size), 1600)

        # Ще заблоковано, поки на перевірці; повторно здати не можна.
        self.client.post(reverse("task_detail", args=[self.t1.pk]), {"photos": [jpeg()]})
        self.assertEqual(Submission.objects.count(), 1)
        self.assertRedirects(
            self.client.get(reverse("task_detail", args=[self.t2.pk])), reverse("quest_detail", args=[self.quest.pk])
        )

        # Адмін приймає, відкривається друге завдання.
        self.client.force_login(self.admin)
        self.client.post(reverse("review_decide", args=[sub.pk]), {"decision": "approved"})
        sub.refresh_from_db()
        self.assertEqual(sub.status, "approved")

        self.client.force_login(self.child)
        self.assertEqual(self.client.get(reverse("task_detail", args=[self.t2.pk])).status_code, 200)
        self.client.post(reverse("task_detail", args=[self.t2.pk]), {"text": "Прочитав «Котигорошко»"})
        self.assertEqual(Submission.objects.filter(task=self.t2).count(), 1)

    def test_reject_requires_comment_and_allows_resubmit(self):
        self.client.post(reverse("task_detail", args=[self.t1.pk]), {"photos": [jpeg()]})
        sub = Submission.objects.get()
        self.client.force_login(self.admin)
        self.client.post(reverse("review_decide", args=[sub.pk]), {"decision": "rejected"})
        sub.refresh_from_db()
        self.assertEqual(sub.status, "pending")
        self.client.post(reverse("review_decide", args=[sub.pk]), {"decision": "rejected", "comment": "Не видно сніговика"})
        sub.refresh_from_db()
        self.assertEqual(sub.status, "rejected")

        self.client.force_login(self.child)
        r = self.client.get(reverse("task_detail", args=[self.t1.pk]))
        self.assertContains(r, "Не видно сніговика")
        self.client.post(reverse("task_detail", args=[self.t1.pk]), {"photos": [jpeg()]})
        self.assertEqual(Submission.objects.filter(status="pending").count(), 1)

    def test_photo_required_and_fake_image_rejected(self):
        r = self.client.post(reverse("task_detail", args=[self.t1.pk]), {})
        self.assertContains(r, "хоча б одне фото")
        fake = SimpleUploadedFile("x.jpg", b"not an image", content_type="image/jpeg")
        r = self.client.post(reverse("task_detail", args=[self.t1.pk]), {"photos": [fake]})
        self.assertContains(r, "не схожий на фото")
        self.assertEqual(Submission.objects.count(), 0)

    def test_photos_private(self):
        self.client.post(reverse("task_detail", args=[self.t1.pk]), {"photos": [jpeg()]})
        url = reverse("protected_media", args=[Submission.objects.get().photos.first().image.name])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)

    def test_child_cannot_review(self):
        self.client.post(reverse("task_detail", args=[self.t1.pk]), {"photos": [jpeg()]})
        sub = Submission.objects.get()
        self.client.post(reverse("review_decide", args=[sub.pk]), {"decision": "approved"})
        sub.refresh_from_db()
        self.assertEqual(sub.status, "pending")
        self.assertNotEqual(self.client.get(reverse("review")).status_code, 200)

    def test_unpublished_quest_hidden(self):
        self.quest.is_published = False
        self.quest.save()
        self.assertEqual(self.client.get(reverse("quest_detail", args=[self.quest.pk])).status_code, 404)
        self.assertNotContains(self.client.get(reverse("quest_list")), "Зима")

    def test_admin_pages_render(self):
        self.client.post(reverse("task_detail", args=[self.t1.pk]), {"photos": [jpeg()]})
        admin = User.objects.create_superuser("+380670000010", "x")
        self.client.force_login(admin)
        for name in ["admin:quests_quest_changelist", "admin:quests_user_changelist", "admin:quests_submission_changelist", "review"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        self.assertEqual(self.client.get(reverse("admin:quests_quest_change", args=[self.quest.pk])).status_code, 200)
        sub = Submission.objects.get()
        self.assertEqual(self.client.get(reverse("admin:quests_submission_change", args=[sub.pk])).status_code, 200)


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class SocialTests(TestCase):
    def setUp(self):
        self.q = Quest.objects.create(title="Зима", is_published=True)
        self.t1 = Task.objects.create(quest=self.q, position=1, title="A")
        self.t2 = Task.objects.create(quest=self.q, position=2, title="B")
        self.ola = User.objects.create_user("+380670000001", name="Оля")
        self.petro = User.objects.create_user("+380670000002", name="Петро")
        self.idle = User.objects.create_user("+380670000003", name="Іра")
        self.admin = User.objects.create_user("+380670000009", name="Тарас", is_staff=True)
        for t in (self.t1, self.t2):
            Submission.objects.create(task=t, child=self.ola, status="approved")
        Submission.objects.create(task=self.t1, child=self.petro, status="pending")

    def test_participants_shown_on_quest(self):
        self.client.force_login(self.idle)
        r = self.client.get(reverse("quest_detail", args=[self.q.pk]))
        self.assertContains(r, "Хто проходить")
        self.assertContains(r, "Оля")
        self.assertContains(r, "Петро")
        self.assertNotContains(r, "+38067")  # телефони інших дітей не показуємо
        r = self.client.get(reverse("quest_list"))
        self.assertContains(r, "Проходять")

    def test_rating_order(self):
        from .progress import rating

        rows = rating()
        self.assertEqual([r.name for r in rows], ["Оля", "Іра", "Петро"])
        self.assertEqual((rows[0].stars, rows[0].trophies, rows[0].place), (2, 1, 1))
        self.assertEqual(rows[1].place, rows[2].place)  # нічия
        self.assertNotIn("Тарас", [r.name for r in rows])
        self.client.force_login(self.petro)
        r = self.client.get(reverse("rating"))
        self.assertContains(r, "🥇")
        self.assertContains(r, "(ти)")


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class AutoCheckAndRewardTests(TestCase):
    def setUp(self):
        self.q = Quest.objects.create(title="Загадки", is_published=True, reward_title="Какао")
        self.q.reward_image.save("r.jpg", jpeg(), save=True)
        self.t1 = Task.objects.create(quest=self.q, position=1, title="Загадка", proof_type=Task.PROOF_AUTO, answers="Сніг\nсніжок")
        self.t2 = Task.objects.create(quest=self.q, position=2, title="Друга", proof_type=Task.PROOF_AUTO, answers="ялинка")
        self.kid = User.objects.create_user("+380670000001", name="Оля")
        self.client.force_login(self.kid)

    def test_normalize(self):
        from .models import normalize_answer
        self.assertTrue(self.t1.check_answer("  СНІГ! "))
        self.assertTrue(self.t1.check_answer("сні жок"))
        self.assertFalse(self.t1.check_answer("дощ"))
        self.assertFalse(self.t1.check_answer(""))
        self.assertEqual(normalize_answer("М’ята"), normalize_answer("мʼята"))

    def test_wrong_then_right_unlocks_next_and_reward(self):
        r = self.client.post(reverse("task_detail", args=[self.t1.pk]), {"text": "дощ"})
        self.assertContains(r, "не те слово")
        self.assertEqual(Submission.objects.count(), 0)
        # друге ще закрите
        self.assertEqual(self.client.get(reverse("task_detail", args=[self.t2.pk])).status_code, 302)

        self.client.post(reverse("task_detail", args=[self.t1.pk]), {"text": "Сніг"})
        self.assertEqual(Submission.objects.get().status, "approved")
        self.assertEqual(self.client.get(reverse("task_detail", args=[self.t2.pk])).status_code, 200)

        r = self.client.get(reverse("rewards"))
        self.assertContains(r, "Какао")
        self.assertContains(r, "locked-reward")

        r = self.client.post(reverse("task_detail", args=[self.t2.pk]), {"text": "Ялинка"}, follow=True)
        self.assertContains(r, "Квест «Загадки» пройдено")
        self.assertContains(r, "Твоя нагорода")
        r = self.client.get(reverse("rewards"))
        self.assertContains(r, "Отримано")

    def test_reward_image_visible_to_logged_in(self):
        url = reverse("protected_media", args=[self.q.reward_image.name])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 200)  # нагороди видно і гостям
        self.q.is_published = False
        self.q.save()
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_auto_requires_answers(self):
        from django.core.exceptions import ValidationError
        t = Task(quest=self.q, position=3, title="x", proof_type=Task.PROOF_AUTO)
        with self.assertRaises(ValidationError):
            t.full_clean()


class OpenQuestTests(TestCase):
    def test_all_tasks_open_when_not_sequential(self):
        q = Quest.objects.create(title="Вільний", is_published=True, sequential=False)
        t1 = Task.objects.create(quest=q, position=1, title="A", proof_type=Task.PROOF_TEXT)
        t2 = Task.objects.create(quest=q, position=2, title="B", proof_type=Task.PROOF_TEXT)
        kid = User.objects.create_user("+380670000001", name="Оля")
        self.client.force_login(kid)
        self.assertEqual(self.client.get(reverse("task_detail", args=[t2.pk])).status_code, 200)
        self.client.post(reverse("task_detail", args=[t2.pk]), {"text": "готово"})
        self.assertEqual(Submission.objects.filter(task=t2).count(), 1)
        q.sequential = True
        q.save()
        self.assertEqual(self.client.get(reverse("task_detail", args=[t2.pk])).status_code, 200)  # уже здане
        self.assertEqual(self.client.get(reverse("task_detail", args=[t1.pk])).status_code, 200)


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class GuestTests(TestCase):
    def setUp(self):
        self.q = Quest.objects.create(title="Зима", description="Опис", is_published=True, reward_title="Какао")
        self.t1 = Task.objects.create(quest=self.q, position=1, title="Сніговик")
        Quest.objects.create(title="Чернетка", is_published=False)
        self.kid = User.objects.create_user("+380670000001", name="Оля")
        Submission.objects.create(task=self.t1, child=self.kid, status="pending")

    def test_guest_sees_public_quests_without_children_data(self):
        r = self.client.get(reverse("home"))
        self.assertContains(r, "Зима")
        self.assertContains(r, "Какао")
        self.assertContains(r, "Взяти участь")
        self.assertContains(r, "Уже проходять: 1")
        self.assertNotContains(r, "Оля")
        self.assertNotContains(r, "Чернетка")
        r = self.client.get(reverse("quest_detail", args=[self.q.pk]))
        self.assertContains(r, "Сніговик")
        self.assertContains(r, f"/login/?next=/quests/{self.q.pk}/")
        self.assertNotContains(r, "Оля")
        # здавати завдання гість не може
        self.assertEqual(self.client.get(reverse("task_detail", args=[self.t1.pk])).status_code, 302)

    def test_login_returns_to_quest(self):
        nxt = reverse("quest_detail", args=[self.q.pk])
        self.client.get(reverse("login") + "?next=" + nxt)
        self.client.post(reverse("login"), {"phone": "0671234567"})
        r = self.client.post(reverse("login_pin"), {"name": "Петро", "pin": "4821", "pin2": "4821"})
        self.assertRedirects(r, nxt, fetch_redirect_response=False)

    def test_external_next_ignored(self):
        self.client.get(reverse("login") + "?next=https://evil.example.com/")
        self.assertNotIn("login_next", self.client.session)


class PinLoginTests(TestCase):
    def start(self, phone="0671234567"):
        r = self.client.post(reverse("login"), {"phone": phone})
        self.assertRedirects(r, reverse("login_pin"))

    def test_signup_then_login(self):
        self.start()
        r = self.client.get(reverse("login_pin"))
        self.assertContains(r, "Придумай PIN")
        r = self.client.post(reverse("login_pin"), {"name": "Оля", "pin": "12", "pin2": "12"})
        self.assertContains(r, "4 цифр")
        r = self.client.post(reverse("login_pin"), {"name": "Оля", "pin": "4821", "pin2": "4822"})
        self.assertContains(r, "не збігаються")
        r = self.client.post(reverse("login_pin"), {"name": "Оля", "pin": "4821", "pin2": "4821"})
        self.assertRedirects(r, reverse("home"), fetch_redirect_response=False)
        user = User.objects.get(phone="+380671234567")
        self.assertEqual(user.name, "Оля")
        self.assertNotEqual(user.password, "4821")
        self.assertTrue(user.password.startswith("pbkdf2_"))  # зберігається лише хеш

        self.client.logout()
        self.start()
        self.assertContains(self.client.get(reverse("login_pin")), "Твій PIN-код")
        r = self.client.post(reverse("login_pin"), {"pin": "0000"})
        self.assertContains(r, "Неправильний PIN")
        r = self.client.post(reverse("login_pin"), {"pin": "4821"})
        self.assertRedirects(r, reverse("home"), fetch_redirect_response=False)

    def test_lock_after_failures(self):
        User.objects.create_user("+380671234567", password="4821", name="Оля")
        self.start()
        for _ in range(5):
            self.client.post(reverse("login_pin"), {"pin": "0000"})
        r = self.client.post(reverse("login_pin"), {"pin": "4821"})  # навіть правильний PIN не пускає
        self.assertContains(r, "Забагато")
        self.assertNotIn("_auth_user_id", self.client.session)
        # через 15 хвилин можна знову
        LoginAttempt.objects.update(created_at=timezone.now() - timedelta(minutes=16))
        r = self.client.post(reverse("login_pin"), {"pin": "4821"})
        self.assertRedirects(r, reverse("home"), fetch_redirect_response=False)

    def test_ip_limit_across_numbers(self):
        for i in range(30):
            LoginAttempt.objects.create(phone=f"+3806700000{i:02d}", ip="127.0.0.1", success=False)
        User.objects.create_user("+380671234567", password="4821", name="Оля")
        self.start()
        r = self.client.post(reverse("login_pin"), {"pin": "4821"})
        self.assertContains(r, "Забагато")

    def test_admin_reset_pin(self):
        kid = User.objects.create_user("+380671234567", password="4821", name="Оля")
        admin = User.objects.create_superuser("+380670000009", "9999", name="Тарас")
        self.client.force_login(admin)
        self.client.post(reverse("admin:quests_user_changelist"), {"action": "reset_pin", "_selected_action": [kid.pk]})
        kid.refresh_from_db()
        self.assertFalse(kid.has_usable_password())
        self.client.logout()
        self.start()
        r = self.client.get(reverse("login_pin"))
        self.assertContains(r, "Придумай PIN")
        self.assertNotContains(r, "Як тебе звати")  # ім'я лишається
        r = self.client.post(reverse("login_pin"), {"pin": "5555", "pin2": "5555"})
        self.assertRedirects(r, reverse("home"), fetch_redirect_response=False)
        kid.refresh_from_db()
        self.assertTrue(kid.check_password("5555"))

    def test_admin_login_page_redirects_to_pin_login(self):
        r = self.client.get("/admin/login/?next=/admin/")
        self.assertRedirects(r, "/login/?next=/admin/", fetch_redirect_response=False)

    def test_pages_require_login(self):
        self.assertRedirects(self.client.get(reverse("rewards")), "/login/?next=/rewards/")


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class ExportImportTests(TestCase):
    def test_roundtrip_skips_existing(self):
        import os
        from django.core.management import call_command

        q = Quest.objects.create(title="Зима", is_published=True, sequential=False, reward_title="Какао")
        q.reward_image.save("r.jpg", jpeg(), save=True)
        Task.objects.create(quest=q, position=1, title="Загадка", proof_type=Task.PROOF_AUTO, answers="сніг")
        Task.objects.create(quest=q, position=2, title="Сніговик")
        Quest.objects.create(title="Друга")
        path = os.path.join(TMP_MEDIA, "export.zip")
        call_command("export_quests", output=path, stdout=open(os.devnull, "w"))

        Quest.objects.filter(title="Зима").delete()
        call_command("import_quests", path, dry_run=True, stdout=open(os.devnull, "w"))
        self.assertFalse(Quest.objects.filter(title="Зима").exists())

        call_command("import_quests", path, stdout=open(os.devnull, "w"))
        q2 = Quest.objects.get(title="Зима")
        self.assertFalse(q2.sequential)
        self.assertEqual(q2.reward_title, "Какао")
        self.assertTrue(q2.reward_image)
        self.assertEqual(list(q2.tasks.values_list("title", flat=True)), ["Загадка", "Сніговик"])
        self.assertTrue(q2.tasks.get(position=1).check_answer("Сніг"))
        self.assertEqual(Quest.objects.filter(title="Друга").count(), 1)  # не задубльовано
