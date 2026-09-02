"use client";

import { useEffect, useState } from "react";

import { ConfirmButton } from "@/components/ConfirmButton";
import { Pagination } from "@/components/Pagination";
import { apiFetch } from "@/lib/api";
import type { Page } from "@/types/common";
import {
  MODERATION_STATUS_LABELS,
  REJECTION_REASON_LABELS,
  type AdminProductRead,
  type ProductModerationStatus,
  type ProductRejectionReason,
} from "@/types/catalog";

const REJECTION_REASONS = Object.keys(
  REJECTION_REASON_LABELS,
) as ProductRejectionReason[];

export default function ProductsPage() {
  const [result, setResult] = useState<Page<AdminProductRead> | null>(null);
  const [moderationStatus, setModerationStatus] = useState<
    ProductModerationStatus | ""
  >("PENDING");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [rejectReason, setRejectReason] = useState<
    Record<string, ProductRejectionReason>
  >({});

  function load() {
    const params = new URLSearchParams({ page: String(page), page_size: "20" });
    if (moderationStatus) params.set("moderation_status", moderationStatus);
    if (search) params.set("search", search);
    apiFetch<Page<AdminProductRead>>(`/admin/products?${params}`).then(
      setResult,
    );
  }

  useEffect(load, [moderationStatus, search, page]);

  async function moderate(
    id: string,
    status: ProductModerationStatus,
    rejection_reason: ProductRejectionReason | null,
  ) {
    await apiFetch(`/admin/products/${id}/moderation`, {
      method: "PATCH",
      body: { status, rejection_reason },
    });
    load();
  }

  const items = result?.items ?? [];

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-xl font-bold">Mahsulotlar moderatsiyasi</h1>

      <div className="flex flex-wrap gap-2">
        <select
          value={moderationStatus}
          onChange={(e) => {
            setModerationStatus(e.target.value as ProductModerationStatus | "");
            setPage(1);
          }}
          className="rounded border px-3 py-2 text-sm"
        >
          <option value="">Barcha holatlar</option>
          {(
            Object.keys(MODERATION_STATUS_LABELS) as ProductModerationStatus[]
          ).map((s) => (
            <option key={s} value={s}>
              {MODERATION_STATUS_LABELS[s]}
            </option>
          ))}
        </select>
        <input
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(1);
          }}
          placeholder="Nomi bo'yicha qidirish"
          className="min-w-[240px] flex-1 rounded border px-3 py-2 text-sm"
        />
      </div>

      <div className="overflow-x-auto rounded-lg border bg-white">
        <table className="w-full text-sm">
          <thead className="border-b bg-neutral-50 text-left text-neutral-500">
            <tr>
              <th className="px-4 py-2">Mahsulot</th>
              <th className="px-4 py-2">Fermer</th>
              <th className="px-4 py-2">Narx</th>
              <th className="px-4 py-2">Holat</th>
              <th className="px-4 py-2">Amallar</th>
            </tr>
          </thead>
          <tbody>
            {items.map((p) => (
              <tr key={p.id} className="border-b last:border-0 align-top">
                <td className="px-4 py-2 font-medium">
                  {p.name}
                  {p.attributes && Object.keys(p.attributes).length > 0 && (
                    <p className="mt-0.5 text-xs font-normal text-neutral-400">
                      {Object.entries(p.attributes)
                        .map(([key, value]) => `${key}: ${value}`)
                        .join(", ")}
                    </p>
                  )}
                </td>
                <td className="px-4 py-2">{p.farmer_business_name}</td>
                <td className="px-4 py-2">{p.price.toLocaleString()} so'm</td>
                <td className="px-4 py-2">
                  <span className="rounded-full bg-neutral-100 px-2 py-0.5 text-xs">
                    {MODERATION_STATUS_LABELS[p.moderation_status]}
                  </span>
                  {p.rejection_reason && (
                    <p className="mt-1 text-xs text-neutral-500">
                      {REJECTION_REASON_LABELS[p.rejection_reason]}
                    </p>
                  )}
                </td>
                <td className="px-4 py-2">
                  <div className="flex flex-wrap items-center gap-2">
                    {p.moderation_status !== "APPROVED" && (
                      <ConfirmButton
                        label="Tasdiqlash"
                        confirmText="Mahsulotni tasdiqlaysizmi?"
                        variant="default"
                        onConfirm={() => moderate(p.id, "APPROVED", null)}
                      />
                    )}
                    {p.moderation_status !== "REJECTED" && (
                      <div className="flex items-center gap-1">
                        <select
                          value={rejectReason[p.id] ?? "OTHER"}
                          onChange={(e) =>
                            setRejectReason((prev) => ({
                              ...prev,
                              [p.id]: e.target.value as ProductRejectionReason,
                            }))
                          }
                          className="rounded border px-2 py-1.5 text-xs"
                        >
                          {REJECTION_REASONS.map((r) => (
                            <option key={r} value={r}>
                              {REJECTION_REASON_LABELS[r]}
                            </option>
                          ))}
                        </select>
                        <ConfirmButton
                          label="Rad etish"
                          confirmText="Mahsulotni rad etishni tasdiqlaysizmi?"
                          requireReason
                          onConfirm={() =>
                            moderate(
                              p.id,
                              "REJECTED",
                              rejectReason[p.id] ?? "OTHER",
                            )
                          }
                        />
                      </div>
                    )}
                    {p.moderation_status !== "SUSPENDED" && (
                      <ConfirmButton
                        label="To'xtatish"
                        confirmText="Mahsulotni to'xtatishni tasdiqlaysizmi?"
                        requireReason
                        onConfirm={() => moderate(p.id, "SUSPENDED", null)}
                      />
                    )}
                  </div>
                </td>
              </tr>
            ))}
            {items.length === 0 && (
              <tr>
                <td
                  colSpan={5}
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
