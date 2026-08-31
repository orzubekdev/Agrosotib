"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import DeliveryChat from "@/components/DeliveryChat";
import LiveMap from "@/components/LiveMap";
import { ApiError, apiFetch } from "@/lib/api";
import { useRealtimeSocket } from "@/lib/ws";
import {
  COMPLAINT_CATEGORY_LABELS,
  type ComplaintCategory,
} from "@/types/complaint";
import type { BuyerDriverLocationRead } from "@/types/driver";
import { DELIVERY_STATUS_LABELS } from "@/types/driver";
import type { NotificationRead } from "@/types/notification";
import {
  BUYER_CANCELLATION_REASONS,
  CANCELLATION_REASON_LABELS,
  DELIVERY_METHOD_LABELS,
  ORDER_STATUS_LABELS,
  PAYMENT_STATUS_LABELS,
} from "@/types/order";
import type {
  BuyerOrderRead,
  CancellationReason,
  OrderStatus,
  PaymentRead,
} from "@/types/order";
import type { Page } from "@/types/favorite";
import { UNIT_LABELS } from "@/types/product";
import { REFUND_REASON_LABELS, type RefundReason } from "@/types/wallet";

const REFUNDABLE_PAYMENT_STATUSES = ["PAID", "PARTIALLY_REFUNDED"];

const COMPLAINT_VISIBLE_STATUSES: OrderStatus[] = [
  "DRIVER_ASSIGNED",
  "DRIVER_ARRIVED",
  "PICKED_UP",
  "IN_TRANSIT",
  "DELIVERED",
  "COMPLETED",
];

const CHAT_VISIBLE_STATUSES: OrderStatus[] = [
  "DRIVER_ASSIGNED",
  "DRIVER_ARRIVED",
  "PICKED_UP",
  "IN_TRANSIT",
  "DELIVERED",
];

const DRIVER_TRACKING_STATUSES: OrderStatus[] = [
  "DRIVER_ASSIGNED",
  "DRIVER_ARRIVED",
  "PICKED_UP",
  "IN_TRANSIT",
];

const CURRENCY = new Intl.NumberFormat("uz-UZ", { maximumFractionDigits: 0 });

const TIMELINE: OrderStatus[] = [
  "PENDING",
  "CONFIRMED",
  "FARMER_ACCEPTED",
  "PREPARING",
  "READY_FOR_PICKUP",
  "DRIVER_SEARCHING",
  "DRIVER_ASSIGNED",
  "PICKED_UP",
  "IN_TRANSIT",
  "DELIVERED",
  "COMPLETED",
];

const CANCELLABLE: OrderStatus[] = ["PENDING", "CONFIRMED", "FARMER_ACCEPTED"];

export default function BuyerOrderDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [order, setOrder] = useState<BuyerOrderRead | null>(null);
  const [payment, setPayment] = useState<PaymentRead | null>(null);
  const [driverLocation, setDriverLocation] =
    useState<BuyerDriverLocationRead | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [cancelReason, setCancelReason] = useState<CancellationReason>(
    "CUSTOMER_CHANGED_MIND",
  );
  const [showCancelForm, setShowCancelForm] = useState(false);
  const [refundReason, setRefundReason] =
    useState<RefundReason>("BUYER_REQUEST");
  const [refundNote, setRefundNote] = useState("");
  const [showRefundForm, setShowRefundForm] = useState(false);
  const [refundSent, setRefundSent] = useState(false);
  const [pickupCode, setPickupCode] = useState<string | null>(null);
  const [buyAgainBusy, setBuyAgainBusy] = useState(false);
  const [buyAgainMessage, setBuyAgainMessage] = useState<string | null>(null);
  const [noDriverFound, setNoDriverFound] = useState(false);
  const [showComplaintForm, setShowComplaintForm] = useState(false);
  const [showFarmerChat, setShowFarmerChat] = useState(false);
  const [complaintCategory, setComplaintCategory] =
    useState<ComplaintCategory>("LATE");
  const [complaintDescription, setComplaintDescription] = useState("");
  const [complaintSent, setComplaintSent] = useState(false);

  function load() {
    setLoading(true);
    apiFetch<BuyerOrderRead>(`/buyer/orders/${id}`)
      .then(setOrder)
      .catch((err) =>
        setError(err instanceof ApiError ? err.message : "Xatolik"),
      )
      .finally(() => setLoading(false));
    apiFetch<PaymentRead>(`/buyer/orders/${id}/payment`)
      .then(setPayment)
      .catch(() => setPayment(null));
    apiFetch<Page<NotificationRead>>("/notifications?page_size=50")
      .then((page) => {
        const match = page.items.find(
          (n) =>
            n.data?.order_id === id && typeof n.data?.pickup_code === "string",
        );
        setPickupCode(match ? (match.data!.pickup_code as string) : null);
        setNoDriverFound(
          page.items.some(
            (n) => n.type === "NO_DRIVER_AVAILABLE" && n.data?.order_id === id,
          ),
        );
      })
      .catch(() => {});
  }

  useEffect(load, [id]);

  // Instant refresh on ORDER_STATUS_CHANGED (Phase 9 spec §13, §37) — the
  // driver-location poll below still runs independently as the fallback/
  // catch-up path per spec §55 if a WebSocket frame is ever missed.
  useRealtimeSocket(id ? [`order:${id}`] : [], () => load());

  const orderStatus = order?.status;

  useEffect(() => {
    if (!orderStatus || !DRIVER_TRACKING_STATUSES.includes(orderStatus)) {
      setDriverLocation(null);
      return;
    }
    let cancelled = false;
    function poll() {
      apiFetch<BuyerDriverLocationRead | null>(
        `/buyer/orders/${id}/driver-location`,
      )
        .then((loc) => {
          if (!cancelled) setDriverLocation(loc);
        })
        .catch(() => {});
    }
    poll();
    const timer = setInterval(poll, 10000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [id, orderStatus]);

  async function pay() {
    setBusy(true);
    setError(null);
    try {
      await apiFetch(`/buyer/orders/${id}/pay`, { method: "POST" });
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "To'lovda xatolik");
    } finally {
      setBusy(false);
    }
  }

  async function retryPayment() {
    setBusy(true);
    setError(null);
    try {
      await apiFetch(`/buyer/orders/${id}/payment/retry`, { method: "POST" });
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik");
    } finally {
      setBusy(false);
    }
  }

  async function requestRefund() {
    setBusy(true);
    setError(null);
    try {
      await apiFetch(`/buyer/orders/${id}/refund-request`, {
        method: "POST",
        body: { reason: refundReason, note: refundNote || undefined },
      });
      setShowRefundForm(false);
      setRefundSent(true);
      load();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Qaytarish so'rovida xatolik",
      );
    } finally {
      setBusy(false);
    }
  }

  async function cancel() {
    setBusy(true);
    setError(null);
    try {
      await apiFetch(`/buyer/orders/${id}/cancel`, {
        method: "POST",
        body: { reason: cancelReason },
      });
      setShowCancelForm(false);
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik");
    } finally {
      setBusy(false);
    }
  }

  async function retryDriverSearch() {
    setBusy(true);
    setError(null);
    try {
      await apiFetch(`/buyer/orders/${id}/retry-driver-search`, {
        method: "POST",
      });
      setNoDriverFound(false);
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik");
    } finally {
      setBusy(false);
    }
  }

  async function fileComplaint() {
    setBusy(true);
    setError(null);
    try {
      await apiFetch("/buyer/complaints", {
        method: "POST",
        body: {
          order_id: id,
          category: complaintCategory,
          description: complaintDescription || undefined,
        },
      });
      setShowComplaintForm(false);
      setComplaintSent(true);
      setComplaintDescription("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Shikoyat yuborilmadi");
    } finally {
      setBusy(false);
    }
  }

  async function buyAgain() {
    if (!order) return;
    setBuyAgainBusy(true);
    setBuyAgainMessage(null);
    let added = 0;
    for (const item of order.items) {
      if (!item.product_id) continue;
      try {
        await apiFetch("/buyer/cart/items", {
          method: "POST",
          body: { product_id: item.product_id, quantity: item.quantity },
        });
        added += 1;
      } catch {
        // Stock/price may have changed since this order — skip and let the
        // buyer review the rest in the cart (spec §49).
      }
    }
    setBuyAgainBusy(false);
    setBuyAgainMessage(
      added > 0
        ? `${added} ta mahsulot savatga qo'shildi`
        : "Mahsulotlarni savatga qo'shib bo'lmadi — ular endi mavjud emas",
    );
  }

  if (loading) return <p className="text-neutral-500">Yuklanmoqda...</p>;
  if (!order)
    return <p className="text-red-600">{error ?? "Buyurtma topilmadi"}</p>;

  const currentIndex = TIMELINE.indexOf(order.status);
  const isCancelled = order.status === "CANCELLED";

  return (
    <div className="max-w-2xl">
      <Link
        href="/buyer/orders"
        className="mb-4 inline-block text-sm text-green-700 hover:underline"
      >
        ← Buyurtmalarim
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

      {!isCancelled && (
        <div className="mb-6 overflow-x-auto rounded-lg border bg-white p-4">
          <div className="flex min-w-max gap-1">
            {TIMELINE.map((status, i) => (
              <div
                key={status}
                className="flex flex-col items-center gap-1 px-2"
              >
                <div
                  className={`h-2.5 w-2.5 rounded-full ${
                    i <= currentIndex ? "bg-green-600" : "bg-neutral-200"
                  }`}
                />
                <span
                  className={`whitespace-nowrap text-[11px] ${
                    i <= currentIndex ? "text-green-800" : "text-neutral-400"
                  }`}
                >
                  {ORDER_STATUS_LABELS[status]}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      {order.cancellation_reason && (
        <p className="mb-4 rounded bg-red-50 px-3 py-2 text-sm text-red-700">
          Bekor qilingan sabab:{" "}
          {CANCELLATION_REASON_LABELS[order.cancellation_reason]}
        </p>
      )}

      {order.status === "READY_FOR_PICKUP" &&
        order.delivery_method === "PICKUP" &&
        pickupCode && (
          <div className="mb-4 rounded-lg border border-amber-300 bg-amber-50 p-4 text-center">
            <p className="text-sm text-amber-800">
              Olib ketishda fermerga shu kodni ko&apos;rsating
            </p>
            <p className="mt-1 text-3xl font-bold tracking-widest text-amber-900">
              {pickupCode}
            </p>
          </div>
        )}

      {order.status === "DRIVER_SEARCHING" && noDriverFound && (
        <div className="mb-4 rounded-lg border border-red-300 bg-red-50 p-4">
          <p className="text-sm font-medium text-red-800">
            Hozircha mos haydovchi topilmadi
          </p>
          <p className="mt-1 text-sm text-red-700">
            Qayta urinib ko&apos;ring yoki buyurtmani bekor qiling.
          </p>
          <div className="mt-3 flex gap-2">
            <button
              onClick={retryDriverSearch}
              disabled={busy}
              className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white hover:bg-green-800 disabled:opacity-50"
            >
              {busy ? "Yuborilmoqda..." : "Qayta qidirish"}
            </button>
            <button
              onClick={() => setShowCancelForm((v) => !v)}
              className="rounded border px-4 py-2 text-sm font-medium text-red-600 hover:bg-red-100"
            >
              Bekor qilish
            </button>
          </div>
        </div>
      )}

      <div className="mb-4 rounded-lg border bg-white p-4">
        <div className="mb-2 flex items-center justify-between">
          <p className="font-medium">{order.farmer.business_name}</p>
          {order.status !== "PENDING" && order.status !== "CANCELLED" && (
            <button
              onClick={() => setShowFarmerChat((v) => !v)}
              className="text-sm text-green-700 hover:underline"
            >
              {showFarmerChat ? "Chatni yopish" : "Fermer bilan chat"}
            </button>
          )}
        </div>
        {showFarmerChat && (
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
        <div className="mt-3 flex flex-col gap-1 border-t pt-3 text-sm">
          <div className="flex justify-between">
            <span>Mahsulotlar</span>
            <span>{CURRENCY.format(order.subtotal)} so'm</span>
          </div>
          <div className="flex justify-between">
            <span>Yetkazib berish</span>
            <span>{CURRENCY.format(order.delivery_fee)} so'm</span>
          </div>
          <div className="flex justify-between">
            <span>Xizmat haqi</span>
            <span>{CURRENCY.format(order.platform_fee)} so'm</span>
          </div>
          <div className="flex justify-between text-base font-bold">
            <span>Jami</span>
            <span>{CURRENCY.format(order.total_amount)} so'm</span>
          </div>
        </div>
        <p className="mt-2 text-xs text-neutral-500">
          {DELIVERY_METHOD_LABELS[order.delivery_method]}
          {order.delivery_address &&
            ` — ${order.delivery_address.address_line}`}
        </p>
        {order.buyer_note && (
          <p className="mt-1 text-xs text-neutral-500">
            Izoh: {order.buyer_note}
          </p>
        )}
      </div>

      {driverLocation && (
        <div className="mb-4 rounded-lg border bg-white p-4 text-sm">
          <p className="mb-2 font-medium">Haydovchi</p>
          <div className="grid grid-cols-2 gap-2">
            <div>
              <span className="text-neutral-500">Ism:</span>{" "}
              {driverLocation.driver_full_name || "—"}
            </div>
            <div>
              <span className="text-neutral-500">Reyting:</span> ★{" "}
              {driverLocation.driver_rating.toFixed(1)}
            </div>
            <div>
              <span className="text-neutral-500">Transport:</span>{" "}
              {driverLocation.vehicle_plate_number}
            </div>
            <div>
              <span className="text-neutral-500">Holat:</span>{" "}
              {DELIVERY_STATUS_LABELS[driverLocation.delivery_status]}
            </div>
            {driverLocation.eta_minutes != null && (
              <div>
                <span className="text-neutral-500">Taxminiy vaqt:</span>{" "}
                {Math.round(driverLocation.eta_minutes)} daqiqa
              </div>
            )}
          </div>
          <div className="mt-3">
            <LiveMap
              pickup={{
                lat: order.pickup_address.latitude,
                lng: order.pickup_address.longitude,
              }}
              destination={
                order.delivery_address
                  ? {
                      lat: order.delivery_address.latitude,
                      lng: order.delivery_address.longitude,
                    }
                  : null
              }
              driver={
                driverLocation.latitude != null &&
                driverLocation.longitude != null
                  ? {
                      lat: driverLocation.latitude,
                      lng: driverLocation.longitude,
                    }
                  : null
              }
            />
          </div>
        </div>
      )}

      {order.status && CHAT_VISIBLE_STATUSES.includes(order.status) && (
        <div className="mb-4">
          <p className="mb-2 text-sm font-medium">Haydovchi bilan chat</p>
          <DeliveryChat
            orderId={id ?? null}
            conversationType="BUYER_DRIVER"
            disabled={order.status === "DELIVERED"}
          />
        </div>
      )}

      {order.status && COMPLAINT_VISIBLE_STATUSES.includes(order.status) && (
        <div className="mb-4 rounded-lg border bg-white p-4 text-sm">
          {complaintSent ? (
            <p className="text-green-700">Shikoyatingiz qabul qilindi</p>
          ) : (
            <>
              <button
                onClick={() => setShowComplaintForm((v) => !v)}
                className="text-red-600 hover:underline"
              >
                Haydovchidan shikoyat qilish
              </button>
              {showComplaintForm && (
                <div className="mt-3 flex flex-col gap-2 border-t pt-3">
                  <label className="text-sm font-medium">
                    Sabab
                    <select
                      className="mt-1 w-full rounded border px-3 py-2"
                      value={complaintCategory}
                      onChange={(e) =>
                        setComplaintCategory(
                          e.target.value as ComplaintCategory,
                        )
                      }
                    >
                      {(
                        Object.keys(
                          COMPLAINT_CATEGORY_LABELS,
                        ) as ComplaintCategory[]
                      ).map((c) => (
                        <option key={c} value={c}>
                          {COMPLAINT_CATEGORY_LABELS[c]}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="text-sm font-medium">
                    Tavsif (ixtiyoriy)
                    <textarea
                      className="mt-1 w-full rounded border px-3 py-2"
                      value={complaintDescription}
                      onChange={(e) => setComplaintDescription(e.target.value)}
                      rows={2}
                      maxLength={2000}
                    />
                  </label>
                  <button
                    onClick={fileComplaint}
                    disabled={busy}
                    className="w-fit rounded bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-50"
                  >
                    {busy ? "Yuborilmoqda..." : "Shikoyatni yuborish"}
                  </button>
                </div>
              )}
            </>
          )}
        </div>
      )}

      {payment && (
        <div className="mb-4 rounded-lg border bg-white p-4 text-sm">
          <div className="flex items-center justify-between">
            <span className="font-medium">To'lov holati</span>
            <span>{PAYMENT_STATUS_LABELS[payment.status]}</span>
          </div>
          {payment.refunded_amount > 0 && (
            <p className="mt-1 text-neutral-500">
              Qaytarilgan: {CURRENCY.format(payment.refunded_amount)} so'm
            </p>
          )}
          {payment.status === "FAILED" && (
            <button
              onClick={retryPayment}
              disabled={busy}
              className="mt-2 rounded border px-3 py-1.5 text-sm font-medium hover:bg-neutral-50"
            >
              To'lovni qayta urinish
            </button>
          )}
          {refundSent && (
            <p className="mt-2 rounded bg-green-50 px-3 py-2 text-green-700">
              Qaytarish so'rovi yuborildi —{" "}
              <Link href="/buyer/refunds" className="underline">
                holatini shu yerdan kuzating
              </Link>
            </p>
          )}
          {!refundSent &&
            REFUNDABLE_PAYMENT_STATUSES.includes(payment.status) && (
              <div className="mt-2">
                <button
                  onClick={() => setShowRefundForm((v) => !v)}
                  className="rounded border px-3 py-1.5 text-sm font-medium text-red-600 hover:bg-red-50"
                >
                  Qaytarish so'rash
                </button>
                {showRefundForm && (
                  <div className="mt-3 flex flex-col gap-2 rounded border bg-neutral-50 p-3">
                    <label className="text-sm font-medium">
                      Sabab
                      <select
                        className="mt-1 w-full rounded border px-3 py-2"
                        value={refundReason}
                        onChange={(e) =>
                          setRefundReason(e.target.value as RefundReason)
                        }
                      >
                        {(
                          Object.keys(REFUND_REASON_LABELS) as RefundReason[]
                        ).map((reason) => (
                          <option key={reason} value={reason}>
                            {REFUND_REASON_LABELS[reason]}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className="text-sm font-medium">
                      Izoh (ixtiyoriy)
                      <textarea
                        className="mt-1 w-full rounded border px-3 py-2"
                        value={refundNote}
                        onChange={(e) => setRefundNote(e.target.value)}
                        rows={2}
                      />
                    </label>
                    <button
                      onClick={requestRefund}
                      disabled={busy}
                      className="w-fit rounded bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-50"
                    >
                      {busy
                        ? "Yuborilmoqda..."
                        : "To'liq summani qaytarishni so'rash"}
                    </button>
                  </div>
                )}
              </div>
            )}
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        {order.status === "PENDING" && !payment && (
          <button
            onClick={pay}
            disabled={busy}
            className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white hover:bg-green-800 disabled:opacity-50"
          >
            {busy ? "Yuborilmoqda..." : "To'lash"}
          </button>
        )}
        {CANCELLABLE.includes(order.status) && (
          <button
            onClick={() => setShowCancelForm((v) => !v)}
            className="rounded border px-4 py-2 text-sm font-medium text-red-600 hover:bg-red-50"
          >
            Bekor qilish
          </button>
        )}
        {order.status === "COMPLETED" && (
          <button
            onClick={buyAgain}
            disabled={buyAgainBusy}
            className="rounded border border-green-700 px-4 py-2 text-sm font-medium text-green-700 hover:bg-green-50 disabled:opacity-50"
          >
            {buyAgainBusy ? "Qo'shilmoqda..." : "Qayta buyurtma berish"}
          </button>
        )}
      </div>

      {buyAgainMessage && (
        <p className="mt-3 rounded bg-green-50 px-3 py-2 text-sm text-green-700">
          {buyAgainMessage}{" "}
          <Link href="/cart" className="underline">
            Savatga o&apos;tish
          </Link>
        </p>
      )}

      {order.status === "COMPLETED" && (
        <div className="mt-6 rounded-lg border bg-white p-4">
          <p className="mb-2 font-medium">Mahsulotlarni baholang</p>
          <ul className="flex flex-col gap-2 text-sm">
            {order.items.map((item) => (
              <li key={item.id} className="flex items-center justify-between">
                <span>{item.product_name_snapshot}</span>
                {item.product_id && (
                  <Link
                    href={`/buyer/orders/${order.id}/items/${item.id}/review`}
                    className="rounded border px-3 py-1 text-xs font-medium text-green-700 hover:bg-green-50"
                  >
                    Sharh qoldirish
                  </Link>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      {showCancelForm && (
        <div className="mt-3 flex flex-col gap-2 rounded-lg border bg-white p-4">
          <label className="text-sm font-medium">
            Bekor qilish sababi
            <select
              className="mt-1 w-full rounded border px-3 py-2"
              value={cancelReason}
              onChange={(e) =>
                setCancelReason(e.target.value as CancellationReason)
              }
            >
              {BUYER_CANCELLATION_REASONS.map((reason) => (
                <option key={reason} value={reason}>
                  {CANCELLATION_REASON_LABELS[reason]}
                </option>
              ))}
            </select>
          </label>
          <button
            onClick={cancel}
            disabled={busy}
            className="w-fit rounded bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-50"
          >
            {busy ? "Yuborilmoqda..." : "Bekor qilishni tasdiqlash"}
          </button>
        </div>
      )}
    </div>
  );
}
