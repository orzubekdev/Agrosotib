"use client";

import { useEffect, useState } from "react";

import { ConfirmButton } from "@/components/ConfirmButton";
import { apiFetch } from "@/lib/api";
import type { FeatureFlagRead, PlatformSettingRead } from "@/types/settings";

export default function SettingsPage() {
  const [settings, setSettings] = useState<PlatformSettingRead[]>([]);
  const [flags, setFlags] = useState<FeatureFlagRead[]>([]);
  const [drafts, setDrafts] = useState<Record<string, string>>({});

  function loadSettings() {
    apiFetch<PlatformSettingRead[]>("/admin/settings").then((data) => {
      setSettings(data);
      setDrafts(Object.fromEntries(data.map((s) => [s.key, s.value])));
    });
  }

  function loadFlags() {
    apiFetch<FeatureFlagRead[]>("/admin/settings/flags").then(setFlags);
  }

  useEffect(loadSettings, []);
  useEffect(loadFlags, []);

  async function saveSetting(key: string) {
    await apiFetch(`/admin/settings/${key}`, {
      method: "PATCH",
      body: { value: drafts[key] },
    });
    loadSettings();
  }

  async function toggleFlag(key: string, is_enabled: boolean) {
    await apiFetch(`/admin/settings/flags/${key}`, {
      method: "PATCH",
      body: { is_enabled },
    });
    loadFlags();
  }

  const maintenance = flags.find((f) => f.key === "MAINTENANCE_MODE");

  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-xl font-bold">Sozlamalar</h1>

      {maintenance && (
        <div
          className={`rounded-lg border p-4 ${
            maintenance.is_enabled ? "border-red-300 bg-red-50" : "bg-white"
          }`}
        >
          <div className="flex items-center justify-between">
            <div>
              <p className="font-semibold">Texnik xizmat rejimi</p>
              <p className="text-sm text-neutral-500">
                Yoqilganda barcha foydalanuvchilar uchun API 503 qaytaradi
                (admin panelidan tashqari).
              </p>
            </div>
            <ConfirmButton
              label={maintenance.is_enabled ? "O'chirish" : "Yoqish"}
              confirmText={
                maintenance.is_enabled
                  ? "Texnik xizmat rejimini o'chirasizmi?"
                  : "Texnik xizmat rejimini yoqasizmi? Bu barcha foydalanuvchilarga ta'sir qiladi."
              }
              variant={maintenance.is_enabled ? "default" : "danger"}
              onConfirm={() =>
                toggleFlag(maintenance.key, !maintenance.is_enabled)
              }
            />
          </div>
        </div>
      )}

      <div className="rounded-lg border bg-white p-4">
        <h2 className="mb-3 font-semibold">Platforma sozlamalari</h2>
        <div className="flex flex-col gap-3">
          {settings.map((s) => (
            <div key={s.key} className="flex flex-wrap items-center gap-2">
              <div className="w-56">
                <p className="text-sm font-medium">{s.key}</p>
                {s.description && (
                  <p className="text-xs text-neutral-500">{s.description}</p>
                )}
              </div>
              <input
                value={drafts[s.key] ?? ""}
                onChange={(e) =>
                  setDrafts((prev) => ({ ...prev, [s.key]: e.target.value }))
                }
                className="rounded border px-3 py-1.5 text-sm"
              />
              <button
                onClick={() => saveSetting(s.key)}
                disabled={drafts[s.key] === s.value}
                className="rounded border px-3 py-1.5 text-sm font-medium hover:bg-neutral-50 disabled:opacity-40"
              >
                Saqlash
              </button>
            </div>
          ))}
          {settings.length === 0 && (
            <p className="text-neutral-400">Sozlamalar yo'q</p>
          )}
        </div>
      </div>

      <div className="rounded-lg border bg-white p-4">
        <h2 className="mb-3 font-semibold">Feature flags</h2>
        <div className="flex flex-col gap-2">
          {flags
            .filter((f) => f.key !== "MAINTENANCE_MODE")
            .map((f) => (
              <div
                key={f.key}
                className="flex items-center justify-between border-b py-2 last:border-0"
              >
                <div>
                  <p className="text-sm font-medium">{f.name}</p>
                  {f.description && (
                    <p className="text-xs text-neutral-500">{f.description}</p>
                  )}
                </div>
                <button
                  onClick={() => toggleFlag(f.key, !f.is_enabled)}
                  className={`rounded-full px-3 py-1 text-xs font-medium ${
                    f.is_enabled
                      ? "bg-green-100 text-green-800"
                      : "bg-neutral-100 text-neutral-500"
                  }`}
                >
                  {f.is_enabled ? "Yoqilgan" : "O'chirilgan"}
                </button>
              </div>
            ))}
          {flags.length === 0 && (
            <p className="text-neutral-400">Flaglar yo'q</p>
          )}
        </div>
      </div>
    </div>
  );
}
