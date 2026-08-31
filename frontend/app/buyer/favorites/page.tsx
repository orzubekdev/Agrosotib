"use client";

import { useEffect, useState } from "react";

import { apiFetch } from "@/lib/api";
import type { FavoriteFarmer, FavoriteProduct, Page } from "@/types/favorite";

export default function BuyerFavoritesPage() {
  const [farmers, setFarmers] = useState<Page<FavoriteFarmer> | null>(null);
  const [products, setProducts] = useState<Page<FavoriteProduct> | null>(null);
  const [loading, setLoading] = useState(true);

  function load() {
    setLoading(true);
    Promise.all([
      apiFetch<Page<FavoriteFarmer>>("/buyer/favorites/farmers"),
      apiFetch<Page<FavoriteProduct>>("/buyer/favorites/products"),
    ])
      .then(([f, p]) => {
        setFarmers(f);
        setProducts(p);
      })
      .finally(() => setLoading(false));
  }

  useEffect(load, []);

  async function unfavoriteFarmer(farmerId: string) {
    await apiFetch(`/buyer/favorites/farmer/${farmerId}`, { method: "DELETE" });
    load();
  }

  if (loading) return <p className="text-neutral-500">Yuklanmoqda...</p>;

  return (
    <div className="flex flex-col gap-8">
      <div>
        <h1 className="mb-4 text-xl font-bold">Sevimli fermerlar</h1>
        {farmers && farmers.items.length === 0 && (
          <p className="text-neutral-500">Hali fermer sevimlilarga qo'shilmagan.</p>
        )}
        <ul className="flex flex-col gap-2">
          {farmers?.items.map((favorite) => (
            <li
              key={favorite.id}
              className="flex items-center justify-between rounded-lg border bg-white p-4"
            >
              <div>
                <p className="font-medium">{favorite.business_name}</p>
                <p className="text-sm text-neutral-500">
                  Reyting: {favorite.rating.toFixed(1)} / 5
                </p>
              </div>
              <button
                onClick={() => unfavoriteFarmer(favorite.farmer_id)}
                className="text-2xl text-red-500 hover:text-red-700"
                title="Sevimlilardan olib tashlash"
              >
                ♥
              </button>
            </li>
          ))}
        </ul>
      </div>

      <div>
        <h2 className="mb-4 text-xl font-bold">Sevimli mahsulotlar</h2>
        {products && products.items.length === 0 && (
          <p className="text-neutral-500">
            Mahsulot katalogi keyingi bosqichda (Phase 6) qo'shiladi — shundan so'ng bu yerda
            sevimli mahsulotlaringiz ko'rinadi.
          </p>
        )}
      </div>
    </div>
  );
}
