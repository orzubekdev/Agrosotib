"use client";

import Link from "next/link";
import { useState } from "react";

import { useNotifications } from "@/hooks/useNotifications";
import { NOTIFICATION_TYPE_LABELS } from "@/types/notification";

function timeAgo(iso: string): string {
  const seconds = Math.floor((Date.now() - new Date(iso).getTime()) / 1000);
  if (seconds < 60) return "hozirgina";
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes} daq oldin`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} soat oldin`;
  return `${Math.floor(hours / 24)} kun oldin`;
}

/** Header bell — unread badge + a short dropdown of recent notifications
 * (Phase 9 spec §35). Drop this into any role's layout header. */
export function NotificationBell() {
  const { unreadCount, recent, markRead, markAllRead } = useNotifications();
  const [open, setOpen] = useState(false);

  return (
    <div className="relative">
      <button
        onClick={() => setOpen((v) => !v)}
        className="relative rounded px-2 py-1.5 text-lg hover:bg-neutral-100"
        aria-label="Bildirishnomalar"
      >
        🔔
        {unreadCount > 0 && (
          <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-red-600 px-1 text-[10px] font-bold text-white">
            {unreadCount > 99 ? "99+" : unreadCount}
          </span>
        )}
      </button>

      {open && (
        <>
          <div className="fixed inset-0 z-10" onClick={() => setOpen(false)} />
          <div className="absolute right-0 z-20 mt-2 w-80 rounded-lg border bg-white shadow-lg">
            <div className="flex items-center justify-between border-b px-3 py-2">
              <span className="text-sm font-semibold">Bildirishnomalar</span>
              {unreadCount > 0 && (
                <button
                  onClick={() => markAllRead()}
                  className="text-xs text-green-700 hover:underline"
                >
                  Barchasini o'qilgan deb belgilash
                </button>
              )}
            </div>
            <div className="max-h-80 overflow-y-auto">
              {recent.length === 0 && (
                <p className="px-3 py-4 text-center text-sm text-neutral-500">
                  Bildirishnomalar yo'q
                </p>
              )}
              {recent.map((n) => (
                <button
                  key={n.id}
                  onClick={() => !n.is_read && markRead(n.id)}
                  className={`block w-full border-b px-3 py-2 text-left text-sm last:border-b-0 hover:bg-neutral-50 ${
                    n.is_read ? "" : "bg-green-50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-neutral-800">
                      {NOTIFICATION_TYPE_LABELS[n.type] ?? n.title}
                    </span>
                    <span className="shrink-0 text-xs text-neutral-400">
                      {timeAgo(n.created_at)}
                    </span>
                  </div>
                  <p className="mt-0.5 text-neutral-600">{n.body}</p>
                </button>
              ))}
            </div>
            <Link
              href="/notifications"
              onClick={() => setOpen(false)}
              className="block border-t px-3 py-2 text-center text-sm font-medium text-green-700 hover:bg-neutral-50"
            >
              Barchasini ko'rish
            </Link>
          </div>
        </>
      )}
    </div>
  );
}
