"use client";

import { useParams, useRouter } from "next/navigation";
import { useState } from "react";

import { ApiError, apiFetch } from "@/lib/api";
import type { ProductReview } from "@/types/review";

export default function LeaveReviewPage() {
  const { id, itemId } = useParams<{ id: string; itemId: string }>();
  const router = useRouter();
  const [rating, setRating] = useState(5);
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await apiFetch<ProductReview>(`/orders/${id}/items/${itemId}/review`, {
        method: "POST",
        body: { rating, comment: comment.trim() || null },
      });
      router.push(`/buyer/orders/${id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik yuz berdi");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-md">
      <h1 className="mb-4 text-xl font-bold">Mahsulotni baholang</h1>

      {error && (
        <p className="mb-3 rounded bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
        </p>
      )}

      <form
        onSubmit={submit}
        className="flex flex-col gap-4 rounded-lg border bg-white p-4"
      >
        <div>
          <p className="mb-1 text-sm font-medium">Baho</p>
          <div className="flex gap-1 text-3xl">
            {[1, 2, 3, 4, 5].map((n) => (
              <button
                key={n}
                type="button"
                onClick={() => setRating(n)}
                className={n <= rating ? "text-amber-500" : "text-neutral-300"}
              >
                ★
              </button>
            ))}
          </div>
        </div>
        <label className="text-sm font-medium">
          Izoh (ixtiyoriy)
          <textarea
            value={comment}
            onChange={(e) => setComment(e.target.value)}
            rows={4}
            maxLength={2000}
            className="mt-1 w-full rounded border px-3 py-2"
            placeholder="Mahsulot haqida fikringiz..."
          />
        </label>
        <button
          type="submit"
          disabled={busy}
          className="rounded bg-green-700 px-4 py-2 font-medium text-white hover:bg-green-800 disabled:opacity-50"
        >
          {busy ? "Yuborilmoqda..." : "Sharhni yuborish"}
        </button>
      </form>
    </div>
  );
}
