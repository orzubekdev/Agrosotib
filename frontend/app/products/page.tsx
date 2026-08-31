"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { ProductCard } from "@/components/ProductCard";
import { apiFetch } from "@/lib/api";
import { isLoggedIn } from "@/lib/auth";
import type { Category, Page, ProductListItem } from "@/types/product";
import type { ProductSuggestion, SearchHistoryEntry } from "@/types/review";

type SortOption = "newest" | "price_asc" | "price_desc" | "popular" | "rating";

const SORT_LABELS: Record<SortOption, string> = {
  newest: "Yangi",
  popular: "Mashhur",
  price_asc: "Arzon narx",
  price_desc: "Qimmat narx",
  rating: "Reyting",
};

export default function ProductsPage() {
  const [categories, setCategories] = useState<Category[]>([]);
  const [categoryId, setCategoryId] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [sort, setSort] = useState<SortOption>("newest");
  const [page, setPage] = useState(1);
  const [result, setResult] = useState<Page<ProductListItem> | null>(null);
  const [loading, setLoading] = useState(true);
  const [loggedIn, setLoggedIn] = useState(false);
  const [suggestions, setSuggestions] = useState<ProductSuggestion[]>([]);
  const [history, setHistory] = useState<SearchHistoryEntry[]>([]);
  const [showDropdown, setShowDropdown] = useState(false);
  const searchBoxRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setLoggedIn(isLoggedIn());
    apiFetch<Category[]>("/categories", { auth: false }).then(setCategories);
  }, []);

  useEffect(() => {
    function onClickOutside(e: MouseEvent) {
      if (
        searchBoxRef.current &&
        !searchBoxRef.current.contains(e.target as Node)
      ) {
        setShowDropdown(false);
      }
    }
    document.addEventListener("mousedown", onClickOutside);
    return () => document.removeEventListener("mousedown", onClickOutside);
  }, []);

  function loadHistory() {
    if (!isLoggedIn()) return;
    apiFetch<SearchHistoryEntry[]>("/buyer/search-history?limit=8")
      .then(setHistory)
      .catch(() => {});
  }

  useEffect(() => {
    if (!q.trim()) {
      setSuggestions([]);
      return;
    }
    const timer = setTimeout(() => {
      apiFetch<ProductSuggestion[]>(
        `/products/search/suggestions?q=${encodeURIComponent(q)}`,
        { auth: false },
      )
        .then(setSuggestions)
        .catch(() => setSuggestions([]));
    }, 250);
    return () => clearTimeout(timer);
  }, [q]);

  function runSearch(value: string) {
    setQ(value);
    setShowDropdown(false);
    setPage(1);
  }

  async function removeHistoryEntry(id: string, e: React.MouseEvent) {
    e.stopPropagation();
    await apiFetch(`/buyer/search-history/${id}`, { method: "DELETE" }).catch(
      () => {},
    );
    setHistory((prev) => prev.filter((h) => h.id !== id));
  }

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams({
      sort,
      page: String(page),
      page_size: "20",
    });
    if (categoryId) params.set("category_id", categoryId);
    if (q) params.set("q", q);

    // Not `auth: false` here on purpose — a logged-in buyer's token is still
    // attached if present (the endpoint itself requires no auth) so the
    // backend can log this query to their search history (spec §7).
    apiFetch<Page<ProductListItem>>(`/products?${params.toString()}`)
      .then(setResult)
      .finally(() => setLoading(false));
  }, [categoryId, sort, page, q]);

  function submitSearch(e: React.FormEvent) {
    e.preventDefault();
    setShowDropdown(false);
    setPage(1);
  }

  return (
    <main className="mx-auto max-w-5xl px-4 py-6">
      <div className="mb-6 flex items-center justify-between">
        <Link href="/" className="text-lg font-bold text-green-800">
          Agrosotib
        </Link>
        {loggedIn ? (
          <Link
            href="/cart"
            className="text-sm font-medium text-green-700 hover:underline"
          >
            Savat
          </Link>
        ) : (
          <Link
            href="/login"
            className="text-sm font-medium text-green-700 hover:underline"
          >
            Kirish
          </Link>
        )}
      </div>

      <div ref={searchBoxRef} className="relative mb-4">
        <form onSubmit={submitSearch} className="flex gap-2">
          <input
            className="flex-1 rounded border px-3 py-2"
            placeholder="Mahsulot qidirish (masalan: pomidor)"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            onFocus={() => {
              setShowDropdown(true);
              if (!q.trim()) loadHistory();
            }}
          />
          <button
            type="submit"
            className="rounded bg-green-700 px-4 py-2 text-white"
          >
            Qidirish
          </button>
        </form>

        {showDropdown &&
          (suggestions.length > 0 || (!q.trim() && history.length > 0)) && (
            <div className="absolute z-30 mt-1 w-full overflow-hidden rounded-lg border bg-white shadow-lg">
              {q.trim() && suggestions.length > 0 && (
                <ul>
                  {suggestions.map((s) => (
                    <li key={s.id}>
                      <button
                        onClick={() => runSearch(s.name)}
                        className="block w-full px-3 py-2 text-left text-sm hover:bg-neutral-50"
                      >
                        {s.name}
                      </button>
                    </li>
                  ))}
                </ul>
              )}
              {!q.trim() && history.length > 0 && (
                <div>
                  <p className="px-3 pt-2 text-xs font-semibold text-neutral-400">
                    Oxirgi qidiruvlar
                  </p>
                  <ul>
                    {history.map((h) => (
                      <li
                        key={h.id}
                        className="flex items-center justify-between hover:bg-neutral-50"
                      >
                        <button
                          onClick={() => runSearch(h.query)}
                          className="flex-1 px-3 py-2 text-left text-sm"
                        >
                          {h.query}
                        </button>
                        <button
                          onClick={(e) => removeHistoryEntry(h.id, e)}
                          className="px-3 text-neutral-400 hover:text-red-500"
                          title="O'chirish"
                        >
                          ×
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
      </div>

      <div className="mb-4 flex flex-wrap gap-2">
        <button
          onClick={() => {
            setCategoryId(null);
            setPage(1);
          }}
          className={`rounded-full px-3 py-1 text-sm ${
            categoryId === null
              ? "bg-green-700 text-white"
              : "bg-neutral-100 text-neutral-700"
          }`}
        >
          Barchasi
        </button>
        {categories.map((category) => (
          <button
            key={category.id}
            onClick={() => {
              setCategoryId(category.id);
              setPage(1);
            }}
            className={`rounded-full px-3 py-1 text-sm ${
              categoryId === category.id
                ? "bg-green-700 text-white"
                : "bg-neutral-100 text-neutral-700"
            }`}
          >
            {category.name}
          </button>
        ))}
      </div>

      <div className="mb-4 flex items-center justify-between">
        <p className="text-sm text-neutral-500">
          {result ? `${result.total} ta mahsulot` : ""}
        </p>
        <select
          className="rounded border px-2 py-1 text-sm"
          value={sort}
          onChange={(e) => {
            setSort(e.target.value as SortOption);
            setPage(1);
          }}
        >
          {(Object.keys(SORT_LABELS) as SortOption[]).map((option) => (
            <option key={option} value={option}>
              {SORT_LABELS[option]}
            </option>
          ))}
        </select>
      </div>

      {loading && <p className="text-neutral-500">Yuklanmoqda...</p>}

      {!loading && result && result.items.length === 0 && (
        <p className="text-neutral-500">Hech narsa topilmadi.</p>
      )}

      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 md:grid-cols-4">
        {result?.items.map((product) => (
          <ProductCard key={product.id} product={product} />
        ))}
      </div>

      {result && result.pages > 1 && (
        <div className="mt-6 flex justify-center gap-2">
          <button
            disabled={page <= 1}
            onClick={() => setPage((p) => p - 1)}
            className="rounded border px-3 py-1 text-sm disabled:opacity-40"
          >
            ← Oldingi
          </button>
          <span className="px-2 py-1 text-sm text-neutral-500">
            {result.page} / {result.pages}
          </span>
          <button
            disabled={page >= result.pages}
            onClick={() => setPage((p) => p + 1)}
            className="rounded border px-3 py-1 text-sm disabled:opacity-40"
          >
            Keyingi →
          </button>
        </div>
      )}
    </main>
  );
}
