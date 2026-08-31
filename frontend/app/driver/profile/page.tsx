"use client";

import { useEffect, useState } from "react";

import { ApiError, apiFetch } from "@/lib/api";
import type { DriverProfile } from "@/types/driver";

export default function DriverProfilePage() {
  const [profile, setProfile] = useState<DriverProfile | null>(null);
  const [licenseNumber, setLicenseNumber] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<DriverProfile>("/driver/profile")
      .then((p) => {
        setProfile(p);
        setLicenseNumber(p.license_number || "");
      })
      .finally(() => setLoading(false));
  }, []);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setMessage(null);
    setError(null);
    try {
      const updated = await apiFetch<DriverProfile>("/driver/profile", {
        method: "PUT",
        body: { license_number: licenseNumber || null },
      });
      setProfile(updated);
      setMessage("Saqlandi");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik yuz berdi");
    } finally {
      setSaving(false);
    }
  }

  if (loading) return <p className="text-neutral-500">Yuklanmoqda...</p>;
  if (!profile) return <p className="text-red-600">Profil topilmadi</p>;

  return (
    <div className="max-w-md">
      <h1 className="mb-4 text-xl font-bold">Profil</h1>

      <div className="mb-4 rounded-lg border bg-white p-4 text-sm">
        <p>
          <span className="text-neutral-500">Telefon:</span> {profile.phone}
        </p>
        <p>
          <span className="text-neutral-500">Ism:</span> {profile.full_name || "—"}
        </p>
        <p>
          <span className="text-neutral-500">Reyting:</span> ★ {profile.rating.toFixed(1)}
        </p>
        <p>
          <span className="text-neutral-500">Jami yetkazishlar:</span> {profile.total_deliveries}
        </p>
        <p>
          <span className="text-neutral-500">Qabul qilish darajasi:</span>{" "}
          {profile.acceptance_rate.toFixed(0)}%
        </p>
      </div>

      {message && <p className="mb-3 rounded bg-green-50 px-3 py-2 text-sm text-green-700">{message}</p>}
      {error && <p className="mb-3 rounded bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}

      <form onSubmit={save} className="flex flex-col gap-3">
        <label className="text-sm font-medium">
          Guvohnoma raqami
          <input
            className="mt-1 w-full rounded border px-3 py-2"
            value={licenseNumber}
            onChange={(e) => setLicenseNumber(e.target.value)}
            maxLength={50}
          />
        </label>
        <button
          type="submit"
          disabled={saving}
          className="w-fit rounded bg-green-700 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
        >
          {saving ? "Saqlanmoqda..." : "Saqlash"}
        </button>
      </form>
    </div>
  );
}
