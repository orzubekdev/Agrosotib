"use client";

import { useEffect, useState } from "react";

import { ApiError, apiFetch } from "@/lib/api";
import { BUSINESS_TYPE_LABELS } from "@/types/buyer";
import type { BusinessType, BuyerProfile } from "@/types/buyer";

const BUSINESS_TYPES = Object.keys(BUSINESS_TYPE_LABELS) as BusinessType[];

export default function BuyerProfilePage() {
  const [profile, setProfile] = useState<BuyerProfile | null>(null);
  const [companyName, setCompanyName] = useState("");
  const [businessType, setBusinessType] = useState<BusinessType>("OTHER");
  const [taxId, setTaxId] = useState("");
  const [description, setDescription] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<BuyerProfile>("/buyer/profile")
      .then((p) => {
        setProfile(p);
        setCompanyName(p.company_name);
        setBusinessType(p.business_type);
        setTaxId(p.tax_id ?? "");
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
      const updated = await apiFetch<BuyerProfile>("/buyer/profile", {
        method: "PUT",
        body: {
          company_name: companyName,
          business_type: businessType,
          tax_id: taxId || null,
          description,
        },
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
      <h1 className="mb-4 text-xl font-bold">Xaridor profili</h1>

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

      {message && (
        <p className="mb-3 rounded bg-green-50 px-3 py-2 text-sm text-green-700">{message}</p>
      )}
      {error && <p className="mb-3 rounded bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}

      <form onSubmit={save} className="flex flex-col gap-3">
        <label className="text-sm font-medium">
          Kompaniya nomi
          <input
            className="mt-1 w-full rounded border px-3 py-2"
            value={companyName}
            onChange={(e) => setCompanyName(e.target.value)}
            minLength={2}
            maxLength={150}
            required
          />
        </label>
        <label className="text-sm font-medium">
          Biznes turi
          <select
            className="mt-1 w-full rounded border px-3 py-2"
            value={businessType}
            onChange={(e) => setBusinessType(e.target.value as BusinessType)}
          >
            {BUSINESS_TYPES.map((type) => (
              <option key={type} value={type}>
                {BUSINESS_TYPE_LABELS[type]}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm font-medium">
          STIR (ixtiyoriy)
          <input
            className="mt-1 w-full rounded border px-3 py-2"
            value={taxId}
            onChange={(e) => setTaxId(e.target.value)}
            maxLength={50}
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
            placeholder="Masalan: Restoranimiz har kuni yangi sabzavot va mevalarni katta hajmda xarid qiladi."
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
