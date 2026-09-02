"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";

import { clearTokens } from "@/lib/auth";
import { isDriverLogisticsEnabled } from "@/lib/featureFlags";

const NAV = [
  { href: "/dashboard", label: "Dashboard" },
  { href: "/users", label: "Users" },
  { href: "/farmers", label: "Sellers" },
  // Phase 25 — hidden while driver/logistics is off; pages/routes stay in
  // the codebase for when it's re-enabled (docs/PHASE_25_DRIVER_DORMANCY.md).
  { href: "/drivers", label: "Drivers", driverOnly: true },
  { href: "/products", label: "Products" },
  { href: "/categories", label: "Categories" },
  { href: "/orders", label: "Orders" },
  { href: "/deliveries", label: "Deliveries", driverOnly: true },
  { href: "/payments", label: "Payments" },
  { href: "/refunds", label: "Refunds" },
  { href: "/payouts", label: "Payouts" },
  { href: "/analytics", label: "Analytics" },
  { href: "/alerts", label: "Alerts" },
  { href: "/reports", label: "Reports" },
  { href: "/support", label: "Support" },
  { href: "/complaints", label: "Complaints" },
  { href: "/announcements", label: "Announcements" },
  { href: "/system", label: "System" },
  { href: "/settings", label: "Settings" },
  { href: "/audit", label: "Audit Log" },
];

export function Sidebar() {
  const pathname = usePathname();
  const router = useRouter();

  function logout() {
    clearTokens();
    router.replace("/login");
  }

  return (
    <aside className="flex h-screen w-56 shrink-0 flex-col border-r bg-white">
      <div className="border-b px-4 py-4">
        <span className="text-lg font-bold text-blue-800">
          Optom.uz Admin
        </span>
      </div>
      <nav className="flex-1 space-y-0.5 overflow-y-auto px-2 py-3">
        {NAV.filter((item) => !item.driverOnly || isDriverLogisticsEnabled()).map((item) => {
          const active =
            pathname === item.href || pathname.startsWith(`${item.href}/`);
          return (
            <Link
              key={item.href}
              href={item.href}
              className={`block rounded px-3 py-2 text-sm font-medium ${
                active
                  ? "bg-blue-100 text-blue-800"
                  : "text-neutral-600 hover:bg-neutral-100"
              }`}
            >
              {item.label}
            </Link>
          );
        })}
      </nav>
      <div className="border-t p-2">
        <button
          onClick={logout}
          className="w-full rounded px-3 py-2 text-left text-sm font-medium text-neutral-500 hover:bg-neutral-100"
        >
          Chiqish
        </button>
      </div>
    </aside>
  );
}
