"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { StatCard } from "@/components/StatCard";
import { apiFetch } from "@/lib/api";
import { BUSINESS_TYPE_LABELS } from "@/types/buyer";
import type { BuyerDashboard, BuyerProfile } from "@/types/buyer";

const CURRENCY = new Intl.NumberFormat("uz-UZ", { maximumFractionDigits: 0 });

export default function BuyerDashboardPage() {
  const [profile, setProfile] = useState<BuyerProfile | null>(null);
  const [dashboard, setDashboard] = useState<BuyerDashboard | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      apiFetch<BuyerProfile>("/buyer/profile"),
      apiFetch<BuyerDashboard>("/buyer/dashboard"),
    ])
      .then(([p, d]) => {
        setProfile(p);
        setDashboard(d);
      })
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <p className="text-neutral-500">Yuklanmoqda...</p>;
  if (!profile || !dashboard) return <p className="text-red-600">Ma'lumotlarni yuklab bo'lmadi</p>;

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-xl font-bold">{profile.company_name}</h1>
        <p className="text-sm text-neutral-500">
          {BUSINESS_TYPE_LABELS[profile.business_type]} · {profile.phone}
        </p>
      </div>

      {dashboard.profile_completion_percentage < 100 && (
        <div className="rounded-lg border bg-white p-4">
          <div className="flex items-center justify-between text-sm">
            <span className="font-medium">Profil to'ldirilishi</span>
            <span>{dashboard.profile_completion_percentage}%</span>
          </div>
          <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-neutral-100">
            <div
              className="h-full bg-green-600"
              style={{ width: `${dashboard.profile_completion_percentage}%` }}
            />
          </div>
          <Link
            href="/buyer/profile"
            className="mt-3 inline-block text-sm font-medium text-green-700 hover:underline"
          >
            Profilni to'ldirish →
          </Link>
        </div>
      )}

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <StatCard label="Buyurtmalar" value={dashboard.total_orders} />
        <StatCard label="Kutilayotgan" value={dashboard.pending_orders} />
        <StatCard label="Yakunlangan" value={dashboard.completed_orders} />
        <StatCard label="Bekor qilingan" value={dashboard.cancelled_orders} />
        <StatCard label="Sevimli fermerlar" value={dashboard.favorite_farmers} />
        <StatCard label="Sevimli mahsulotlar" value={dashboard.favorite_products} />
        <StatCard label="Saqlangan manzillar" value={dashboard.saved_addresses} />
        <StatCard label="Jami xarajat" value={`${CURRENCY.format(dashboard.total_spent)} so'm`} />
      </div>

      <div className="flex flex-wrap gap-2">
        <Link
          href="/products"
          className="rounded border px-4 py-2 text-sm font-medium hover:bg-neutral-50"
        >
          Mahsulot qidirish
        </Link>
        <Link
          href="/cart"
          className="rounded border px-4 py-2 text-sm font-medium hover:bg-neutral-50"
        >
          Savat
        </Link>
        <Link
          href="/buyer/orders"
          className="rounded border px-4 py-2 text-sm font-medium hover:bg-neutral-50"
        >
          Buyurtmalarim
        </Link>
        <Link
          href="/buyer/favorites"
          className="rounded border px-4 py-2 text-sm font-medium hover:bg-neutral-50"
        >
          Sevimlilar
        </Link>
        <Link
          href="/buyer/addresses"
          className="rounded border px-4 py-2 text-sm font-medium hover:bg-neutral-50"
        >
          Manzillar
        </Link>
        <Link
          href="/buyer/profile"
          className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white hover:bg-green-800"
        >
          Profil
        </Link>
      </div>
    </div>
  );
}
