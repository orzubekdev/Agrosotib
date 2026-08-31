"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { ProductCard } from "@/components/ProductCard";
import { apiFetch } from "@/lib/api";
import type { Category, Page, ProductListItem } from "@/types/product";

export default function CategoryPage() {
  const { slug } = useParams<{ slug: string }>();
  const [category, setCategory] = useState<Category | null>(null);
  const [result, setResult] = useState<Page<ProductListItem> | null>(null);
  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);

  useEffect(() => {
    setLoading(true);
    apiFetch<Category[]>("/categories", { auth: false }).then((categories) => {
      const match = categories.find((c) => c.slug === slug);
      if (!match) {
        setNotFound(true);
        setLoading(false);
        return;
      }
      setCategory(match);
      apiFetch<Page<ProductListItem>>(`/products?category_id=${match.id}&page_size=40`, {
        auth: false,
      })
        .then(setResult)
        .finally(() => setLoading(false));
    });
  }, [slug]);

  if (loading) return <p className="p-6 text-neutral-500">Yuklanmoqda...</p>;
  if (notFound) return <p className="p-6 text-red-600">Kategoriya topilmadi</p>;

  return (
    <main className="mx-auto max-w-5xl px-4 py-6">
      <Link href="/products" className="mb-4 inline-block text-sm text-green-700 hover:underline">
        ← Barcha mahsulotlar
      </Link>
      <h1 className="mb-1 text-xl font-bold">{category?.name}</h1>
      {category?.description && <p className="mb-4 text-sm text-neutral-500">{category.description}</p>}

      {result && result.items.length === 0 && (
        <p className="text-neutral-500">Bu kategoriyada hozircha mahsulot yo'q.</p>
      )}

      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 md:grid-cols-4">
        {result?.items.map((product) => (
          <ProductCard key={product.id} product={product} />
        ))}
      </div>
    </main>
  );
}
