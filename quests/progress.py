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
        elif not all_prev_approved:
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
