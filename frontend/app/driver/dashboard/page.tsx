"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { StatCard } from "@/components/StatCard";
import { ApiError, apiFetch } from "@/lib/api";
import type { DriverDashboard, DriverProfile, DriverStatus } from "@/types/driver";
import { DRIVER_STATUS_LABELS } from "@/types/driver";

const CURRENCY = new Intl.NumberFormat("uz-UZ", { maximumFractionDigits: 0 });

export default function DriverDashboardPage() {
  const [profile, setProfile] = useState<DriverProfile | null>(null);
  const [dashboard, setDashboard] = useState<DriverDashboard | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function load() {
    setLoading(true);
    Promise.all([
      apiFetch<DriverProfile>("/driver/profile"),
      apiFetch<DriverDashboard>("/driver/dashboard"),
    ])
      .then(([p, d]) => {
        setProfile(p);
        setDashboard(d);
      })
      .finally(() => setLoading(false));
  }

  useEffect(load, []);

  async function toggleStatus() {
    if (!profile) return;
    const next: DriverStatus = profile.status === "AVAILABLE" ? "OFFLINE" : "AVAILABLE";
    setBusy(true);
    setError(null);
    try {
      await apiFetch("/driver/status", { method: "POST", body: { status: next } });
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik yuz berdi");
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <p className="text-neutral-500">Yuklanmoqda...</p>;
  if (!profile || !dashboard) return <p className="text-red-600">Ma'lumotlarni yuklab bo'lmadi</p>;

  const isOnline = profile.status === "AVAILABLE";

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold">{profile.full_name || profile.phone}</h1>
          <p className="text-sm text-neutral-500">
            {profile.phone} · ★ {profile.rating.toFixed(1)}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <span
            className={`rounded-full px-3 py-1 text-sm font-medium ${
              profile.status === "AVAILABLE"
                ? "bg-green-100 text-green-800"
                : profile.status === "OFFLINE"
                  ? "bg-neutral-100 text-neutral-600"
                  : "bg-amber-100 text-amber-800"
            }`}
          >
            {DRIVER_STATUS_LABELS[profile.status]}
          </span>
          {(profile.status === "AVAILABLE" || profile.status === "OFFLINE") && (
            <button
              onClick={toggleStatus}
              disabled={busy}
              className={`rounded px-4 py-2 text-sm font-medium text-white disabled:opacity-50 ${
                isOnline ? "bg-neutral-500 hover:bg-neutral-600" : "bg-green-700 hover:bg-green-800"
              }`}
            >
              {busy ? "..." : isOnline ? "Oflayn bo'lish" : "Onlayn bo'lish"}
            </button>
          )}
        </div>
      </div>

      {error && <p className="rounded bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}

      {profile.verification_status !== "APPROVED" && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          {profile.verification_status === "PENDING"
            ? "Hisobingiz hali tasdiqlanmagan. Admin tomonidan tekshirilgach onlayn bo'la olasiz."
            : "Hisobingiz rad etilgan. Qo'llab-quvvatlash xizmatiga murojaat qiling."}
        </div>
      )}

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <StatCard label="Bugungi yetkazishlar" value={dashboard.today_deliveries} />
        <StatCard label="Bugungi daromad" value={`${CURRENCY.format(dashboard.today_earnings)} so'm`} />
        <StatCard label="Kutilayotgan takliflar" value={dashboard.pending_offers} />
        <StatCard label="Jami yetkazishlar" value={dashboard.total_deliveries} />
      </div>

      <div className="flex flex-wrap gap-2">
        {dashboard.current_delivery_id && (
          <Link
            href="/driver/deliveries"
            className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white hover:bg-green-800"
          >
            Joriy yetkazishni ko'rish
          </Link>
        )}
        <Link
          href="/driver/offers"
          className="rounded border px-4 py-2 text-sm font-medium hover:bg-neutral-50"
        >
          Takliflar ({dashboard.pending_offers})
        </Link>
        <Link
          href="/driver/vehicles"
          className="rounded border px-4 py-2 text-sm font-medium hover:bg-neutral-50"
        >
          Transport vositalari
        </Link>
      </div>
    </div>
  );
}
