"use client";

import { useEffect, useState } from "react";

import { Pagination } from "@/components/Pagination";
import { apiFetch } from "@/lib/api";
import type { Page } from "@/types/common";
import {
  ANNOUNCEMENT_TARGET_LABELS,
  type AnnouncementRead,
  type AnnouncementTarget,
} from "@/types/communication";

export default function AnnouncementsPage() {
  const [result, setResult] = useState<Page<AnnouncementRead> | null>(null);
  const [page, setPage] = useState(1);
  const [showForm, setShowForm] = useState(false);
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [target, setTarget] = useState<AnnouncementTarget>("ALL");
  const [scheduledAt, setScheduledAt] = useState("");
  const [busy, setBusy] = useState(false);

  function load() {
    apiFetch<Page<AnnouncementRead>>(
      `/admin/announcements?page=${page}&page_size=20`,
    ).then(setResult);
  }

  useEffect(load, [page]);

  async function create() {
    setBusy(true);
    try {
      await apiFetch("/admin/announcements", {
        method: "POST",
        body: {
          title,
          body,
          target,
          scheduled_at: scheduledAt
            ? new Date(scheduledAt).toISOString()
            : null,
        },
      });
      setShowForm(false);
      setTitle("");
      setBody("");
      setScheduledAt("");
      load();
    } finally {
      setBusy(false);
    }
  }

  const items = result?.items ?? [];

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-bold">Announcements</h1>
        <button
          onClick={() => setShowForm((v) => !v)}
          className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white hover:bg-green-800"
        >
          {showForm ? "Cancel" : "New announcement"}
        </button>
      </div>

      {showForm && (
        <div className="flex flex-col gap-3 rounded-lg border bg-white p-4">
          <label className="text-sm">
            Title
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="mt-1 block w-full rounded border px-3 py-2"
            />
          </label>
          <label className="text-sm">
            Body
            <textarea
              value={body}
              onChange={(e) => setBody(e.target.value)}
              rows={3}
              className="mt-1 block w-full rounded border px-3 py-2"
            />
          </label>
          <label className="text-sm">
            Target
            <select
              value={target}
              onChange={(e) => setTarget(e.target.value as AnnouncementTarget)}
              className="mt-1 block w-full rounded border px-3 py-2"
            >
              {(
                Object.keys(ANNOUNCEMENT_TARGET_LABELS) as AnnouncementTarget[]
              ).map((t) => (
                <option key={t} value={t}>
                  {ANNOUNCEMENT_TARGET_LABELS[t]}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            Schedule for (optional — leave blank to send immediately)
            <input
              type="datetime-local"
              value={scheduledAt}
              onChange={(e) => setScheduledAt(e.target.value)}
              className="mt-1 block w-full rounded border px-3 py-2"
            />
          </label>
          <button
            onClick={create}
            disabled={busy || !title || !body}
            className="w-fit rounded bg-green-700 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            {busy ? "Sending..." : "Send"}
          </button>
        </div>
      )}

      <div className="overflow-x-auto rounded-lg border bg-white">
        <table className="w-full text-sm">
          <thead className="border-b bg-neutral-50 text-left text-neutral-500">
            <tr>
              <th className="px-4 py-2">Title</th>
              <th className="px-4 py-2">Target</th>
              <th className="px-4 py-2">Scheduled</th>
              <th className="px-4 py-2">Sent</th>
            </tr>
          </thead>
          <tbody>
            {items.map((a) => (
              <tr
                key={a.id}
                className="border-b last:border-0 hover:bg-neutral-50"
              >
                <td className="px-4 py-2 font-medium">{a.title}</td>
                <td className="px-4 py-2">
                  {ANNOUNCEMENT_TARGET_LABELS[a.target]}
                </td>
                <td className="px-4 py-2 text-neutral-500">
                  {a.scheduled_at
                    ? new Date(a.scheduled_at).toLocaleString("uz-UZ")
                    : "—"}
                </td>
                <td className="px-4 py-2">
                  <span
                    className={`rounded-full px-2 py-0.5 text-xs ${
                      a.sent_at
                        ? "bg-green-100 text-green-800"
                        : "bg-neutral-100"
                    }`}
                  >
                    {a.sent_at ? "Sent" : "Pending"}
                  </span>
                </td>
              </tr>
            ))}
            {items.length === 0 && (
              <tr>
                <td
                  colSpan={4}
                  className="px-4 py-6 text-center text-neutral-400"
                >
                  No announcements
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {result && (
        <Pagination
          page={result.page}
          pages={result.pages}
          total={result.total}
          onChange={setPage}
        />
      )}
    </div>
  );
}
