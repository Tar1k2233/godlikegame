"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { createClient } from "@/lib/supabase/client";
import { compressImage } from "@/lib/image";

const MAX_PHOTOS = 5;

export function SubmitForm({
  taskId,
  questId,
  userId,
  proofType,
}: {
  taskId: string;
  questId: string;
  userId: string;
  proofType: "photo" | "text" | "photo_or_text";
}) {
  const router = useRouter();
  const [files, setFiles] = useState<File[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const allowPhoto = proofType !== "text";
  const allowText = proofType !== "photo";

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (proofType === "photo" && files.length === 0) return setError("Додай хоча б одне фото 📷");
    if (proofType === "text" && !text.trim()) return setError("Напиши відповідь ✏️");
    if (proofType === "photo_or_text" && files.length === 0 && !text.trim())
      return setError("Додай фото або напиши відповідь");

    setBusy(true);
    const supabase = createClient();
    try {
      const paths: string[] = [];
      for (const file of files) {
        const blob = await compressImage(file);
        const path = `${userId}/${taskId}/${crypto.randomUUID()}.jpg`;
        const { error } = await supabase.storage
          .from("submissions")
          .upload(path, blob, { contentType: "image/jpeg" });
        if (error) throw error;
        paths.push(path);
      }
      const { error } = await supabase.from("submissions").insert({
        task_id: taskId,
        child_id: userId,
        text: text.trim() || null,
        photo_paths: paths,
      });
      if (error) throw error;
      router.push(`/quests/${questId}`);
      router.refresh();
    } catch {
      setError("Не вдалося надіслати. Спробуй ще раз.");
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      {allowPhoto && (
        <div className="space-y-2">
          <label className="block font-medium">📷 Фото (до {MAX_PHOTOS})</label>
          <input
            type="file"
            accept="image/*"
            multiple
            onChange={(e) => setFiles(Array.from(e.target.files ?? []).slice(0, MAX_PHOTOS))}
            className="block w-full text-sm"
          />
          {files.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {files.map((f, i) => (
                // eslint-disable-next-line @next/next/no-img-element
                <img key={i} src={URL.createObjectURL(f)} alt="" className="h-20 w-20 rounded-lg object-cover" />
              ))}
            </div>
          )}
        </div>
      )}
      {allowText && (
        <div className="space-y-2">
          <label className="block font-medium">✏️ Відповідь</label>
          <textarea className="input min-h-24" value={text} onChange={(e) => setText(e.target.value)} maxLength={2000} />
        </div>
      )}
      <button className="btn w-full" disabled={busy}>
        {busy ? "Надсилаю…" : "Надіслати на перевірку"}
      </button>
      {error && <p className="text-rose-600">{error}</p>}
    </form>
  );
}
