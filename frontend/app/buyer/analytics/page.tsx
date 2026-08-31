"use client";

import { useEffect, useState } from "react";

import { StatCard } from "@/components/StatCard";
import { apiFetch } from "@/lib/api";
import type { BuyerAnalytics } from "@/types/buyer";

const CURRENCY = new Intl.NumberFormat("uz-UZ", { maximumFractionDigits: 0 });

function daysAgoIso(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() - days);
  return d.toISOString().slice(0, 10);
}

export default function BuyerAnalyticsPage() {
  const [dateFrom, setDateFrom] = useState(daysAgoIso(30));
  const [dateTo, setDateTo] = useState(daysAgoIso(0));
  const [analytics, setAnalytics] = useState<BuyerAnalytics | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    apiFetch<BuyerAnalytics>(
      `/buyer/analytics?date_from=${dateFrom}&date_to=${dateTo}`,
    )
      .then(setAnalytics)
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

      {analytics && (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <StatCard label="Buyurtmalar" value={analytics.orders} />
            <StatCard
              label="Yakunlangan"
              value={analytics.completed_orders}
            />
            <StatCard
              label="Bekor qilingan"
              value={analytics.cancelled_orders}
            />
            <StatCard label="Takroriy buyurtmalar" value={analytics.repeat_orders} />
            <StatCard
              label="Jami xarajat"
              value={`${CURRENCY.format(analytics.total_spending)} so'm`}
            />
            <StatCard
              label="O'rtacha buyurtma"
              value={`${CURRENCY.format(analytics.average_order_value)} so'm`}
            />
          </div>

          <div className="rounded-lg border bg-white p-4">
            <h2 className="mb-2 font-semibold">Sevimli kategoriyalar</h2>
            <ul className="flex flex-col gap-1 text-sm">
              {analytics.favorite_categories.map((c) => (
                <li
                  key={c.category_id}
                  className="flex justify-between border-b py-1 last:border-0"
                >
                  <span>{c.category_id}</span>
                  <span>{CURRENCY.format(c.revenue)} so&apos;m</span>
                </li>
              ))}
              {analytics.favorite_categories.length === 0 && (
                <li className="text-neutral-400">Ma&apos;lumot yo&apos;q</li>
              )}
            </ul>
          </div>
        </>
      )}
    </div>
  );
}
