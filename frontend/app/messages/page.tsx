"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { apiFetch } from "@/lib/api";
import { isLoggedIn } from "@/lib/auth";
import type { Page } from "@/types/favorite";
import type {
  ConversationSummary,
  ConversationType,
} from "@/types/conversation";

const TYPE_LABELS: Record<ConversationType, string> = {
  BUYER_FARMER: "Fermer bilan",
  BUYER_DRIVER: "Haydovchi bilan",
  FARMER_DRIVER: "Haydovchi bilan",
  SUPPORT: "Qo'llab-quvvatlash",
};

function timeAgo(iso: string): string {
  const seconds = Math.floor((Date.now() - new Date(iso).getTime()) / 1000);
  if (seconds < 60) return "hozirgina";
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes} daq oldin`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} soat oldin`;
  return `${Math.floor(hours / 24)} kun oldin`;
}

/** Conversation inbox (Phase 14 spec §56) — not role-scoped, same as
 * /notifications: any logged-in user lands here and sees every
 * conversation (buyer<->farmer, buyer<->driver, farmer<->driver, support)
 * they're a participant of. */
export default function MessagesPage() {
  const router = useRouter();
  const [result, setResult] = useState<Page<ConversationSummary> | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!isLoggedIn()) router.replace("/login");
  }, [router]);

  useEffect(() => {
    setLoading(true);
    apiFetch<Page<ConversationSummary>>("/conversations?page_size=50")
      .then(setResult)
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <p className="text-neutral-500">Yuklanmoqda...</p>;

  const items = result?.items ?? [];

  return (
    <div className="mx-auto max-w-2xl px-4 py-6">
      <h1 className="mb-4 text-xl font-bold">Xabarlar</h1>

      {items.length === 0 && (
        <p className="text-neutral-500">Hozircha suhbatlar yo&apos;q</p>
      )}

      <div className="flex flex-col gap-2">
        {items.map(({ conversation, last_message, unread_count }) => (
          <Link
            key={conversation.id}
            href={`/messages/${conversation.id}`}
            className="flex items-center justify-between gap-3 rounded-lg border bg-white p-4 hover:bg-neutral-50"
          >
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2">
                <span className="font-medium">
                  {TYPE_LABELS[conversation.type]}
                </span>
                {unread_count > 0 && (
                  <span className="flex h-5 min-w-5 items-center justify-center rounded-full bg-green-700 px-1.5 text-xs font-bold text-white">
                    {unread_count > 99 ? "99+" : unread_count}
                  </span>
                )}
              </div>
              <p className="truncate text-sm text-neutral-500">
                {last_message ? last_message.content : "Xabarlar yo'q"}
              </p>
            </div>
            {last_message && (
              <span className="shrink-0 text-xs text-neutral-400">
                {timeAgo(last_message.created_at)}
              </span>
            )}
          </Link>
        ))}
      </div>
    </div>
  );
}
