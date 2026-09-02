"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { ApiError, apiFetch } from "@/lib/api";
import { isDriverLogisticsEnabled } from "@/lib/featureFlags";
import type { Address } from "@/types/address";
import type { Cart } from "@/types/cart";
import { DELIVERY_METHOD_LABELS } from "@/types/order";
import type { DeliveryMethod, OrderGroupRead } from "@/types/order";
import { UNIT_LABELS } from "@/types/product";

const CURRENCY = new Intl.NumberFormat("uz-UZ", { maximumFractionDigits: 0 });

// Phase 25 — AGROSOTIB_DRIVER stays a valid DeliveryMethod value (the
// backend enum/schema/order history all still support it), it's just not
// offered here while driver/logistics is off; PICKUP/FARMER_DELIVERY cover
// the launch marketplace. See docs/PHASE_25_DRIVER_DORMANCY.md.
const AVAILABLE_DELIVERY_METHODS = (Object.keys(DELIVERY_METHOD_LABELS) as DeliveryMethod[]).filter(
  (method) => method !== "AGROSOTIB_DRIVER" || isDriverLogisticsEnabled(),
);

export default function CheckoutPage() {
  const router = useRouter();
  const idempotencyKey = useRef(crypto.randomUUID());

  const [cart, setCart] = useState<Cart | null>(null);
  const [addresses, setAddresses] = useState<Address[]>([]);
  const [deliveryMethod, setDeliveryMethod] = useState<DeliveryMethod>("PICKUP");
  const [addressId, setAddressId] = useState("");
  const [notes, setNotes] = useState("");

  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [priceChanged, setPriceChanged] = useState(false);

  function load() {
    setLoading(true);
    Promise.all([apiFetch<Cart>("/buyer/cart"), apiFetch<Address[]>("/buyer/addresses")])
      .then(([c, a]) => {
        setCart(c);
        setAddresses(a);
        const defaultAddress = a.find((addr) => addr.is_default) ?? a[0];
        if (defaultAddress) setAddressId(defaultAddress.id);
      })
      .finally(() => setLoading(false));
  }

  useEffect(load, []);

  const needsAddress = deliveryMethod !== "PICKUP";

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    setPriceChanged(false);
    try {
      const orderGroup = await apiFetch<OrderGroupRead>("/buyer/checkout", {
        method: "POST",
        headers: { "Idempotency-Key": idempotencyKey.current },
        body: {
          address_id: needsAddress ? addressId || null : null,
          delivery_method: deliveryMethod,
          notes: notes || null,
        },
      });
      router.push(`/buyer/order-groups/${orderGroup.id}`);
    } catch (err) {
      if (err instanceof ApiError && err.code === "PRICE_CHANGED") {
        setPriceChanged(true);
        setError(err.message);
      } else {
        setError(err instanceof ApiError ? err.message : "Xatolik yuz berdi");
      }
    } finally {
      setSubmitting(false);
    }
  }

  if (loading) return <p className="text-neutral-500">Yuklanmoqda...</p>;

  const items = cart?.items ?? [];

  if (items.length === 0) {
    return (
      <p className="text-neutral-500">
        Savatingiz bo'sh.{" "}
        <Link href="/products" className="text-green-700 hover:underline">
          Mahsulotlarni ko'rish
        </Link>
        .
      </p>
    );
  }

  return (
    <div className="max-w-2xl">
      <h1 className="mb-4 text-xl font-bold">Buyurtmani rasmiylashtirish</h1>

      <div className="mb-6 rounded-lg border bg-white p-4">
        <p className="mb-3 text-sm font-medium">Savatdagi mahsulotlar</p>
        <ul className="flex flex-col gap-2">
          {items.map((item) => (
            <li key={item.id} className="flex items-center justify-between text-sm">
              <span>
                {item.product.name} — {item.quantity} {UNIT_LABELS[item.product.unit]}
              </span>
              <span className="font-medium">{CURRENCY.format(item.subtotal)} so'm</span>
            </li>
          ))}
        </ul>
        <div className="mt-3 flex items-center justify-between border-t pt-3 font-bold">
          <span>Mahsulotlar summasi</span>
          <span>{CURRENCY.format(cart?.items_total ?? 0)} so'm</span>
        </div>
        <p className="mt-1 text-xs text-neutral-500">
          Yetkazib berish va xizmat haqi buyurtma yaratilgach hisoblanadi.
        </p>
      </div>

      {error && (
        <div className="mb-4 rounded bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
          {priceChanged && (
            <button
              onClick={load}
              className="ml-2 font-medium underline hover:no-underline"
            >
              Narxlarni yangilash
            </button>
          )}
        </div>
      )}

      <form onSubmit={submit} className="flex flex-col gap-4">
        <div>
          <p className="mb-2 text-sm font-medium">Yetkazib berish usuli</p>
          <div className="flex flex-col gap-2">
            {AVAILABLE_DELIVERY_METHODS.map((method) => (
              <label
                key={method}
                className="flex items-center gap-2 rounded border px-3 py-2 text-sm"
              >
                <input
                  type="radio"
                  name="delivery_method"
                  checked={deliveryMethod === method}
                  onChange={() => setDeliveryMethod(method)}
                />
                {DELIVERY_METHOD_LABELS[method]}
              </label>
            ))}
          </div>
        </div>

        {needsAddress && (
          <label className="text-sm font-medium">
            Yetkazib berish manzili
            {addresses.length === 0 ? (
              <p className="mt-1 rounded bg-amber-50 px-3 py-2 text-sm text-amber-800">
                Manzilingiz yo'q.{" "}
                <Link href="/buyer/addresses" className="underline">
                  Avval manzil qo'shing
                </Link>
                .
              </p>
            ) : (
              <select
                className="mt-1 w-full rounded border px-3 py-2"
                value={addressId}
                onChange={(e) => setAddressId(e.target.value)}
                required
              >
                {addresses.map((address) => (
                  <option key={address.id} value={address.id}>
                    {address.title || address.address_line}
                  </option>
                ))}
              </select>
            )}
          </label>
        )}

        <label className="text-sm font-medium">
          Izoh (ixtiyoriy)
          <textarea
            className="mt-1 w-full rounded border px-3 py-2"
            rows={2}
            maxLength={1000}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
          />
        </label>

        <button
          type="submit"
          disabled={submitting || (needsAddress && addresses.length === 0)}
          className="w-fit rounded bg-green-700 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
        >
          {submitting ? "Yuborilmoqda..." : "Buyurtmani tasdiqlash"}
        </button>
      </form>
    </div>
  );
}
