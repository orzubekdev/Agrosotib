"use client";

import { useEffect, useState } from "react";

import { Pagination } from "@/components/Pagination";
import { apiFetch } from "@/lib/api";
import type { Page } from "@/types/common";
import {
  DELIVERY_STATUS_LABELS,
  type AdminDeliveryRead,
  type CandidateDriver,
  type DeliveryRequestStatus,
} from "@/types/deliveries";

export default function DeliveriesPage() {
  const [result, setResult] = useState<Page<AdminDeliveryRead> | null>(null);
  const [status, setStatus] = useState<DeliveryRequestStatus | "">("");
  const [page, setPage] = useState(1);
  const [reassigning, setReassigning] = useState<string | null>(null);
  const [candidates, setCandidates] = useState<CandidateDriver[]>([]);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);

  function load() {
    const params = new URLSearchParams({ page: String(page), page_size: "20" });
    if (status) params.set("status", status);
    apiFetch<Page<AdminDeliveryRead>>(`/admin/deliveries?${params}`).then(
      setResult,
    );
  }

  useEffect(load, [status, page]);

  async function openReassign(deliveryRequestId: string) {
    setReassigning(deliveryRequestId);
    setReason("");
    const list = await apiFetch<CandidateDriver[]>(
      `/admin/deliveries/${deliveryRequestId}/candidate-drivers`,
    );
    setCandidates(list);
  }

  async function confirmReassign(newDriverId: string) {
    if (!reassigning) return;
    setBusy(true);
    try {
      const params = new URLSearchParams({ new_driver_id: newDriverId });
      if (reason) params.set("reason", reason);
      await apiFetch(`/admin/deliveries/${reassigning}/reassign?${params}`, {
        method: "POST",
      });
      setReassigning(null);
      load();
    } finally {
      setBusy(false);
    }
  }

  const items = result?.items ?? [];

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-xl font-bold">Yetkazishlar monitoringi</h1>

      <select
        value={status}
        onChange={(e) => {
          setStatus(e.target.value as DeliveryRequestStatus | "");
          setPage(1);
        }}
        className="w-fit rounded border px-3 py-2 text-sm"
      >
        <option value="">Barcha holatlar</option>
        {(Object.keys(DELIVERY_STATUS_LABELS) as DeliveryRequestStatus[]).map(
          (s) => (
            <option key={s} value={s}>
              {DELIVERY_STATUS_LABELS[s]}
            </option>
          ),
        )}
      </select>

      <div className="overflow-x-auto rounded-lg border bg-white">
        <table className="w-full text-sm">
          <thead className="border-b bg-neutral-50 text-left text-neutral-500">
            <tr>
              <th className="px-4 py-2">ID</th>
              <th className="px-4 py-2">Holat</th>
              <th className="px-4 py-2">Masofa</th>
              <th className="px-4 py-2">Narx</th>
              <th className="px-4 py-2">Sana</th>
              <th className="px-4 py-2">Amallar</th>
            </tr>
          </thead>
          <tbody>
            {items.map((d) => (
              <tr key={d.id} className="border-b last:border-0">
                <td className="px-4 py-2 font-mono text-xs">
                  {d.id.slice(0, 8)}
                </td>
                <td className="px-4 py-2">
                  <span className="rounded-full bg-neutral-100 px-2 py-0.5 text-xs">
                    {DELIVERY_STATUS_LABELS[d.status]}
                  </span>
                </td>
                <td className="px-4 py-2">
                  {d.distance_km ? `${d.distance_km.toFixed(1)} km` : "—"}
                </td>
                <td className="px-4 py-2">
                  {d.total_price
                    ? `${d.total_price.toLocaleString()} so'm`
                    : "—"}
                </td>
                <td className="px-4 py-2 text-neutral-500">
                  {new Date(d.created_at).toLocaleDateString("uz-UZ")}
                </td>
                <td className="px-4 py-2">
                  {!["DELIVERED", "CANCELLED"].includes(d.status) && (
                    <button
                      onClick={() => openReassign(d.id)}
                      className="rounded border px-3 py-1.5 text-sm font-medium hover:bg-neutral-50"
                    >
                      Qayta tayinlash
                    </button>
                  )}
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

      {reassigning && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-md rounded-lg bg-white p-5 shadow-lg">
            <h2 className="mb-3 font-semibold">Haydovchini qayta tayinlash</h2>
            <textarea
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Sabab (ixtiyoriy)"
              className="mb-3 w-full rounded border px-3 py-2 text-sm"
              rows={2}
            />
            <div className="flex max-h-64 flex-col gap-2 overflow-y-auto">
              {candidates.length === 0 && (
                <p className="text-sm text-neutral-400">
                  Mos haydovchilar topilmadi
                </p>
              )}
              {candidates.map((c) => (
                <button
                  key={c.driver_id}
                  disabled={busy}
                  onClick={() => confirmReassign(c.driver_id)}
                  className="flex items-center justify-between rounded border px-3 py-2 text-left text-sm hover:bg-neutral-50 disabled:opacity-50"
                >
                  <span>
                    {c.full_name ?? "—"} · {c.phone}
                  </span>
                  <span className="text-neutral-500">
                    {c.rating.toFixed(1)} ★ · {c.distance_km.toFixed(1)} km
                  </span>
                </button>
              ))}
            </div>
            <div className="mt-4 flex justify-end">
              <button
                onClick={() => setReassigning(null)}
                className="rounded border px-3 py-1.5 text-sm font-medium hover:bg-neutral-50"
              >
                Yopish
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
