import Link from "next/link";
import { requireAdmin } from "@/lib/supabase/server";
import { createQuest } from "../actions";

export default async function AdminQuestsPage() {
  const { supabase } = await requireAdmin();
  const { data: quests } = await supabase
    .from("quests")
    .select("id, title, is_published, tasks(count)")
    .order("created_at");

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">Квести</h1>
      <ul className="space-y-2">
        {quests?.map((q) => (
          <li key={q.id}>
            <Link href={`/admin/quests/${q.id}`} className="card flex justify-between hover:shadow-md">
              <span className="font-semibold">{q.title}</span>
              <span className="text-sm text-slate-500">
                {(q.tasks as unknown as { count: number }[])[0]?.count ?? 0} завд. ·{" "}
                {q.is_published ? "опубліковано" : "чернетка"}
              </span>
            </Link>
          </li>
        ))}
      </ul>
      <form action={createQuest} className="card space-y-3">
        <h2 className="text-lg font-semibold">Новий квест</h2>
        <input className="input" name="title" placeholder="Назва, наприклад «Зимові пригоди»" required />
        <textarea className="input" name="description" placeholder="Короткий опис (необов'язково)" />
        <button className="btn">Створити</button>
      </form>
    </div>
  );
}
