"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";

import { NotificationBell } from "@/components/NotificationBell";
import { clearTokens, isLoggedIn } from "@/lib/auth";
import { isDriverLogisticsEnabled } from "@/lib/featureFlags";

const NAV = [
  { href: "/driver/dashboard", label: "Dashboard" },
  { href: "/driver/offers", label: "Takliflar" },
  { href: "/driver/deliveries", label: "Yetkazishlar" },
  { href: "/driver/vehicles", label: "Transport" },
  { href: "/driver/earnings", label: "Daromad" },
  { href: "/driver/analytics", label: "Statistika" },
  { href: "/driver/wallet", label: "Hamyon" },
  { href: "/driver/profile", label: "Profil" },
  { href: "/messages", label: "Xabarlar" },
  { href: "/support", label: "Yordam" },
  { href: "/settings/notifications", label: "Sozlamalar" },
];

export default function DriverLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const router = useRouter();
  const pathname = usePathname();
  const driverLogisticsEnabled = isDriverLogisticsEnabled();

  useEffect(() => {
    // Phase 25: the driver app isn't part of the public Optom.uz launch —
    // this UI-side redirect is a convenience for anyone with an old
    // driver-role session; the backend rejects every /driver/* API call
    // regardless (see docs/PHASE_25_DRIVER_DORMANCY.md).
    if (!driverLogisticsEnabled) {
      router.replace("/");
      return;
    }
    if (!isLoggedIn()) {
      router.replace("/login");
    }
  }, [router, driverLogisticsEnabled]);

  function logout() {
    clearTokens();
    router.replace("/login");
  }

  if (!driverLogisticsEnabled) return null;

  return (
    <div className="min-h-screen bg-neutral-50">
      <header className="border-b bg-white">
        <div className="mx-auto flex max-w-4xl items-center justify-between px-4 py-3">
          <span className="font-bold text-blue-800">
            Optom.uz · Haydovchi
          </span>
          <nav className="flex flex-wrap gap-1">
            {NAV.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                className={`rounded px-3 py-1.5 text-sm font-medium ${
                  pathname === item.href
                    ? "bg-blue-100 text-blue-800"
                    : "text-neutral-600 hover:bg-neutral-100"
                }`}
              >
                {item.label}
              </Link>
            ))}
            <NotificationBell />
            <button
              onClick={logout}
              className="rounded px-3 py-1.5 text-sm font-medium text-neutral-500 hover:bg-neutral-100"
            >
              Chiqish
            </button>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-4xl px-4 py-6">{children}</main>
    </div>
  );
}
