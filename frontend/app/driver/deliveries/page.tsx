"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { apiFetch } from "@/lib/api";
import type { DriverDeliveryRead } from "@/types/driver";
import { DELIVERY_STATUS_LABELS } from "@/types/driver";

export default function DriverDeliveriesPage() {
  const [delivery, setDelivery] = useState<DriverDeliveryRead | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiFetch<DriverDeliveryRead | null>("/driver/current-delivery")
      .then(setDelivery)
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <p className="text-neutral-500">Yuklanmoqda...</p>;

  return (
    <div>
      <h1 className="mb-4 text-xl font-bold">Yetkazishlar</h1>

      {!delivery && (
        <p className="text-neutral-500">
          Hozirda faol yetkazishingiz yo'q.{" "}
          <Link href="/driver/offers" className="text-green-700 hover:underline">
            Takliflarni ko'ring
          </Link>
          .
        </p>
      )}

      {delivery && (
        <Link
          href={`/driver/deliveries/${delivery.delivery_request.id}`}
          className="block rounded-lg border bg-white p-4 hover:border-green-600"
        >
          <div className="flex items-center justify-between">
            <p className="font-medium">{delivery.order.order_number}</p>
            <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs text-amber-800">
              {DELIVERY_STATUS_LABELS[delivery.delivery_request.status]}
            </span>
          </div>
          <p className="mt-1 text-sm text-neutral-500">
            {delivery.order.pickup_address_line} → {delivery.order.delivery_address_line || "—"}
          </p>
        </Link>
      )}
    </div>
  );
}
