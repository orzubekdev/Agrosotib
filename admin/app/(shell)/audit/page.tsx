"use client";

import { useEffect, useState } from "react";

import { Pagination } from "@/components/Pagination";
import { apiFetch } from "@/lib/api";
import type { AuditLogRead } from "@/types/admin";
import type { Page } from "@/types/common";

export default function AuditLogPage() {
  const [result, setResult] = useState<Page<AuditLogRead> | null>(null);
  const [action, setAction] = useState("");
  const [entityType, setEntityType] = useState("");
  const [page, setPage] = useState(1);

  useEffect(() => {
    const params = new URLSearchParams({ page: String(page), page_size: "20" });
    if (action) params.set("action", action);
    if (entityType) params.set("entity_type", entityType);
    apiFetch<Page<AuditLogRead>>(`/admin/audit-logs?${params}`).then(setResult);
  }, [action, entityType, page]);

  const items = result?.items ?? [];

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-xl font-bold">Audit jurnali</h1>

      <div className="flex flex-wrap gap-2">
        <input
          value={action}
          onChange={(e) => {
            setAction(e.target.value);
            setPage(1);
          }}
          placeholder="Amal (masalan: USER_STATUS_BLOCKED)"
          className="min-w-[220px] rounded border px-3 py-2 text-sm"
        />
        <input
          value={entityType}
          onChange={(e) => {
            setEntityType(e.target.value);
            setPage(1);
          }}
          placeholder="Obyekt turi (masalan: user)"
          className="min-w-[180px] rounded border px-3 py-2 text-sm"
        />
      </div>

      <div className="overflow-x-auto rounded-lg border bg-white">
        <table className="w-full text-sm">
          <thead className="border-b bg-neutral-50 text-left text-neutral-500">
            <tr>
              <th className="px-4 py-2">Amal</th>
              <th className="px-4 py-2">Obyekt</th>
              <th className="px-4 py-2">Eski qiymat</th>
              <th className="px-4 py-2">Yangi qiymat</th>
              <th className="px-4 py-2">IP</th>
              <th className="px-4 py-2">Sana</th>
            </tr>
          </thead>
          <tbody>
            {items.map((a) => (
              <tr key={a.id} className="border-b last:border-0 align-top">
                <td className="px-4 py-2 font-medium">{a.action}</td>
                <td className="px-4 py-2 text-neutral-500">
                  {a.entity_type}
                  {a.entity_id ? ` #${a.entity_id.slice(0, 8)}` : ""}
                </td>
                <td className="px-4 py-2 font-mono text-xs">
                  {a.old_value ? JSON.stringify(a.old_value) : "—"}
                </td>
                <td className="px-4 py-2 font-mono text-xs">
                  {a.new_value ? JSON.stringify(a.new_value) : "—"}
                </td>
                <td className="px-4 py-2 text-neutral-500">
                  {a.ip_address ?? "—"}
                </td>
                <td className="px-4 py-2 text-neutral-500">
                  {new Date(a.created_at).toLocaleString("uz-UZ")}
                </td>
              </tr>
            ))}
            {items.length === 0 && (
              <tr>
                <td
                  colSpan={6}
                  className="px-4 py-6 text-center text-neutral-400"
                >
                  Yozuvlar yo'q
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
