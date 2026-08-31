"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import DeliveryChat from "@/components/DeliveryChat";
import { ApiError, apiFetch } from "@/lib/api";
import {
  CANCELLATION_REASON_LABELS,
  DELIVERY_METHOD_LABELS,
  FARMER_REJECTION_REASONS,
  ORDER_STATUS_LABELS,
} from "@/types/order";
import type { CancellationReason, FarmerOrderRead } from "@/types/order";
import { UNIT_LABELS } from "@/types/product";

const CURRENCY = new Intl.NumberFormat("uz-UZ", { maximumFractionDigits: 0 });

const DRIVER_CHAT_VISIBLE_STATUSES = [
  "DRIVER_ASSIGNED",
  "DRIVER_ARRIVED",
  "PICKED_UP",
  "IN_TRANSIT",
  "DELIVERED",
];

export default function FarmerOrderDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [order, setOrder] = useState<FarmerOrderRead | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [showRejectForm, setShowRejectForm] = useState(false);
  const [rejectReason, setRejectReason] = useState<CancellationReason>(
    "PRODUCT_UNAVAILABLE",
  );
  const [pickupCode, setPickupCode] = useState("");
  const [showPickupForm, setShowPickupForm] = useState(false);
  const [showBuyerChat, setShowBuyerChat] = useState(false);
  const [showDriverChat, setShowDriverChat] = useState(false);

  function load() {
    setLoading(true);
    apiFetch<FarmerOrderRead>(`/farmer/orders/${id}`)
      .then(setOrder)
      .catch((err) =>
        setError(err instanceof ApiError ? err.message : "Xatolik"),
      )
      .finally(() => setLoading(false));
  }

  useEffect(load, [id]);

  async function act(action: "accept" | "preparing" | "ready") {
    setBusy(true);
    setError(null);
    try {
      await apiFetch(`/farmer/orders/${id}/${action}`, { method: "POST" });
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik yuz berdi");
    } finally {
      setBusy(false);
    }
  }

  async function reject() {
    setBusy(true);
    setError(null);
    try {
      await apiFetch(`/farmer/orders/${id}/reject`, {
        method: "POST",
        body: { reason: rejectReason },
      });
      setShowRejectForm(false);
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik yuz berdi");
    } finally {
      setBusy(false);
    }
  }

  async function completePickup() {
    setBusy(true);
    setError(null);
    try {
      await apiFetch(`/farmer/orders/${id}/complete-pickup`, {
        method: "POST",
        body: { pickup_code: pickupCode },
      });
      setShowPickupForm(false);
      setPickupCode("");
      load();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Noto'g'ri kod yoki xatolik",
      );
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <p className="text-neutral-500">Yuklanmoqda...</p>;
  if (!order)
    return <p className="text-red-600">{error ?? "Buyurtma topilmadi"}</p>;

  return (
    <div className="max-w-2xl">
      <Link
        href="/farmer/orders"
        className="mb-4 inline-block text-sm text-green-700 hover:underline"
      >
        ← Buyurtmalar
      </Link>

      <div className="mb-4 flex items-center justify-between">
        <h1 className="text-xl font-bold">{order.order_number}</h1>
        <span className="rounded-full bg-neutral-100 px-3 py-1 text-sm font-medium">
          {ORDER_STATUS_LABELS[order.status]}
        </span>
      </div>

      {error && (
        <p className="mb-3 rounded bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
        </p>
      )}

      {order.cancellation_reason && (
        <p className="mb-4 rounded bg-red-50 px-3 py-2 text-sm text-red-700">
          Sabab: {CANCELLATION_REASON_LABELS[order.cancellation_reason]}
        </p>
      )}

      <div className="mb-4 rounded-lg border bg-white p-4">
        <div className="mb-2 flex items-center justify-between">
          <p className="font-medium">{order.buyer.company_name}</p>
          <button
            onClick={() => setShowBuyerChat((v) => !v)}
            className="text-sm text-green-700 hover:underline"
          >
            {showBuyerChat ? "Chatni yopish" : "Xaridor bilan chat"}
          </button>
        </div>
        {showBuyerChat && (
          <div className="mb-3">
            <DeliveryChat
              orderId={id ?? null}
              conversationType="BUYER_FARMER"
              disabled={order.status === "COMPLETED"}
            />
          </div>
        )}
        <ul className="flex flex-col gap-1 text-sm">
          {order.items.map((item) => (
            <li key={item.id} className="flex justify-between">
              <span>
                {item.product_name_snapshot} — {item.quantity}{" "}
                {UNIT_LABELS[item.unit]}
              </span>
              <span>{CURRENCY.format(item.total_price)} so'm</span>
            </li>
          ))}
        </ul>
        <div className="mt-3 flex justify-between border-t pt-3 text-base font-bold">
          <span>Jami</span>
          <span>{CURRENCY.format(order.total_amount)} so'm</span>
        </div>
        <p className="mt-2 text-xs text-neutral-500">
          {DELIVERY_METHOD_LABELS[order.delivery_method]}
          {order.delivery_address &&
            ` — ${order.delivery_address.address_line}`}
        </p>
        {order.buyer_note && (
          <p className="mt-1 text-xs text-neutral-500">
            Xaridor izohi: {order.buyer_note}
          </p>
        )}
      </div>

      {DRIVER_CHAT_VISIBLE_STATUSES.includes(order.status) && (
        <div className="mb-4">
          <button
            onClick={() => setShowDriverChat((v) => !v)}
            className="mb-2 text-sm text-green-700 hover:underline"
          >
            {showDriverChat ? "Chatni yopish" : "Haydovchi bilan chat"}
          </button>
          {showDriverChat && (
            <DeliveryChat
              orderId={id ?? null}
              conversationType="FARMER_DRIVER"
              disabled={order.status === "DELIVERED"}
            />
          )}
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        {order.status === "CONFIRMED" && (
          <>
            <button
              onClick={() => act("accept")}
              disabled={busy}
              className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white hover:bg-green-800 disabled:opacity-50"
            >
              Qabul qilish
            </button>
            <button
              onClick={() => setShowRejectForm((v) => !v)}
              className="rounded border px-4 py-2 text-sm font-medium text-red-600 hover:bg-red-50"
            >
              Rad etish
            </button>
          </>
        )}
        {order.status === "FARMER_ACCEPTED" && (
          <button
            onClick={() => act("preparing")}
            disabled={busy}
            className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white hover:bg-green-800 disabled:opacity-50"
          >
            Tayyorlashni boshlash
          </button>
        )}
        {order.status === "PREPARING" && (
          <button
            onClick={() => act("ready")}
            disabled={busy}
            className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white hover:bg-green-800 disabled:opacity-50"
          >
            Tayyor deb belgilash
          </button>
        )}
        {order.status === "READY_FOR_PICKUP" &&
          order.delivery_method === "PICKUP" && (
            <button
              onClick={() => setShowPickupForm((v) => !v)}
              className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white hover:bg-green-800"
            >
              Olib ketishni tasdiqlash
            </button>
          )}
      </div>

      {showPickupForm && (
        <div className="mt-3 flex flex-col gap-2 rounded-lg border bg-white p-4">
          <label className="text-sm font-medium">
            Xaridor ko&apos;rsatgan kod
            <input
              type="text"
              inputMode="numeric"
              maxLength={6}
              value={pickupCode}
              onChange={(e) => setPickupCode(e.target.value)}
              className="mt-1 w-full rounded border px-3 py-2 text-center text-lg tracking-widest"
              placeholder="000000"
            />
          </label>
          <button
            onClick={completePickup}
            disabled={busy || pickupCode.length === 0}
            className="w-fit rounded bg-green-700 px-4 py-2 text-sm font-medium text-white hover:bg-green-800 disabled:opacity-50"
          >
            {busy ? "Tekshirilmoqda..." : "Kodni tasdiqlash"}
          </button>
        </div>
      )}

      {showRejectForm && (
        <div className="mt-3 flex flex-col gap-2 rounded-lg border bg-white p-4">
          <label className="text-sm font-medium">
            Rad etish sababi
            <select
              className="mt-1 w-full rounded border px-3 py-2"
              value={rejectReason}
              onChange={(e) =>
                setRejectReason(e.target.value as CancellationReason)
              }
            >
              {FARMER_REJECTION_REASONS.map((reason) => (
                <option key={reason} value={reason}>
                  {CANCELLATION_REASON_LABELS[reason]}
                </option>
              ))}
            </select>
          </label>
          <button
            onClick={reject}
            disabled={busy}
            className="w-fit rounded bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-50"
          >
            {busy ? "Yuborilmoqda..." : "Rad etishni tasdiqlash"}
          </button>
        </div>
      )}
    </div>
  );
}
