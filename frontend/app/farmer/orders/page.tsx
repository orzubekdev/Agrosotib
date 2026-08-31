"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { apiFetch } from "@/lib/api";
import type { Page } from "@/types/favorite";
import { DELIVERY_METHOD_LABELS, ORDER_STATUS_LABELS } from "@/types/order";
import type { FarmerOrderListItem, OrderStatus } from "@/types/order";

const CURRENCY = new Intl.NumberFormat("uz-UZ", { maximumFractionDigits: 0 });

type Tab = "new" | "preparing" | "ready" | "completed" | "cancelled";

const TAB_LABELS: Record<Tab, string> = {
  new: "Yangi",
  preparing: "Tayyorlanmoqda",
  ready: "Tayyor / Yo'lda",
  completed: "Yakunlangan",
  cancelled: "Bekor qilingan",
};

const TAB_STATUSES: Record<Tab, OrderStatus[]> = {
  new: ["CONFIRMED", "FARMER_ACCEPTED"],
  preparing: ["PREPARING"],
  ready: [
    "READY_FOR_PICKUP",
    "DRIVER_SEARCHING",
    "DRIVER_ASSIGNED",
    "DRIVER_ARRIVED",
    "PICKED_UP",
    "IN_TRANSIT",
    "DELIVERED",
  ],
  completed: ["COMPLETED"],
  cancelled: ["CANCELLED"],
};

export default function FarmerOrdersPage() {
  const [orders, setOrders] = useState<FarmerOrderListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState<Tab>("new");

  useEffect(() => {
    apiFetch<Page<FarmerOrderListItem>>("/farmer/orders?page_size=100")
      .then((page) => setOrders(page.items))
      .finally(() => setLoading(false));
  }, []);

  const visible = useMemo(
    () => orders.filter((o) => TAB_STATUSES[tab].includes(o.status)),
    [orders, tab],
  );

  if (loading) return <p className="text-neutral-500">Yuklanmoqda...</p>;

  return (
    <div>
      <h1 className="mb-4 text-xl font-bold">Buyurtmalar</h1>

      <div className="mb-4 flex flex-wrap gap-1">
        {(Object.keys(TAB_LABELS) as Tab[]).map((t) => {
          const count = orders.filter((o) =>
            TAB_STATUSES[t].includes(o.status),
          ).length;
          return (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={`rounded px-3 py-1.5 text-sm font-medium ${
                tab === t
                  ? "bg-green-100 text-green-800"
                  : "text-neutral-600 hover:bg-neutral-100"
              }`}
            >
              {TAB_LABELS[t]} ({count})
            </button>
          );
        })}
      </div>

      {visible.length === 0 && (
        <p className="text-neutral-500">Bu bo'limda buyurtma yo'q.</p>
      )}

      <div className="overflow-x-auto rounded-lg border bg-white">
        <table className="w-full text-sm">
          <thead className="border-b bg-neutral-50 text-left text-neutral-500">
            <tr>
              <th className="px-3 py-2">Buyurtma</th>
              <th className="px-3 py-2">Xaridor</th>
              <th className="px-3 py-2">Mahsulotlar</th>
              <th className="px-3 py-2">Jami</th>
              <th className="px-3 py-2">Yetkazish</th>
              <th className="px-3 py-2">Holat</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((order) => (
              <tr key={order.id} className="border-b last:border-0">
                <td className="px-3 py-2">
                  <Link
                    href={`/farmer/orders/${order.id}`}
                    className="font-medium text-green-700 hover:underline"
                  >
                    {order.order_number}
                  </Link>
                </td>
                <td className="px-3 py-2">{order.buyer.company_name}</td>
                <td className="px-3 py-2">{order.items_count}</td>
                <td className="px-3 py-2">
                  {CURRENCY.format(order.total_amount)} so'm
                </td>
                <td className="px-3 py-2">
                  {DELIVERY_METHOD_LABELS[order.delivery_method]}
                </td>
                <td className="px-3 py-2">
                  <span className="rounded-full bg-neutral-100 px-2 py-0.5 text-xs">
                    {ORDER_STATUS_LABELS[order.status]}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
