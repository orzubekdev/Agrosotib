"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { apiFetch } from "@/lib/api";
import type { Farm } from "@/types/farmer";

export default function FarmsListPage() {
  const [farms, setFarms] = useState<Farm[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiFetch<Farm[]>("/farmer/farms")
      .then(setFarms)
      .finally(() => setLoading(false));
  }, []);

  return (
    <div>
      <div className="mb-4 flex items-center justify-between">
        <h1 className="text-xl font-bold">Xo'jaliklarim</h1>
        <Link
          href="/farmer/farms/new"
          className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white hover:bg-green-800"
        >
          + Yangi xo'jalik
        </Link>
      </div>

      {loading && <p className="text-neutral-500">Yuklanmoqda...</p>}

      {!loading && farms.length === 0 && (
        <p className="text-neutral-500">
          Hali xo'jalik qo'shmagansiz.{" "}
          <Link href="/farmer/farms/new" className="text-green-700 hover:underline">
            Birinchi xo'jalikni qo'shing
          </Link>
          .
        </p>
      )}

      <ul className="flex flex-col gap-2">
        {farms.map((farm) => (
          <li key={farm.id}>
            <Link
              href={`/farmer/farms/${farm.id}`}
              className="block rounded-lg border bg-white p-4 hover:border-green-600"
            >
              <p className="font-medium">{farm.name}</p>
              <p className="text-sm text-neutral-500">
                {farm.area_hectare ? `${farm.area_hectare} gektar` : "Maydon ko'rsatilmagan"}
              </p>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
