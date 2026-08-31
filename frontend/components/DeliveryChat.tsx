"use client";

import { useEffect, useRef, useState } from "react";

import { getCurrentUserId } from "@/lib/auth";
import { ApiError, apiFetch } from "@/lib/api";
import { useRealtimeSocket } from "@/lib/ws";
import type {
  ConversationRead,
  ConversationType,
  CursorPage,
  MessageRead,
} from "@/types/conversation";

const TIME_FORMAT = new Intl.DateTimeFormat("uz-UZ", {
  hour: "2-digit",
  minute: "2-digit",
});

/** Buyer<->farmer/driver chat for one order (Phase 14 spec §2-9). Resolves
 * (get-or-creates) the right `Conversation` for `orderId`/`conversationType`
 * on mount, then drives everything else through the generic
 * `/api/v1/conversations/{id}/*` surface — the same component serves every
 * BUYER_FARMER/BUYER_DRIVER/FARMER_DRIVER pairing, just with a different
 * `conversationType`. */
export default function DeliveryChat({
  orderId,
  conversationType,
  disabled,
}: {
  orderId: string | null;
  conversationType: ConversationType;
  disabled?: boolean;
}) {
  const [conversation, setConversation] = useState<ConversationRead | null>(
    null,
  );
  const [messages, setMessages] = useState<MessageRead[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [unavailable, setUnavailable] = useState(false);
  const myUserId = useRef(getCurrentUserId());
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!orderId) return;
    apiFetch<ConversationRead>("/conversations", {
      method: "POST",
      body: { type: conversationType, order_id: orderId },
    })
      .then(setConversation)
      .catch(() => setUnavailable(true));
  }, [orderId, conversationType]);

  function load() {
    if (!conversation) return;
    apiFetch<CursorPage>(`/conversations/${conversation.id}/messages?limit=50`)
      .then((page) => {
        setMessages([...page.items].reverse());
        apiFetch(`/conversations/${conversation.id}/read`, {
          method: "POST",
        }).catch(() => {});
      })
      .catch(() => {});
  }

  useEffect(load, [conversation]);
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length]);

  useRealtimeSocket(
    conversation ? [`conversation:${conversation.id}`] : [],
    (event) => {
      if (
        event.event === "message.created" ||
        event.event === "message.deleted"
      )
        load();
    },
  );

  async function send(e: React.FormEvent) {
    e.preventDefault();
    if (!text.trim() || !conversation) return;
    setBusy(true);
    setError(null);
    try {
      await apiFetch(`/conversations/${conversation.id}/messages`, {
        method: "POST",
        body: { content: text.trim() },
      });
      setText("");
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xabar yuborilmadi");
    } finally {
      setBusy(false);
    }
  }

  if (unavailable) return null;
  if (!conversation)
    return <p className="text-sm text-neutral-400">Chat yuklanmoqda...</p>;

  return (
    <div className="flex flex-col rounded-lg border bg-white">
      <div className="max-h-80 min-h-[8rem] flex-1 overflow-y-auto p-3">
        {messages.length === 0 && (
          <p className="text-center text-sm text-neutral-400">
            Xabarlar yo&apos;q
          </p>
        )}
        <div className="flex flex-col gap-2">
          {messages.map((m) => {
            const mine = m.sender_id === myUserId.current;
            const isSystem = m.message_type === "SYSTEM";
            if (isSystem) {
              return (
                <p key={m.id} className="text-center text-xs text-neutral-400">
                  {m.content}
                </p>
              );
            }
            return (
              <div
                key={m.id}
                className={`flex ${mine ? "justify-end" : "justify-start"}`}
              >
                <div
                  className={`max-w-[75%] rounded-lg px-3 py-2 text-sm ${
                    mine
                      ? "bg-green-700 text-white"
                      : "bg-neutral-100 text-neutral-900"
                  }`}
                >
                  <p>
                    {m.deleted_at ? (
                      <span className="italic opacity-70">O&apos;chirildi</span>
                    ) : (
                      m.content
                    )}
                  </p>
                  <p
                    className={`mt-1 text-[10px] ${mine ? "text-green-100" : "text-neutral-400"}`}
                  >
                    {TIME_FORMAT.format(new Date(m.created_at))}
                    {m.edited_at && " · tahrirlangan"}
                    {mine && m.status === "READ" && " · o'qildi"}
                  </p>
                </div>
              </div>
            );
          })}
          <div ref={bottomRef} />
        </div>
      </div>

      {error && <p className="px-3 pb-1 text-xs text-red-600">{error}</p>}

      {disabled ? (
        <p className="border-t px-3 py-2 text-center text-xs text-neutral-400">
          Bu suhbat tugagan — chat faqat o&apos;qish uchun
        </p>
      ) : (
        <form onSubmit={send} className="flex gap-2 border-t p-2">
          <input
            className="flex-1 rounded border px-3 py-2 text-sm"
            placeholder="Xabar yozing..."
            value={text}
            onChange={(e) => setText(e.target.value)}
            maxLength={2000}
          />
          <button
            type="submit"
            disabled={busy || !text.trim()}
            className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white hover:bg-green-800 disabled:opacity-50"
          >
            Yuborish
          </button>
        </form>
      )}
    </div>
  );
}
