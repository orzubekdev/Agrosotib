"use client";

import { useEffect, useState } from "react";

import { StatCard } from "@/components/StatCard";
import { apiFetch } from "@/lib/api";
import type { DriverEarningsPeriod, DriverPerformance } from "@/types/driver";

const CURRENCY = new Intl.NumberFormat("uz-UZ", { maximumFractionDigits: 0 });

function daysAgoIso(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() - days);
  return d.toISOString().slice(0, 10);
}

export default function DriverAnalyticsPage() {
  const [dateFrom, setDateFrom] = useState(daysAgoIso(30));
  const [dateTo, setDateTo] = useState(daysAgoIso(0));
  const [performance, setPerformance] = useState<DriverPerformance | null>(
    null,
  );
  const [earnings, setEarnings] = useState<DriverEarningsPeriod | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    Promise.all([
      apiFetch<DriverPerformance>(
        `/driver/analytics?date_from=${dateFrom}&date_to=${dateTo}`,
      ),
      apiFetch<DriverEarningsPeriod>("/driver/analytics/earnings"),
    ])
      .then(([p, e]) => {
        setPerformance(p);
        setEarnings(e);
      })
      .finally(() => setLoading(false));
  }, [dateFrom, dateTo]);

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-xl font-bold">Statistikam</h1>

      <div className="flex flex-wrap gap-2">
        <label className="text-sm">
          Boshlanish
          <input
            type="date"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            className="mt-1 block rounded border px-3 py-2"
          />
        </label>
        <label className="text-sm">
          Tugash
          <input
            type="date"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            className="mt-1 block rounded border px-3 py-2"
          />
        </label>
      </div>

      {loading && <p className="text-neutral-500">Yuklanmoqda...</p>}

      {performance && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <StatCard
            label="Yakunlangan yetkazishlar"
            value={performance.completed_deliveries}
          />
          <StatCard
            label="Qabul qilish darajasi"
            value={`${performance.acceptance_rate.toFixed(1)}%`}
          />
          <StatCard
            label="Bekor qilish darajasi"
            value={`${performance.cancellation_rate.toFixed(1)}%`}
          />
          <StatCard
            label="O'rtacha baho"
            value={performance.average_rating.toFixed(2)}
          />
          <StatCard
            label="O'rtacha yetkazish vaqti"
            value={
              performance.average_delivery_seconds
                ? `${Math.round(performance.average_delivery_seconds / 60)} daq`
                : "—"
            }
          />
          <StatCard
            label="Jami masofa"
            value={`${performance.total_distance_km.toFixed(1)} km`}
          />
          <StatCard
            label="Davr daromadi"
            value={`${CURRENCY.format(performance.total_earnings)} so'm`}
          />
        </div>
      )}

      {earnings && (
        <div>
          <h2 className="mb-2 mt-2 font-semibold">Daromad (davr bo'yicha)</h2>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            <StatCard
              label="Bugun"
              value={`${CURRENCY.format(earnings.today)} so'm`}
            />
            <StatCard
              label="Bu hafta"
              value={`${CURRENCY.format(earnings.week)} so'm`}
            />
            <StatCard
              label="Bu oy"
              value={`${CURRENCY.format(earnings.month)} so'm`}
            />
            <StatCard
              label="Bu yil"
              value={`${CURRENCY.format(earnings.year)} so'm`}
            />
            <StatCard
              label="Barcha vaqt"
              value={`${CURRENCY.format(earnings.all_time)} so'm`}
            />
          </div>
        </div>
      )}
    </div>
  );
}
