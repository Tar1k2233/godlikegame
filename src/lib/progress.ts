export type TaskRow = {
  id: string;
  quest_id: string;
  position: number;
  title: string;
  description: string;
  proof_type: "photo" | "text" | "photo_or_text";
};

export type SubmissionRow = {
  id: string;
  task_id: string;
  status: "pending" | "approved" | "rejected";
  admin_comment: string | null;
  created_at: string;
};

export type TaskState = "approved" | "pending" | "rejected" | "open" | "locked";

/**
 * Стан кожного завдання для дитини. Завдання відкрите, якщо всі попередні прийняті.
 * Та сама логіка діє в базі (task_unlocked), тож обійти її з браузера не вийде.
 */
export function computeTaskStates(tasks: TaskRow[], submissions: SubmissionRow[]) {
  const sorted = [...tasks].sort((a, b) => a.position - b.position);
  const latest = new Map<string, SubmissionRow>();
  for (const s of [...submissions].sort((a, b) => a.created_at.localeCompare(b.created_at))) {
    latest.set(s.task_id, s);
  }
  const approved = new Set(submissions.filter((s) => s.status === "approved").map((s) => s.task_id));

  let allPrevApproved = true;
  return sorted.map((task) => {
    let state: TaskState;
    if (approved.has(task.id)) state = "approved";
    else if (!allPrevApproved) state = "locked";
    else state = (latest.get(task.id)?.status as TaskState | undefined) ?? "open";
    if (!approved.has(task.id)) allPrevApproved = false;
    return { task, state, submission: latest.get(task.id) ?? null };
  });
}

export const stateLabel: Record<TaskState, string> = {
  approved: "✅ Виконано",
  pending: "⏳ На перевірці",
  rejected: "🔁 Треба переробити",
  open: "⭐ Можна виконувати",
  locked: "🔒 Відкриється пізніше",
};

export const proofLabel = {
  photo: "Фото",
  text: "Текст",
  photo_or_text: "Фото або текст",
} as const;
