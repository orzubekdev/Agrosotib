"use client";

import { useEffect, useState } from "react";

import { StatCard } from "@/components/StatCard";
import { isDriverLogisticsEnabled } from "@/lib/featureFlags";
import { apiFetch } from "@/lib/api";
import type { AdminDashboard } from "@/types/admin";

const CURRENCY = new Intl.NumberFormat("uz-UZ", { maximumFractionDigits: 0 });

export default function DashboardPage() {
  const [data, setData] = useState<AdminDashboard | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiFetch<AdminDashboard>("/admin/dashboard")
      .then(setData)
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <p className="text-neutral-500">Yuklanmoqda...</p>;
  if (!data)
    return <p className="text-red-600">Ma'lumotlarni yuklab bo'lmadi</p>;

  // Phase 25: today_deliveries/active_drivers/active_deliveries are always 0
  // while driver/logistics is off (nothing dispatches) — hide those cards
  // instead of showing a permanent zero.
  const driverLogisticsEnabled = isDriverLogisticsEnabled();

  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-xl font-bold">Dashboard</h1>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <StatCard label="Jami foydalanuvchilar" value={data.total_users} />
        <StatCard label="Sotuvchilar" value={data.total_farmers} />
        <StatCard label="Xaridorlar" value={data.total_buyers} />
        <StatCard label="Haydovchilar" value={data.total_drivers} />
      </div>

      <div>
        <h2 className="mb-2 text-sm font-semibold text-neutral-500">Bugun</h2>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <StatCard label="Buyurtmalar" value={data.today_orders} />
          {driverLogisticsEnabled && (
            <StatCard label="Yetkazishlar" value={data.today_deliveries} />
          )}
          <StatCard
            label="GMV"
            value={`${CURRENCY.format(data.today_gmv)} so'm`}
          />
          <StatCard
            label="Daromad"
            value={`${CURRENCY.format(data.today_revenue)} so'm`}
          />
        </div>
      </div>

      {driverLogisticsEnabled && (
        <div>
          <h2 className="mb-2 text-sm font-semibold text-neutral-500">Faol</h2>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <StatCard label="Faol haydovchilar" value={data.active_drivers} />
            <StatCard label="Faol yetkazishlar" value={data.active_deliveries} />
          </div>
        </div>
      )}

      <div>
        <h2 className="mb-2 text-sm font-semibold text-neutral-500">
          Kutilayotgan
        </h2>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <StatCard label="Buyurtmalar" value={data.pending_orders} />
          <StatCard label="To'lovlar" value={data.pending_payments} />
          <StatCard label="Qaytarishlar" value={data.pending_refunds} />
          <StatCard label="Pul yechishlar" value={data.pending_payouts} />
        </div>
      </div>
    </div>
  );
}
