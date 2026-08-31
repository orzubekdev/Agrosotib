"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { ApiError, apiFetch } from "@/lib/api";
import { isLoggedIn } from "@/lib/auth";
import { UNIT_LABELS } from "@/types/product";
import type { Cart, CartValidationResult } from "@/types/cart";

const CURRENCY = new Intl.NumberFormat("uz-UZ", { maximumFractionDigits: 0 });

export default function CartPage() {
  const router = useRouter();
  const [cart, setCart] = useState<Cart | null>(null);
  const [validation, setValidation] = useState<CartValidationResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  function load() {
    setLoading(true);
    apiFetch<Cart>("/buyer/cart")
      .then(setCart)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Xatolik"))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    if (!isLoggedIn()) {
      router.replace("/login");
      return;
    }
    load();
  }, [router]);

  async function updateQuantity(itemId: string, quantity: number) {
    setError(null);
    try {
      const updated = await apiFetch<Cart>(`/buyer/cart/items/${itemId}`, {
        method: "PUT",
        body: { quantity },
      });
      setCart(updated);
      setValidation(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik yuz berdi");
    }
  }

  async function removeItem(itemId: string) {
    setError(null);
    try {
      const updated = await apiFetch<Cart>(`/buyer/cart/items/${itemId}`, { method: "DELETE" });
      setCart(updated);
      setValidation(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik yuz berdi");
    }
  }

  async function clearCart() {
    if (!window.confirm("Savatni butunlay tozalaysizmi?")) return;
    await apiFetch("/buyer/cart", { method: "DELETE" });
    setValidation(null);
    load();
  }

  async function checkValidity() {
    setError(null);
    try {
      const result = await apiFetch<CartValidationResult>("/buyer/cart/validate");
      setValidation(result);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik yuz berdi");
    }
  }

  if (loading) return <p className="p-6 text-neutral-500">Yuklanmoqda...</p>;

  const items = cart?.items ?? [];

  return (
    <main className="mx-auto max-w-3xl px-4 py-6">
      <div className="mb-6 flex items-center justify-between">
        <Link href="/products" className="text-lg font-bold text-green-800">
          Agrosotib
        </Link>
        <Link href="/products" className="text-sm font-medium text-green-700 hover:underline">
          ← Xaridni davom ettirish
        </Link>
      </div>

      <h1 className="mb-4 text-xl font-bold">Savat</h1>

      {error && <p className="mb-3 rounded bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}

      {items.length === 0 ? (
        <p className="text-neutral-500">
          Savatingiz bo'sh.{" "}
          <Link href="/products" className="text-green-700 hover:underline">
            Mahsulotlarni ko'rish
          </Link>
          .
        </p>
      ) : (
        <>
          {cart && cart.farmers_count > 1 && (
            <p className="mb-4 rounded bg-amber-50 px-3 py-2 text-sm text-amber-800">
              Savatingizda {cart.farmers_count} ta turli fermerdan mahsulotlar bor — buyurtma
              berilganda har bir fermer uchun alohida buyurtma yaratiladi.
            </p>
          )}

          <div className="flex flex-col gap-3">
            {items.map((item) => (
              <div key={item.id} className="flex gap-3 rounded-lg border bg-white p-3">
                <div className="h-16 w-16 shrink-0 overflow-hidden rounded bg-neutral-100">
                  {item.product.image_url && (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={item.product.image_url}
                      alt=""
                      className="h-full w-full object-cover"
                    />
                  )}
                </div>
                <div className="flex flex-1 flex-col gap-1">
                  <div className="flex items-start justify-between">
                    <Link
                      href={`/products/${item.product.slug}`}
                      className="font-medium hover:underline"
                    >
                      {item.product.name}
                    </Link>
                    <button
                      onClick={() => removeItem(item.id)}
                      className="text-sm text-red-600 hover:underline"
                    >
                      O'chirish
                    </button>
                  </div>

                  {!item.product.is_active && (
                    <p className="text-xs text-red-600">Bu mahsulot endi mavjud emas</p>
                  )}
                  {item.price_changed && (
                    <p className="text-xs text-amber-700">
                      Narx o'zgargan: {CURRENCY.format(item.price_snapshot)} →{" "}
                      {CURRENCY.format(item.product.current_price)} so'm
                    </p>
                  )}

                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <input
                        type="number"
                        className="w-20 rounded border px-2 py-1 text-sm"
                        value={item.quantity}
                        min={item.product.minimum_order_quantity}
                        max={item.product.available_quantity}
                        step="0.01"
                        onChange={(e) => updateQuantity(item.id, Number(e.target.value))}
                      />
                      <span className="text-sm text-neutral-500">{UNIT_LABELS[item.product.unit]}</span>
                    </div>
                    <span className="font-medium">{CURRENCY.format(item.subtotal)} so'm</span>
                  </div>
                </div>
              </div>
            ))}
          </div>

          <div className="mt-6 rounded-lg border bg-white p-4">
            <div className="flex items-center justify-between text-lg font-bold">
              <span>Jami</span>
              <span>{CURRENCY.format(cart?.items_total ?? 0)} so'm</span>
            </div>

            {validation && (
              <div className="mt-3 text-sm">
                {validation.is_valid ? (
                  <p className="text-green-700">Savat buyurtma berishga tayyor.</p>
                ) : (
                  <ul className="list-inside list-disc text-red-600">
                    {validation.issues.map((issue) => (
                      <li key={`${issue.cart_item_id}-${issue.code}`}>{issue.message}</li>
                    ))}
                  </ul>
                )}
              </div>
            )}

            <div className="mt-4 flex gap-2">
              <button
                onClick={checkValidity}
                className="rounded border px-4 py-2 text-sm font-medium hover:bg-neutral-50"
              >
                Tekshirish
              </button>
              <button
                onClick={clearCart}
                className="rounded border px-4 py-2 text-sm font-medium text-red-600 hover:bg-red-50"
              >
                Savatni tozalash
              </button>
              <Link
                href="/buyer/checkout"
                className="flex-1 rounded bg-green-700 px-4 py-2 text-center text-sm font-medium text-white hover:bg-green-800"
              >
                Buyurtma berish
              </Link>
            </div>
          </div>
        </>
      )}
    </main>
  );
}
