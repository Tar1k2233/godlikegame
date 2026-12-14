import { redirect } from "next/navigation";
import { requireUser } from "@/lib/supabase/server";

export default async function Home() {
  const { profile } = await requireUser();
  if (!profile.name) redirect("/welcome");
  redirect(profile.role === "admin" ? "/admin/review" : "/quests");
}
