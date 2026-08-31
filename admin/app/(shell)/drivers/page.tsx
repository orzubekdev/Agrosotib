"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { ConfirmButton } from "@/components/ConfirmButton";
import { Pagination } from "@/components/Pagination";
import { apiFetch } from "@/lib/api";
import {
  VERIFICATION_STATUS_LABELS,
  type Page,
  type VerificationStatus,
} from "@/types/common";
import {
  DRIVER_STATUS_LABELS,
  type AdminDriverRead,
  type DriverAdminStatus,
} from "@/types/people";

const ADMIN_STATUS_LABELS: Record<DriverAdminStatus, string> = {
  ACTIVE: "Faol",
  SUSPENDED: "To'xtatilgan",
};

export default function DriversPage() {
  const [result, setResult] = useState<Page<AdminDriverRead> | null>(null);
  const [verificationStatus, setVerificationStatus] = useState<
    VerificationStatus | ""
  >("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);

  function load() {
    const params = new URLSearchParams({ page: String(page), page_size: "20" });
    if (verificationStatus)
      params.set("verification_status", verificationStatus);
    if (search) params.set("search", search);
    apiFetch<Page<AdminDriverRead>>(`/admin/drivers?${params}`).then(setResult);
  }

  useEffect(load, [verificationStatus, search, page]);

  async function setVerification(
    id: string,
    status: "APPROVED" | "REJECTED",
    note: string,
  ) {
    await apiFetch(`/admin/drivers/${id}/verification`, {
      method: "PATCH",
      body: { status, note },
    });
    load();
  }

  async function setSuspension(
    id: string,
    status: DriverAdminStatus,
    note: string,
  ) {
    await apiFetch(`/admin/drivers/${id}/suspend`, {
      method: "PATCH",
      body: { status, note: note || null },
    });
    load();
  }

  const items = result?.items ?? [];

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-xl font-bold">Haydovchilar</h1>

      <div className="flex flex-wrap gap-2">
        <select
          value={verificationStatus}
          onChange={(e) => {
            setVerificationStatus(e.target.value as VerificationStatus | "");
            setPage(1);
          }}
          className="rounded border px-3 py-2 text-sm"
        >
          <option value="">Barcha holatlar</option>
          {(
            Object.keys(VERIFICATION_STATUS_LABELS) as VerificationStatus[]
          ).map((s) => (
            <option key={s} value={s}>
              {VERIFICATION_STATUS_LABELS[s]}
            </option>
          ))}
        </select>
        <input
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(1);
          }}
          placeholder="Ism yoki telefon bo'yicha qidirish"
          className="min-w-[240px] flex-1 rounded border px-3 py-2 text-sm"
        />
      </div>

      <div className="flex flex-col gap-3">
        {items.map((d) => (
          <div key={d.id} className="rounded-lg border bg-white p-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="font-semibold">{d.full_name ?? "—"}</p>
                <p className="text-sm text-neutral-500">
                  {d.phone} · Litsenziya: {d.license_number ?? "—"}
                </p>
                <p className="mt-1 text-sm text-neutral-500">
                  Reyting: {d.rating.toFixed(1)} · Yetkazishlar:{" "}
                  {d.total_deliveries} · Qabul qilish:{" "}
                  {(d.acceptance_rate * 100).toFixed(0)}% · Transport:{" "}
                  {d.vehicles_count}
                </p>
                <div className="mt-2 flex gap-2 text-xs">
                  <span className="rounded-full bg-neutral-100 px-2 py-0.5">
                    {VERIFICATION_STATUS_LABELS[d.verification_status]}
                  </span>
                  <span className="rounded-full bg-neutral-100 px-2 py-0.5">
                    {DRIVER_STATUS_LABELS[d.status]}
                  </span>
                  <span className="rounded-full bg-neutral-100 px-2 py-0.5">
                    {ADMIN_STATUS_LABELS[d.admin_status]}
                  </span>
                </div>
              </div>
              <div className="flex flex-wrap gap-2">
                {d.verification_status === "PENDING" && (
                  <>
                    <ConfirmButton
                      label="Tasdiqlash"
                      confirmText="Haydovchini tasdiqlaysizmi?"
                      variant="default"
                      onConfirm={(note) =>
                        setVerification(d.id, "APPROVED", note)
                      }
                    />
                    <ConfirmButton
                      label="Rad etish"
                      confirmText="Haydovchini rad etishni tasdiqlaysizmi?"
                      requireReason
                      onConfirm={(note) =>
                        setVerification(d.id, "REJECTED", note)
                      }
                    />
                  </>
                )}
                {d.admin_status === "ACTIVE" ? (
                  <ConfirmButton
                    label="To'xtatish"
                    confirmText="Haydovchini to'xtatishni tasdiqlaysizmi?"
                    requireReason
                    onConfirm={(note) => setSuspension(d.id, "SUSPENDED", note)}
                  />
                ) : (
                  <ConfirmButton
                    label="Faollashtirish"
                    confirmText="Haydovchini qayta faollashtirishni tasdiqlaysizmi?"
                    variant="default"
                    onConfirm={(note) => setSuspension(d.id, "ACTIVE", note)}
                  />
                )}
                <Link
                  href={`/deliveries?driver_id=${d.id}`}
                  className="rounded border px-3 py-1.5 text-sm font-medium hover:bg-neutral-50"
                >
                  Yetkazishlar
                </Link>
                <Link
                  href={`/drivers/${d.id}/performance`}
                  className="rounded border px-3 py-1.5 text-sm font-medium hover:bg-neutral-50"
                >
                  Performance
                </Link>
              </div>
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
