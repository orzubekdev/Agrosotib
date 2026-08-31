"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { ApiError, apiFetch } from "@/lib/api";
import { getCurrentUserId } from "@/lib/auth";
import type { MessageRead } from "@/types/conversation";
import { SUPPORT_STATUS_LABELS, type SupportTicketRead } from "@/types/support";

interface SupportTicketDetail extends SupportTicketRead {
  messages: MessageRead[];
}

const TIME_FORMAT = new Intl.DateTimeFormat("uz-UZ", {
  hour: "2-digit",
  minute: "2-digit",
});

export default function SupportTicketDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [ticket, setTicket] = useState<SupportTicketDetail | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const myUserId = useRef(getCurrentUserId());
  const bottomRef = useRef<HTMLDivElement>(null);

  function load() {
    apiFetch<SupportTicketDetail>(`/support/tickets/${id}`)
      .then(setTicket)
      .catch((err) =>
        setError(err instanceof ApiError ? err.message : "Xatolik"),
      );
  }

  useEffect(load, [id]);
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [ticket?.messages.length]);

  async function send(e: React.FormEvent) {
    e.preventDefault();
    if (!text.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await apiFetch(`/support/tickets/${id}/messages`, {
        method: "POST",
        body: { message: text.trim() },
      });
      setText("");
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xabar yuborilmadi");
    } finally {
      setBusy(false);
    }
  }

  if (!ticket)
    return (
      <p className="mx-auto max-w-2xl px-4 py-6 text-neutral-500">
        Yuklanmoqda...
      </p>
    );

  const closed = ticket.status === "CLOSED" || ticket.status === "RESOLVED";

  return (
    <div className="mx-auto max-w-2xl px-4 py-6">
      <Link
        href="/support"
        className="mb-4 inline-block text-sm text-green-700 hover:underline"
      >
        ← Qo&apos;llab-quvvatlash
      </Link>

      <div className="mb-4 flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold">{ticket.subject}</h1>
          <p className="text-sm text-neutral-500">{ticket.ticket_number}</p>
        </div>
        <span className="rounded-full bg-neutral-100 px-3 py-1 text-sm font-medium">
          {SUPPORT_STATUS_LABELS[ticket.status]}
        </span>
      </div>

      {error && (
        <p className="mb-3 rounded bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
        </p>
      )}

      <div className="flex flex-col rounded-lg border bg-white">
        <div className="max-h-[28rem] min-h-[12rem] flex-1 overflow-y-auto p-3">
          <div className="flex flex-col gap-2">
            {ticket.messages.map((m) => {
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
                  className={`flex ${mine ? "justify-end" : "justify-start"}`}
                >
                  <div
                    className={`max-w-[75%] rounded-lg px-3 py-2 text-sm ${
                      mine
                        ? "bg-green-700 text-white"
                        : "bg-neutral-100 text-neutral-900"
                    }`}
                  >
                    <p>{m.content}</p>
                    <p
                      className={`mt-1 text-[10px] ${mine ? "text-green-100" : "text-neutral-400"}`}
                    >
                      {TIME_FORMAT.format(new Date(m.created_at))}
                    </p>
                  </div>
                </div>
              );
            })}
            <div ref={bottomRef} />
          </div>
        </div>

        {closed ? (
          <p className="border-t px-3 py-2 text-center text-xs text-neutral-400">
            Ariza yopilgan — yangi xabar yozsangiz qayta ochiladi
          </p>
        ) : null}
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
      </div>
    </div>
  );
}
