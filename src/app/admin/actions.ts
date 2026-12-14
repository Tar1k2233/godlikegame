"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { requireAdmin } from "@/lib/supabase/server";

const PROOF_TYPES = ["photo", "text", "photo_or_text"] as const;

function str(formData: FormData, key: string) {
  return String(formData.get(key) ?? "").trim();
}

export async function createQuest(formData: FormData) {
  const { supabase } = await requireAdmin();
  const title = str(formData, "title");
  if (!title) return;
  const { data, error } = await supabase
    .from("quests")
    .insert({ title, description: str(formData, "description") })
    .select("id")
    .single();
  if (error) throw error;
  redirect(`/admin/quests/${data.id}`);
}

export async function updateQuest(formData: FormData) {
  const { supabase } = await requireAdmin();
  const id = str(formData, "id");
  await supabase
    .from("quests")
    .update({ title: str(formData, "title"), description: str(formData, "description") })
    .eq("id", id);
  revalidatePath(`/admin/quests/${id}`);
}

export async function setPublished(formData: FormData) {
  const { supabase } = await requireAdmin();
  const id = str(formData, "id");
  await supabase.from("quests").update({ is_published: str(formData, "publish") === "1" }).eq("id", id);
  revalidatePath(`/admin/quests/${id}`);
}

export async function deleteQuest(formData: FormData) {
  const { supabase } = await requireAdmin();
  await supabase.from("quests").delete().eq("id", str(formData, "id"));
  redirect("/admin/quests");
}

export async function addTask(formData: FormData) {
  const { supabase } = await requireAdmin();
  const questId = str(formData, "quest_id");
  const proof = str(formData, "proof_type") as (typeof PROOF_TYPES)[number];
  const title = str(formData, "title");
  if (!title || !PROOF_TYPES.includes(proof)) return;
  const { data: last } = await supabase
    .from("tasks")
    .select("position")
    .eq("quest_id", questId)
    .order("position", { ascending: false })
    .limit(1)
    .maybeSingle();
  await supabase.from("tasks").insert({
    quest_id: questId,
    title,
    description: str(formData, "description"),
    proof_type: proof,
    position: (last?.position ?? 0) + 1,
  });
  revalidatePath(`/admin/quests/${questId}`);
}

export async function updateTask(formData: FormData) {
  const { supabase } = await requireAdmin();
  const proof = str(formData, "proof_type") as (typeof PROOF_TYPES)[number];
  if (!PROOF_TYPES.includes(proof)) return;
  await supabase
    .from("tasks")
    .update({ title: str(formData, "title"), description: str(formData, "description"), proof_type: proof })
    .eq("id", str(formData, "id"));
  revalidatePath(`/admin/quests/${str(formData, "quest_id")}`);
}

export async function deleteTask(formData: FormData) {
  const { supabase } = await requireAdmin();
  await supabase.from("tasks").delete().eq("id", str(formData, "id"));
  revalidatePath(`/admin/quests/${str(formData, "quest_id")}`);
}

/** Міняє завдання місцями з сусіднім (вгору або вниз). */
export async function moveTask(formData: FormData) {
  const { supabase } = await requireAdmin();
  const questId = str(formData, "quest_id");
  const id = str(formData, "id");
  const dir = str(formData, "dir");
  const { data: tasks } = await supabase
    .from("tasks")
    .select("id, position")
    .eq("quest_id", questId)
    .order("position");
  if (!tasks) return;
  const i = tasks.findIndex((t) => t.id === id);
  const j = dir === "up" ? i - 1 : i + 1;
  if (i < 0 || j < 0 || j >= tasks.length) return;
  await supabase.from("tasks").update({ position: tasks[j].position }).eq("id", tasks[i].id);
  await supabase.from("tasks").update({ position: tasks[i].position }).eq("id", tasks[j].id);
  revalidatePath(`/admin/quests/${questId}`);
}

export async function reviewSubmission(formData: FormData) {
  const { supabase } = await requireAdmin();
  const decision = str(formData, "decision");
  if (decision !== "approved" && decision !== "rejected") return;
  const comment = str(formData, "comment");
  await supabase
    .from("submissions")
    .update({
      status: decision,
      admin_comment: comment || null,
      reviewed_at: new Date().toISOString(),
    })
    .eq("id", str(formData, "id"))
    .eq("status", "pending");
  revalidatePath("/admin/review");
}
