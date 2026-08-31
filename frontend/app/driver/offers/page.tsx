"use client";

import { useEffect, useState } from "react";

import { ApiError, apiFetch } from "@/lib/api";
import { useRealtimeSocket } from "@/lib/ws";
import type { Page } from "@/types/favorite";
import type {
  DriverOfferJobCard,
  DriverProfile,
  RejectionReason,
} from "@/types/driver";
import { REJECTION_REASON_LABELS, VEHICLE_TYPE_LABELS } from "@/types/driver";

const CURRENCY = new Intl.NumberFormat("uz-UZ", { maximumFractionDigits: 0 });

function secondsLeft(expiresAt: string): number {
  return Math.max(
    0,
    Math.floor((new Date(expiresAt).getTime() - Date.now()) / 1000),
  );
}

function OfferCard({
  card,
  onDone,
}: {
  card: DriverOfferJobCard;
  onDone: () => void;
}) {
  const [remaining, setRemaining] = useState(() =>
    secondsLeft(card.expires_at),
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showReject, setShowReject] = useState(false);
  const [reason, setReason] = useState<RejectionReason>("TOO_FAR");

  useEffect(() => {
    const timer = setInterval(
      () => setRemaining(secondsLeft(card.expires_at)),
      1000,
    );
    return () => clearInterval(timer);
  }, [card.expires_at]);

  async function accept() {
    setBusy(true);
    setError(null);
    try {
      await apiFetch(`/driver/offers/${card.offer.id}/accept`, {
        method: "POST",
      });
      onDone();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik yuz berdi");
      setBusy(false);
    }
  }

  async function reject() {
    setBusy(true);
    setError(null);
    try {
      await apiFetch(`/driver/offers/${card.offer.id}/reject`, {
        method: "POST",
        body: { reason },
      });
      onDone();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik yuz berdi");
      setBusy(false);
    }
  }

  const expired = remaining <= 0;

  return (
    <div className="rounded-lg border bg-white p-4">
      <div className="mb-2 flex items-center justify-between">
        <p className="font-medium">
          Yangi buyurtma — {card.order.order_number}
        </p>
        <span
          className={`rounded-full px-2 py-0.5 text-xs font-medium ${
            expired
              ? "bg-neutral-100 text-neutral-500"
              : "bg-amber-100 text-amber-800"
          }`}
        >
          {expired ? "Muddati tugadi" : `${remaining} sek`}
        </span>
      </div>

      <dl className="mb-3 grid grid-cols-2 gap-2 text-sm">
        <div>
          <dt className="text-neutral-500">Olib ketish</dt>
          <dd>{card.order.pickup_address_line}</dd>
        </div>
        <div>
          <dt className="text-neutral-500">Yetkazish</dt>
          <dd>{card.order.delivery_address_line || "—"}</dd>
        </div>
        <div>
          <dt className="text-neutral-500">Masofa</dt>
          <dd>
            {card.distance_km != null
              ? `${card.distance_km.toFixed(1)} km`
              : "—"}
          </dd>
        </div>
        <div>
          <dt className="text-neutral-500">Yuk</dt>
          <dd>{card.cargo_weight_kg} kg</dd>
        </div>
        {card.vehicle_type_required && (
          <div>
            <dt className="text-neutral-500">Transport turi</dt>
            <dd>{VEHICLE_TYPE_LABELS[card.vehicle_type_required]}</dd>
          </div>
        )}
        <div>
          <dt className="text-neutral-500">Daromadingiz</dt>
          <dd className="font-bold text-green-800">
            {CURRENCY.format(
              card.offer.driver_earning ?? card.offer.offered_price,
            )}{" "}
            so'm
          </dd>
        </div>
        {card.offer.estimated_arrival_minutes != null && (
          <div>
            <dt className="text-neutral-500">Taxminiy vaqt</dt>
            <dd>{Math.round(card.offer.estimated_arrival_minutes)} daqiqa</dd>
          </div>
        )}
      </dl>

      {error && (
        <p className="mb-2 rounded bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
        </p>
      )}

      {card.offer.status === "SENT" && !expired && (
        <div className="flex gap-2">
          <button
            onClick={accept}
            disabled={busy}
            className="flex-1 rounded bg-green-700 px-4 py-2 text-sm font-medium text-white hover:bg-green-800 disabled:opacity-50"
          >
            QABUL QILISH
          </button>
          <button
            onClick={() => setShowReject((v) => !v)}
            disabled={busy}
            className="flex-1 rounded border px-4 py-2 text-sm font-medium text-red-600 hover:bg-red-50 disabled:opacity-50"
          >
            RAD ETISH
          </button>
        </div>
      )}

      {showReject && (
        <div className="mt-3 flex flex-col gap-2 border-t pt-3">
          <select
            className="rounded border px-3 py-2 text-sm"
            value={reason}
            onChange={(e) => setReason(e.target.value as RejectionReason)}
          >
            {(Object.keys(REJECTION_REASON_LABELS) as RejectionReason[]).map(
              (r) => (
                <option key={r} value={r}>
                  {REJECTION_REASON_LABELS[r]}
                </option>
              ),
            )}
          </select>
          <button
            onClick={reject}
            disabled={busy}
            className="w-fit rounded bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-50"
          >
            Tasdiqlash
          </button>
        </div>
      )}
    </div>
  );
}

export default function DriverOffersPage() {
  const [result, setResult] = useState<Page<DriverOfferJobCard> | null>(null);
  const [driverId, setDriverId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  function load() {
    setLoading(true);
    apiFetch<Page<DriverOfferJobCard>>(
      "/driver/offers?status=SENT&page_size=50",
    )
      .then(setResult)
      .finally(() => setLoading(false));
  }

  useEffect(load, []);
  useEffect(() => {
    apiFetch<DriverProfile>("/driver/profile").then((p) => setDriverId(p.id));
  }, []);

  // NEW_DRIVER_OFFER/OFFER_CANCELLED/OFFER_EXPIRED all land on our own
  // driver:{id} channel (Phase 9 spec §42-44) — any of them means the offer
  // list is stale, so just refetch rather than patching state per event type.
  useRealtimeSocket(driverId ? [`driver:${driverId}`] : [], () => load());

  if (loading) return <p className="text-neutral-500">Yuklanmoqda...</p>;

  const offers = result?.items ?? [];

  return (
    <div>
      <h1 className="mb-4 text-xl font-bold">Takliflar</h1>
      {offers.length === 0 && (
        <p className="text-neutral-500">
          Hozircha yangi taklif yo'q. Onlayn ekanligingizga ishonch hosil
          qiling.
        </p>
      )}
      <div className="flex flex-col gap-3">
        {offers.map((card) => (
          <OfferCard key={card.offer.id} card={card} onDone={load} />
        ))}
      </div>
    </div>
  );
}
