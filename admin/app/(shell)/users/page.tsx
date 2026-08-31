"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Pagination } from "@/components/Pagination";
import { apiFetch } from "@/lib/api";
import {
  ROLE_LABELS,
  USER_ACCOUNT_STATUS_LABELS,
  type Page,
  type UserRole,
} from "@/types/common";
import type { AdminUserRead } from "@/types/admin";

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString("uz-UZ");
}

export default function UsersPage() {
  const [result, setResult] = useState<Page<AdminUserRead> | null>(null);
  const [role, setRole] = useState<UserRole | "">("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams({ page: String(page), page_size: "20" });
    if (role) params.set("role", role);
    if (search) params.set("search", search);
    apiFetch<Page<AdminUserRead>>(`/admin/users?${params}`)
      .then(setResult)
      .finally(() => setLoading(false));
  }, [role, search, page]);

  const items = result?.items ?? [];

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-xl font-bold">Foydalanuvchilar</h1>

      <div className="flex flex-wrap gap-2">
        <select
          value={role}
          onChange={(e) => {
            setRole(e.target.value as UserRole | "");
            setPage(1);
          }}
          className="rounded border px-3 py-2 text-sm"
        >
          <option value="">Barcha rollar</option>
          {(Object.keys(ROLE_LABELS) as UserRole[]).map((r) => (
            <option key={r} value={r}>
              {ROLE_LABELS[r]}
            </option>
          ))}
        </select>
        <input
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(1);
          }}
          placeholder="Ism yoki telefon bo'yicha qidirish"
          className="min-w-[240px] flex-1 rounded border px-3 py-2 text-sm"
        />
      </div>

      <div className="overflow-x-auto rounded-lg border bg-white">
        <table className="w-full text-sm">
          <thead className="border-b bg-neutral-50 text-left text-neutral-500">
            <tr>
              <th className="px-4 py-2">Ism</th>
              <th className="px-4 py-2">Telefon</th>
              <th className="px-4 py-2">Rol</th>
              <th className="px-4 py-2">Holat</th>
              <th className="px-4 py-2">Ro'yxatdan o'tgan</th>
            </tr>
          </thead>
          <tbody>
            {loading && (
              <tr>
                <td
                  colSpan={5}
                  className="px-4 py-6 text-center text-neutral-400"
                >
                  Yuklanmoqda...
                </td>
              </tr>
            )}
            {!loading && items.length === 0 && (
              <tr>
                <td
                  colSpan={5}
                  className="px-4 py-6 text-center text-neutral-400"
                >
                  Hech narsa topilmadi
                </td>
              </tr>
            )}
            {items.map((u) => (
              <tr
                key={u.id}
                className="border-b last:border-0 hover:bg-neutral-50"
              >
                <td className="px-4 py-2">
                  <Link
                    href={`/users/${u.id}`}
                    className="text-green-700 hover:underline"
                  >
                    {u.full_name ?? "—"}
                  </Link>
                </td>
                <td className="px-4 py-2">{u.phone}</td>
                <td className="px-4 py-2">
                  {u.role ? ROLE_LABELS[u.role] : "—"}
                </td>
                <td className="px-4 py-2">
                  {USER_ACCOUNT_STATUS_LABELS[u.status]}
                </td>
                <td className="px-4 py-2 text-neutral-500">
                  {formatDate(u.created_at)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {result && (
        <Pagination
          page={result.page}
          pages={result.pages}
          total={result.total}
          onChange={setPage}
        />
      )}
    </div>
  );
}
