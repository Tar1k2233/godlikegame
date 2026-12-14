import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { Header } from "@/components/Header";
import { SubmitForm } from "@/components/SubmitForm";
import { requireUser } from "@/lib/supabase/server";
import {
  computeTaskStates,
  proofLabel,
  stateLabel,
  type SubmissionRow,
  type TaskRow,
} from "@/lib/progress";

export default async function TaskPage({ params }: PageProps<"/tasks/[id]">) {
  const { id } = await params;
  const { supabase, user, profile } = await requireUser();

  const { data: task } = await supabase
    .from("tasks")
    .select("id, quest_id, position, title, description, proof_type")
    .eq("id", id)
    .maybeSingle<TaskRow>();
  if (!task) notFound();

  const [{ data: tasks }, { data: subs }] = await Promise.all([
    supabase.from("tasks").select("id, quest_id, position, title, description, proof_type").eq("quest_id", task.quest_id),
    supabase.from("submissions").select("id, task_id, status, admin_comment, created_at").eq("child_id", user.id),
  ]);
  const entry = computeTaskStates((tasks ?? []) as TaskRow[], (subs ?? []) as SubmissionRow[]).find(
    (s) => s.task.id === id,
  );
  if (!entry || entry.state === "locked") redirect(`/quests/${task.quest_id}`);

  return (
    <>
      <Header profile={profile} />
      <Link href={`/quests/${task.quest_id}`} className="text-sm underline">← До квесту</Link>
      <div className="card mt-2 space-y-3">
        <h1 className="text-2xl font-bold">{task.title}</h1>
        <p className="whitespace-pre-line">{task.description}</p>
        <p className="text-sm text-slate-500">Як здати: {proofLabel[task.proof_type]}</p>
        <p className="font-medium">{stateLabel[entry.state]}</p>
        {entry.state === "rejected" && entry.submission?.admin_comment && (
          <p className="rounded-xl bg-rose-50 p-3 text-rose-700">💬 {entry.submission.admin_comment}</p>
        )}
      </div>
      {(entry.state === "open" || entry.state === "rejected") && (
        <div className="card mt-4">
          <SubmitForm taskId={task.id} questId={task.quest_id} userId={user.id} proofType={task.proof_type} />
        </div>
      )}
    </>
  );
}
