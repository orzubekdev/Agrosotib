"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";

import { clearTokens } from "@/lib/auth";

const NAV = [
  { href: "/dashboard", label: "Dashboard" },
  { href: "/users", label: "Users" },
  { href: "/farmers", label: "Farmers" },
  { href: "/drivers", label: "Drivers" },
  { href: "/products", label: "Products" },
  { href: "/categories", label: "Categories" },
  { href: "/orders", label: "Orders" },
  { href: "/deliveries", label: "Deliveries" },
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
        <span className="text-lg font-bold text-green-800">
          Agrosotib Admin
        </span>
      </div>
      <nav className="flex-1 space-y-0.5 overflow-y-auto px-2 py-3">
        {NAV.map((item) => {
          const active =
            pathname === item.href || pathname.startsWith(`${item.href}/`);
          return (
            <Link
              key={item.href}
              href={item.href}
              className={`block rounded px-3 py-2 text-sm font-medium ${
                active
                  ? "bg-green-100 text-green-800"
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
