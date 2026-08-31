"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { ApiError, apiFetch } from "@/lib/api";
import { isLoggedIn } from "@/lib/auth";
import {
  CRITICAL_NOTIFICATION_TYPES,
  NOTIFICATION_TYPE_LABELS,
  PREFERENCE_TOGGLEABLE_TYPES,
  type NotificationPreferenceRead,
  type NotificationTypePreferenceRead,
} from "@/types/notification";

/** Global channel toggles (Phase 9) + per-type push overrides (Phase 14
 * spec §29-31) on one page. A critical type's row is shown as always-on
 * and its checkbox disabled, matching the backend's own CRITICAL_
 * NOTIFICATION_TYPES guard (never fully silenceable). */
export default function NotificationSettingsPage() {
  const router = useRouter();
  const [prefs, setPrefs] = useState<NotificationPreferenceRead | null>(null);
  const [typePrefs, setTypePrefs] = useState<
    Record<string, NotificationTypePreferenceRead>
  >({});
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!isLoggedIn()) router.replace("/login");
  }, [router]);

  function load() {
    apiFetch<NotificationPreferenceRead>("/notification-preferences").then(
      setPrefs,
    );
    apiFetch<NotificationTypePreferenceRead[]>(
      "/notification-preferences/types",
    ).then((rows) => {
      const map: Record<string, NotificationTypePreferenceRead> = {};
      for (const row of rows) map[row.notification_type] = row;
      setTypePrefs(map);
    });
  }

  useEffect(load, []);

  async function updateGlobal(
    field: keyof NotificationPreferenceRead,
    value: boolean,
  ) {
    if (!prefs) return;
    setSaving(true);
    setError(null);
    try {
      const updated = await apiFetch<NotificationPreferenceRead>(
        "/notification-preferences",
        {
          method: "PUT",
          body: { [field]: value },
        },
      );
      setPrefs(updated);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik");
    } finally {
      setSaving(false);
    }
  }

  async function updateType(type: string, pushEnabled: boolean) {
    setSaving(true);
    setError(null);
    try {
      const updated = await apiFetch<NotificationTypePreferenceRead>(
        `/notification-preferences/types/${type}`,
        { method: "PUT", body: { push_enabled: pushEnabled } },
      );
      setTypePrefs((prev) => ({ ...prev, [type]: updated }));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik");
    } finally {
      setSaving(false);
    }
  }

  if (!prefs)
    return (
      <p className="mx-auto max-w-2xl px-4 py-6 text-neutral-500">
        Yuklanmoqda...
      </p>
    );

  return (
    <div className="mx-auto max-w-2xl px-4 py-6">
      <div className="mb-4 flex items-center justify-between">
        <h1 className="text-xl font-bold">Bildirishnoma sozlamalari</h1>
        <div className="flex gap-3 text-sm">
          <Link
            href="/settings/security"
            className="text-green-700 hover:underline"
          >
            Xavfsizlik
          </Link>
          <Link
            href="/notifications"
            className="text-green-700 hover:underline"
          >
            Bildirishnomalar
          </Link>
        </div>
      </div>

      {error && (
        <p className="mb-3 rounded bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
        </p>
      )}

      <div className="mb-6 rounded-lg border bg-white p-4">
        <p className="mb-3 font-medium">Umumiy kanallar</p>
        <div className="flex flex-col gap-2 text-sm">
          {(
            [
              ["in_app", "Ilova ichida"],
              ["push", "Push bildirishnoma"],
              ["email", "Email"],
              ["sms", "SMS"],
            ] as const
          ).map(([field, label]) => (
            <label key={field} className="flex items-center justify-between">
              <span>{label}</span>
              <input
                type="checkbox"
                checked={prefs[field]}
                disabled={saving}
                onChange={(e) => updateGlobal(field, e.target.checked)}
                className="h-4 w-4"
              />
            </label>
          ))}
        </div>
      </div>

      <div className="rounded-lg border bg-white p-4">
        <p className="mb-1 font-medium">
          Turlar bo&apos;yicha push bildirishnomalar
        </p>
        <p className="mb-3 text-xs text-neutral-500">
          Belgilanmagan turlar yuqoridagi umumiy sozlamaga amal qiladi.
        </p>
        <div className="flex flex-col gap-2 text-sm">
          {PREFERENCE_TOGGLEABLE_TYPES.map((type) => {
            const critical = CRITICAL_NOTIFICATION_TYPES.includes(type);
            const override = typePrefs[type]?.push_enabled;
            const checked = critical ? true : (override ?? prefs.push);
            return (
              <label key={type} className="flex items-center justify-between">
                <span>
                  {NOTIFICATION_TYPE_LABELS[type] ?? type}
                  {critical && (
                    <span className="ml-1 text-xs text-neutral-400">
                      (majburiy)
                    </span>
                  )}
                </span>
                <input
                  type="checkbox"
                  checked={checked}
                  disabled={saving || critical}
                  onChange={(e) => updateType(type, e.target.checked)}
                  className="h-4 w-4"
                />
              </label>
            );
          })}
        </div>
      </div>
    </div>
  );
}
