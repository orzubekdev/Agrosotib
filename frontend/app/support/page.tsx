"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { ApiError, apiFetch } from "@/lib/api";
import { isLoggedIn } from "@/lib/auth";
import type { Page } from "@/types/favorite";
import {
  SUPPORT_CATEGORY_LABELS,
  SUPPORT_STATUS_LABELS,
  type SupportTicketCategory,
  type SupportTicketRead,
} from "@/types/support";

/** Support ticket list + creation (Phase 14 spec §99). Not role-scoped —
 * any logged-in user can open a ticket. */
export default function SupportPage() {
  const router = useRouter();
  const [result, setResult] = useState<Page<SupportTicketRead> | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [category, setCategory] = useState<SupportTicketCategory>("ORDER");
  const [subject, setSubject] = useState("");
  const [description, setDescription] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isLoggedIn()) router.replace("/login");
  }, [router]);

  function load() {
    apiFetch<Page<SupportTicketRead>>("/support/tickets?page_size=50").then(
      setResult,
    );
  }

  useEffect(load, []);

  async function createTicket(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const ticket = await apiFetch<SupportTicketRead>("/support/tickets", {
        method: "POST",
        body: { category, subject, description },
      });
      setShowForm(false);
      setSubject("");
      setDescription("");
      load();
      router.push(`/support/${ticket.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik");
    } finally {
      setBusy(false);
    }
  }

  const items = result?.items ?? [];

  return (
    <div className="mx-auto max-w-2xl px-4 py-6">
      <div className="mb-4 flex items-center justify-between">
        <h1 className="text-xl font-bold">Qo&apos;llab-quvvatlash</h1>
        <button
          onClick={() => setShowForm((v) => !v)}
          className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white hover:bg-green-800"
        >
          {showForm ? "Bekor qilish" : "Yangi ariza"}
        </button>
      </div>

      {showForm && (
        <form
          onSubmit={createTicket}
          className="mb-6 flex flex-col gap-3 rounded-lg border bg-white p-4"
        >
          {error && (
            <p className="rounded bg-red-50 px-3 py-2 text-sm text-red-700">
              {error}
            </p>
          )}
          <label className="text-sm font-medium">
            Kategoriya
            <select
              value={category}
              onChange={(e) =>
                setCategory(e.target.value as SupportTicketCategory)
              }
              className="mt-1 w-full rounded border px-3 py-2"
            >
              {(
                Object.keys(SUPPORT_CATEGORY_LABELS) as SupportTicketCategory[]
              ).map((c) => (
                <option key={c} value={c}>
                  {SUPPORT_CATEGORY_LABELS[c]}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm font-medium">
            Mavzu
            <input
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              required
              minLength={3}
              className="mt-1 w-full rounded border px-3 py-2"
            />
          </label>
          <label className="text-sm font-medium">
            Tavsif
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              required
              rows={4}
              className="mt-1 w-full rounded border px-3 py-2"
            />
          </label>
          <button
            type="submit"
            disabled={busy}
            className="w-fit rounded bg-green-700 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            {busy ? "Yuborilmoqda..." : "Yuborish"}
          </button>
        </form>
      )}

      <div className="flex flex-col gap-2">
        {items.map((t) => (
          <Link
            key={t.id}
            href={`/support/${t.id}`}
            className="flex items-center justify-between gap-3 rounded-lg border bg-white p-4 hover:bg-neutral-50"
          >
            <div className="min-w-0">
              <p className="font-medium">{t.subject}</p>
              <p className="text-xs text-neutral-500">
                {t.ticket_number} · {SUPPORT_CATEGORY_LABELS[t.category]}
              </p>
            </div>
            <span className="shrink-0 rounded-full bg-neutral-100 px-2 py-0.5 text-xs">
              {SUPPORT_STATUS_LABELS[t.status]}
            </span>
          </Link>
        ))}
        {items.length === 0 && (
          <p className="text-neutral-400">Arizalar yo&apos;q</p>
        )}
      </div>
    </div>
  );
}
