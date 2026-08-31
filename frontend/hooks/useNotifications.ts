"use client";

import { useCallback, useEffect, useState } from "react";

import { apiFetch } from "@/lib/api";
import { isLoggedIn } from "@/lib/auth";
import { useRealtimeSocket } from "@/lib/ws";
import type { Page } from "@/types/favorite";
import type { NotificationRead } from "@/types/notification";
import { useCurrentUser } from "./useCurrentUser";

/** Unread count + recent notifications, kept live via the `user:{id}`
 * WebSocket channel (Phase 9 spec §26 — "WebSocket orqali count update
 * qilinsin") with a REST refetch as the source of truth on every event
 * (simple, correct, and avoids the bell ever drifting from the server). */
export function useNotifications() {
  const { user } = useCurrentUser();
  const [unreadCount, setUnreadCount] = useState(0);
  const [recent, setRecent] = useState<NotificationRead[]>([]);

  const refetch = useCallback(async () => {
    if (!isLoggedIn()) return;
    const [countResult, listResult] = await Promise.all([
      apiFetch<{ count: number }>("/notifications/unread-count"),
      apiFetch<Page<NotificationRead>>("/notifications?page_size=10"),
    ]);
    setUnreadCount(countResult.count);
    setRecent(listResult.items);
  }, []);

  useEffect(() => {
    refetch();
  }, [refetch]);

  const channels = user ? [`user:${user.id}`] : [];
  useRealtimeSocket(channels, () => {
    // Any event on our own channel might mean a new notification —
    // ORDER_STATUS_CHANGED, NOTIFICATION_CREATED, driver offer events, etc.
    // A full refetch is simple and correct at this notification volume.
    refetch();
  });

  async function markRead(id: string) {
    await apiFetch(`/notifications/${id}/read`, { method: "POST" });
    refetch();
  }

  async function markAllRead() {
    await apiFetch("/notifications/read-all", { method: "POST" });
    refetch();
  }

  return { unreadCount, recent, refetch, markRead, markAllRead };
}
