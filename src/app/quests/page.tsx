import Link from "next/link";
import { redirect } from "next/navigation";
import { Header } from "@/components/Header";
import { requireUser } from "@/lib/supabase/server";
import { computeTaskStates, type SubmissionRow, type TaskRow } from "@/lib/progress";

export default async function QuestsPage() {
  const { supabase, user, profile } = await requireUser();
  if (!profile.name) redirect("/welcome");

  const [{ data: quests }, { data: tasks }, { data: subs }] = await Promise.all([
    supabase.from("quests").select("id, title, description").eq("is_published", true).order("created_at"),
    supabase.from("tasks").select("id, quest_id, position, title, description, proof_type"),
    supabase.from("submissions").select("id, task_id, status, admin_comment, created_at").eq("child_id", user.id),
  ]);

  return (
    <>
      <Header profile={profile} />
      <h1 className="mb-4 text-2xl font-bold">Мої квести</h1>
      {!quests?.length && <p className="card">Квестів поки немає. Скоро з&apos;являться! 🚀</p>}
      <div className="space-y-3">
        {quests?.map((q) => {
          const qTasks = (tasks ?? []).filter((t) => t.quest_id === q.id) as TaskRow[];
          const states = computeTaskStates(qTasks, (subs ?? []) as SubmissionRow[]);
          const done = states.filter((s) => s.state === "approved").length;
          const total = states.length;
          return (
            <Link key={q.id} href={`/quests/${q.id}`} className="card block hover:shadow-md">
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-semibold">{q.title}</h2>
                <span className="text-sm text-slate-500">
                  {total > 0 && done === total ? "🏆 Пройдено" : `${done} / ${total}`}
                </span>
              </div>
              {q.description && <p className="mt-1 text-slate-600">{q.description}</p>}
              <div className="mt-3 h-2 rounded-full bg-slate-100">
                <div
                  className="h-2 rounded-full bg-orange-400"
                  style={{ width: total ? `${(done / total) * 100}%` : "0%" }}
                />
              </div>
            </Link>
          );
        })}
      </div>
    </>
  );
}
