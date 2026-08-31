"use client";

import { useEffect, useState } from "react";

import { StatCard } from "@/components/StatCard";
import { apiFetch } from "@/lib/api";
import type {
  FarmerAnalyticsOverview,
  FarmerProductAnalyticsItem,
} from "@/types/farmer";

const CURRENCY = new Intl.NumberFormat("uz-UZ", { maximumFractionDigits: 0 });

function daysAgoIso(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() - days);
  return d.toISOString().slice(0, 10);
}

export default function FarmerAnalyticsPage() {
  const [dateFrom, setDateFrom] = useState(daysAgoIso(30));
  const [dateTo, setDateTo] = useState(daysAgoIso(0));
  const [overview, setOverview] = useState<FarmerAnalyticsOverview | null>(
    null,
  );
  const [products, setProducts] = useState<FarmerProductAnalyticsItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    Promise.all([
      apiFetch<FarmerAnalyticsOverview>(
        `/farmer/analytics?date_from=${dateFrom}&date_to=${dateTo}`,
      ),
      apiFetch<FarmerProductAnalyticsItem[]>(
        `/farmer/analytics/products?date_from=${dateFrom}&date_to=${dateTo}`,
      ),
    ])
      .then(([o, p]) => {
        setOverview(o);
        setProducts(p);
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

      {overview && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <StatCard label="Buyurtmalar" value={overview.orders ?? "—"} />
          <StatCard
            label="Daromad"
            value={
              overview.revenue
                ? `${CURRENCY.format(overview.revenue)} so'm`
                : "—"
            }
          />
          <StatCard
            label="O'rtacha buyurtma"
            value={
              overview.average_order_value
                ? `${CURRENCY.format(overview.average_order_value)} so'm`
                : "—"
            }
          />
          <StatCard
            label="O'rtacha baho"
            value={overview.average_rating?.toFixed(2) ?? "—"}
          />
        </div>
      )}

      <div className="rounded-lg border bg-white">
        <div className="border-b p-4">
          <h2 className="font-semibold">Mahsulotlar bo&apos;yicha</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="border-b bg-neutral-50 text-left text-neutral-500">
              <tr>
                <th className="px-4 py-2">Mahsulot</th>
                <th className="px-4 py-2">Ko&apos;rishlar</th>
                <th className="px-4 py-2">Buyurtmalar</th>
                <th className="px-4 py-2">Sotilgan</th>
                <th className="px-4 py-2">Daromad</th>
                <th className="px-4 py-2">Bekor qilinganlar</th>
              </tr>
            </thead>
            <tbody>
              {products.map((p) => (
                <tr
                  key={p.product_id}
                  className="border-b last:border-0 hover:bg-neutral-50"
                >
                  <td className="px-4 py-2 font-medium">{p.name}</td>
                  <td className="px-4 py-2">{p.views}</td>
                  <td className="px-4 py-2">{p.orders}</td>
                  <td className="px-4 py-2">{p.units_sold}</td>
                  <td className="px-4 py-2">
                    {CURRENCY.format(p.revenue)} so&apos;m
                  </td>
                  <td className="px-4 py-2">{p.cancellations}</td>
                </tr>
              ))}
              {products.length === 0 && !loading && (
                <tr>
                  <td
                    colSpan={6}
                    className="px-4 py-6 text-center text-neutral-400"
                  >
                    Ma&apos;lumot yo&apos;q
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
