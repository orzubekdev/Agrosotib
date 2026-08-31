"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { ApiError, apiFetch } from "@/lib/api";
import { isLoggedIn } from "@/lib/auth";

interface SessionRead {
  id: string;
  device_info: string | null;
  ip_address: string | null;
  created_at: string;
  expires_at: string;
}

type Language = "UZ" | "RU" | "EN";

const LANGUAGE_LABELS: Record<Language, string> = {
  UZ: "O'zbekcha",
  RU: "Русский",
  EN: "English",
};

/** Sessions + phone change + language (Phase 14 spec §75-78). */
export default function SecuritySettingsPage() {
  const router = useRouter();
  const [sessions, setSessions] = useState<SessionRead[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [newPhone, setNewPhone] = useState("");
  const [phoneStep, setPhoneStep] = useState<"idle" | "code">("idle");
  const [code, setCode] = useState("");
  const [phoneMessage, setPhoneMessage] = useState<string | null>(null);

  useEffect(() => {
    if (!isLoggedIn()) router.replace("/login");
  }, [router]);

  function loadSessions() {
    apiFetch<SessionRead[]>("/auth/sessions").then(setSessions);
  }

  useEffect(loadSessions, []);

  async function revoke(sessionId: string) {
    setBusy(true);
    setError(null);
    try {
      await apiFetch(`/auth/sessions/${sessionId}`, { method: "DELETE" });
      loadSessions();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik");
    } finally {
      setBusy(false);
    }
  }

  async function logoutAll() {
    setBusy(true);
    setError(null);
    try {
      await apiFetch("/auth/logout-all", { method: "POST" });
      loadSessions();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik");
    } finally {
      setBusy(false);
    }
  }

  async function requestPhoneChange(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setPhoneMessage(null);
    try {
      await apiFetch("/auth/phone/change-request", {
        method: "POST",
        body: { new_phone: newPhone },
      });
      setPhoneStep("code");
      setPhoneMessage("Yangi raqamga tasdiqlash kodi yuborildi");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik");
    } finally {
      setBusy(false);
    }
  }

  async function confirmPhoneChange(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await apiFetch("/auth/phone/change-confirm", {
        method: "POST",
        body: { new_phone: newPhone, code },
      });
      setPhoneMessage("Telefon raqami muvaffaqiyatli o'zgartirildi");
      setPhoneStep("idle");
      setNewPhone("");
      setCode("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Kod noto'g'ri");
    } finally {
      setBusy(false);
    }
  }

  async function setLanguage(language: Language) {
    setBusy(true);
    try {
      await apiFetch("/auth/language", {
        method: "PUT",
        body: { preferred_language: language },
      });
    } catch {
      // best-effort — not critical to block the UI on
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-2xl px-4 py-6">
      <div className="mb-4 flex items-center justify-between">
        <h1 className="text-xl font-bold">Xavfsizlik</h1>
        <Link
          href="/settings/notifications"
          className="text-sm text-green-700 hover:underline"
        >
          Bildirishnoma sozlamalari
        </Link>
      </div>

      {error && (
        <p className="mb-3 rounded bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
        </p>
      )}

      <div className="mb-6 rounded-lg border bg-white p-4">
        <div className="mb-3 flex items-center justify-between">
          <p className="font-medium">Faol seanslar</p>
          {sessions && sessions.length > 1 && (
            <button
              onClick={logoutAll}
              disabled={busy}
              className="text-sm text-red-600 hover:underline disabled:opacity-50"
            >
              Barchasidan chiqish
            </button>
          )}
        </div>
        <div className="flex flex-col gap-2">
          {(sessions ?? []).map((s) => (
            <div
              key={s.id}
              className="flex items-center justify-between rounded border p-3 text-sm"
            >
              <div>
                <p className="font-medium">
                  {s.device_info || "Noma'lum qurilma"}
                </p>
                <p className="text-xs text-neutral-500">
                  {s.ip_address || "—"} ·{" "}
                  {new Date(s.created_at).toLocaleString("uz-UZ", {
                    dateStyle: "medium",
                  })}
                </p>
              </div>
              <button
                onClick={() => revoke(s.id)}
                disabled={busy}
                className="rounded border px-3 py-1.5 text-xs font-medium text-red-600 hover:bg-red-50 disabled:opacity-50"
              >
                Chiqish
              </button>
            </div>
          ))}
          {sessions?.length === 0 && (
            <p className="text-sm text-neutral-400">Faol seans yo&apos;q</p>
          )}
        </div>
      </div>

      <div className="mb-6 rounded-lg border bg-white p-4">
        <p className="mb-3 font-medium">Telefon raqamini o&apos;zgartirish</p>
        {phoneMessage && (
          <p className="mb-2 text-sm text-green-700">{phoneMessage}</p>
        )}
        {phoneStep === "idle" ? (
          <form onSubmit={requestPhoneChange} className="flex gap-2">
            <input
              value={newPhone}
              onChange={(e) => setNewPhone(e.target.value)}
              placeholder="+998901234567"
              className="flex-1 rounded border px-3 py-2 text-sm"
              required
            />
            <button
              type="submit"
              disabled={busy}
              className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
            >
              Kod yuborish
            </button>
          </form>
        ) : (
          <form onSubmit={confirmPhoneChange} className="flex gap-2">
            <input
              value={code}
              onChange={(e) => setCode(e.target.value)}
              placeholder="6 xonali kod"
              maxLength={6}
              className="flex-1 rounded border px-3 py-2 text-sm"
              required
            />
            <button
              type="submit"
              disabled={busy}
              className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
            >
              Tasdiqlash
            </button>
          </form>
        )}
      </div>

      <div className="rounded-lg border bg-white p-4">
        <p className="mb-3 font-medium">Til</p>
        <div className="flex gap-2">
          {(Object.keys(LANGUAGE_LABELS) as Language[]).map((lang) => (
            <button
              key={lang}
              onClick={() => setLanguage(lang)}
              disabled={busy}
              className="rounded border px-3 py-1.5 text-sm hover:bg-neutral-50 disabled:opacity-50"
            >
              {LANGUAGE_LABELS[lang]}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
