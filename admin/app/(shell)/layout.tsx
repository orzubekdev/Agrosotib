"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";

import { Sidebar } from "@/components/Sidebar";
import { apiFetch } from "@/lib/api";
import { isLoggedIn } from "@/lib/auth";
import {
  ADMIN_ROLE_LABELS,
  type AdminMeResponse,
  type SearchResult,
} from "@/types/admin";

export default function ShellLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const router = useRouter();
  const [me, setMe] = useState<AdminMeResponse | null>(null);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResult | null>(null);
  const [open, setOpen] = useState(false);
  const boxRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!isLoggedIn()) {
      router.replace("/login");
      return;
    }
    apiFetch<AdminMeResponse>("/admin/auth/me")
      .then(setMe)
      .catch(() => router.replace("/login"));
  }, [router]);

  useEffect(() => {
    if (query.trim().length < 2) {
      setResults(null);
      return;
    }
    const timer = setTimeout(() => {
      apiFetch<SearchResult>(`/admin/search?q=${encodeURIComponent(query)}`)
        .then((r) => {
          setResults(r);
          setOpen(true);
        })
        .catch(() => setResults(null));
    }, 300);
    return () => clearTimeout(timer);
  }, [query]);

  useEffect(() => {
    function onClickOutside(e: MouseEvent) {
      if (boxRef.current && !boxRef.current.contains(e.target as Node))
        setOpen(false);
    }
    document.addEventListener("mousedown", onClickOutside);
    return () => document.removeEventListener("mousedown", onClickOutside);
  }, []);

  function go(path: string) {
    setOpen(false);
    setQuery("");
    router.push(path);
  }

  return (
    <div className="flex min-h-screen bg-neutral-50">
      <Sidebar />
      <div className="flex flex-1 flex-col">
        <header className="flex items-center justify-between border-b bg-white px-6 py-3">
          <div ref={boxRef} className="relative w-80">
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onFocus={() => results && setOpen(true)}
              placeholder="Qidiruv: foydalanuvchi, buyurtma, mahsulot..."
              className="w-full rounded border px-3 py-1.5 text-sm"
            />
            {open && results && (
              <div className="absolute z-40 mt-1 max-h-96 w-full overflow-y-auto rounded-lg border bg-white p-2 shadow-lg">
                {results.users.length > 0 && (
                  <SearchGroup title="Foydalanuvchilar">
                    {results.users.map((u) => (
                      <SearchRow
                        key={u.id}
                        label={`${u.full_name ?? u.phone} (${u.role ?? "—"})`}
                        onClick={() => go(`/users/${u.id}`)}
                      />
                    ))}
                  </SearchGroup>
                )}
                {results.orders.length > 0 && (
                  <SearchGroup title="Buyurtmalar">
                    {results.orders.map((o) => (
                      <SearchRow
                        key={o.id}
                        label={`${o.order_number} (${o.status})`}
                        onClick={() => go(`/orders/${o.id}`)}
                      />
                    ))}
                  </SearchGroup>
                )}
                {results.products.length > 0 && (
                  <SearchGroup title="Mahsulotlar">
                    {results.products.map((p) => (
                      <SearchRow
                        key={p.id}
                        label={p.name}
                        onClick={() => go(`/products`)}
                      />
                    ))}
                  </SearchGroup>
                )}
                {results.farmers.length > 0 && (
                  <SearchGroup title="Sotuvchilar">
                    {results.farmers.map((f) => (
                      <SearchRow
                        key={f.id}
                        label={f.business_name}
                        onClick={() => go(`/farmers`)}
                      />
                    ))}
                  </SearchGroup>
                )}
                {results.drivers.length > 0 && (
                  <SearchGroup title="Haydovchilar">
                    {results.drivers.map((d) => (
                      <SearchRow
                        key={d.id}
                        label={`${d.full_name ?? d.phone}`}
                        onClick={() => go(`/drivers`)}
                      />
                    ))}
                  </SearchGroup>
                )}
                {results.payments.length > 0 && (
                  <SearchGroup title="To'lovlar">
                    {results.payments.map((p) => (
                      <SearchRow
                        key={p.id}
                        label={`${p.provider_transaction_id ?? p.id.slice(0, 8)} (${p.status})`}
                        onClick={() => go(`/payments`)}
                      />
                    ))}
                  </SearchGroup>
                )}
                {Object.values(results).every((arr) => arr.length === 0) && (
                  <p className="px-2 py-1 text-sm text-neutral-400">
                    Hech narsa topilmadi
                  </p>
                )}
              </div>
            )}
          </div>
          {me && (
            <span className="text-sm text-neutral-600">
              {me.full_name ?? me.email ?? "Admin"}
              {me.role && (
                <span className="ml-2 rounded-full bg-neutral-100 px-2 py-0.5 text-xs font-medium">
                  {ADMIN_ROLE_LABELS[me.role]}
                </span>
              )}
              {me.is_legacy && (
                <span className="ml-2 rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800">
                  legacy
                </span>
              )}
            </span>
          )}
        </header>
        <main className="flex-1 overflow-y-auto p-6">{children}</main>
      </div>
    </div>
  );
}

function SearchGroup({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <div className="mb-1">
      <p className="px-2 py-1 text-xs font-semibold text-neutral-400">
        {title}
      </p>
      {children}
    </div>
  );
}

function SearchRow({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button
      onClick={onClick}
      className="block w-full rounded px-2 py-1.5 text-left text-sm hover:bg-neutral-50"
    >
      {label}
    </button>
  );
}
