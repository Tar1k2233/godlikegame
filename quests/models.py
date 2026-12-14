import re
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.db.models import Q
from django.utils import timezone


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, phone, password=None, **extra):
        if not phone:
            raise ValueError("Потрібен номер телефону")
        user = self.model(phone=phone, **extra)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, phone, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        return self.create_user(phone, password, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    """Користувач входить за номером телефону. Дитина: is_staff=False. Адмін: is_staff=True."""

    phone = models.CharField("телефон", max_length=20, unique=True, help_text="Формат +380XXXXXXXXX")
    name = models.CharField("ім'я", max_length=50, blank=True)
    is_active = models.BooleanField("активний", default=True)
    is_staff = models.BooleanField("адмін", default=False)
    date_joined = models.DateTimeField("зареєстровано", default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "phone"
    REQUIRED_FIELDS: list[str] = []

    class Meta:
        verbose_name = "користувач"
        verbose_name_plural = "користувачі"

    def __str__(self):
        return f"{self.name or 'Без імені'} ({self.phone})"


class Quest(models.Model):
    title = models.CharField("назва", max_length=200)
    description = models.TextField("опис", blank=True)
    is_published = models.BooleanField("опубліковано", default=False, help_text="Діти бачать лише опубліковані квести")
    sequential = models.BooleanField(
        "завдання по черзі",
        default=True,
        help_text="Увімкнено: наступне завдання відкривається після прийняття попереднього. "
        "Вимкнено: усі завдання квесту відкриті одразу.",
    )
    order = models.PositiveIntegerField("порядок", default=0)
    reward_title = models.CharField(
        "нагорода", max_length=200, blank=True, help_text="Що дитина отримає, коли пройде квест. Напр. «Похід у кіно»"
    )
    reward_description = models.TextField("опис нагороди", blank=True)
    reward_image = models.ImageField("фото нагороди", upload_to="rewards/", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["order", "created_at"]
        verbose_name = "квест"
        verbose_name_plural = "квести"

    def __str__(self):
        return self.title

    @property
    def has_reward(self):
        return bool(self.reward_title or self.reward_image)


def normalize_answer(text: str) -> str:
    """Для автоперевірки: без регістру, пробілів, лапок і розділових знаків; різні апострофи однакові."""
    text = (text or "").casefold().replace("ё", "е")
    return re.sub(r"[\s'’ʼ`\".,!?;:«»„“”()\-–—]+", "", text)


class Task(models.Model):
    PROOF_PHOTO = "photo"
    PROOF_TEXT = "text"
    PROOF_ANY = "photo_or_text"
    PROOF_AUTO = "auto"
    PROOF_CHOICES = [
        (PROOF_PHOTO, "Фото"),
        (PROOF_TEXT, "Текст"),
        (PROOF_ANY, "Фото або текст"),
        (PROOF_AUTO, "Відповідь з автоперевіркою"),
    ]

    quest = models.ForeignKey(Quest, on_delete=models.CASCADE, related_name="tasks", verbose_name="квест")
    position = models.PositiveIntegerField("крок №", default=0)
    title = models.CharField("назва", max_length=200)
    description = models.TextField("що зробити", blank=True)
    proof_type = models.CharField("як здати", max_length=20, choices=PROOF_CHOICES, default=PROOF_PHOTO)
    answers = models.TextField(
        "правильні відповіді",
        blank=True,
        help_text="Лише для «Відповідь з автоперевіркою»: кожен допустимий варіант з нового рядка. "
        "Великі/малі літери, пробіли й розділові знаки не враховуються.",
    )

    class Meta:
        ordering = ["quest", "position", "id"]
        verbose_name = "завдання"
        verbose_name_plural = "завдання"

    def __str__(self):
        return f"{self.quest}: {self.position}. {self.title}"

    def clean(self):
        if self.proof_type == self.PROOF_AUTO and not self.answer_set():
            raise ValidationError({"answers": "Для автоперевірки впиши хоча б одну правильну відповідь."})

    @property
    def allows_photo(self):
        return self.proof_type in (self.PROOF_PHOTO, self.PROOF_ANY)

    @property
    def allows_text(self):
        return self.proof_type in (self.PROOF_TEXT, self.PROOF_ANY, self.PROOF_AUTO)

    @property
    def is_auto(self):
        return self.proof_type == self.PROOF_AUTO

    def answer_set(self) -> set[str]:
        return {n for line in self.answers.splitlines() if (n := normalize_answer(line))}

    def check_answer(self, text: str) -> bool:
        n = normalize_answer(text)
        return bool(n) and n in self.answer_set()


class Submission(models.Model):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    STATUS_CHOICES = [(PENDING, "На перевірці"), (APPROVED, "Прийнято"), (REJECTED, "Повернуто")]

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="submissions", verbose_name="завдання")
    child = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="submissions", verbose_name="дитина"
    )
    text = models.TextField("відповідь", blank=True)
    status = models.CharField("статус", max_length=10, choices=STATUS_CHOICES, default=PENDING, db_index=True)
    admin_comment = models.TextField("коментар адміна", blank=True)
    reviewed_at = models.DateTimeField("перевірено", null=True, blank=True)
    created_at = models.DateTimeField("здано", auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "здача"
        verbose_name_plural = "здачі"
        constraints = [
            # Не більше однієї активної (на перевірці або прийнятої) здачі на завдання.
            models.UniqueConstraint(
                fields=["child", "task"],
                condition=Q(status__in=["pending", "approved"]),
                name="one_active_submission_per_task",
            )
        ]

    def __str__(self):
        return f"{self.child} → {self.task.title}"


def photo_upload_to(instance, filename):
    return f"submissions/{instance.submission.child_id}/{uuid.uuid4().hex}.jpg"


class SubmissionPhoto(models.Model):
    submission = models.ForeignKey(Submission, on_delete=models.CASCADE, related_name="photos")
    image = models.ImageField(upload_to=photo_upload_to)

    class Meta:
        verbose_name = "фото"
        verbose_name_plural = "фото"


class PhoneCode(models.Model):
    """Журнал надісланих SMS-кодів: для обмеження частоти і для тестового режиму."""

    phone = models.CharField(max_length=20, db_index=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    code_hash = models.CharField(max_length=128, blank=True)
    attempts = models.PositiveIntegerField(default=0)
    used = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
