"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import DeliveryChat from "@/components/DeliveryChat";
import LiveMap from "@/components/LiveMap";
import { ApiError, apiFetch } from "@/lib/api";
import type {
  DeliveryRequestStatus,
  DriverCancellationReason,
  DriverDeliveryRead,
} from "@/types/driver";
import {
  DELIVERY_STATUS_LABELS,
  DRIVER_CANCELLATION_REASON_LABELS,
} from "@/types/driver";

const CHAT_DISABLED_STATUSES: DeliveryRequestStatus[] = [
  "DELIVERED",
  "CANCELLED",
  "FAILED",
];

const TIMELINE: DeliveryRequestStatus[] = [
  "ASSIGNED",
  "DRIVER_ARRIVED",
  "PICKED_UP",
  "IN_TRANSIT",
  "DELIVERED",
];

const NEXT_ACTION: Partial<
  Record<DeliveryRequestStatus, { action: string; label: string }>
> = {
  ASSIGNED: { action: "arrived", label: "Yetib keldim" },
  DRIVER_ARRIVED: { action: "pickup", label: "Yukni oldim" },
  PICKED_UP: { action: "start", label: "Yo'lga chiqdim" },
};

export default function DriverDeliveryDetailPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [delivery, setDelivery] = useState<DriverDeliveryRead | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [code, setCode] = useState("");
  const [showCancel, setShowCancel] = useState(false);
  const [cancelReason, setCancelReason] =
    useState<DriverCancellationReason>("VEHICLE_PROBLEM");

  function load() {
    setLoading(true);
    apiFetch<DriverDeliveryRead | null>("/driver/current-delivery")
      .then((d) => {
        if (d && d.delivery_request.id !== id) {
          setError("Bu yetkazish endi faol emas");
          setDelivery(null);
        } else {
          setDelivery(d);
        }
      })
      .catch((err) =>
        setError(err instanceof ApiError ? err.message : "Xatolik"),
      )
      .finally(() => setLoading(false));
  }

  useEffect(load, [id]);

  async function act(action: string) {
    setBusy(true);
    setError(null);
    try {
      await apiFetch(`/driver/deliveries/${id}/${action}`, { method: "POST" });
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik yuz berdi");
    } finally {
      setBusy(false);
    }
  }

  async function complete(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await apiFetch(`/driver/deliveries/${id}/complete`, {
        method: "POST",
        body: { delivery_code: code },
      });
      router.push("/driver/deliveries");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Kod noto'g'ri");
    } finally {
      setBusy(false);
    }
  }

  async function cancel() {
    setBusy(true);
    setError(null);
    try {
      await apiFetch(`/driver/deliveries/${id}/cancel`, {
        method: "POST",
        body: { reason: cancelReason },
      });
      router.push("/driver/deliveries");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik yuz berdi");
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <p className="text-neutral-500">Yuklanmoqda...</p>;
  if (!delivery)
    return <p className="text-red-600">{error ?? "Yetkazish topilmadi"}</p>;

  const status = delivery.delivery_request.status;
  const currentIndex = TIMELINE.indexOf(status);
  const nextAction = NEXT_ACTION[status];
  const canCancel = status === "ASSIGNED" || status === "DRIVER_ARRIVED";

  return (
    <div className="max-w-xl">
      <Link
        href="/driver/deliveries"
        className="mb-4 inline-block text-sm text-green-700 hover:underline"
      >
        ← Yetkazishlar
      </Link>

      <div className="mb-4 flex items-center justify-between">
        <h1 className="text-xl font-bold">{delivery.order.order_number}</h1>
        <span className="rounded-full bg-amber-100 px-3 py-1 text-sm font-medium text-amber-800">
          {DELIVERY_STATUS_LABELS[status]}
        </span>
      </div>

      {error && (
        <p className="mb-3 rounded bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
        </p>
      )}

      <div className="mb-4 overflow-x-auto rounded-lg border bg-white p-4">
        <div className="flex min-w-max gap-1">
          {TIMELINE.map((s, i) => (
            <div key={s} className="flex flex-col items-center gap-1 px-2">
              <div
                className={`h-2.5 w-2.5 rounded-full ${i <= currentIndex ? "bg-green-600" : "bg-neutral-200"}`}
              />
              <span
                className={`whitespace-nowrap text-[11px] ${i <= currentIndex ? "text-green-800" : "text-neutral-400"}`}
              >
                {DELIVERY_STATUS_LABELS[s]}
              </span>
            </div>
          ))}
        </div>
      </div>

      <div className="mb-4 rounded-lg border bg-white p-4 text-sm">
        <p>
          <span className="text-neutral-500">Olib ketish:</span>{" "}
          {delivery.order.pickup_address_line}
        </p>
        <p>
          <span className="text-neutral-500">Yetkazish:</span>{" "}
          {delivery.order.delivery_address_line || "—"}
        </p>
        {delivery.order.buyer_note && (
          <p>
            <span className="text-neutral-500">Izoh:</span>{" "}
            {delivery.order.buyer_note}
          </p>
        )}
        <div className="mt-3">
          <LiveMap
            pickup={{
              lat: delivery.pickup.latitude,
              lng: delivery.pickup.longitude,
            }}
            destination={{
              lat: delivery.destination.latitude,
              lng: delivery.destination.longitude,
            }}
          />
        </div>
      </div>

      <div className="mb-4">
        <DeliveryChat
          orderId={delivery.delivery_request.order_id}
          conversationType="BUYER_DRIVER"
          disabled={CHAT_DISABLED_STATUSES.includes(status)}
        />
      </div>

      {nextAction && (
        <button
          onClick={() => act(nextAction.action)}
          disabled={busy}
          className="w-full rounded bg-green-700 px-4 py-3 font-medium text-white hover:bg-green-800 disabled:opacity-50"
        >
          {busy ? "..." : nextAction.label}
        </button>
      )}

      {status === "IN_TRANSIT" && (
        <form
          onSubmit={complete}
          className="mt-3 flex flex-col gap-2 rounded-lg border bg-white p-4"
        >
          <label className="text-sm font-medium">
            Yetkazib berish kodi
            <input
              className="mt-1 w-full rounded border px-3 py-2 text-center text-xl tracking-widest"
              inputMode="numeric"
              maxLength={6}
              value={code}
              onChange={(e) => setCode(e.target.value)}
              required
            />
          </label>
          <button
            type="submit"
            disabled={busy}
            className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            Yetkazildi deb belgilash
          </button>
        </form>
      )}

      {canCancel && (
        <div className="mt-4">
          <button
            onClick={() => setShowCancel((v) => !v)}
            className="text-sm text-red-600 hover:underline"
          >
            Bekor qilish
          </button>
          {showCancel && (
            <div className="mt-2 flex flex-col gap-2 rounded-lg border bg-white p-4">
              <select
                className="rounded border px-3 py-2 text-sm"
                value={cancelReason}
                onChange={(e) =>
                  setCancelReason(e.target.value as DriverCancellationReason)
                }
              >
                {(
                  Object.keys(
                    DRIVER_CANCELLATION_REASON_LABELS,
                  ) as DriverCancellationReason[]
                ).map((r) => (
                  <option key={r} value={r}>
                    {DRIVER_CANCELLATION_REASON_LABELS[r]}
                  </option>
                ))}
              </select>
              <button
                onClick={cancel}
                disabled={busy}
                className="w-fit rounded bg-red-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
              >
                Bekor qilishni tasdiqlash
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
