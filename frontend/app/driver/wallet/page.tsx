"use client";

import { useCallback, useEffect, useState } from "react";

import { StatCard } from "@/components/StatCard";
import { ApiError, apiFetch } from "@/lib/api";
import type { DriverEarnings } from "@/types/driver";
import type { Page } from "@/types/favorite";
import {
  PAYOUT_STATUS_LABELS,
  type FinancialTransactionRead,
  type PayoutRead,
  type WalletRead,
} from "@/types/wallet";

const CURRENCY = new Intl.NumberFormat("uz-UZ", { maximumFractionDigits: 0 });

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString("uz-UZ", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

const LEDGER_TYPE_LABELS: Record<string, string> = {
  DRIVER_EARNING: "Daromad",
  PLATFORM_COMMISSION: "Platforma komissiyasi",
  DELIVERY_FEE: "Yetkazib berish haqi",
  REFUND: "Qaytarish",
  PAYOUT: "Pul yechish",
  ADJUSTMENT: "Tuzatish",
};

export default function DriverWalletPage() {
  const [wallet, setWallet] = useState<WalletRead | null>(null);
  const [earnings, setEarnings] = useState<DriverEarnings | null>(null);
  const [transactions, setTransactions] = useState<FinancialTransactionRead[]>(
    [],
  );
  const [payouts, setPayouts] = useState<PayoutRead[]>([]);
  const [loading, setLoading] = useState(true);
  const [amount, setAmount] = useState("");
  const [destination, setDestination] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    Promise.all([
      apiFetch<WalletRead>("/driver/wallet"),
      apiFetch<DriverEarnings>("/driver/earnings"),
      apiFetch<Page<FinancialTransactionRead>>(
        "/driver/transactions?page_size=20",
      ),
      apiFetch<Page<PayoutRead>>("/driver/payouts?page_size=20"),
    ])
      .then(([w, e, t, p]) => {
        setWallet(w);
        setEarnings(e);
        setTransactions(t.items);
        setPayouts(p.items);
      })
      .finally(() => setLoading(false));
  }, []);

  useEffect(load, [load]);

  async function requestPayout(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      await apiFetch("/driver/payouts", {
        method: "POST",
        body: { amount: Number(amount), destination },
      });
      setSuccess("Pul yechish so'rovi yuborildi");
      setAmount("");
      setDestination("");
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik yuz berdi");
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <p className="text-neutral-500">Yuklanmoqda...</p>;
  if (!wallet)
    return <p className="text-red-600">Ma'lumotlarni yuklab bo'lmadi</p>;

  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-xl font-bold">Hamyon</h1>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        <StatCard
          label="Yechish mumkin"
          value={`${CURRENCY.format(wallet.available_balance)} so'm`}
        />
        <StatCard
          label="Kutilmoqda"
          value={`${CURRENCY.format(wallet.pending_balance)} so'm`}
        />
        <StatCard
          label="Jami"
          value={`${CURRENCY.format(wallet.available_balance + wallet.pending_balance)} so'm`}
        />
      </div>

      {earnings && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <StatCard
            label="Bugun"
            value={`${CURRENCY.format(earnings.today_earnings)} so'm`}
          />
          <StatCard
            label="Bu hafta"
            value={`${CURRENCY.format(earnings.weekly_earnings)} so'm`}
          />
          <StatCard
            label="Bu oy"
            value={`${CURRENCY.format(earnings.monthly_earnings)} so'm`}
          />
          <StatCard
            label="Jami daromad"
            value={`${CURRENCY.format(earnings.total_earnings)} so'm`}
          />
        </div>
      )}

      <div className="rounded-lg border bg-white p-4">
        <h2 className="mb-3 font-medium">Pul yechish so'rovi</h2>
        {error && (
          <p className="mb-3 rounded bg-red-50 px-3 py-2 text-sm text-red-700">
            {error}
          </p>
        )}
        {success && (
          <p className="mb-3 rounded bg-green-50 px-3 py-2 text-sm text-green-700">
            {success}
          </p>
        )}
        <form
          onSubmit={requestPayout}
          className="flex flex-col gap-3 sm:flex-row sm:items-end"
        >
          <label className="flex-1 text-sm font-medium">
            Summasi (so'm)
            <input
              type="number"
              min={1}
              required
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              className="mt-1 w-full rounded border px-3 py-2"
              placeholder="Masalan: 200000"
            />
          </label>
          <label className="flex-1 text-sm font-medium">
            Karta / hisob raqami
            <input
              type="text"
              required
              minLength={3}
              value={destination}
              onChange={(e) => setDestination(e.target.value)}
              className="mt-1 w-full rounded border px-3 py-2"
              placeholder="8600 0000 0000 0000"
            />
          </label>
          <button
            type="submit"
            disabled={busy}
            className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white hover:bg-green-800 disabled:opacity-50"
          >
            {busy ? "Yuborilmoqda..." : "So'rov yuborish"}
          </button>
        </form>
      </div>

      <div className="rounded-lg border bg-white p-4">
        <h2 className="mb-3 font-medium">Pul yechish tarixi</h2>
        {payouts.length === 0 && (
          <p className="text-sm text-neutral-500">Hali so'rov yo'q</p>
        )}
        <ul className="flex flex-col gap-2">
          {payouts.map((p) => (
            <li
              key={p.id}
              className="flex items-center justify-between text-sm"
            >
              <div>
                <span className="font-medium">
                  {CURRENCY.format(p.amount)} so'm
                </span>
                <span className="ml-2 text-neutral-500">{p.destination}</span>
                {p.failed_reason && (
                  <span className="ml-2 text-red-600">({p.failed_reason})</span>
                )}
              </div>
              <div className="flex items-center gap-2">
                <span className="text-xs text-neutral-400">
                  {formatDate(p.created_at)}
                </span>
                <span
                  className={`rounded-full px-2 py-0.5 text-xs font-medium ${
                    p.status === "COMPLETED"
                      ? "bg-green-100 text-green-800"
                      : p.status === "FAILED"
                        ? "bg-red-100 text-red-700"
                        : "bg-neutral-100 text-neutral-600"
                  }`}
                >
                  {PAYOUT_STATUS_LABELS[p.status]}
                </span>
              </div>
            </li>
          ))}
        </ul>
      </div>

      <div className="rounded-lg border bg-white p-4">
        <h2 className="mb-3 font-medium">Tranzaksiyalar tarixi</h2>
        {transactions.length === 0 && (
          <p className="text-sm text-neutral-500">Hali tranzaksiya yo'q</p>
        )}
        <ul className="flex flex-col gap-2">
          {transactions.map((t) => (
            <li
              key={t.id}
              className="flex items-center justify-between text-sm"
            >
              <span>{LEDGER_TYPE_LABELS[t.type] ?? t.type}</span>
              <div className="flex items-center gap-2">
                <span className="text-xs text-neutral-400">
                  {formatDate(t.created_at)}
                </span>
                <span className="font-medium">
                  {CURRENCY.format(t.amount)} so'm
                </span>
              </div>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
