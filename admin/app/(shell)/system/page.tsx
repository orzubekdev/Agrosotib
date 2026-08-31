"use client";

import { useEffect, useState } from "react";

import { ConfirmButton } from "@/components/ConfirmButton";
import { Pagination } from "@/components/Pagination";
import { StatCard } from "@/components/StatCard";
import { apiFetch } from "@/lib/api";
import type { Page } from "@/types/common";
import {
  JOB_STATUS_LABELS,
  type BackgroundJobRead,
  type BackgroundJobStatus,
  type SystemHealth,
} from "@/types/system";

const HEALTH_COLORS: Record<string, string> = {
  ok: "bg-green-100 text-green-800",
  degraded: "bg-amber-100 text-amber-800",
  down: "bg-red-100 text-red-800",
};

export default function SystemPage() {
  const [health, setHealth] = useState<SystemHealth | null>(null);
  const [jobs, setJobs] = useState<Page<BackgroundJobRead> | null>(null);
  const [status, setStatus] = useState<BackgroundJobStatus | "">("FAILED");
  const [page, setPage] = useState(1);

  function loadHealth() {
    apiFetch<SystemHealth>("/admin/system").then(setHealth);
  }

  function loadJobs() {
    const params = new URLSearchParams({ page: String(page), page_size: "20" });
    if (status) params.set("status", status);
    apiFetch<Page<BackgroundJobRead>>(`/admin/system/jobs?${params}`).then(
      setJobs,
    );
  }

  useEffect(loadHealth, []);
  useEffect(loadJobs, [status, page]);

  async function retry(id: string) {
    await apiFetch(`/admin/system/jobs/${id}/retry`, { method: "POST" });
    loadJobs();
  }

  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-xl font-bold">Tizim monitoringi</h1>

      {health && (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            <StatCard
              label="WebSocket ulanishlar"
              value={health.websocket_connections}
            />
            <StatCard
              label="Muvaffaqiyatsiz vazifalar"
              value={health.failed_jobs}
            />
            <StatCard
              label="Muvaffaqiyatsiz hodisalar"
              value={health.failed_events}
            />
          </div>
          <div className="rounded-lg border bg-white p-4">
            <h2 className="mb-3 font-semibold">Komponentlar</h2>
            <div className="flex flex-wrap gap-2">
              {health.components.map((c) => (
                <span
                  key={c.name}
                  className={`rounded-full px-3 py-1 text-sm ${HEALTH_COLORS[c.status] ?? "bg-neutral-100"}`}
                  title={c.detail ?? undefined}
                >
                  {c.name}: {c.status}
                </span>
              ))}
            </div>
          </div>
        </>
      )}

      <div>
        <h2 className="mb-2 font-semibold">Fon vazifalari</h2>
        <select
          value={status}
          onChange={(e) => {
            setStatus(e.target.value as BackgroundJobStatus | "");
            setPage(1);
          }}
          className="mb-3 w-fit rounded border px-3 py-2 text-sm"
        >
          <option value="">Barcha holatlar</option>
          {(Object.keys(JOB_STATUS_LABELS) as BackgroundJobStatus[]).map(
            (s) => (
              <option key={s} value={s}>
                {JOB_STATUS_LABELS[s]}
              </option>
            ),
          )}
        </select>

        <div className="overflow-x-auto rounded-lg border bg-white">
          <table className="w-full text-sm">
            <thead className="border-b bg-neutral-50 text-left text-neutral-500">
              <tr>
                <th className="px-4 py-2">Vazifa</th>
                <th className="px-4 py-2">Holat</th>
                <th className="px-4 py-2">Urinishlar</th>
                <th className="px-4 py-2">Xato</th>
                <th className="px-4 py-2">Amallar</th>
              </tr>
            </thead>
            <tbody>
              {(jobs?.items ?? []).map((j) => (
                <tr key={j.id} className="border-b last:border-0">
                  <td className="px-4 py-2">{j.job_name}</td>
                  <td className="px-4 py-2">{JOB_STATUS_LABELS[j.status]}</td>
                  <td className="px-4 py-2">{j.attempts}</td>
                  <td className="px-4 py-2 text-red-600">{j.error ?? "—"}</td>
                  <td className="px-4 py-2">
                    {j.status === "FAILED" && (
                      <ConfirmButton
                        label="Qayta urinish"
                        confirmText="Vazifani qayta ishga tushirishni tasdiqlaysizmi?"
                        variant="default"
                        onConfirm={() => retry(j.id)}
                      />
                    )}
                  </td>
                </tr>
              ))}
              {(jobs?.items.length ?? 0) === 0 && (
                <tr>
                  <td
                    colSpan={5}
                    className="px-4 py-6 text-center text-neutral-400"
                  >
                    Vazifalar yo'q
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        {jobs && (
          <div className="mt-3">
            <Pagination
              page={jobs.page}
              pages={jobs.pages}
              total={jobs.total}
              onChange={setPage}
            />
          </div>
        )}
      </div>
    </div>
  );
}
