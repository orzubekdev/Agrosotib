"use client";

import { useEffect, useState } from "react";

import { ApiError, apiFetch } from "@/lib/api";
import type { Vehicle, VehicleType } from "@/types/driver";
import { VEHICLE_TYPE_LABELS } from "@/types/driver";

const EMPTY_FORM = {
  vehicleType: "VAN" as VehicleType,
  brand: "",
  model: "",
  plateNumber: "",
  capacityKg: "",
  year: "",
};

export default function DriverVehiclesPage() {
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState(EMPTY_FORM);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function load() {
    setLoading(true);
    apiFetch<Vehicle[]>("/driver/vehicles")
      .then(setVehicles)
      .finally(() => setLoading(false));
  }

  useEffect(load, []);

  async function createVehicle(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await apiFetch("/driver/vehicles", {
        method: "POST",
        body: {
          vehicle_type: form.vehicleType,
          brand: form.brand || null,
          model: form.model || null,
          plate_number: form.plateNumber,
          capacity_kg: Number(form.capacityKg),
          year: form.year ? Number(form.year) : null,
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

  async function toggleActive(vehicle: Vehicle) {
    await apiFetch(`/driver/vehicles/${vehicle.id}`, {
      method: "PUT",
      body: { is_active: !vehicle.is_active },
    });
    load();
  }

  async function remove(vehicle: Vehicle) {
    if (!window.confirm(`${vehicle.plate_number} o'chirilsinmi?`)) return;
    await apiFetch(`/driver/vehicles/${vehicle.id}`, { method: "DELETE" });
    load();
  }

  return (
    <div>
      <div className="mb-4 flex items-center justify-between">
        <h1 className="text-xl font-bold">Transport vositalari</h1>
        <button
          onClick={() => setShowForm((v) => !v)}
          className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white hover:bg-green-800"
        >
          {showForm ? "Bekor qilish" : "+ Qo'shish"}
        </button>
      </div>

      {showForm && (
        <form onSubmit={createVehicle} className="mb-6 flex flex-col gap-3 rounded-lg border bg-white p-4">
          {error && <p className="rounded bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
          <label className="text-sm font-medium">
            Turi
            <select
              className="mt-1 w-full rounded border px-3 py-2"
              value={form.vehicleType}
              onChange={(e) => setForm({ ...form, vehicleType: e.target.value as VehicleType })}
            >
              {(Object.keys(VEHICLE_TYPE_LABELS) as VehicleType[]).map((t) => (
                <option key={t} value={t}>
                  {VEHICLE_TYPE_LABELS[t]}
                </option>
              ))}
            </select>
          </label>
          <div className="grid grid-cols-2 gap-3">
            <input
              className="rounded border px-3 py-2"
              placeholder="Marka"
              value={form.brand}
              onChange={(e) => setForm({ ...form, brand: e.target.value })}
            />
            <input
              className="rounded border px-3 py-2"
              placeholder="Model"
              value={form.model}
              onChange={(e) => setForm({ ...form, model: e.target.value })}
            />
          </div>
          <input
            className="rounded border px-3 py-2"
            placeholder="Davlat raqami"
            value={form.plateNumber}
            onChange={(e) => setForm({ ...form, plateNumber: e.target.value })}
            required
          />
          <div className="grid grid-cols-2 gap-3">
            <input
              className="rounded border px-3 py-2"
              type="number"
              placeholder="Yuk sig'imi (kg)"
              value={form.capacityKg}
              onChange={(e) => setForm({ ...form, capacityKg: e.target.value })}
              required
              min="1"
            />
            <input
              className="rounded border px-3 py-2"
              type="number"
              placeholder="Yili"
              value={form.year}
              onChange={(e) => setForm({ ...form, year: e.target.value })}
            />
          </div>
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
      {!loading && vehicles.length === 0 && !showForm && (
        <p className="text-neutral-500">Hali transport vositasi qo'shmagansiz.</p>
      )}

      <ul className="flex flex-col gap-2">
        {vehicles.map((vehicle) => (
          <li key={vehicle.id} className="rounded-lg border bg-white p-4">
            <div className="flex items-start justify-between">
              <div>
                <p className="font-medium">
                  {VEHICLE_TYPE_LABELS[vehicle.vehicle_type]} — {vehicle.plate_number}{" "}
                  {vehicle.is_active && (
                    <span className="ml-1 rounded-full bg-green-100 px-2 py-0.5 text-xs text-green-800">
                      Faol
                    </span>
                  )}
                </p>
                <p className="text-sm text-neutral-500">
                  {[vehicle.brand, vehicle.model, vehicle.year].filter(Boolean).join(" ")} ·{" "}
                  {vehicle.capacity_kg} kg
                </p>
              </div>
              <div className="flex gap-2 text-sm">
                <button onClick={() => toggleActive(vehicle)} className="text-green-700 hover:underline">
                  {vehicle.is_active ? "Nofaol qilish" : "Faollashtirish"}
                </button>
                <button onClick={() => remove(vehicle)} className="text-red-600 hover:underline">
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
