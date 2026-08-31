"use client";

import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { ApiError, apiFetch } from "@/lib/api";
import type { Farm } from "@/types/farmer";

export default function FarmDetailPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();

  const [farm, setFarm] = useState<Farm | null>(null);
  const [name, setName] = useState("");
  const [areaHectare, setAreaHectare] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<Farm>(`/farmer/farms/${id}`)
      .then((f) => {
        setFarm(f);
        setName(f.name);
        setAreaHectare(f.area_hectare?.toString() ?? "");
      })
      .catch((err) => setError(err instanceof ApiError ? err.message : "Xatolik"))
      .finally(() => setLoading(false));
  }, [id]);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setMessage(null);
    setError(null);
    try {
      const updated = await apiFetch<Farm>(`/farmer/farms/${id}`, {
        method: "PUT",
        body: { name, area_hectare: areaHectare ? Number(areaHectare) : null },
      });
      setFarm(updated);
      setMessage("Saqlandi");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik yuz berdi");
    } finally {
      setSaving(false);
    }
  }

  async function remove() {
    if (!window.confirm("Ushbu xo'jalikni o'chirishga ishonchingiz komilmi?")) return;
    try {
      await apiFetch(`/farmer/farms/${id}`, { method: "DELETE" });
      router.push("/farmer/farms");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik yuz berdi");
    }
  }

  if (loading) return <p className="text-neutral-500">Yuklanmoqda...</p>;
  if (!farm) return <p className="text-red-600">{error ?? "Xo'jalik topilmadi"}</p>;

  return (
    <div className="max-w-xl">
      <h1 className="mb-4 text-xl font-bold">{farm.name}</h1>

      {message && <p className="mb-3 rounded bg-green-50 px-3 py-2 text-sm text-green-700">{message}</p>}
      {error && <p className="mb-3 rounded bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}

      <form onSubmit={save} className="flex flex-col gap-3">
        <label className="text-sm font-medium">
          Nomi
          <input
            className="mt-1 w-full rounded border px-3 py-2"
            value={name}
            onChange={(e) => setName(e.target.value)}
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
            value={areaHectare}
            onChange={(e) => setAreaHectare(e.target.value)}
          />
        </label>
        <p className="text-xs text-neutral-500">
          Koordinata: {farm.latitude ?? "—"}, {farm.longitude ?? "—"}
        </p>

        <div className="flex gap-2">
          <button
            type="submit"
            disabled={saving}
            className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            {saving ? "Saqlanmoqda..." : "Saqlash"}
          </button>
          <button
            type="button"
            onClick={remove}
            className="rounded border border-red-300 px-4 py-2 text-sm font-medium text-red-700 hover:bg-red-50"
          >
            O'chirish
          </button>
        </div>
      </form>
    </div>
  );
}
