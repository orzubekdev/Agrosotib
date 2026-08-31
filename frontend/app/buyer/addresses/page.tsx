"use client";

import { useEffect, useState } from "react";

import { ApiError, apiFetch } from "@/lib/api";
import type { Address } from "@/types/address";

const EMPTY_FORM = {
  title: "",
  addressLine: "",
  city: "",
  district: "",
  latitude: "41.311081",
  longitude: "69.240562",
  isDefault: false,
};

export default function BuyerAddressesPage() {
  const [addresses, setAddresses] = useState<Address[]>([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState(EMPTY_FORM);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function load() {
    setLoading(true);
    apiFetch<Address[]>("/buyer/addresses")
      .then(setAddresses)
      .finally(() => setLoading(false));
  }

  useEffect(load, []);

  async function createAddress(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await apiFetch("/buyer/addresses", {
        method: "POST",
        body: {
          title: form.title || null,
          address_line: form.addressLine,
          city: form.city || null,
          district: form.district || null,
          latitude: Number(form.latitude),
          longitude: Number(form.longitude),
          is_default: form.isDefault,
        },
      });
      setForm(EMPTY_FORM);
      setShowForm(false);
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik yuz berdi");
    } finally {
      setSaving(false);
    }
  }

  async function setDefault(address: Address) {
    await apiFetch(`/buyer/addresses/${address.id}`, {
      method: "PUT",
      body: { is_default: true },
    });
    load();
  }

  async function remove(address: Address) {
    if (!window.confirm(`"${address.title || address.address_line}" manzilini o'chirasizmi?`)) return;
    await apiFetch(`/buyer/addresses/${address.id}`, { method: "DELETE" });
    load();
  }

  return (
    <div>
      <div className="mb-4 flex items-center justify-between">
        <h1 className="text-xl font-bold">Manzillarim</h1>
        <button
          onClick={() => setShowForm((v) => !v)}
          className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white hover:bg-green-800"
        >
          {showForm ? "Bekor qilish" : "+ Manzil qo'shish"}
        </button>
      </div>

      {showForm && (
        <form onSubmit={createAddress} className="mb-6 flex flex-col gap-3 rounded-lg border bg-white p-4">
          {error && <p className="rounded bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
          <input
            className="rounded border px-3 py-2"
            placeholder="Nomi (masalan: Asosiy restoran)"
            value={form.title}
            onChange={(e) => setForm({ ...form, title: e.target.value })}
          />
          <input
            className="rounded border px-3 py-2"
            placeholder="Manzil"
            value={form.addressLine}
            onChange={(e) => setForm({ ...form, addressLine: e.target.value })}
            required
          />
          <div className="grid grid-cols-2 gap-3">
            <input
              className="rounded border px-3 py-2"
              placeholder="Shahar/viloyat"
              value={form.city}
              onChange={(e) => setForm({ ...form, city: e.target.value })}
            />
            <input
              className="rounded border px-3 py-2"
              placeholder="Tuman"
              value={form.district}
              onChange={(e) => setForm({ ...form, district: e.target.value })}
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <input
              className="rounded border px-3 py-2"
              type="number"
              step="any"
              placeholder="Latitude"
              value={form.latitude}
              onChange={(e) => setForm({ ...form, latitude: e.target.value })}
              required
            />
            <input
              className="rounded border px-3 py-2"
              type="number"
              step="any"
              placeholder="Longitude"
              value={form.longitude}
              onChange={(e) => setForm({ ...form, longitude: e.target.value })}
              required
            />
          </div>
          <p className="text-xs text-neutral-500">
            Xaritadan joylashuv tanlash keyingi bosqichda (Phase 11 — Maps) qo'shiladi.
          </p>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={form.isDefault}
              onChange={(e) => setForm({ ...form, isDefault: e.target.checked })}
            />
            Standart manzil sifatida belgilash
          </label>
          <button
            type="submit"
            disabled={saving}
            className="w-fit rounded bg-green-700 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            {saving ? "Saqlanmoqda..." : "Saqlash"}
          </button>
        </form>
      )}

      {loading && <p className="text-neutral-500">Yuklanmoqda...</p>}
      {!loading && addresses.length === 0 && !showForm && (
        <p className="text-neutral-500">Hali manzil qo'shmagansiz.</p>
      )}

      <ul className="flex flex-col gap-2">
        {addresses.map((address) => (
          <li key={address.id} className="rounded-lg border bg-white p-4">
            <div className="flex items-start justify-between">
              <div>
                <p className="font-medium">
                  {address.title || "Nomsiz manzil"}{" "}
                  {address.is_default && (
                    <span className="ml-1 rounded-full bg-green-100 px-2 py-0.5 text-xs text-green-800">
                      Standart
                    </span>
                  )}
                </p>
                <p className="text-sm text-neutral-500">
                  {address.address_line}
                  {address.city ? `, ${address.city}` : ""}
                  {address.district ? `, ${address.district}` : ""}
                </p>
              </div>
              <div className="flex gap-2 text-sm">
                {!address.is_default && (
                  <button
                    onClick={() => setDefault(address)}
                    className="text-green-700 hover:underline"
                  >
                    Standart qilish
                  </button>
                )}
                <button onClick={() => remove(address)} className="text-red-600 hover:underline">
                  O'chirish
                </button>
              </div>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
