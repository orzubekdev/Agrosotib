"use client";

import { useEffect, useState } from "react";

import { VerificationBadge } from "@/components/VerificationBadge";
import { ApiError, apiFetch } from "@/lib/api";
import type { FarmerProfile } from "@/types/farmer";

export default function FarmerProfilePage() {
  const [profile, setProfile] = useState<FarmerProfile | null>(null);
  const [businessName, setBusinessName] = useState("");
  const [description, setDescription] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<FarmerProfile>("/farmer/profile")
      .then((p) => {
        setProfile(p);
        setBusinessName(p.business_name);
        setDescription(p.description ?? "");
      })
      .catch((err) => setError(err instanceof ApiError ? err.message : "Xatolik"))
      .finally(() => setLoading(false));
  }, []);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setMessage(null);
    setError(null);
    try {
      const updated = await apiFetch<FarmerProfile>("/farmer/profile", {
        method: "PUT",
        body: { business_name: businessName, description },
      });
      setProfile(updated);
      setMessage("Profil saqlandi");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik yuz berdi");
    } finally {
      setSaving(false);
    }
  }

  if (loading) return <p className="text-neutral-500">Yuklanmoqda...</p>;
  if (!profile) return <p className="text-red-600">{error ?? "Profil topilmadi"}</p>;

  return (
    <div className="max-w-xl">
      <div className="mb-4 flex items-center justify-between">
        <h1 className="text-xl font-bold">Farmer profili</h1>
        <VerificationBadge status={profile.verification_status} />
      </div>

      <dl className="mb-6 grid grid-cols-2 gap-3 rounded-lg border bg-white p-4 text-sm">
        <div>
          <dt className="text-neutral-500">Telefon</dt>
          <dd className="font-medium">{profile.phone}</dd>
        </div>
        <div>
          <dt className="text-neutral-500">Reyting</dt>
          <dd className="font-medium">{profile.rating.toFixed(1)} / 5</dd>
        </div>
      </dl>

      {message && <p className="mb-3 rounded bg-green-50 px-3 py-2 text-sm text-green-700">{message}</p>}
      {error && <p className="mb-3 rounded bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}

      <form onSubmit={save} className="flex flex-col gap-3">
        <label className="text-sm font-medium">
          Xo'jalik nomi
          <input
            className="mt-1 w-full rounded border px-3 py-2"
            value={businessName}
            onChange={(e) => setBusinessName(e.target.value)}
            minLength={2}
            maxLength={100}
            required
          />
        </label>
        <label className="text-sm font-medium">
          Tavsif
          <textarea
            className="mt-1 w-full rounded border px-3 py-2"
            rows={4}
            maxLength={1000}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Masalan: Samarqand viloyatida pomidor, bodring va piyoz yetishtiramiz."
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
