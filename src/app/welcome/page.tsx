import { redirect } from "next/navigation";
import { requireUser } from "@/lib/supabase/server";

async function saveName(formData: FormData) {
  "use server";
  const name = String(formData.get("name") ?? "").trim().slice(0, 50);
  if (!name) return;
  const { supabase, user } = await requireUser();
  await supabase.from("profiles").update({ name }).eq("id", user.id);
  redirect("/");
}

export default async function WelcomePage() {
  const { profile } = await requireUser();
  return (
    <div className="mt-12 card space-y-4">
      <h1 className="text-2xl font-bold">Привіт! 👋 Як тебе звати?</h1>
      <form action={saveName} className="space-y-4">
        <input className="input" name="name" defaultValue={profile.name ?? ""} required maxLength={50} />
        <button className="btn w-full">Далі</button>
      </form>
    </div>
  );
}
