import { requireAdmin } from "@/lib/supabase/server";

export default async function ChildrenPage() {
  const { supabase } = await requireAdmin();
  const [{ data: children }, { data: subs }] = await Promise.all([
    supabase.from("profiles").select("id, name, phone, created_at").eq("role", "child").order("created_at"),
    supabase.from("submissions").select("child_id, status"),
  ]);

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Діти ({children?.length ?? 0})</h1>
      <div className="card overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="text-slate-500">
            <tr>
              <th className="py-1">Ім&apos;я</th>
              <th>Телефон</th>
              <th>Виконано</th>
              <th>Чекає</th>
            </tr>
          </thead>
          <tbody>
            {children?.map((c) => {
              const mine = subs?.filter((s) => s.child_id === c.id) ?? [];
              return (
                <tr key={c.id} className="border-t">
                  <td className="py-2">{c.name ?? "—"}</td>
                  <td>{c.phone}</td>
                  <td>{mine.filter((s) => s.status === "approved").length}</td>
                  <td>{mine.filter((s) => s.status === "pending").length}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
