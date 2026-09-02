"use client";

import { useEffect, useState } from "react";

import { ConfirmButton } from "@/components/ConfirmButton";
import { Pagination } from "@/components/Pagination";
import { apiFetch } from "@/lib/api";
import type { Page } from "@/types/common";
import {
  PAYOUT_STATUS_LABELS,
  type PayoutRead,
  type PayoutStatus,
} from "@/types/finance";

export default function PayoutsPage() {
  const [result, setResult] = useState<Page<PayoutRead> | null>(null);
  const [status, setStatus] = useState<PayoutStatus | "">("PENDING");
  const [page, setPage] = useState(1);

  function load() {
    const params = new URLSearchParams({ page: String(page), page_size: "20" });
    if (status) params.set("status", status);
    apiFetch<Page<PayoutRead>>(`/admin/payouts?${params}`).then(setResult);
  }

  useEffect(load, [status, page]);

  async function complete(id: string) {
    await apiFetch(`/admin/payouts/${id}/complete`, { method: "POST" });
    load();
  }

  async function fail(id: string, reason: string) {
    await apiFetch(`/admin/payouts/${id}/fail`, {
      method: "POST",
      body: { reason },
    });
    load();
  }

  const items = result?.items ?? [];

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-xl font-bold">Pul yechishlar</h1>

      <select
        value={status}
        onChange={(e) => {
          setStatus(e.target.value as PayoutStatus | "");
          setPage(1);
        }}
        className="w-fit rounded border px-3 py-2 text-sm"
      >
        <option value="">Barcha holatlar</option>
        {(Object.keys(PAYOUT_STATUS_LABELS) as PayoutStatus[]).map((s) => (
          <option key={s} value={s}>
            {PAYOUT_STATUS_LABELS[s]}
          </option>
        ))}
      </select>

      <div className="flex flex-col gap-3">
        {items.map((p) => (
          <div key={p.id} className="rounded-lg border bg-white p-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="font-semibold">
                  {p.amount.toLocaleString()} {p.currency} ·{" "}
                  {p.owner_type === "FARMER" ? "Sotuvchi" : "Haydovchi"}
                </p>
                <p className="text-sm text-neutral-500">
                  Manzil: {p.destination}
                </p>
                {p.failed_reason && (
                  <p className="text-sm text-red-600">
                    Sabab: {p.failed_reason}
                  </p>
                )}
                <span className="mt-2 inline-block rounded-full bg-neutral-100 px-2 py-0.5 text-xs">
                  {PAYOUT_STATUS_LABELS[p.status]}
                </span>
              </div>
              {(p.status === "PENDING" || p.status === "PROCESSING") && (
                <div className="flex gap-2">
                  <ConfirmButton
                    label="Yakunlash"
                    confirmText="Pul yechishni yakunlangan deb belgilaysizmi?"
                    variant="default"
                    onConfirm={() => complete(p.id)}
                  />
                  <ConfirmButton
                    label="Muvaffaqiyatsiz"
                    confirmText="Pul yechishni muvaffaqiyatsiz deb belgilaysizmi?"
                    requireReason
                    onConfirm={(reason) => fail(p.id, reason)}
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
