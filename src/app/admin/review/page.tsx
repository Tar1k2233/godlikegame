import { requireAdmin } from "@/lib/supabase/server";
import { reviewSubmission } from "../actions";

type PendingRow = {
  id: string;
  text: string | null;
  photo_paths: string[];
  created_at: string;
  profiles: { name: string | null; phone: string | null } | null;
  tasks: { title: string; position: number; quests: { title: string } | null } | null;
};

export default async function ReviewPage() {
  const { supabase } = await requireAdmin();
  const { data: pending } = await supabase
    .from("submissions")
    .select("id, text, photo_paths, created_at, profiles(name, phone), tasks(title, position, quests(title))")
    .eq("status", "pending")
    .order("created_at")
    .returns<PendingRow[]>();

  // Тимчасові посилання на приватні фото (діють 1 годину).
  const allPaths = (pending ?? []).flatMap((s) => s.photo_paths);
  const urls = new Map<string, string>();
  if (allPaths.length) {
    const { data } = await supabase.storage.from("submissions").createSignedUrls(allPaths, 3600);
    data?.forEach((d) => d.path && d.signedUrl && urls.set(d.path, d.signedUrl));
  }

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">На перевірці ({pending?.length ?? 0})</h1>
      {!pending?.length && <p className="card">Усе перевірено 🎉</p>}
      {pending?.map((s) => (
        <div key={s.id} className="card space-y-3">
          <div>
            <p className="font-semibold">
              {s.profiles?.name ?? "Без імені"} <span className="text-sm text-slate-500">{s.profiles?.phone}</span>
            </p>
            <p className="text-sm text-slate-600">
              {s.tasks?.quests?.title} → {s.tasks?.title}
            </p>
            <p className="text-xs text-slate-400">{new Date(s.created_at).toLocaleString("uk-UA")}</p>
          </div>
          {s.text && <p className="whitespace-pre-line rounded-xl bg-slate-50 p-3">{s.text}</p>}
          {s.photo_paths.length > 0 && (
            <div className="grid grid-cols-2 gap-2">
              {s.photo_paths.map((p) =>
                urls.get(p) ? (
                  <a key={p} href={urls.get(p)} target="_blank" rel="noreferrer">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img src={urls.get(p)} alt="" className="w-full rounded-lg object-cover" />
                  </a>
                ) : null,
              )}
            </div>
          )}
          <form action={reviewSubmission} className="space-y-2">
            <input type="hidden" name="id" value={s.id} />
            <input className="input text-base" name="comment" placeholder="Коментар (обов'язково, якщо повертаєш)" />
            <div className="flex gap-2">
              <button name="decision" value="approved" className="btn flex-1">✅ Прийняти</button>
              <button name="decision" value="rejected" className="btn-secondary flex-1">🔁 Повернути</button>
            </div>
          </form>
        </div>
      ))}
    </div>
  );
}
