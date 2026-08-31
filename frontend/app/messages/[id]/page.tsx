"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { ApiError, apiFetch } from "@/lib/api";
import { getCurrentUserId } from "@/lib/auth";
import { useRealtimeSocket } from "@/lib/ws";
import type {
  ConversationRead,
  ConversationType,
  CursorPage,
  MessageRead,
} from "@/types/conversation";
import {
  MESSAGE_REPORT_REASON_LABELS,
  type MessageReportReason,
} from "@/types/conversation";

const TYPE_LABELS: Record<ConversationType, string> = {
  BUYER_FARMER: "Fermer bilan suhbat",
  BUYER_DRIVER: "Haydovchi bilan suhbat",
  FARMER_DRIVER: "Haydovchi bilan suhbat",
  SUPPORT: "Qo'llab-quvvatlash",
};

const TIME_FORMAT = new Intl.DateTimeFormat("uz-UZ", {
  hour: "2-digit",
  minute: "2-digit",
});

export default function ConversationDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [conversation, setConversation] = useState<ConversationRead | null>(
    null,
  );
  const [messages, setMessages] = useState<MessageRead[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reportingId, setReportingId] = useState<string | null>(null);
  const [reportReason, setReportReason] = useState<MessageReportReason>("SPAM");
  const myUserId = useRef(getCurrentUserId());
  const bottomRef = useRef<HTMLDivElement>(null);

  function load() {
    if (!id) return;
    apiFetch<ConversationRead>(`/conversations/${id}`)
      .then(setConversation)
      .catch((err) =>
        setError(err instanceof ApiError ? err.message : "Xatolik"),
      );
    apiFetch<CursorPage>(`/conversations/${id}/messages?limit=50`)
      .then((page) => {
        setMessages([...page.items].reverse());
        apiFetch(`/conversations/${id}/read`, { method: "POST" }).catch(
          () => {},
        );
      })
      .catch(() => {});
  }

  useEffect(load, [id]);
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length]);

  useRealtimeSocket(id ? [`conversation:${id}`] : [], (event) => {
    if (event.event === "message.created" || event.event === "message.deleted")
      load();
  });

  async function send(e: React.FormEvent) {
    e.preventDefault();
    if (!text.trim() || !id) return;
    setBusy(true);
    setError(null);
    try {
      await apiFetch(`/conversations/${id}/messages`, {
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

  async function submitReport(messageId: string) {
    try {
      await apiFetch(`/messages/${messageId}/report?conversation_id=${id}`, {
        method: "POST",
        body: { reason: reportReason },
      });
      setReportingId(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik");
    }
  }

  if (!conversation)
    return (
      <p className="mx-auto max-w-2xl px-4 py-6 text-neutral-500">
        Yuklanmoqda...
      </p>
    );

  const writable = conversation.status === "ACTIVE";

  return (
    <div className="mx-auto max-w-2xl px-4 py-6">
      <Link
        href="/messages"
        className="mb-4 inline-block text-sm text-green-700 hover:underline"
      >
        ← Xabarlar
      </Link>

      <h1 className="mb-4 text-xl font-bold">
        {TYPE_LABELS[conversation.type]}
      </h1>

      {error && (
        <p className="mb-3 rounded bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
        </p>
      )}

      <div className="flex flex-col rounded-lg border bg-white">
        <div className="max-h-[28rem] min-h-[12rem] flex-1 overflow-y-auto p-3">
          {messages.length === 0 && (
            <p className="text-center text-sm text-neutral-400">
              Xabarlar yo&apos;q
            </p>
          )}
          <div className="flex flex-col gap-2">
            {messages.map((m) => {
              const mine = m.sender_id === myUserId.current;
              if (m.message_type === "SYSTEM") {
                return (
                  <p
                    key={m.id}
                    className="text-center text-xs text-neutral-400"
                  >
                    {m.content}
                  </p>
                );
              }
              return (
                <div
                  key={m.id}
                  className={`group flex ${mine ? "justify-end" : "justify-start"}`}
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
                        <span className="italic opacity-70">
                          O&apos;chirildi
                        </span>
                      ) : (
                        m.content
                      )}
                    </p>
                    <div
                      className={`mt-1 flex items-center gap-2 text-[10px] ${mine ? "text-green-100" : "text-neutral-400"}`}
                    >
                      <span>
                        {TIME_FORMAT.format(new Date(m.created_at))}
                        {m.edited_at && " · tahrirlangan"}
                      </span>
                      {!mine && !m.deleted_at && (
                        <button
                          onClick={() => setReportingId(m.id)}
                          className="opacity-0 group-hover:opacity-100 hover:underline"
                        >
                          Shikoyat
                        </button>
                      )}
                    </div>
                    {reportingId === m.id && (
                      <div className="mt-2 flex flex-col gap-1 rounded bg-white/90 p-2 text-neutral-900">
                        <select
                          value={reportReason}
                          onChange={(e) =>
                            setReportReason(
                              e.target.value as MessageReportReason,
                            )
                          }
                          className="rounded border px-2 py-1 text-xs"
                        >
                          {(
                            Object.keys(
                              MESSAGE_REPORT_REASON_LABELS,
                            ) as MessageReportReason[]
                          ).map((r) => (
                            <option key={r} value={r}>
                              {MESSAGE_REPORT_REASON_LABELS[r]}
                            </option>
                          ))}
                        </select>
                        <div className="flex gap-2">
                          <button
                            onClick={() => submitReport(m.id)}
                            className="rounded bg-red-600 px-2 py-1 text-xs font-medium text-white"
                          >
                            Yuborish
                          </button>
                          <button
                            onClick={() => setReportingId(null)}
                            className="rounded border px-2 py-1 text-xs"
                          >
                            Bekor qilish
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
            <div ref={bottomRef} />
          </div>
        </div>

        {writable ? (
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
        ) : (
          <p className="border-t px-3 py-2 text-center text-xs text-neutral-400">
            Bu suhbat tugagan — chat faqat o&apos;qish uchun
          </p>
        )}
      </div>
    </div>
  );
}
