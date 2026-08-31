"use client";

import { useState } from "react";

/** Dangerous-action confirmation (spec §65) — a modal asking "...tasdiqlaysizmi?"
 * and, when `requireReason` is set, a mandatory reason field before the action
 * fires. Used for suspend/block/reject/cancel-style buttons across the panel. */
export function ConfirmButton({
  label,
  confirmText,
  requireReason = false,
  variant = "danger",
  onConfirm,
  disabled,
}: {
  label: string;
  confirmText: string;
  requireReason?: boolean;
  variant?: "danger" | "default";
  onConfirm: (reason: string) => void | Promise<void>;
  disabled?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);

  async function handleConfirm() {
    setBusy(true);
    try {
      await onConfirm(reason);
      setOpen(false);
      setReason("");
    } finally {
      setBusy(false);
    }
  }

  const colorClass =
    variant === "danger"
      ? "border-red-300 text-red-600 hover:bg-red-50"
      : "border-neutral-300 text-neutral-700 hover:bg-neutral-50";

  return (
    <>
      <button
        type="button"
        disabled={disabled}
        onClick={() => setOpen(true)}
        className={`rounded border px-3 py-1.5 text-sm font-medium disabled:opacity-50 ${colorClass}`}
      >
        {label}
      </button>
      {open && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-sm rounded-lg bg-white p-5 shadow-lg">
            <p className="font-medium text-neutral-900">{confirmText}</p>
            {requireReason && (
              <textarea
                autoFocus
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="Sabab (majburiy)"
                className="mt-3 w-full rounded border px-3 py-2 text-sm"
                rows={3}
              />
            )}
            <div className="mt-4 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setOpen(false)}
                className="rounded border px-3 py-1.5 text-sm font-medium hover:bg-neutral-50"
              >
                Bekor qilish
              </button>
              <button
                type="button"
                disabled={busy || (requireReason && reason.trim() === "")}
                onClick={handleConfirm}
                className="rounded bg-red-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-50"
              >
                {busy ? "Yuborilmoqda..." : "Tasdiqlash"}
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
