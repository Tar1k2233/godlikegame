"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { createClient } from "@/lib/supabase/client";
import { normalizeUaPhone } from "@/lib/phone";

export default function LoginPage() {
  const router = useRouter();
  const supabase = createClient();
  const [step, setStep] = useState<"phone" | "code">("phone");
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function sendCode(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    const normalized = normalizeUaPhone(phone);
    if (!normalized) {
      setError("Введи номер у форматі 0XX XXX XX XX");
      return;
    }
    setBusy(true);
    const { error } = await supabase.auth.signInWithOtp({ phone: normalized });
    setBusy(false);
    if (error) {
      setError("Не вдалося надіслати SMS. Спробуй ще раз трохи пізніше.");
      return;
    }
    setPhone(normalized);
    setStep("code");
  }

  async function verify(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    const { error } = await supabase.auth.verifyOtp({ phone, token: code.trim(), type: "sms" });
    setBusy(false);
    if (error) {
      setError("Код неправильний або застарів.");
      return;
    }
    router.replace("/");
    router.refresh();
  }

  return (
    <div className="mt-12 space-y-6">
      <h1 className="text-center text-3xl font-bold">🏔️ Квести</h1>
      <div className="card space-y-4">
        {step === "phone" ? (
          <form onSubmit={sendCode} className="space-y-4">
            <label className="block font-medium">Твій номер телефону</label>
            <input
              className="input"
              type="tel"
              inputMode="tel"
              autoComplete="tel"
              placeholder="0XX XXX XX XX"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              required
            />
            <button className="btn w-full" disabled={busy}>
              {busy ? "Надсилаю…" : "Отримати код"}
            </button>
          </form>
        ) : (
          <form onSubmit={verify} className="space-y-4">
            <label className="block font-medium">Код із SMS на {phone}</label>
            <input
              className="input tracking-widest"
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={6}
              value={code}
              onChange={(e) => setCode(e.target.value)}
              required
            />
            <button className="btn w-full" disabled={busy}>
              {busy ? "Перевіряю…" : "Увійти"}
            </button>
            <button
              type="button"
              className="w-full text-sm text-slate-500 underline"
              onClick={() => {
                setStep("phone");
                setCode("");
              }}
            >
              Змінити номер
            </button>
          </form>
        )}
        {error && <p className="text-rose-600">{error}</p>}
      </div>
    </div>
  );
}
