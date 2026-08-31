"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Pagination } from "@/components/Pagination";
import { apiFetch } from "@/lib/api";
import type { Page } from "@/types/common";
import {
  COMPLAINT_CATEGORY_LABELS,
  COMPLAINT_STATUS_LABELS,
  type ComplaintRead,
  type ComplaintStatus,
} from "@/types/complaints";

export default function ComplaintsPage() {
  const [result, setResult] = useState<Page<ComplaintRead> | null>(null);
  const [status, setStatus] = useState<ComplaintStatus | "">("OPEN");
  const [page, setPage] = useState(1);

  useEffect(() => {
    const params = new URLSearchParams({ page: String(page), page_size: "20" });
    if (status) params.set("status", status);
    apiFetch<Page<ComplaintRead>>(`/admin/complaints?${params}`).then(
      setResult,
    );
  }, [status, page]);

  const items = result?.items ?? [];

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-xl font-bold">Driver complaints</h1>

      <div className="flex flex-wrap gap-2">
        <select
          value={status}
          onChange={(e) => {
            setStatus(e.target.value as ComplaintStatus | "");
            setPage(1);
          }}
          className="rounded border px-3 py-2 text-sm"
        >
          <option value="">All statuses</option>
          {(Object.keys(COMPLAINT_STATUS_LABELS) as ComplaintStatus[]).map(
            (s) => (
              <option key={s} value={s}>
                {COMPLAINT_STATUS_LABELS[s]}
              </option>
            ),
          )}
        </select>
      </div>

      <div className="overflow-x-auto rounded-lg border bg-white">
        <table className="w-full text-sm">
          <thead className="border-b bg-neutral-50 text-left text-neutral-500">
            <tr>
              <th className="px-4 py-2">Category</th>
              <th className="px-4 py-2">Description</th>
              <th className="px-4 py-2">Status</th>
              <th className="px-4 py-2">Filed</th>
            </tr>
          </thead>
          <tbody>
            {items.map((c) => (
              <tr
                key={c.id}
                className="border-b last:border-0 hover:bg-neutral-50"
              >
                <td className="px-4 py-2">
                  <Link
                    href={`/complaints/${c.id}`}
                    className="font-medium text-green-700 hover:underline"
                  >
                    {c.category
                      ? COMPLAINT_CATEGORY_LABELS[c.category]
                      : c.reason}
                  </Link>
                </td>
                <td className="max-w-xs truncate px-4 py-2 text-neutral-600">
                  {c.description || "—"}
                </td>
                <td className="px-4 py-2">
                  <span className="rounded-full bg-neutral-100 px-2 py-0.5 text-xs">
                    {COMPLAINT_STATUS_LABELS[c.status]}
                  </span>
                </td>
                <td className="px-4 py-2 text-neutral-500">
                  {new Date(c.created_at).toLocaleDateString("uz-UZ")}
                </td>
              </tr>
            ))}
            {items.length === 0 && (
              <tr>
                <td
                  colSpan={4}
                  className="px-4 py-6 text-center text-neutral-400"
                >
                  No complaints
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
