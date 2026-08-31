"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Pagination } from "@/components/Pagination";
import { apiFetch } from "@/lib/api";
import type { Page } from "@/types/common";
import {
  TICKET_PRIORITY_LABELS,
  TICKET_STATUS_LABELS,
  type SupportTicketPriority,
  type SupportTicketRead,
  type SupportTicketStatus,
} from "@/types/support";

export default function SupportPage() {
  const [result, setResult] = useState<Page<SupportTicketRead> | null>(null);
  const [status, setStatus] = useState<SupportTicketStatus | "">("OPEN");
  const [priority, setPriority] = useState<SupportTicketPriority | "">("");
  const [page, setPage] = useState(1);

  useEffect(() => {
    const params = new URLSearchParams({ page: String(page), page_size: "20" });
    if (status) params.set("status", status);
    if (priority) params.set("priority", priority);
    apiFetch<Page<SupportTicketRead>>(`/admin/support?${params}`).then(
      setResult,
    );
  }, [status, priority, page]);

  const items = result?.items ?? [];

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-xl font-bold">Qo'llab-quvvatlash</h1>

      <div className="flex flex-wrap gap-2">
        <select
          value={status}
          onChange={(e) => {
            setStatus(e.target.value as SupportTicketStatus | "");
            setPage(1);
          }}
          className="rounded border px-3 py-2 text-sm"
        >
          <option value="">Barcha holatlar</option>
          {(Object.keys(TICKET_STATUS_LABELS) as SupportTicketStatus[]).map(
            (s) => (
              <option key={s} value={s}>
                {TICKET_STATUS_LABELS[s]}
              </option>
            ),
          )}
        </select>
        <select
          value={priority}
          onChange={(e) => {
            setPriority(e.target.value as SupportTicketPriority | "");
            setPage(1);
          }}
          className="rounded border px-3 py-2 text-sm"
        >
          <option value="">Barcha darajalar</option>
          {(Object.keys(TICKET_PRIORITY_LABELS) as SupportTicketPriority[]).map(
            (p) => (
              <option key={p} value={p}>
                {TICKET_PRIORITY_LABELS[p]}
              </option>
            ),
          )}
        </select>
      </div>

      <div className="overflow-x-auto rounded-lg border bg-white">
        <table className="w-full text-sm">
          <thead className="border-b bg-neutral-50 text-left text-neutral-500">
            <tr>
              <th className="px-4 py-2">Mavzu</th>
              <th className="px-4 py-2">Kategoriya</th>
              <th className="px-4 py-2">Daraja</th>
              <th className="px-4 py-2">Holat</th>
              <th className="px-4 py-2">Yaratilgan</th>
            </tr>
          </thead>
          <tbody>
            {items.map((t) => (
              <tr
                key={t.id}
                className="border-b last:border-0 hover:bg-neutral-50"
              >
                <td className="px-4 py-2">
                  <Link
                    href={`/support/${t.id}`}
                    className="font-medium text-green-700 hover:underline"
                  >
                    {t.subject}
                  </Link>
                </td>
                <td className="px-4 py-2">{t.category}</td>
                <td className="px-4 py-2">
                  {TICKET_PRIORITY_LABELS[t.priority]}
                </td>
                <td className="px-4 py-2">
                  <span className="rounded-full bg-neutral-100 px-2 py-0.5 text-xs">
                    {TICKET_STATUS_LABELS[t.status]}
                  </span>
                </td>
                <td className="px-4 py-2 text-neutral-500">
                  {new Date(t.created_at).toLocaleDateString("uz-UZ")}
                </td>
              </tr>
            ))}
            {items.length === 0 && (
              <tr>
                <td
                  colSpan={5}
                  className="px-4 py-6 text-center text-neutral-400"
                >
                  Tiketlar yo'q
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
