import Link from "next/link";
import { notFound } from "next/navigation";
import { Header } from "@/components/Header";
import { requireUser } from "@/lib/supabase/server";
import { computeTaskStates, stateLabel, type SubmissionRow, type TaskRow } from "@/lib/progress";

export default async function QuestPage({ params }: PageProps<"/quests/[id]">) {
  const { id } = await params;
  const { supabase, user, profile } = await requireUser();

  const { data: quest } = await supabase
    .from("quests")
    .select("id, title, description")
    .eq("id", id)
    .maybeSingle();
  if (!quest) notFound();

  const [{ data: tasks }, { data: subs }] = await Promise.all([
    supabase.from("tasks").select("id, quest_id, position, title, description, proof_type").eq("quest_id", id),
    supabase.from("submissions").select("id, task_id, status, admin_comment, created_at").eq("child_id", user.id),
  ]);
  const states = computeTaskStates((tasks ?? []) as TaskRow[], (subs ?? []) as SubmissionRow[]);
  const finished = states.length > 0 && states.every((s) => s.state === "approved");

  return (
    <>
      <Header profile={profile} />
      <Link href="/quests" className="text-sm underline">← Усі квести</Link>
      <h1 className="mt-2 text-2xl font-bold">{quest.title}</h1>
      {quest.description && <p className="mt-1 text-slate-600">{quest.description}</p>}
      {finished && (
        <p className="card mt-4 text-center text-xl font-semibold">🏆 Вітаю! Квест пройдено!</p>
      )}
      <ol className="mt-4 space-y-3">
        {states.map(({ task, state }, i) => (
          <li key={task.id}>
            {state === "locked" ? (
              <div className="card opacity-60">
                <p className="font-semibold">{i + 1}. ???</p>
                <p className="text-sm">{stateLabel.locked}</p>
              </div>
            ) : (
              <Link href={`/tasks/${task.id}`} className="card block hover:shadow-md">
                <p className="font-semibold">{i + 1}. {task.title}</p>
                <p className="text-sm">{stateLabel[state]}</p>
              </Link>
            )}
          </li>
        ))}
      </ol>
    </>
  );
}
