"use client";

import { useEffect, useState } from "react";

import { Pagination } from "@/components/Pagination";
import { apiFetch } from "@/lib/api";
import type { Page } from "@/types/common";
import {
  PAYMENT_STATUS_LABELS,
  type PaymentRead,
  type PaymentStatus,
} from "@/types/finance";

export default function PaymentsPage() {
  const [result, setResult] = useState<Page<PaymentRead> | null>(null);
  const [status, setStatus] = useState<PaymentStatus | "">("");
  const [page, setPage] = useState(1);

  useEffect(() => {
    const params = new URLSearchParams({ page: String(page), page_size: "20" });
    if (status) params.set("status", status);
    apiFetch<Page<PaymentRead>>(`/admin/payments?${params}`).then(setResult);
  }, [status, page]);

  const items = result?.items ?? [];

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-xl font-bold">To'lovlar</h1>

      <select
        value={status}
        onChange={(e) => {
          setStatus(e.target.value as PaymentStatus | "");
          setPage(1);
        }}
        className="w-fit rounded border px-3 py-2 text-sm"
      >
        <option value="">Barcha holatlar</option>
        {(Object.keys(PAYMENT_STATUS_LABELS) as PaymentStatus[]).map((s) => (
          <option key={s} value={s}>
            {PAYMENT_STATUS_LABELS[s]}
          </option>
        ))}
      </select>

      <div className="overflow-x-auto rounded-lg border bg-white">
        <table className="w-full text-sm">
          <thead className="border-b bg-neutral-50 text-left text-neutral-500">
            <tr>
              <th className="px-4 py-2">Tranzaksiya</th>
              <th className="px-4 py-2">Summa</th>
              <th className="px-4 py-2">Usul</th>
              <th className="px-4 py-2">Holat</th>
              <th className="px-4 py-2">Qaytarilgan</th>
              <th className="px-4 py-2">Sana</th>
            </tr>
          </thead>
          <tbody>
            {items.map((p) => (
              <tr key={p.id} className="border-b last:border-0">
                <td className="px-4 py-2 font-mono text-xs">
                  {p.provider_transaction_id ?? p.id.slice(0, 8)}
                </td>
                <td className="px-4 py-2">
                  {p.amount.toLocaleString()} {p.currency}
                </td>
                <td className="px-4 py-2">{p.payment_method}</td>
                <td className="px-4 py-2">
                  <span className="rounded-full bg-neutral-100 px-2 py-0.5 text-xs">
                    {PAYMENT_STATUS_LABELS[p.status]}
                  </span>
                </td>
                <td className="px-4 py-2">
                  {p.refunded_amount > 0
                    ? `${p.refunded_amount.toLocaleString()} ${p.currency}`
                    : "—"}
                </td>
                <td className="px-4 py-2 text-neutral-500">
                  {new Date(p.created_at).toLocaleDateString("uz-UZ")}
                </td>
              </tr>
            ))}
            {items.length === 0 && (
              <tr>
                <td
                  colSpan={6}
                  className="px-4 py-6 text-center text-neutral-400"
                >
                  Hech narsa topilmadi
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
