"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { apiFetch } from "@/lib/api";
import { isLoggedIn } from "@/lib/auth";
import type { Page } from "@/types/favorite";
import { NOTIFICATION_TYPE_LABELS, type NotificationRead } from "@/types/notification";

type Filter = "ALL" | "UNREAD";

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString("uz-UZ", { dateStyle: "medium", timeStyle: "short" });
}

/** Notification Center (Phase 9 spec §36) — All/Unread filter, mark
 * read/delete per item. Not role-scoped: any logged-in user (buyer, farmer,
 * driver, admin) lands here from the header bell. */
export default function NotificationsPage() {
  const router = useRouter();
  const [result, setResult] = useState<Page<NotificationRead> | null>(null);
  const [filter, setFilter] = useState<Filter>("ALL");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!isLoggedIn()) router.replace("/login");
  }, [router]);

  const load = useCallback((f: Filter) => {
    setLoading(true);
    const query = f === "UNREAD" ? "&is_read=false" : "";
    apiFetch<Page<NotificationRead>>(`/notifications?page_size=50${query}`)
      .then(setResult)
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => load(filter), [filter, load]);

  async function markRead(id: string) {
    await apiFetch(`/notifications/${id}/read`, { method: "POST" });
    load(filter);
  }

  async function markAllRead() {
    await apiFetch("/notifications/read-all", { method: "POST" });
    load(filter);
  }

  async function remove(id: string) {
    await apiFetch(`/notifications/${id}`, { method: "DELETE" });
    load(filter);
  }

  const items = result?.items ?? [];

  return (
    <div className="mx-auto max-w-2xl px-4 py-6">
      <div className="mb-4 flex items-center justify-between">
        <h1 className="text-xl font-bold">Bildirishnomalar</h1>
        <button onClick={markAllRead} className="text-sm text-green-700 hover:underline">
          Barchasini o'qilgan deb belgilash
        </button>
      </div>

      <div className="mb-4 flex gap-2">
        {(["ALL", "UNREAD"] as Filter[]).map((f) => (
          <button
            key={f}
            onClick={() => setFilter(f)}
            className={`rounded-full px-3 py-1 text-sm font-medium ${
              filter === f ? "bg-green-700 text-white" : "bg-neutral-100 text-neutral-600"
            }`}
          >
            {f === "ALL" ? "Barchasi" : "O'qilmagan"}
          </button>
        ))}
      </div>

      {loading && <p className="text-neutral-500">Yuklanmoqda...</p>}
      {!loading && items.length === 0 && (
        <p className="text-neutral-500">Bildirishnomalar yo'q</p>
      )}

      <div className="flex flex-col gap-2">
        {items.map((n) => (
          <div
            key={n.id}
            className={`rounded-lg border p-3 ${n.is_read ? "bg-white" : "border-green-200 bg-green-50"}`}
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="font-medium text-neutral-800">
                  {NOTIFICATION_TYPE_LABELS[n.type] ?? n.title}
                </p>
                <p className="text-sm text-neutral-600">{n.body}</p>
                <p className="mt-1 text-xs text-neutral-400">{formatDate(n.created_at)}</p>
              </div>
              <div className="flex shrink-0 gap-2 text-xs">
                {!n.is_read && (
                  <button
                    onClick={() => markRead(n.id)}
                    className="text-green-700 hover:underline"
                  >
                    O'qilgan
                  </button>
                )}
                <button onClick={() => remove(n.id)} className="text-red-600 hover:underline">
                  O'chirish
                </button>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
