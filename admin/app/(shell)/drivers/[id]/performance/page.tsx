"use client";

import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { ApiError, apiFetch } from "@/lib/api";
import type { DriverPerformanceRead } from "@/types/people";

const CURRENCY = new Intl.NumberFormat("uz-UZ", { maximumFractionDigits: 0 });

function isoDaysAgo(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() - days);
  return d.toISOString().slice(0, 10);
}

export default function DriverPerformancePage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const [dateFrom, setDateFrom] = useState(isoDaysAgo(30));
  const [dateTo, setDateTo] = useState(isoDaysAgo(0));
  const [stats, setStats] = useState<DriverPerformanceRead | null>(null);
  const [error, setError] = useState<string | null>(null);

  function load() {
    apiFetch<DriverPerformanceRead>(
      `/admin/drivers/${params.id}/performance?date_from=${dateFrom}&date_to=${dateTo}`,
    )
      .then(setStats)
      .catch((err) =>
        setError(err instanceof ApiError ? err.message : "Failed to load"),
      );
  }

  useEffect(load, [params.id, dateFrom, dateTo]);

  return (
    <div className="flex max-w-2xl flex-col gap-4">
      <button
        onClick={() => router.back()}
        className="w-fit text-sm text-neutral-500 hover:underline"
      >
        ← Back
      </button>

      <h1 className="text-xl font-bold">Driver performance</h1>

      <div className="flex flex-wrap items-end gap-2">
        <label className="text-sm">
          From
          <input
            type="date"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            className="mt-1 block rounded border px-3 py-2"
          />
        </label>
        <label className="text-sm">
          To
          <input
            type="date"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            className="mt-1 block rounded border px-3 py-2"
          />
        </label>
      </div>

      {error && <p className="text-red-600">{error}</p>}

      {stats && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          <div className="rounded-lg border bg-white p-4">
            <p className="text-xs text-neutral-500">Completed deliveries</p>
            <p className="mt-1 text-2xl font-bold">
              {stats.completed_deliveries}
            </p>
          </div>
          <div className="rounded-lg border bg-white p-4">
            <p className="text-xs text-neutral-500">Acceptance rate</p>
            <p className="mt-1 text-2xl font-bold">
              {stats.acceptance_rate.toFixed(1)}%
            </p>
          </div>
          <div className="rounded-lg border bg-white p-4">
            <p className="text-xs text-neutral-500">Cancellation rate</p>
            <p className="mt-1 text-2xl font-bold">
              {stats.cancellation_rate.toFixed(1)}%
            </p>
          </div>
          <div className="rounded-lg border bg-white p-4">
            <p className="text-xs text-neutral-500">Average rating</p>
            <p className="mt-1 text-2xl font-bold">
              ★ {stats.average_rating.toFixed(1)}
            </p>
          </div>
          <div className="rounded-lg border bg-white p-4">
            <p className="text-xs text-neutral-500">Avg delivery time</p>
            <p className="mt-1 text-2xl font-bold">
              {stats.average_delivery_seconds != null
                ? `${Math.round(stats.average_delivery_seconds / 60)} min`
                : "—"}
            </p>
          </div>
          <div className="rounded-lg border bg-white p-4">
            <p className="text-xs text-neutral-500">Total distance</p>
            <p className="mt-1 text-2xl font-bold">
              {stats.total_distance_km.toFixed(1)} km
            </p>
          </div>
          <div className="col-span-2 rounded-lg border bg-white p-4 sm:col-span-3">
            <p className="text-xs text-neutral-500">Total earnings</p>
            <p className="mt-1 text-2xl font-bold">
              {CURRENCY.format(stats.total_earnings)} so&apos;m
            </p>
          </div>
        </div>
      )}
    </div>
  );
}
