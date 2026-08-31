"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { apiFetch } from "@/lib/api";
import type { Page } from "@/types/favorite";
import {
  REFUND_REASON_LABELS,
  REFUND_STATUS_LABELS,
  type RefundRead,
} from "@/types/wallet";

const CURRENCY = new Intl.NumberFormat("uz-UZ", { maximumFractionDigits: 0 });

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString("uz-UZ", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

const STATUS_COLOR: Record<string, string> = {
  REFUNDED: "bg-green-100 text-green-800",
  REJECTED: "bg-red-100 text-red-700",
  FAILED: "bg-red-100 text-red-700",
  APPROVED: "bg-blue-100 text-blue-700",
  PROCESSING: "bg-blue-100 text-blue-700",
  REFUND_PENDING: "bg-neutral-100 text-neutral-600",
};

export default function BuyerRefundsPage() {
  const [result, setResult] = useState<Page<RefundRead> | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiFetch<Page<RefundRead>>("/buyer/refunds?page_size=50")
      .then(setResult)
      .finally(() => setLoading(false));
  }, []);

  const items = result?.items ?? [];

  return (
    <div className="max-w-2xl">
      <h1 className="mb-4 text-xl font-bold">Qaytarish so'rovlari</h1>

      {loading && <p className="text-neutral-500">Yuklanmoqda...</p>}
      {!loading && items.length === 0 && (
        <p className="text-neutral-500">
          Hali qaytarish so'rovi yo'q — bu sahifa{" "}
          <Link href="/buyer/orders" className="text-green-700 hover:underline">
            buyurtma sahifasidagi
          </Link>{" "}
          "Qaytarish so'rash" tugmasi orqali to'ldiriladi.
        </p>
      )}

      <div className="flex flex-col gap-2">
        {items.map((r) => (
          <div key={r.id} className="rounded-lg border bg-white p-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="font-medium">{CURRENCY.format(r.amount)} so'm</p>
                <p className="text-sm text-neutral-500">
                  {REFUND_REASON_LABELS[r.reason]}
                </p>
                <p className="mt-1 text-xs text-neutral-400">
                  {formatDate(r.created_at)}
                </p>
                {r.admin_note && (
                  <p className="mt-1 text-xs text-neutral-500">
                    Admin izohi: {r.admin_note}
                  </p>
                )}
              </div>
              <span
                className={`shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ${
                  STATUS_COLOR[r.status] ?? "bg-neutral-100 text-neutral-600"
                }`}
              >
                {REFUND_STATUS_LABELS[r.status]}
              </span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
