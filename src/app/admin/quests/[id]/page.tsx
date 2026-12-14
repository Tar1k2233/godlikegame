import Link from "next/link";
import { notFound } from "next/navigation";
import { requireAdmin } from "@/lib/supabase/server";
import { proofLabel, type TaskRow } from "@/lib/progress";
import {
  addTask,
  deleteQuest,
  deleteTask,
  moveTask,
  setPublished,
  updateQuest,
  updateTask,
} from "../../actions";

function ProofSelect({ value }: { value?: string }) {
  return (
    <select name="proof_type" defaultValue={value ?? "photo"} className="input">
      {Object.entries(proofLabel).map(([k, v]) => (
        <option key={k} value={k}>{v}</option>
      ))}
    </select>
  );
}

export default async function AdminQuestPage({ params }: PageProps<"/admin/quests/[id]">) {
  const { id } = await params;
  const { supabase } = await requireAdmin();
  const { data: quest } = await supabase
    .from("quests")
    .select("id, title, description, is_published")
    .eq("id", id)
    .maybeSingle();
  if (!quest) notFound();
  const { data: tasks } = await supabase
    .from("tasks")
    .select("id, quest_id, position, title, description, proof_type")
    .eq("quest_id", id)
    .order("position")
    .returns<TaskRow[]>();

  return (
    <div className="space-y-6">
      <Link href="/admin/quests" className="text-sm underline">← Усі квести</Link>

      <form action={updateQuest} className="card space-y-3">
        <input type="hidden" name="id" value={quest.id} />
        <input className="input text-xl font-bold" name="title" defaultValue={quest.title} required />
        <textarea className="input" name="description" defaultValue={quest.description} placeholder="Опис" />
        <div className="flex flex-wrap gap-2">
          <button className="btn">Зберегти</button>
        </div>
      </form>

      <div className="card flex flex-wrap items-center justify-between gap-2">
        <span>{quest.is_published ? "🟢 Опубліковано: діти бачать квест" : "⚪ Чернетка: діти не бачать"}</span>
        <form action={setPublished}>
          <input type="hidden" name="id" value={quest.id} />
          <input type="hidden" name="publish" value={quest.is_published ? "0" : "1"} />
          <button className={quest.is_published ? "btn-secondary" : "btn"}>
            {quest.is_published ? "Сховати" : "Опублікувати"}
          </button>
        </form>
      </div>

      <h2 className="text-xl font-bold">Завдання (по черзі)</h2>
      <ol className="space-y-3">
        {tasks?.map((t, i) => (
          <li key={t.id} className="card space-y-2">
            <div className="flex items-center justify-between">
              <span className="font-semibold">Крок {i + 1}</span>
              <div className="flex gap-1">
                {(["up", "down"] as const).map((dir) => (
                  <form key={dir} action={moveTask}>
                    <input type="hidden" name="id" value={t.id} />
                    <input type="hidden" name="quest_id" value={quest.id} />
                    <input type="hidden" name="dir" value={dir} />
                    <button
                      className="btn-secondary px-2 py-1"
                      disabled={dir === "up" ? i === 0 : i === tasks.length - 1}
                      aria-label={dir === "up" ? "Вгору" : "Вниз"}
                    >
                      {dir === "up" ? "↑" : "↓"}
                    </button>
                  </form>
                ))}
              </div>
            </div>
            <form action={updateTask} className="space-y-2">
              <input type="hidden" name="id" value={t.id} />
              <input type="hidden" name="quest_id" value={quest.id} />
              <input className="input" name="title" defaultValue={t.title} required />
              <textarea className="input" name="description" defaultValue={t.description} />
              <ProofSelect value={t.proof_type} />
              <button className="btn-secondary">Зберегти завдання</button>
            </form>
            <form action={deleteTask}>
              <input type="hidden" name="id" value={t.id} />
              <input type="hidden" name="quest_id" value={quest.id} />
              <button className="text-sm text-rose-600 underline">Видалити завдання</button>
            </form>
          </li>
        ))}
      </ol>

      <form action={addTask} className="card space-y-3">
        <h3 className="text-lg font-semibold">Додати завдання</h3>
        <input type="hidden" name="quest_id" value={quest.id} />
        <input className="input" name="title" placeholder="Напр. «Зліпи сніговика»" required />
        <textarea className="input" name="description" placeholder="Що саме треба зробити і що надіслати" />
        <ProofSelect />
        <button className="btn">Додати</button>
      </form>

      <form action={deleteQuest} className="pt-4">
        <input type="hidden" name="id" value={quest.id} />
        <button className="btn-danger">Видалити квест разом із завданнями</button>
      </form>
    </div>
  );
}
