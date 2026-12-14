import Link from "next/link";
import type { Profile } from "@/lib/supabase/server";
import { signOut } from "@/lib/actions";

export function Header({ profile }: { profile: Profile }) {
  return (
    <header className="mb-6 flex items-center justify-between gap-2">
      <Link href="/" className="text-xl font-bold">🏔️ Квести</Link>
      <div className="flex items-center gap-3 text-sm">
        {profile.role === "admin" && (
          <>
            <Link href="/admin/review" className="underline">Перевірка</Link>
            <Link href="/admin/quests" className="underline">Квести</Link>
            <Link href="/admin/children" className="underline">Діти</Link>
          </>
        )}
        <span className="text-slate-500">{profile.name}</span>
        <form action={signOut}>
          <button className="text-slate-500 underline">Вийти</button>
        </form>
      </div>
    </header>
  );
}
