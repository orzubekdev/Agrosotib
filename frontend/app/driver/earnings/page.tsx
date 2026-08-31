"use client";

import { useEffect, useState } from "react";

import { StatCard } from "@/components/StatCard";
import { apiFetch } from "@/lib/api";
import type { DriverEarnings } from "@/types/driver";

const CURRENCY = new Intl.NumberFormat("uz-UZ", { maximumFractionDigits: 0 });

export default function DriverEarningsPage() {
  const [earnings, setEarnings] = useState<DriverEarnings | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiFetch<DriverEarnings>("/driver/earnings")
      .then(setEarnings)
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <p className="text-neutral-500">Yuklanmoqda...</p>;
  if (!earnings) return <p className="text-red-600">Ma'lumotlarni yuklab bo'lmadi</p>;

  return (
    <div>
      <h1 className="mb-4 text-xl font-bold">Daromad</h1>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <StatCard label="Bugun" value={`${CURRENCY.format(earnings.today_earnings)} so'm`} />
        <StatCard label="Bu hafta" value={`${CURRENCY.format(earnings.weekly_earnings)} so'm`} />
        <StatCard label="Bu oy" value={`${CURRENCY.format(earnings.monthly_earnings)} so'm`} />
        <StatCard label="Jami" value={`${CURRENCY.format(earnings.total_earnings)} so'm`} />
      </div>
      <p className="mt-4 text-sm text-neutral-500">
        Yakunlangan yetkazishlar: {earnings.completed_deliveries}
      </p>
    </div>
  );
}
