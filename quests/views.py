import mimetypes
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.contrib.admin.views.decorators import staff_member_required
from django.db import IntegrityError, transaction
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from . import progress
from .images import BadImage, normalize_photo
from .models import Quest, Submission, SubmissionPhoto, Task
from .phone import normalize_ua_phone
from . import pin as pins
from .models import LoginAttempt

User = get_user_model()


def _client_ip(request):
    fwd = request.META.get("HTTP_X_FORWARDED_FOR")
    return fwd.split(",")[0].strip() if fwd else request.META.get("REMOTE_ADDR")


# ---------- Вхід ----------

def _remember_next(request):
    """Куди повернути дитину після входу (напр. на квест, де вона натиснула «Взяти участь»)."""
    nxt = request.GET.get("next")
    if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        request.session["login_next"] = nxt


def _after_login_redirect(request):
    if not request.user.name:
        return redirect("welcome")
    nxt = request.session.pop("login_next", None)
    return redirect(nxt) if nxt else redirect("home")


def login_phone(request):
    """Крок 1: номер телефону."""
    _remember_next(request)
    if request.user.is_authenticated:
        return _after_login_redirect(request)
    error = None
    phone_input = ""
    if request.method == "POST":
        phone_input = request.POST.get("phone", "")
        phone = normalize_ua_phone(phone_input)
        if not phone:
            error = "Введи номер у форматі 0XX XXX XX XX"
        else:
            request.session["login_phone"] = phone
            return redirect("login_pin")
    return render(request, "quests/login_phone.html", {"error": error, "phone": phone_input})


def login_pin(request):
    """Крок 2: ввести свій PIN або, якщо номер новий (чи PIN скинуто), придумати його."""
    phone = request.session.get("login_phone")
    if not phone:
        return redirect("login")
    user = User.objects.filter(phone=phone).first()
    creating = not (user and user.has_usable_password())
    need_name = not (user and user.name)
    ip = _client_ip(request)
    error = None

    if request.method == "POST":
        pin = request.POST.get("pin", "").strip()
        if creating:
            pin2 = request.POST.get("pin2", "").strip()
            name = request.POST.get("name", "").strip()[:50]
            if need_name and not name:
                error = "Напиши, як тебе звати."
            elif not pins.valid_pin(pin):
                error = "PIN має складатися з 4 цифр."
            elif pin != pin2:
                error = "PIN-коди не збігаються. Спробуй ще раз."
            elif pins.signup_blocked(ip):
                error = "Забагато реєстрацій. Спробуй пізніше."
            elif user and not user.is_active:
                error = "Акаунт вимкнено."
            else:
                with transaction.atomic():
                    user = user or User(phone=phone)
                    if need_name:
                        user.name = name
                    user.set_password(pin)
                    user.save()
                pins.record(phone, ip, True, LoginAttempt.SIGNUP)
                return _finish_login(request, user)
        else:
            error = pins.lock_message(phone, ip)
            if not error:
                ok = user.is_active and user.check_password(pin)
                pins.record(phone, ip, ok)
                if ok:
                    return _finish_login(request, user)
                error = pins.lock_message(phone, ip) or "Неправильний PIN. Спробуй ще раз."

    return render(
        request,
        "quests/login_pin.html",
        {"error": error, "phone": phone, "creating": creating, "need_name": need_name},
    )


def _finish_login(request, user):
    nxt = request.session.get("login_next")
    request.session.pop("login_phone", None)
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    if nxt:  # login() міняє сесію, переносимо адресу повернення
        request.session["login_next"] = nxt
    return _after_login_redirect(request)


@require_POST
def logout_view(request):
    logout(request)
    return redirect("login")


@login_required
def welcome(request):
    if request.method == "POST":
        name = request.POST.get("name", "").strip()[:50]
        if name:
            request.user.name = name
            request.user.save(update_fields=["name"])
            return _after_login_redirect(request)
    return render(request, "quests/welcome.html")


def home(request):
    if not request.user.is_authenticated:
        return public_quest_list(request)
    if not request.user.name:
        return redirect("welcome")
    if request.user.is_staff:
        return redirect("review")
    return redirect("quest_list")


# ---------- Дитяча частина ----------

def public_quest_list(request):
    """Стартова сторінка для гостей: усі квести й нагороди, без імен, фото і телефонів дітей."""
    quests = list(Quest.objects.filter(is_published=True))
    participants = progress.quest_participants(quests)
    items = [
        {"quest": q, "total": q.tasks.count(), "players": len(participants[q.id])}
        for q in quests
    ]
    return render(request, "quests/public_list.html", {"items": items})


def quest_list(request):
    if not request.user.is_authenticated:
        return public_quest_list(request)
    if not request.user.name:
        return redirect("welcome")
    items = []
    quests = list(Quest.objects.filter(is_published=True))
    participants = progress.quest_participants(quests)
    for quest in quests:
        states = progress.quest_states(quest, request.user)
        done = sum(1 for s in states if s.state == progress.APPROVED)
        total = len(states)
        items.append(
            {
                "quest": quest,
                "done": done,
                "total": total,
                "percent": int(done * 100 / total) if total else 0,
                "participants": participants[quest.id],
            }
        )
    return render(request, "quests/quest_list.html", {"items": items})


def quest_detail(request, pk):
    quest = get_object_or_404(Quest, pk=pk, is_published=True)
    if not request.user.is_authenticated:
        return render(
            request,
            "quests/public_detail.html",
            {"quest": quest, "tasks": quest.tasks.order_by("position", "id"),
             "players": len(progress.quest_participants([quest])[quest.id])},
        )
    states = progress.quest_states(quest, request.user)
    finished = bool(states) and all(s.state == progress.APPROVED for s in states)
    participants = progress.quest_participants([quest])[quest.id]
    return render(
        request,
        "quests/quest_detail.html",
        {"quest": quest, "states": states, "finished": finished, "participants": participants},
    )


@login_required
def rating(request):
    return render(request, "quests/rating.html", {"rows": progress.rating()})


@login_required
def task_detail(request, pk):
    task = get_object_or_404(Task.objects.select_related("quest"), pk=pk, quest__is_published=True)
    ts = progress.task_state(task, request.user)
    if ts.state == progress.LOCKED:
        return redirect("quest_detail", pk=task.quest_id)

    error = None
    if request.method == "POST" and ts.can_submit:
        text = request.POST.get("text", "").strip()[:2000] if task.allows_text else ""
        if task.is_auto:
            return _submit_auto_answer(request, task, text)
        files = request.FILES.getlist("photos") if task.allows_photo else []
        if len(files) > settings.MAX_PHOTOS_PER_SUBMISSION:
            error = f"Можна додати не більше {settings.MAX_PHOTOS_PER_SUBMISSION} фото."
        elif any(f.size > settings.MAX_PHOTO_BYTES for f in files):
            error = "Фото завелике."
        elif task.proof_type == Task.PROOF_PHOTO and not files:
            error = "Додай хоча б одне фото 📷"
        elif task.proof_type == Task.PROOF_TEXT and not text:
            error = "Напиши відповідь ✏️"
        elif task.proof_type == Task.PROOF_ANY and not files and not text:
            error = "Додай фото або напиши відповідь"
        else:
            try:
                photos = [normalize_photo(f) for f in files]
            except BadImage:
                error = "Один із файлів не схожий на фото. Спробуй інше."
            else:
                try:
                    with transaction.atomic():
                        # Перевіряємо ще раз усередині транзакції.
                        if not progress.task_state(task, request.user).can_submit:
                            return redirect("quest_detail", pk=task.quest_id)
                        sub = Submission.objects.create(task=task, child=request.user, text=text)
                        for content in photos:
                            p = SubmissionPhoto(submission=sub)
                            p.image.save("photo.jpg", content, save=True)
                except IntegrityError:
                    return redirect("quest_detail", pk=task.quest_id)
                messages.success(request, "Надіслано на перевірку! 🎉")
                return redirect("quest_detail", pk=task.quest_id)

    return render(
        request,
        "quests/task_detail.html",
        {"task": task, "ts": ts, "error": error, "max_photos": settings.MAX_PHOTOS_PER_SUBMISSION},
    )


def _finished_message(request, task):
    states = progress.quest_states(task.quest, request.user)
    if states and all(st.state == progress.APPROVED for st in states):
        reward = f" Твоя нагорода: {task.quest.reward_title} 🎁" if task.quest.reward_title else ""
        messages.success(request, f"🏆 Квест «{task.quest.title}» пройдено!{reward}")


def _submit_auto_answer(request, task, text):
    """Завдання з автоперевіркою: правильна відповідь зараховується одразу, без адміна."""
    if not text:
        error = "Напиши відповідь ✏️"
    elif not task.check_answer(text):
        error = "Ні, це не те слово. Подумай ще раз 🤔"
    else:
        try:
            with transaction.atomic():
                if not progress.task_state(task, request.user).can_submit:
                    return redirect("quest_detail", pk=task.quest_id)
                Submission.objects.create(
                    task=task, child=request.user, text=text, status=Submission.APPROVED, reviewed_at=timezone.now()
                )
        except IntegrityError:
            return redirect("quest_detail", pk=task.quest_id)
        messages.success(request, "Правильно! 🎉 Наступне завдання вже відкрите.")
        _finished_message(request, task)
        return redirect("quest_detail", pk=task.quest_id)
    ts = progress.task_state(task, request.user)
    return render(
        request,
        "quests/task_detail.html",
        {"task": task, "ts": ts, "error": error, "answer": text, "max_photos": settings.MAX_PHOTOS_PER_SUBMISSION},
    )


@login_required
def rewards(request):
    items = []
    for quest in Quest.objects.filter(is_published=True):
        if not quest.has_reward:
            continue
        states = progress.quest_states(quest, request.user)
        done = sum(1 for st in states if st.state == progress.APPROVED)
        items.append({"quest": quest, "earned": bool(states) and done == len(states), "done": done, "total": len(states)})
    items.sort(key=lambda it: not it["earned"])
    return render(
        request, "quests/rewards.html", {"items": items, "earned_count": sum(1 for it in items if it["earned"])}
    )


# ---------- Перевірка (адмін) ----------

@staff_member_required(login_url="login")
def review(request):
    pending = (
        Submission.objects.filter(status=Submission.PENDING)
        .select_related("child", "task", "task__quest")
        .prefetch_related("photos")
        .order_by("created_at")
    )
    return render(request, "quests/review.html", {"pending": pending})


@staff_member_required(login_url="login")
@require_POST
def review_decide(request, pk):
    decision = request.POST.get("decision")
    comment = request.POST.get("comment", "").strip()
    if decision not in (Submission.APPROVED, Submission.REJECTED):
        return redirect("review")
    if decision == Submission.REJECTED and not comment:
        messages.error(request, "Щоб повернути здачу, напиши коментар: що треба виправити.")
        return redirect("review")
    updated = Submission.objects.filter(pk=pk, status=Submission.PENDING).update(
        status=decision, admin_comment=comment, reviewed_at=timezone.now()
    )
    if updated:
        messages.success(request, "Прийнято ✅" if decision == Submission.APPROVED else "Повернуто на доопрацювання 🔁")
    return redirect("review")


# ---------- Фото з перевіркою доступу ----------

def protected_media(request, path):
    if path.startswith("rewards/"):
        # Фото нагород опублікованих квестів показуємо всім, навіть гостям: це вітрина сайту.
        if not Quest.objects.filter(reward_image=path, is_published=True).exists():
            if not (request.user.is_authenticated and request.user.is_staff and Quest.objects.filter(reward_image=path).exists()):
                raise Http404
    else:
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        photo = SubmissionPhoto.objects.filter(image=path).select_related("submission").first()
        if not photo or not (request.user.is_staff or photo.submission.child_id == request.user.id):
            raise Http404
    full = (Path(settings.MEDIA_ROOT) / path).resolve()
    if not full.is_relative_to(Path(settings.MEDIA_ROOT).resolve()) or not full.exists():
        raise Http404
    resp = FileResponse(open(full, "rb"), content_type=mimetypes.guess_type(full.name)[0] or "image/jpeg")
    resp["Cache-Control"] = "private, max-age=3600"
    return resp
