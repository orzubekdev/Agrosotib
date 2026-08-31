"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { StatCard } from "@/components/StatCard";
import { apiFetch } from "@/lib/api";
import { STATUS_LABELS, UNIT_LABELS } from "@/types/product";
import type { FarmerProduct, Page } from "@/types/product";

const CURRENCY = new Intl.NumberFormat("uz-UZ", { maximumFractionDigits: 0 });

const STATUS_STYLES: Record<string, string> = {
  DRAFT: "bg-neutral-100 text-neutral-700",
  ACTIVE: "bg-green-100 text-green-800",
  OUT_OF_STOCK: "bg-amber-100 text-amber-800",
  INACTIVE: "bg-red-100 text-red-700",
};

export default function FarmerProductsPage() {
  const [result, setResult] = useState<Page<FarmerProduct> | null>(null);
  const [loading, setLoading] = useState(true);

  function load() {
    setLoading(true);
    apiFetch<Page<FarmerProduct>>("/farmer/products?page_size=100")
      .then(setResult)
      .finally(() => setLoading(false));
  }

  useEffect(load, []);

  async function deleteProduct(id: string) {
    if (!window.confirm("Ushbu mahsulotni o'chirasizmi?")) return;
    await apiFetch(`/farmer/products/${id}`, { method: "DELETE" });
    load();
  }

  if (loading) return <p className="text-neutral-500">Yuklanmoqda...</p>;

  const products = result?.items ?? [];
  const active = products.filter((p) => p.status === "ACTIVE").length;
  const outOfStock = products.filter((p) => p.status === "OUT_OF_STOCK").length;
  const totalViews = products.reduce((sum, p) => sum + p.view_count, 0);

  return (
    <div>
      <div className="mb-4 flex items-center justify-between">
        <h1 className="text-xl font-bold">Mahsulotlarim</h1>
        <Link
          href="/farmer/products/new"
          className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white hover:bg-green-800"
        >
          + Mahsulot qo'shish
        </Link>
      </div>

      <div className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <StatCard label="Jami mahsulot" value={result?.total ?? 0} />
        <StatCard label="Faol" value={active} />
        <StatCard label="Tugagan" value={outOfStock} />
        <StatCard label="Jami ko'rishlar" value={totalViews} />
      </div>

      {products.length === 0 && (
        <p className="text-neutral-500">
          Hali mahsulot qo'shmagansiz.{" "}
          <Link href="/farmer/products/new" className="text-green-700 hover:underline">
            Birinchi mahsulotni qo'shing
          </Link>
          .
        </p>
      )}

      <div className="overflow-x-auto rounded-lg border bg-white">
        <table className="w-full text-sm">
          <thead className="border-b bg-neutral-50 text-left text-neutral-500">
            <tr>
              <th className="px-3 py-2">Nomi</th>
              <th className="px-3 py-2">Narx</th>
              <th className="px-3 py-2">Miqdor</th>
              <th className="px-3 py-2">Holat</th>
              <th className="px-3 py-2">Ko'rishlar</th>
              <th className="px-3 py-2">Amallar</th>
            </tr>
          </thead>
          <tbody>
            {products.map((product) => (
              <tr key={product.id} className="border-b last:border-0">
                <td className="flex items-center gap-2 px-3 py-2">
                  <div className="h-10 w-10 shrink-0 overflow-hidden rounded bg-neutral-100">
                    {product.images[0] && (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img
                        src={product.images[0].image_url}
                        alt=""
                        className="h-full w-full object-cover"
                      />
                    )}
                  </div>
                  <span className="font-medium">{product.name}</span>
                </td>
                <td className="px-3 py-2">
                  {CURRENCY.format(product.price)} / {UNIT_LABELS[product.unit]}
                </td>
                <td className="px-3 py-2">
                  {product.available_quantity} {UNIT_LABELS[product.unit]}
                </td>
                <td className="px-3 py-2">
                  <span className={`rounded-full px-2 py-0.5 text-xs ${STATUS_STYLES[product.status]}`}>
                    {STATUS_LABELS[product.status]}
                  </span>
                </td>
                <td className="px-3 py-2">{product.view_count}</td>
                <td className="px-3 py-2">
                  <div className="flex gap-2">
                    <Link
                      href={`/farmer/products/${product.id}/edit`}
                      className="text-green-700 hover:underline"
                    >
                      Tahrirlash
                    </Link>
                    <button
                      onClick={() => deleteProduct(product.id)}
                      className="text-red-600 hover:underline"
                    >
                      O'chirish
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
