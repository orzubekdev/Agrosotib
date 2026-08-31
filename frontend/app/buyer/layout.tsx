"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";

import { NotificationBell } from "@/components/NotificationBell";
import { clearTokens, isLoggedIn } from "@/lib/auth";

const NAV = [
  { href: "/buyer/dashboard", label: "Dashboard" },
  { href: "/products", label: "Mahsulotlar" },
  { href: "/buyer/profile", label: "Profil" },
  { href: "/buyer/addresses", label: "Manzillar" },
  { href: "/buyer/favorites", label: "Sevimlilar" },
  { href: "/buyer/orders", label: "Buyurtmalar" },
  { href: "/buyer/refunds", label: "Qaytarishlar" },
  { href: "/buyer/analytics", label: "Statistika" },
  { href: "/cart", label: "Savat" },
  { href: "/messages", label: "Xabarlar" },
  { href: "/support", label: "Yordam" },
  { href: "/settings/notifications", label: "Sozlamalar" },
];

export default function BuyerLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (!isLoggedIn()) {
      router.replace("/login");
    }
  }, [router]);

  function logout() {
    clearTokens();
    router.replace("/login");
  }

  return (
    <div className="min-h-screen bg-neutral-50">
      <header className="border-b bg-white">
        <div className="mx-auto flex max-w-4xl items-center justify-between px-4 py-3">
          <span className="font-bold text-green-800">Agrosotib · Xaridor</span>
          <nav className="flex flex-wrap gap-1">
            {NAV.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                className={`rounded px-3 py-1.5 text-sm font-medium ${
                  pathname === item.href
                    ? "bg-green-100 text-green-800"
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
