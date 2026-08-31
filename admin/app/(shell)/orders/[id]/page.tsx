"use client";

import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { ConfirmButton } from "@/components/ConfirmButton";
import { ApiError, apiFetch } from "@/lib/api";
import { ORDER_STATUS_LABELS, type AdminOrderRead } from "@/types/orders";

export default function OrderDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const [order, setOrder] = useState<AdminOrderRead | null>(null);
  const [error, setError] = useState<string | null>(null);

  function load() {
    apiFetch<AdminOrderRead>(`/admin/orders/${params.id}`)
      .then(setOrder)
      .catch((err) =>
        setError(err instanceof ApiError ? err.message : "Yuklab bo'lmadi"),
      );
  }

  useEffect(load, [params.id]);

  async function cancel(note: string) {
    const query = note ? `?note=${encodeURIComponent(note)}` : "";
    await apiFetch(`/admin/orders/${params.id}/cancel${query}`, {
      method: "POST",
    });
    load();
  }

  if (error) return <p className="text-red-600">{error}</p>;
  if (!order) return <p className="text-neutral-500">Yuklanmoqda...</p>;

  const cancellable = !["DELIVERED", "CANCELLED", "COMPLETED"].includes(
    order.status,
  );

  return (
    <div className="flex flex-col gap-4">
      <button
        onClick={() => router.back()}
        className="w-fit text-sm text-neutral-500 hover:underline"
      >
        ← Orqaga
      </button>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">{order.order_number}</h1>
          <span className="mt-1 inline-block rounded-full bg-neutral-100 px-2 py-0.5 text-xs">
            {ORDER_STATUS_LABELS[order.status]}
          </span>
        </div>
        {cancellable && (
          <ConfirmButton
            label="Buyurtmani bekor qilish"
            confirmText="Buyurtmani bekor qilishni tasdiqlaysizmi?"
            requireReason
            onConfirm={cancel}
          />
        )}
      </div>

      <div className="grid grid-cols-2 gap-4 rounded-lg border bg-white p-4 sm:grid-cols-4">
        <Field label="Xaridor" value={order.buyer_company_name} />
        <Field label="Fermer" value={order.farmer_business_name} />
        <Field label="Yetkazish usuli" value={order.delivery_method} />
        <Field label="To'lov holati" value={order.payment_status ?? "—"} />
        <Field label="Yetkazish holati" value={order.delivery_status ?? "—"} />
        <Field
          label="Oraliq summa"
          value={`${order.subtotal.toLocaleString()} ${order.currency}`}
        />
        <Field
          label="Yetkazish narxi"
          value={`${order.delivery_fee.toLocaleString()} ${order.currency}`}
        />
        <Field
          label="Jami"
          value={`${order.total_amount.toLocaleString()} ${order.currency}`}
        />
      </div>

      {order.cancellation_reason && (
        <p className="rounded bg-red-50 px-3 py-2 text-sm text-red-700">
          Bekor qilish sababi: {order.cancellation_reason}
        </p>
      )}

      <div className="rounded-lg border bg-white p-4">
        <h2 className="mb-2 font-semibold">Mahsulotlar</h2>
        <table className="w-full text-sm">
          <thead className="text-left text-neutral-500">
            <tr>
              <th className="py-1">Nomi</th>
              <th className="py-1">Miqdor</th>
              <th className="py-1">Narx</th>
              <th className="py-1">Jami</th>
            </tr>
          </thead>
          <tbody>
            {order.items.map((i) => (
              <tr key={i.id} className="border-t">
                <td className="py-1">{i.product_name_snapshot}</td>
                <td className="py-1">
                  {i.quantity} {i.unit}
                </td>
                <td className="py-1">{i.unit_price.toLocaleString()}</td>
                <td className="py-1">{i.total_price.toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="rounded-lg border bg-white p-4">
        <h2 className="mb-2 font-semibold">Holat tarixi</h2>
        <ul className="flex flex-col gap-1 text-sm">
          {order.status_history.map((h, idx) => (
            <li
              key={idx}
              className="flex justify-between border-b py-1 last:border-0"
            >
              <span>
                {h.old_status ? `${ORDER_STATUS_LABELS[h.old_status]} → ` : ""}
                {ORDER_STATUS_LABELS[h.new_status]}
                {h.note ? ` (${h.note})` : ""}
              </span>
              <span className="text-neutral-500">
                {new Date(h.created_at).toLocaleString("uz-UZ")}
              </span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="text-xs text-neutral-500">{label}</p>
      <p className="font-medium text-neutral-900">{value}</p>
    </div>
  );
}
