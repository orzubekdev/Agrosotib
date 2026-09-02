"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { ProductCard } from "@/components/ProductCard";
import { ApiError, apiFetch } from "@/lib/api";
import { isLoggedIn } from "@/lib/auth";
import { UNIT_LABELS } from "@/types/product";
import type { ProductDetail, ProductListItem, Page } from "@/types/product";
import type { ProductReviewListItem } from "@/types/review";

const CURRENCY = new Intl.NumberFormat("uz-UZ", { maximumFractionDigits: 0 });

export default function ProductDetailPage() {
  const { slug } = useParams<{ slug: string }>();
  const [product, setProduct] = useState<ProductDetail | null>(null);
  const [similar, setSimilar] = useState<ProductListItem[]>([]);
  const [reviews, setReviews] = useState<ProductReviewListItem[]>([]);
  const [activeImage, setActiveImage] = useState(0);
  const [quantity, setQuantity] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notifySubscribed, setNotifySubscribed] = useState(false);

  useEffect(() => {
    apiFetch<ProductDetail>(`/products/${slug}`, { auth: false })
      .then((p) => {
        setProduct(p);
        setQuantity(p.minimum_order_quantity);
        apiFetch<Page<ProductReviewListItem>>(`/products/${p.id}/reviews`, {
          auth: false,
        })
          .then((page) => setReviews(page.items))
          .catch(() => {});
      })
      .catch((err) =>
        setError(err instanceof ApiError ? err.message : "Xatolik"),
      )
      .finally(() => setLoading(false));
    apiFetch<ProductListItem[]>(`/products/${slug}/similar`, { auth: false })
      .then(setSimilar)
      .catch(() => {});
  }, [slug]);

  async function addToCart() {
    setMessage(null);
    setError(null);
    if (!isLoggedIn()) {
      setError("Savatga qo'shish uchun avval tizimga kiring");
      return;
    }
    if (!product || quantity === null) return;
    try {
      await apiFetch("/buyer/cart/items", {
        method: "POST",
        body: { product_id: product.id, quantity },
      });
      setMessage("Savatga qo'shildi");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik yuz berdi");
    }
  }

  async function toggleFavorite() {
    if (!product) return;
    if (!isLoggedIn()) {
      setError("Sevimlilarga qo'shish uchun avval tizimga kiring");
      return;
    }
    try {
      await apiFetch(`/buyer/favorites/farmer/${product.farmer.id}`, {
        method: "POST",
      });
      setMessage("Fermer sevimlilarga qo'shildi");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik yuz berdi");
    }
  }

  async function notifyWhenBackInStock() {
    setMessage(null);
    setError(null);
    if (!product) return;
    if (!isLoggedIn()) {
      setError("Xabar olish uchun avval tizimga kiring");
      return;
    }
    try {
      await apiFetch(`/products/${product.id}/stock-alerts`, {
        method: "POST",
      });
      setNotifySubscribed(true);
      setMessage("Mahsulot qayta sotuvga chiqqanda sizga xabar beramiz");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik yuz berdi");
    }
  }

  if (loading) return <p className="p-6 text-neutral-500">Yuklanmoqda...</p>;
  if (!product)
    return <p className="p-6 text-red-600">{error ?? "Mahsulot topilmadi"}</p>;

  const image = product.images[activeImage]?.image_url;

  return (
    <main className="mx-auto max-w-4xl px-4 py-6">
      <Link
        href="/products"
        className="mb-4 inline-block text-sm text-green-700 hover:underline"
      >
        ← Mahsulotlarga qaytish
      </Link>

      <div className="grid gap-6 md:grid-cols-2">
        <div>
          <div className="flex h-72 items-center justify-center overflow-hidden rounded-lg bg-neutral-100 text-neutral-400">
            {image ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={image}
                alt={product.name}
                className="h-full w-full object-cover"
              />
            ) : (
              <span>Rasm yo'q</span>
            )}
          </div>
          {product.images.length > 1 && (
            <div className="mt-2 flex gap-2">
              {product.images.map((img, i) => (
                <button
                  key={img.id}
                  onClick={() => setActiveImage(i)}
                  className={`h-14 w-14 overflow-hidden rounded border ${i === activeImage ? "border-green-600" : ""}`}
                >
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={img.image_url}
                    alt=""
                    className="h-full w-full object-cover"
                  />
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="flex flex-col gap-3">
          <div className="flex items-start justify-between">
            <h1 className="text-2xl font-bold">{product.name}</h1>
            <button
              onClick={toggleFavorite}
              className="text-2xl text-neutral-300 hover:text-red-500"
              title="Fermerni sevimlilarga qo'shish"
            >
              ♡
            </button>
          </div>

          <p className="text-2xl font-bold text-green-800">
            {CURRENCY.format(product.price)} so'm
            <span className="text-base font-normal text-neutral-500">
              {" "}
              / {UNIT_LABELS[product.unit]}
            </span>
          </p>

          <dl className="grid grid-cols-2 gap-2 text-sm">
            <div>
              <dt className="text-neutral-500">Mavjud miqdor</dt>
              <dd>
                {product.available_quantity} {UNIT_LABELS[product.unit]}
              </dd>
            </div>
            <div>
              <dt className="text-neutral-500">Minimal buyurtma</dt>
              <dd>
                {product.minimum_order_quantity} {UNIT_LABELS[product.unit]}
              </dd>
            </div>
            {product.harvest_date && (
              <div>
                <dt className="text-neutral-500">Hosil sanasi</dt>
                <dd>{product.harvest_date}</dd>
              </div>
            )}
            {product.farm && (
              <div>
                <dt className="text-neutral-500">Joylashuv</dt>
                <dd>
                  {[product.farm.city, product.farm.district]
                    .filter(Boolean)
                    .join(", ") || "—"}
                </dd>
              </div>
            )}
          </dl>

          <div className="flex gap-1">
            {product.delivery_available && (
              <span className="rounded bg-blue-50 px-2 py-1 text-xs text-blue-700">
                Yetkazib berish
              </span>
            )}
            {product.pickup_available && (
              <span className="rounded bg-amber-50 px-2 py-1 text-xs text-amber-700">
                Olib ketish
              </span>
            )}
          </div>

          {product.description && (
            <p className="text-sm text-neutral-700">{product.description}</p>
          )}

          <div className="rounded-lg border bg-white p-3">
            <p className="font-medium">{product.farmer.business_name}</p>
            <p className="text-sm text-neutral-500">
              ★ {product.rating.toFixed(1)} / 5 (fermer reytingi)
            </p>
            {product.review_count > 0 && (
              <p className="text-sm text-neutral-500">
                ★ {(product.average_rating ?? 0).toFixed(1)} / 5 —{" "}
                {product.review_count} ta sharh
              </p>
            )}
          </div>

          {message && (
            <p className="rounded bg-green-50 px-3 py-2 text-sm text-green-700">
              {message}
            </p>
          )}
          {error && (
            <p className="rounded bg-red-50 px-3 py-2 text-sm text-red-700">
              {error}
            </p>
          )}

          {product.available_quantity > 0 ? (
            <div className="flex items-center gap-2">
              <input
                type="number"
                className="w-24 rounded border px-2 py-2"
                value={quantity ?? ""}
                min={product.minimum_order_quantity}
                max={product.available_quantity}
                onChange={(e) => setQuantity(Number(e.target.value))}
              />
              <button
                onClick={addToCart}
                className="flex-1 rounded bg-green-700 px-4 py-2 font-medium text-white hover:bg-green-800"
              >
                Savatga qo'shish
              </button>
            </div>
          ) : (
            <div>
              <p className="mb-2 rounded bg-neutral-100 px-3 py-2 text-sm text-neutral-600">
                Mahsulot hozir mavjud emas.
              </p>
              <button
                onClick={notifyWhenBackInStock}
                disabled={notifySubscribed}
                className="w-full rounded border border-green-700 px-4 py-2 font-medium text-green-700 hover:bg-green-50 disabled:opacity-50"
              >
                {notifySubscribed
                  ? "Xabar berish yoqildi"
                  : "Mavjud bo'lganda xabar bering"}
              </button>
            </div>
          )}
        </div>
      </div>

      {product.attributes && Object.keys(product.attributes).length > 0 && (
        <div className="mt-10">
          <h2 className="mb-3 text-lg font-bold">Xususiyatlar</h2>
          <table className="w-full max-w-md overflow-hidden rounded-lg border bg-white text-sm">
            <tbody>
              {Object.entries(product.attributes).map(([key, value]) => (
                <tr key={key} className="border-b last:border-b-0">
                  <td className="w-1/2 bg-neutral-50 px-3 py-2 text-neutral-500">{key}</td>
                  <td className="px-3 py-2">{value}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="mt-10">
        <h2 className="mb-3 text-lg font-bold">Sharhlar ({reviews.length})</h2>
        {reviews.length === 0 ? (
          <p className="text-sm text-neutral-400">Hali sharhlar yo'q.</p>
        ) : (
          <div className="flex flex-col gap-3">
            {reviews.map((r) => (
              <div key={r.id} className="rounded-lg border bg-white p-3">
                <div className="flex items-center justify-between">
                  <p className="font-medium">{r.buyer.company_name}</p>
                  <p className="text-sm text-amber-600">★ {r.rating} / 5</p>
                </div>
                {r.comment && (
                  <p className="mt-1 text-sm text-neutral-700">{r.comment}</p>
                )}
                <p className="mt-1 text-xs text-neutral-400">
                  {new Date(r.created_at).toLocaleDateString("uz-UZ")}
                </p>
              </div>
            ))}
          </div>
        )}
      </div>

      {similar.length > 0 && (
        <div className="mt-10">
          <h2 className="mb-3 text-lg font-bold">
            Shunga o'xshash mahsulotlar
          </h2>
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 md:grid-cols-4">
            {similar.map((p) => (
              <ProductCard key={p.id} product={p} />
            ))}
          </div>
        </div>
      )}
    </main>
  );
}
