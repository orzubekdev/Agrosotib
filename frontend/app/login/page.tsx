"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { ApiError, apiFetch } from "@/lib/api";
import { setTokens } from "@/lib/auth";
import { isDriverLogisticsEnabled } from "@/lib/featureFlags";
import type { TokenResponse, UserRole } from "@/types/auth";
import { BUSINESS_TYPE_LABELS } from "@/types/buyer";
import type { BusinessType } from "@/types/buyer";

type Step = "phone" | "otp" | "role";
// SELLER is the only farmer-equivalent value selectable/submitted from this
// form (Phase 23: backend's SELECTABLE_ROLES no longer accepts FARMER for
// new signups). The dashboard route itself is still /farmer/dashboard — the
// frontend route tree wasn't renamed in this phase, only the domain role.
type Role = "SELLER" | "BUYER" | "DRIVER";

const BUSINESS_TYPES = Object.keys(BUSINESS_TYPE_LABELS) as BusinessType[];

function dashboardPathForRole(role: UserRole | null): string {
  if (role === "SELLER" || role === "FARMER") return "/farmer/dashboard";
  if (role === "BUYER") return "/buyer/dashboard";
  if (role === "DRIVER") return "/driver/dashboard";
  return "/";
}

export default function LoginPage() {
  const router = useRouter();
  const [step, setStep] = useState<Step>("phone");
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [role, setRole] = useState<Role>("SELLER");
  const [businessName, setBusinessName] = useState("");
  const [businessType, setBusinessType] = useState<BusinessType>("RESTAURANT");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function sendOtp(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await apiFetch("/auth/send-otp", { method: "POST", body: { phone }, auth: false });
      setStep("otp");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik yuz berdi");
    } finally {
      setBusy(false);
    }
  }

  async function verifyOtp(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const result = await apiFetch<TokenResponse>("/auth/verify-otp", {
        method: "POST",
        body: { phone, code },
        auth: false,
      });
      setTokens(result.access_token, result.refresh_token);

      if (result.user.role === null) {
        setStep("role");
      } else {
        router.push(dashboardPathForRole(result.user.role));
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik yuz berdi");
    } finally {
      setBusy(false);
    }
  }

  async function selectRole(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const body: Record<string, unknown> = { role };
      if (role === "SELLER") body.business_name = businessName;
      if (role === "BUYER") {
        body.company_name = businessName;
        body.business_type = businessType;
      }
      await apiFetch("/auth/select-role", { method: "POST", body });
      router.push(dashboardPathForRole(role));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik yuz berdi");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-sm flex-col justify-center gap-6 px-4">
      <div>
        <h1 className="text-2xl font-bold">Optom.uz</h1>
        <p className="text-neutral-500">Telefon raqamingiz orqali kiring</p>
      </div>

      {error && <p className="rounded bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}

      {step === "phone" && (
        <form onSubmit={sendOtp} className="flex flex-col gap-3">
          <label className="text-sm font-medium">
            Telefon raqam
            <input
              className="mt-1 w-full rounded border px-3 py-2"
              type="tel"
              placeholder="+998901234567"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              required
            />
          </label>
          <button
            type="submit"
            disabled={busy}
            className="rounded bg-blue-700 px-4 py-2 font-medium text-white disabled:opacity-50"
          >
            {busy ? "Yuborilmoqda..." : "OTP olish"}
          </button>
        </form>
      )}

      {step === "otp" && (
        <form onSubmit={verifyOtp} className="flex flex-col gap-3">
          <p className="text-sm text-neutral-500">
            {phone} raqamiga yuborilgan 6 xonali kodni kiriting
          </p>
          <input
            className="mt-1 w-full rounded border px-3 py-2 text-center text-2xl tracking-widest"
            inputMode="numeric"
            maxLength={6}
            value={code}
            onChange={(e) => setCode(e.target.value)}
            required
          />
          <button
            type="submit"
            disabled={busy}
            className="rounded bg-blue-700 px-4 py-2 font-medium text-white disabled:opacity-50"
          >
            {busy ? "Tekshirilmoqda..." : "Tasdiqlash"}
          </button>
        </form>
      )}

      {step === "role" && (
        <form onSubmit={selectRole} className="flex flex-col gap-3">
          <p className="text-sm text-neutral-500">Siz kim sifatida ro'yxatdan o'tmoqchisiz?</p>
          <div className="flex gap-2">
            {(
              isDriverLogisticsEnabled()
                ? (["SELLER", "BUYER", "DRIVER"] as Role[])
                : (["SELLER", "BUYER"] as Role[])
            ).map((r) => (
              <button
                type="button"
                key={r}
                onClick={() => setRole(r)}
                className={`flex-1 rounded border px-3 py-2 text-sm font-medium ${
                  role === r ? "border-blue-700 bg-blue-50 text-blue-800" : "border-neutral-300"
                }`}
              >
                {r === "SELLER" ? "Sotuvchi" : r === "BUYER" ? "Xaridor" : "Haydovchi"}
              </button>
            ))}
          </div>
          {(role === "SELLER" || role === "BUYER") && (
            <label className="text-sm font-medium">
              {role === "SELLER" ? "Biznes nomi" : "Kompaniya nomi"}
              <input
                className="mt-1 w-full rounded border px-3 py-2"
                value={businessName}
                onChange={(e) => setBusinessName(e.target.value)}
                required
                minLength={2}
              />
            </label>
          )}
          {role === "BUYER" && (
            <label className="text-sm font-medium">
              Biznes turi
              <select
                className="mt-1 w-full rounded border px-3 py-2"
                value={businessType}
                onChange={(e) => setBusinessType(e.target.value as BusinessType)}
              >
                {BUSINESS_TYPES.map((type) => (
                  <option key={type} value={type}>
                    {BUSINESS_TYPE_LABELS[type]}
                  </option>
                ))}
              </select>
            </label>
          )}
          <button
            type="submit"
            disabled={busy}
            className="rounded bg-blue-700 px-4 py-2 font-medium text-white disabled:opacity-50"
          >
            {busy ? "Saqlanmoqda..." : "Davom etish"}
          </button>
        </form>
      )}
    </main>
  );
}
