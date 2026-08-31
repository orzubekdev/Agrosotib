"use client";

import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { ApiError, apiFetch } from "@/lib/api";
import {
  COMPLAINT_CATEGORY_LABELS,
  COMPLAINT_STATUS_LABELS,
  type ComplaintRead,
  type ComplaintStatus,
} from "@/types/complaints";

export default function ComplaintDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const [complaint, setComplaint] = useState<ComplaintRead | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);

  function load() {
    apiFetch<ComplaintRead>(`/admin/complaints/${params.id}`)
      .then((c) => {
        setComplaint(c);
        setNote(c.admin_note ?? "");
      })
      .catch((err) =>
        setError(err instanceof ApiError ? err.message : "Failed to load"),
      );
  }

  useEffect(load, [params.id]);

  async function setStatus(status: ComplaintStatus) {
    setBusy(true);
    try {
      await apiFetch(`/admin/complaints/${params.id}`, {
        method: "PATCH",
        body: { status },
      });
      load();
    } finally {
      setBusy(false);
    }
  }

  async function saveNote() {
    setBusy(true);
    try {
      await apiFetch(`/admin/complaints/${params.id}`, {
        method: "PATCH",
        body: { admin_note: note },
      });
      load();
    } finally {
      setBusy(false);
    }
  }

  if (error) return <p className="text-red-600">{error}</p>;
  if (!complaint) return <p className="text-neutral-500">Loading...</p>;

  return (
    <div className="flex max-w-xl flex-col gap-4">
      <button
        onClick={() => router.back()}
        className="w-fit text-sm text-neutral-500 hover:underline"
      >
        ← Back
      </button>

      <div>
        <h1 className="text-xl font-bold">
          {complaint.category
            ? COMPLAINT_CATEGORY_LABELS[complaint.category]
            : complaint.reason}
        </h1>
        <p className="mt-1 text-sm text-neutral-600">
          {complaint.description || "No description"}
        </p>
      </div>

      <div className="grid grid-cols-2 gap-2 rounded-lg border bg-white p-4 text-sm">
        <div>
          <span className="text-neutral-500">Order:</span> {complaint.order_id}
        </div>
        <div>
          <span className="text-neutral-500">Filed by:</span>{" "}
          {complaint.created_by_user_id}
        </div>
        <div>
          <span className="text-neutral-500">Against:</span>{" "}
          {complaint.against_user_id ?? "No driver resolved"}
        </div>
        <div>
          <span className="text-neutral-500">Filed:</span>{" "}
          {new Date(complaint.created_at).toLocaleString("uz-UZ")}
        </div>
      </div>

      <label className="text-sm">
        Status
        <select
          value={complaint.status}
          onChange={(e) => setStatus(e.target.value as ComplaintStatus)}
          disabled={busy}
          className="mt-1 block rounded border px-3 py-2"
        >
          {(Object.keys(COMPLAINT_STATUS_LABELS) as ComplaintStatus[]).map(
            (s) => (
              <option key={s} value={s}>
                {COMPLAINT_STATUS_LABELS[s]}
              </option>
            ),
          )}
        </select>
      </label>

      <div className="rounded-lg border bg-white p-4">
        <label className="text-sm font-medium">
          Admin note
          <textarea
            value={note}
            onChange={(e) => setNote(e.target.value)}
            rows={3}
            className="mt-1 w-full rounded border px-3 py-2 text-sm"
          />
        </label>
        <button
          onClick={saveNote}
          disabled={busy}
          className="mt-2 rounded bg-green-700 px-4 py-2 text-sm font-medium text-white hover:bg-green-800 disabled:opacity-50"
        >
          Save note
        </button>
      </div>
    </div>
  );
}
