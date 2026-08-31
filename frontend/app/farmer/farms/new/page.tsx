"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { ApiError, apiFetch } from "@/lib/api";
import type { Farm } from "@/types/farmer";

export default function NewFarmPage() {
  const router = useRouter();
  const [name, setName] = useState("");
  const [areaHectare, setAreaHectare] = useState("");
  const [latitude, setLatitude] = useState("41.311081");
  const [longitude, setLongitude] = useState("69.240562");
  const [addressLine, setAddressLine] = useState("");
  const [city, setCity] = useState("");
  const [district, setDistrict] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const body: Record<string, unknown> = {
        name,
        latitude: Number(latitude),
        longitude: Number(longitude),
        area_hectare: areaHectare ? Number(areaHectare) : null,
      };
      if (addressLine) {
        body.address = {
          address_line: addressLine,
          city: city || null,
          district: district || null,
          latitude: Number(latitude),
          longitude: Number(longitude),
        };
      }
      const farm = await apiFetch<Farm>("/farmer/farms", { method: "POST", body });
      router.push(`/farmer/farms/${farm.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik yuz berdi");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="max-w-xl">
      <h1 className="mb-4 text-xl font-bold">Yangi xo'jalik qo'shish</h1>

      {error && <p className="mb-3 rounded bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}

      <form onSubmit={create} className="flex flex-col gap-3">
        <label className="text-sm font-medium">
          Nomi
          <input
            className="mt-1 w-full rounded border px-3 py-2"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Masalan: 1-dala"
            minLength={2}
            required
          />
        </label>

        <label className="text-sm font-medium">
          Maydon (gektar)
          <input
            className="mt-1 w-full rounded border px-3 py-2"
            type="number"
            step="0.1"
            min="0.1"
            value={areaHectare}
            onChange={(e) => setAreaHectare(e.target.value)}
          />
        </label>

        <div className="grid grid-cols-2 gap-3">
          <label className="text-sm font-medium">
            Latitude
            <input
              className="mt-1 w-full rounded border px-3 py-2"
              type="number"
              step="any"
              value={latitude}
              onChange={(e) => setLatitude(e.target.value)}
              required
            />
          </label>
          <label className="text-sm font-medium">
            Longitude
            <input
              className="mt-1 w-full rounded border px-3 py-2"
              type="number"
              step="any"
              value={longitude}
              onChange={(e) => setLongitude(e.target.value)}
              required
            />
          </label>
        </div>
        <p className="text-xs text-neutral-500">
          Xarita orqali joylashuv tanlash keyingi bosqichda (Phase 11 — Maps) qo'shiladi.
        </p>

        <fieldset className="rounded border p-3">
          <legend className="px-1 text-sm font-medium text-neutral-600">
            Manzil (ixtiyoriy)
          </legend>
          <div className="flex flex-col gap-3">
            <input
              className="rounded border px-3 py-2"
              placeholder="Manzil (ko'cha, mahalla)"
              value={addressLine}
              onChange={(e) => setAddressLine(e.target.value)}
            />
            <div className="grid grid-cols-2 gap-3">
              <input
                className="rounded border px-3 py-2"
                placeholder="Shahar/viloyat"
                value={city}
                onChange={(e) => setCity(e.target.value)}
              />
              <input
                className="rounded border px-3 py-2"
                placeholder="Tuman"
                value={district}
                onChange={(e) => setDistrict(e.target.value)}
              />
            </div>
          </div>
        </fieldset>

        <button
          type="submit"
          disabled={saving}
          className="w-fit rounded bg-green-700 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
        >
          {saving ? "Saqlanmoqda..." : "Xo'jalikni saqlash"}
        </button>
      </form>
    </div>
  );
}
