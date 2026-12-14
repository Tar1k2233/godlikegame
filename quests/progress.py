"""Логіка послідовного відкриття завдань.

Завдання відкрите, якщо всі попередні завдання квесту в дитини прийняті.
"""

from dataclasses import dataclass

from .models import Quest, Submission, Task

APPROVED = "approved"
PENDING = "pending"
REJECTED = "rejected"
OPEN = "open"
LOCKED = "locked"

STATE_LABELS = {
    APPROVED: "✅ Виконано",
    PENDING: "⏳ На перевірці",
    REJECTED: "🔁 Треба переробити",
    OPEN: "⭐ Можна виконувати",
    LOCKED: "🔒 Відкриється пізніше",
}


@dataclass
class TaskState:
    task: Task
    state: str
    submission: Submission | None
    number: int

    @property
    def label(self):
        return STATE_LABELS[self.state]

    @property
    def can_submit(self):
        return self.state in (OPEN, REJECTED)


def quest_states(quest: Quest, child) -> list[TaskState]:
    tasks = list(quest.tasks.order_by("position", "id"))
    subs = Submission.objects.filter(child=child, task__quest=quest).order_by("created_at")
    latest: dict[int, Submission] = {}
    approved: set[int] = set()
    for s in subs:
        latest[s.task_id] = s
        if s.status == Submission.APPROVED:
            approved.add(s.task_id)

    result = []
    all_prev_approved = True
    for i, task in enumerate(tasks, start=1):
        if task.id in approved:
            state = APPROVED
        elif quest.sequential and not all_prev_approved and task.id not in latest:
            # Уже здані завдання не ховаємо, навіть якщо адмін згодом увімкнув режим «по черзі».
            state = LOCKED
        else:
            sub = latest.get(task.id)
            state = sub.status if sub else OPEN
        if task.id not in approved:
            all_prev_approved = False
        result.append(TaskState(task=task, state=state, submission=latest.get(task.id), number=i))
    return result


def task_state(task: Task, child) -> TaskState:
    for ts in quest_states(task.quest, child):
        if ts.task.id == task.id:
            return ts
    raise ValueError("task not in quest")


# ---------- Учасники квестів і рейтинг ----------

AVATAR_COLORS = ["#b91c1c", "#15803d", "#b45309", "#1d4ed8", "#7e22ce", "#be185d", "#0f766e", "#c2410c"]


def avatar_color(user_id: int) -> str:
    return AVATAR_COLORS[user_id % len(AVATAR_COLORS)]


@dataclass
class Participant:
    id: int
    name: str
    done: int
    total: int

    @property
    def initial(self):
        return (self.name or "?")[0].upper()

    @property
    def color(self):
        return avatar_color(self.id)

    @property
    def finished(self):
        return self.total > 0 and self.done >= self.total


def quest_participants(quests) -> dict[int, list[Participant]]:
    """Для кожного квесту: діти, які його почали (мають хоча б одну здачу), і скільки завдань у них прийнято."""
    from django.db.models import Count, Q

    quest_ids = [q.id for q in quests]
    totals = {q.id: q.tasks.count() for q in quests}
    rows = (
        Submission.objects.filter(task__quest_id__in=quest_ids, child__is_staff=False, child__is_active=True)
        .values("task__quest_id", "child_id", "child__name")
        .annotate(done=Count("task", filter=Q(status=Submission.APPROVED), distinct=True))
    )
    result: dict[int, list[Participant]] = {qid: [] for qid in quest_ids}
    for r in rows:
        qid = r["task__quest_id"]
        result[qid].append(Participant(r["child_id"], r["child__name"] or "Без імені", r["done"], totals[qid]))
    for lst in result.values():
        lst.sort(key=lambda p: (-p.done, p.name))
    return result


@dataclass
class RatingRow:
    place: int
    id: int
    name: str
    stars: int
    trophies: int

    @property
    def initial(self):
        return (self.name or "?")[0].upper()

    @property
    def color(self):
        return avatar_color(self.id)

    @property
    def medal(self):
        return {1: "🥇", 2: "🥈", 3: "🥉"}.get(self.place, "")


def rating():
    """Рейтинг дітей: ⭐ за кожне прийняте завдання, 🏆 за кожен пройдений квест."""
    from django.contrib.auth import get_user_model
    from django.db.models import Count

    User = get_user_model()
    quest_sizes = dict(
        Quest.objects.filter(is_published=True).annotate(n=Count("tasks")).filter(n__gt=0).values_list("id", "n")
    )
    approved = (
        Submission.objects.filter(status=Submission.APPROVED, task__quest_id__in=quest_sizes)
        .values("child_id", "task__quest_id")
        .annotate(n=Count("task", distinct=True))
    )
    stars: dict[int, int] = {}
    trophies: dict[int, int] = {}
    for r in approved:
        stars[r["child_id"]] = stars.get(r["child_id"], 0) + r["n"]
        if r["n"] >= quest_sizes[r["task__quest_id"]]:
            trophies[r["child_id"]] = trophies.get(r["child_id"], 0) + 1

    kids = User.objects.filter(is_staff=False, is_active=True).exclude(name="")
    rows = sorted(
        ((k.id, k.name, stars.get(k.id, 0), trophies.get(k.id, 0)) for k in kids),
        key=lambda r: (-r[3], -r[2], r[1]),
    )
    result, place, prev = [], 0, None
    for i, (uid, name, s, t) in enumerate(rows, start=1):
        if (t, s) != prev:
            place, prev = i, (t, s)
        result.append(RatingRow(place, uid, name, s, t))
    return result
