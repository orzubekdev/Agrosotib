"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { StatCard } from "@/components/StatCard";
import { VerificationBadge } from "@/components/VerificationBadge";
import { apiFetch } from "@/lib/api";
import type { Farm, FarmerDashboard, FarmerProfile } from "@/types/farmer";

const CURRENCY = new Intl.NumberFormat("uz-UZ", { maximumFractionDigits: 0 });

export default function FarmerDashboardPage() {
  const [profile, setProfile] = useState<FarmerProfile | null>(null);
  const [dashboard, setDashboard] = useState<FarmerDashboard | null>(null);
  const [farms, setFarms] = useState<Farm[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      apiFetch<FarmerProfile>("/farmer/profile"),
      apiFetch<FarmerDashboard>("/farmer/dashboard"),
      apiFetch<Farm[]>("/farmer/farms"),
    ])
      .then(([p, d, f]) => {
        setProfile(p);
        setDashboard(d);
        setFarms(f);
      })
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <p className="text-neutral-500">Yuklanmoqda...</p>;
  if (!profile || !dashboard)
    return <p className="text-red-600">Ma'lumotlarni yuklab bo'lmadi</p>;

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold">{profile.business_name}</h1>
          <p className="text-sm text-neutral-500">{profile.phone}</p>
        </div>
        <VerificationBadge status={profile.verification_status} />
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
            href="/farmer/profile"
            className="mt-3 inline-block text-sm font-medium text-green-700 hover:underline"
          >
            Profilni to'ldirish →
          </Link>
        </div>
      )}

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <StatCard label="Xo'jaliklar" value={farms.length} />
        <StatCard label="Mahsulotlar" value={dashboard.total_products} />
        <StatCard label="Buyurtmalar" value={dashboard.total_orders} />
        <StatCard label="Reyting" value={dashboard.rating.toFixed(1)} />
        <StatCard
          label="Kutilayotgan buyurtmalar"
          value={dashboard.pending_orders}
        />
        <StatCard
          label="Yakunlangan buyurtmalar"
          value={dashboard.completed_orders}
        />
        <StatCard
          label="Umumiy savdo"
          value={`${CURRENCY.format(dashboard.total_sales)} so'm`}
        />
        <StatCard
          label="Joriy balans"
          value={`${CURRENCY.format(dashboard.current_balance)} so'm`}
        />
      </div>

      <div className="flex flex-wrap gap-2">
        <Link
          href="/farmer/profile"
          className="rounded bg-white border px-4 py-2 text-sm font-medium hover:bg-neutral-50"
        >
          Profilni to'ldirish
        </Link>
        <Link
          href="/farmer/farms/new"
          className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white hover:bg-green-800"
        >
          Xo'jalik qo'shish
        </Link>
        <Link
          href="/farmer/products/new"
          className="rounded border px-4 py-2 text-sm font-medium hover:bg-neutral-50"
        >
          Mahsulot qo'shish
        </Link>
        <Link
          href="/farmer/orders"
          className="rounded border px-4 py-2 text-sm font-medium hover:bg-neutral-50"
        >
          Buyurtmalar
        </Link>
        <Link
          href="/farmer/wallet"
          className="rounded border px-4 py-2 text-sm font-medium hover:bg-neutral-50"
        >
          Hamyon
        </Link>
      </div>

      {profile.verification_status !== "APPROVED" && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          {profile.verification_status === "PENDING"
            ? "Hisobingiz hali tasdiqlanmagan. Admin tomonidan ko'rib chiqilgach, mahsulot sotishni boshlashingiz mumkin bo'ladi."
            : "Hisobingiz rad etilgan. Batafsil ma'lumot uchun qo'llab-quvvatlash xizmatiga murojaat qiling."}
        </div>
      )}
    </div>
  );
}
