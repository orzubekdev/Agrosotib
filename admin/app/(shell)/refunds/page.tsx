"use client";

import { useEffect, useState } from "react";

import { ConfirmButton } from "@/components/ConfirmButton";
import { Pagination } from "@/components/Pagination";
import { apiFetch } from "@/lib/api";
import type { Page } from "@/types/common";
import {
  REFUND_STATUS_LABELS,
  type RefundRead,
  type RefundStatus,
} from "@/types/finance";

export default function RefundsPage() {
  const [result, setResult] = useState<Page<RefundRead> | null>(null);
  const [status, setStatus] = useState<RefundStatus | "">("REFUND_PENDING");
  const [page, setPage] = useState(1);

  function load() {
    const params = new URLSearchParams({ page: String(page), page_size: "20" });
    if (status) params.set("status", status);
    apiFetch<Page<RefundRead>>(`/admin/refunds?${params}`).then(setResult);
  }

  useEffect(load, [status, page]);

  async function approve(id: string) {
    await apiFetch(`/admin/refunds/${id}/approve`, { method: "POST" });
    load();
  }

  async function reject(id: string, note: string) {
    await apiFetch(`/admin/refunds/${id}/reject`, {
      method: "POST",
      body: { note },
    });
    load();
  }

  const items = result?.items ?? [];

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-xl font-bold">Qaytarishlar</h1>

      <select
        value={status}
        onChange={(e) => {
          setStatus(e.target.value as RefundStatus | "");
          setPage(1);
        }}
        className="w-fit rounded border px-3 py-2 text-sm"
      >
        <option value="">Barcha holatlar</option>
        {(Object.keys(REFUND_STATUS_LABELS) as RefundStatus[]).map((s) => (
          <option key={s} value={s}>
            {REFUND_STATUS_LABELS[s]}
          </option>
        ))}
      </select>

      <div className="flex flex-col gap-3">
        {items.map((r) => (
          <div key={r.id} className="rounded-lg border bg-white p-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="font-semibold">
                  {r.amount.toLocaleString()} {r.currency} ·{" "}
                  {r.type === "FULL_REFUND" ? "To'liq" : "Qisman"}
                </p>
                <p className="text-sm text-neutral-500">Sabab: {r.reason}</p>
                {r.admin_note && (
                  <p className="text-sm text-neutral-500">
                    Izoh: {r.admin_note}
                  </p>
                )}
                <span className="mt-2 inline-block rounded-full bg-neutral-100 px-2 py-0.5 text-xs">
                  {REFUND_STATUS_LABELS[r.status]}
                </span>
              </div>
              {r.status === "REFUND_PENDING" && (
                <div className="flex gap-2">
                  <ConfirmButton
                    label="Tasdiqlash"
                    confirmText="Qaytarishni tasdiqlaysizmi?"
                    variant="default"
                    onConfirm={() => approve(r.id)}
                  />
                  <ConfirmButton
                    label="Rad etish"
                    confirmText="Qaytarishni rad etishni tasdiqlaysizmi?"
                    requireReason
                    onConfirm={(note) => reject(r.id, note)}
                  />
                </div>
              )}
            </div>
          </div>
        ))}
        {items.length === 0 && (
          <p className="text-neutral-400">Hech narsa topilmadi</p>
        )}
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
