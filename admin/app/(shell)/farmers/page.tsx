"use client";

import { useEffect, useState } from "react";

import { ConfirmButton } from "@/components/ConfirmButton";
import { Pagination } from "@/components/Pagination";
import { apiFetch } from "@/lib/api";
import {
  VERIFICATION_STATUS_LABELS,
  type Page,
  type VerificationStatus,
} from "@/types/common";
import type {
  AdminFarmerRead,
  FarmerDocumentRead,
  FarmerStatus,
} from "@/types/people";

const FARMER_STATUS_LABELS: Record<FarmerStatus, string> = {
  ACTIVE: "Faol",
  SUSPENDED: "To'xtatilgan",
};

export default function FarmersPage() {
  const [result, setResult] = useState<Page<AdminFarmerRead> | null>(null);
  const [verificationStatus, setVerificationStatus] = useState<
    VerificationStatus | ""
  >("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [documents, setDocuments] = useState<FarmerDocumentRead[]>([]);

  function load() {
    const params = new URLSearchParams({ page: String(page), page_size: "20" });
    if (verificationStatus)
      params.set("verification_status", verificationStatus);
    if (search) params.set("search", search);
    apiFetch<Page<AdminFarmerRead>>(`/admin/farmers?${params}`).then(setResult);
  }

  useEffect(load, [verificationStatus, search, page]);

  async function setVerification(
    id: string,
    status: "APPROVED" | "REJECTED",
    note: string,
  ) {
    await apiFetch(`/admin/farmers/${id}/verification`, {
      method: "PATCH",
      body: { status, note },
    });
    load();
  }

  async function setStatus(id: string, status: FarmerStatus, note: string) {
    await apiFetch(`/admin/farmers/${id}/status`, {
      method: "PATCH",
      body: { status, note },
    });
    load();
  }

  async function toggleDocuments(id: string) {
    if (expanded === id) {
      setExpanded(null);
      return;
    }
    setExpanded(id);
    const docs = await apiFetch<FarmerDocumentRead[]>(
      `/admin/farmers/${id}/documents`,
    );
    setDocuments(docs);
  }

  const items = result?.items ?? [];

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-xl font-bold">Sotuvchilar</h1>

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
          placeholder="Nom yoki telefon bo'yicha qidirish"
          className="min-w-[240px] flex-1 rounded border px-3 py-2 text-sm"
        />
      </div>

      <div className="flex flex-col gap-3">
        {items.map((f) => (
          <div key={f.id} className="rounded-lg border bg-white p-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="font-semibold">{f.business_name}</p>
                <p className="text-sm text-neutral-500">
                  {f.full_name ?? "—"} · {f.phone}
                </p>
                <p className="mt-1 text-sm text-neutral-500">
                  Reyting: {f.rating.toFixed(1)} · Sotuv:{" "}
                  {f.total_sales.toLocaleString()} so'm · Fermalar:{" "}
                  {f.farms_count}
                </p>
                <div className="mt-2 flex gap-2 text-xs">
                  <span className="rounded-full bg-neutral-100 px-2 py-0.5">
                    {VERIFICATION_STATUS_LABELS[f.verification_status]}
                  </span>
                  <span className="rounded-full bg-neutral-100 px-2 py-0.5">
                    {FARMER_STATUS_LABELS[f.status]}
                  </span>
                </div>
              </div>
              <div className="flex flex-wrap gap-2">
                {f.verification_status === "PENDING" && (
                  <>
                    <ConfirmButton
                      label="Tasdiqlash"
                      confirmText="Fermerni tasdiqlaysizmi?"
                      variant="default"
                      onConfirm={(note) =>
                        setVerification(f.id, "APPROVED", note)
                      }
                    />
                    <ConfirmButton
                      label="Rad etish"
                      confirmText="Fermerni rad etishni tasdiqlaysizmi?"
                      requireReason
                      onConfirm={(note) =>
                        setVerification(f.id, "REJECTED", note)
                      }
                    />
                  </>
                )}
                {f.status === "ACTIVE" ? (
                  <ConfirmButton
                    label="To'xtatish"
                    confirmText="Fermerni to'xtatishni tasdiqlaysizmi?"
                    requireReason
                    onConfirm={(note) => setStatus(f.id, "SUSPENDED", note)}
                  />
                ) : (
                  <ConfirmButton
                    label="Faollashtirish"
                    confirmText="Fermerni qayta faollashtirishni tasdiqlaysizmi?"
                    variant="default"
                    onConfirm={(note) => setStatus(f.id, "ACTIVE", note)}
                  />
                )}
                <button
                  onClick={() => toggleDocuments(f.id)}
                  className="rounded border px-3 py-1.5 text-sm font-medium hover:bg-neutral-50"
                >
                  Hujjatlar
                </button>
              </div>
            </div>
            {expanded === f.id && (
              <div className="mt-3 border-t pt-3 text-sm">
                {documents.length === 0 && (
                  <p className="text-neutral-400">Hujjatlar yo'q</p>
                )}
                {documents.map((d) => (
                  <div
                    key={d.id}
                    className="flex items-center justify-between py-1"
                  >
                    <span>
                      {d.document_type}{" "}
                      {d.document_number ? `(${d.document_number})` : ""}
                    </span>
                    <span className="text-neutral-500">
                      {d.status}
                      {d.expires_at
                        ? ` · muddati: ${new Date(d.expires_at).toLocaleDateString("uz-UZ")}`
                        : ""}
                    </span>
                  </div>
                ))}
              </div>
            )}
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
