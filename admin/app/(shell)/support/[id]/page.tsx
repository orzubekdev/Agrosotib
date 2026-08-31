"use client";

import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { ApiError, apiFetch } from "@/lib/api";
import {
  TICKET_PRIORITY_LABELS,
  TICKET_STATUS_LABELS,
  type SupportTicketDetail,
  type SupportTicketNoteRead,
  type SupportTicketPriority,
  type SupportTicketStatus,
} from "@/types/support";

export default function SupportTicketPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const [ticket, setTicket] = useState<SupportTicketDetail | null>(null);
  const [notes, setNotes] = useState<SupportTicketNoteRead[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  const [sending, setSending] = useState(false);
  const [newNote, setNewNote] = useState("");
  const [savingNote, setSavingNote] = useState(false);

  function load() {
    apiFetch<SupportTicketDetail>(`/admin/support/${params.id}`)
      .then(setTicket)
      .catch((err) =>
        setError(err instanceof ApiError ? err.message : "Yuklab bo'lmadi"),
      );
    apiFetch<SupportTicketNoteRead[]>(`/admin/support/${params.id}/notes`)
      .then(setNotes)
      .catch(() => {});
  }

  useEffect(load, [params.id]);

  async function addNote() {
    if (!newNote.trim()) return;
    setSavingNote(true);
    try {
      await apiFetch(`/admin/support/${params.id}/notes`, {
        method: "POST",
        body: { note: newNote.trim() },
      });
      setNewNote("");
      load();
    } finally {
      setSavingNote(false);
    }
  }

  async function reply() {
    if (!message.trim()) return;
    setSending(true);
    try {
      await apiFetch(`/admin/support/${params.id}/reply`, {
        method: "POST",
        body: { message },
      });
      setMessage("");
      load();
    } finally {
      setSending(false);
    }
  }

  async function setStatus(status: SupportTicketStatus) {
    await apiFetch(`/admin/support/${params.id}/status`, {
      method: "PATCH",
      body: { status },
    });
    load();
  }

  async function setPriority(priority: SupportTicketPriority) {
    await apiFetch(`/admin/support/${params.id}/priority`, {
      method: "PATCH",
      body: { priority },
    });
    load();
  }

  if (error) return <p className="text-red-600">{error}</p>;
  if (!ticket) return <p className="text-neutral-500">Yuklanmoqda...</p>;

  return (
    <div className="flex flex-col gap-4">
      <button
        onClick={() => router.back()}
        className="w-fit text-sm text-neutral-500 hover:underline"
      >
        ← Orqaga
      </button>

      <div>
        <h1 className="text-xl font-bold">{ticket.subject}</h1>
        <p className="text-xs text-neutral-400">
          {ticket.ticket_number}
          {ticket.escalated_at && (
            <span className="ml-2 rounded-full bg-red-100 px-2 py-0.5 text-red-700">
              SLA escalated
            </span>
          )}
        </p>
        <p className="mt-1 text-sm text-neutral-600">{ticket.description}</p>
      </div>

      <div className="flex flex-wrap gap-2">
        <label className="text-sm">
          Holat
          <select
            value={ticket.status}
            onChange={(e) => setStatus(e.target.value as SupportTicketStatus)}
            className="mt-1 block rounded border px-3 py-2"
          >
            {(Object.keys(TICKET_STATUS_LABELS) as SupportTicketStatus[]).map(
              (s) => (
                <option key={s} value={s}>
                  {TICKET_STATUS_LABELS[s]}
                </option>
              ),
            )}
          </select>
        </label>
        <label className="text-sm">
          Daraja
          <select
            value={ticket.priority}
            onChange={(e) =>
              setPriority(e.target.value as SupportTicketPriority)
            }
            className="mt-1 block rounded border px-3 py-2"
          >
            {(
              Object.keys(TICKET_PRIORITY_LABELS) as SupportTicketPriority[]
            ).map((p) => (
              <option key={p} value={p}>
                {TICKET_PRIORITY_LABELS[p]}
              </option>
            ))}
          </select>
        </label>
      </div>

      <div className="rounded-lg border bg-white p-4">
        <h2 className="mb-3 font-semibold">Xabarlar</h2>
        <div className="flex flex-col gap-2">
          {ticket.messages.map((m) => (
            <div
              key={m.id}
              className={`max-w-lg rounded-lg px-3 py-2 text-sm ${
                m.sender_id === ticket.user_id
                  ? "bg-neutral-100"
                  : "self-end bg-green-100"
              }`}
            >
              <p>
                {m.message_type === "SYSTEM" ? (
                  <span className="italic text-neutral-500">{m.content}</span>
                ) : (
                  m.content
                )}
              </p>
              <p className="mt-1 text-xs text-neutral-500">
                {new Date(m.created_at).toLocaleString("uz-UZ")}
              </p>
            </div>
          ))}
          {ticket.messages.length === 0 && (
            <p className="text-neutral-400">Xabarlar yo'q</p>
          )}
        </div>
        <div className="mt-4 flex gap-2">
          <textarea
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            placeholder="Javob yozing..."
            className="flex-1 rounded border px-3 py-2 text-sm"
            rows={2}
          />
          <button
            onClick={reply}
            disabled={sending || !message.trim()}
            className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white hover:bg-green-800 disabled:opacity-50"
          >
            Yuborish
          </button>
        </div>
      </div>

      <div className="rounded-lg border bg-amber-50 p-4">
        <h2 className="mb-1 font-semibold">Internal notes</h2>
        <p className="mb-3 text-xs text-neutral-500">
          Never visible to the ticket&apos;s user.
        </p>
        <div className="flex flex-col gap-2">
          {notes.map((n) => (
            <div
              key={n.id}
              className="rounded border bg-white px-3 py-2 text-sm"
            >
              <p>{n.note}</p>
              <p className="mt-1 text-xs text-neutral-400">
                {new Date(n.created_at).toLocaleString("uz-UZ")}
              </p>
            </div>
          ))}
          {notes.length === 0 && (
            <p className="text-sm text-neutral-400">No notes yet</p>
          )}
        </div>
        <div className="mt-3 flex gap-2">
          <input
            value={newNote}
            onChange={(e) => setNewNote(e.target.value)}
            placeholder="Add an internal note..."
            className="flex-1 rounded border px-3 py-2 text-sm"
          />
          <button
            onClick={addNote}
            disabled={savingNote || !newNote.trim()}
            className="rounded bg-neutral-800 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            Add
          </button>
        </div>
      </div>
    </div>
  );
}
