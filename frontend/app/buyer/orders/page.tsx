"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { apiFetch } from "@/lib/api";
import { DELIVERY_METHOD_LABELS, ORDER_STATUS_LABELS } from "@/types/order";
import type { BuyerOrderListItem, OrderStatus } from "@/types/order";
import type { Page } from "@/types/favorite";

const CURRENCY = new Intl.NumberFormat("uz-UZ", { maximumFractionDigits: 0 });

const STATUS_STYLES: Record<OrderStatus, string> = {
  PENDING: "bg-neutral-100 text-neutral-700",
  CONFIRMED: "bg-blue-100 text-blue-800",
  FARMER_ACCEPTED: "bg-blue-100 text-blue-800",
  PREPARING: "bg-amber-100 text-amber-800",
  READY_FOR_PICKUP: "bg-amber-100 text-amber-800",
  DRIVER_SEARCHING: "bg-amber-100 text-amber-800",
  DRIVER_ASSIGNED: "bg-amber-100 text-amber-800",
  DRIVER_ARRIVED: "bg-amber-100 text-amber-800",
  PICKED_UP: "bg-amber-100 text-amber-800",
  IN_TRANSIT: "bg-amber-100 text-amber-800",
  DELIVERED: "bg-green-100 text-green-800",
  COMPLETED: "bg-green-100 text-green-800",
  CANCELLED: "bg-red-100 text-red-700",
};

export default function BuyerOrdersPage() {
  const [result, setResult] = useState<Page<BuyerOrderListItem> | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiFetch<Page<BuyerOrderListItem>>("/buyer/orders?page_size=50")
      .then(setResult)
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <p className="text-neutral-500">Yuklanmoqda...</p>;

  const orders = result?.items ?? [];

  return (
    <div>
      <h1 className="mb-4 text-xl font-bold">Buyurtmalarim</h1>

      {orders.length === 0 && (
        <p className="text-neutral-500">
          Hali buyurtma bermagansiz.{" "}
          <Link href="/products" className="text-green-700 hover:underline">
            Mahsulotlarni ko'ring
          </Link>
          .
        </p>
      )}

      <div className="flex flex-col gap-2">
        {orders.map((order) => (
          <Link
            key={order.id}
            href={`/buyer/orders/${order.id}`}
            className="flex items-center justify-between rounded-lg border bg-white p-4 hover:border-green-600"
          >
            <div>
              <p className="font-medium">{order.order_number}</p>
              <p className="text-sm text-neutral-500">
                {order.farmer.business_name} · {order.items_count} mahsulot ·{" "}
                {DELIVERY_METHOD_LABELS[order.delivery_method]}
              </p>
            </div>
            <div className="flex items-center gap-3">
              <span className="font-medium">
                {CURRENCY.format(order.total_amount)} so'm
              </span>
              <span
                className={`rounded-full px-2 py-0.5 text-xs ${STATUS_STYLES[order.status]}`}
              >
                {ORDER_STATUS_LABELS[order.status]}
              </span>
            </div>
          </Link>
        ))}
      </div>
    </div>
  );
}
