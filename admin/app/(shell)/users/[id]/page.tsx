"use client";

import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { ConfirmButton } from "@/components/ConfirmButton";
import { ApiError, apiFetch } from "@/lib/api";
import {
  ROLE_LABELS,
  USER_ACCOUNT_STATUS_LABELS,
  type UserAccountStatus,
} from "@/types/common";
import type { AdminUserDetail } from "@/types/admin";

export default function UserDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const [user, setUser] = useState<AdminUserDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  function load() {
    apiFetch<AdminUserDetail>(`/admin/users/${params.id}`)
      .then(setUser)
      .catch((err) =>
        setError(err instanceof ApiError ? err.message : "Yuklab bo'lmadi"),
      );
  }

  useEffect(load, [params.id]);

  async function setStatus(status: UserAccountStatus, reason: string) {
    await apiFetch(`/admin/users/${params.id}/status`, {
      method: "PATCH",
      body: { status, reason: reason || null },
    });
    load();
  }

  if (error) return <p className="text-red-600">{error}</p>;
  if (!user) return <p className="text-neutral-500">Yuklanmoqda...</p>;

  return (
    <div className="flex flex-col gap-4">
      <button
        onClick={() => router.back()}
        className="w-fit text-sm text-neutral-500 hover:underline"
      >
        ← Orqaga
      </button>
      <h1 className="text-xl font-bold">{user.full_name ?? user.phone}</h1>

      <div className="grid grid-cols-2 gap-4 rounded-lg border bg-white p-4 sm:grid-cols-4">
        <Field label="Telefon" value={user.phone} />
        <Field label="Rol" value={user.role ? (ROLE_LABELS[user.role] ?? user.role) : "—"} />
        <Field label="Holat" value={USER_ACCOUNT_STATUS_LABELS[user.status]} />
        <Field label="Tasdiqlangan" value={user.is_verified ? "Ha" : "Yo'q"} />
        <Field label="Buyurtmalar" value={user.orders_count} />
        <Field label="To'lovlar" value={user.payments_count} />
        <Field label="Baholar" value={user.ratings_count} />
        <Field
          label="O'rtacha baho"
          value={user.average_rating?.toFixed(2) ?? "—"}
        />
      </div>

      {user.status_reason && (
        <p className="rounded bg-amber-50 px-3 py-2 text-sm text-amber-800">
          Sabab: {user.status_reason}
        </p>
      )}

      <div className="flex flex-wrap gap-2">
        {user.status !== "ACTIVE" && (
          <ConfirmButton
            label="Faollashtirish"
            confirmText="Foydalanuvchini faollashtirishni tasdiqlaysizmi?"
            variant="default"
            onConfirm={() => setStatus("ACTIVE", "")}
          />
        )}
        {user.status !== "BLOCKED" && (
          <ConfirmButton
            label="Bloklash"
            confirmText="Foydalanuvchini bloklashni tasdiqlaysizmi?"
            requireReason
            onConfirm={(reason) => setStatus("BLOCKED", reason)}
          />
        )}
        {user.status !== "SUSPENDED" && (
          <ConfirmButton
            label="To'xtatish"
            confirmText="Foydalanuvchini vaqtincha to'xtatishni tasdiqlaysizmi?"
            requireReason
            onConfirm={(reason) => setStatus("SUSPENDED", reason)}
          />
        )}
      </div>
    </div>
  );
}

function Field({ label, value }: { label: string; value: string | number }) {
  return (
    <div>
      <p className="text-xs text-neutral-500">{label}</p>
      <p className="font-medium text-neutral-900">{value}</p>
    </div>
  );
}
