"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { ApiError, apiFetch } from "@/lib/api";
import { ORDER_GROUP_STATUS_LABELS, ORDER_STATUS_LABELS } from "@/types/order";
import type { OrderGroupRead } from "@/types/order";

const CURRENCY = new Intl.NumberFormat("uz-UZ", { maximumFractionDigits: 0 });

export default function OrderGroupDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [group, setGroup] = useState<OrderGroupRead | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [paying, setPaying] = useState(false);

  function load() {
    apiFetch<OrderGroupRead>(`/buyer/order-groups/${id}`)
      .then(setGroup)
      .catch((err) =>
        setError(err instanceof ApiError ? err.message : "Xatolik"),
      )
      .finally(() => setLoading(false));
  }

  useEffect(load, [id]);

  async function payAll() {
    setPaying(true);
    setError(null);
    try {
      await apiFetch(`/buyer/order-groups/${id}/pay`, { method: "POST" });
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "To'lovda xatolik");
    } finally {
      setPaying(false);
    }
  }

  if (loading) return <p className="text-neutral-500">Yuklanmoqda...</p>;
  if (!group) return <p className="text-red-600">{error ?? "Topilmadi"}</p>;

  const unpaidCount = group.orders.filter((o) => o.status === "PENDING").length;

  return (
    <div className="max-w-2xl">
      <Link
        href="/buyer/orders"
        className="mb-4 inline-block text-sm text-green-700 hover:underline"
      >
        ← Buyurtmalarim
      </Link>

      <div className="mb-4 flex items-center justify-between">
        <h1 className="text-xl font-bold">{group.group_number}</h1>
        <span className="rounded-full bg-neutral-100 px-3 py-1 text-sm font-medium">
          {ORDER_GROUP_STATUS_LABELS[group.status]}
        </span>
      </div>

      {group.orders.length > 1 && (
        <p className="mb-4 rounded bg-amber-50 px-3 py-2 text-sm text-amber-800">
          Bu buyurtma {group.orders.length} ta fermerdan mahsulotlarni o'z
          ichiga oladi — har biri alohida buyurtma sifatida boshqariladi.
        </p>
      )}

      {error && (
        <p className="mb-4 rounded bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
        </p>
      )}

      {unpaidCount > 0 && (
        <button
          onClick={payAll}
          disabled={paying}
          className="mb-4 w-full rounded bg-green-700 px-4 py-3 font-medium text-white hover:bg-green-800 disabled:opacity-50"
        >
          {paying
            ? "To'lanmoqda..."
            : unpaidCount > 1
              ? `Barcha ${unpaidCount} ta buyurtma uchun to'lash`
              : "To'lash"}
        </button>
      )}

      <div className="mb-4 flex flex-col gap-2">
        {group.orders.map((order) => (
          <Link
            key={order.id}
            href={`/buyer/orders/${order.id}`}
            className="flex items-center justify-between rounded-lg border bg-white p-4 hover:border-green-600"
          >
            <div>
              <p className="font-medium">{order.order_number}</p>
              <p className="text-sm text-neutral-500">
                {order.farmer.business_name}
              </p>
            </div>
            <div className="flex items-center gap-3">
              <span className="font-medium">
                {CURRENCY.format(order.total_amount)} so'm
              </span>
              <span className="rounded-full bg-neutral-100 px-2 py-0.5 text-xs">
                {ORDER_STATUS_LABELS[order.status]}
              </span>
            </div>
          </Link>
        ))}
      </div>

      <div className="rounded-lg border bg-white p-4 text-sm">
        <div className="flex justify-between">
          <span>Mahsulotlar</span>
          <span>{CURRENCY.format(group.subtotal)} so'm</span>
        </div>
        <div className="flex justify-between">
          <span>Yetkazib berish</span>
          <span>{CURRENCY.format(group.delivery_fee)} so'm</span>
        </div>
        <div className="flex justify-between">
          <span>Xizmat haqi</span>
          <span>{CURRENCY.format(group.platform_fee)} so'm</span>
        </div>
        <div className="mt-1 flex justify-between border-t pt-1 text-base font-bold">
          <span>Umumiy jami</span>
          <span>{CURRENCY.format(group.total_amount)} so'm</span>
        </div>
      </div>
    </div>
  );
}
