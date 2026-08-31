"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Pagination } from "@/components/Pagination";
import { apiFetch } from "@/lib/api";
import type { Page } from "@/types/common";
import {
  ORDER_STATUS_LABELS,
  type AdminOrderListItem,
  type OrderStatus,
} from "@/types/orders";

export default function OrdersPage() {
  const [result, setResult] = useState<Page<AdminOrderListItem> | null>(null);
  const [status, setStatus] = useState<OrderStatus | "">("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);

  useEffect(() => {
    const params = new URLSearchParams({ page: String(page), page_size: "20" });
    if (status) params.set("status", status);
    if (search) params.set("search", search);
    apiFetch<Page<AdminOrderListItem>>(`/admin/orders?${params}`).then(
      setResult,
    );
  }, [status, search, page]);

  const items = result?.items ?? [];

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-xl font-bold">Buyurtmalar</h1>

      <div className="flex flex-wrap gap-2">
        <select
          value={status}
          onChange={(e) => {
            setStatus(e.target.value as OrderStatus | "");
            setPage(1);
          }}
          className="rounded border px-3 py-2 text-sm"
        >
          <option value="">Barcha holatlar</option>
          {(Object.keys(ORDER_STATUS_LABELS) as OrderStatus[]).map((s) => (
            <option key={s} value={s}>
              {ORDER_STATUS_LABELS[s]}
            </option>
          ))}
        </select>
        <input
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(1);
          }}
          placeholder="Buyurtma raqami bo'yicha qidirish"
          className="min-w-[240px] flex-1 rounded border px-3 py-2 text-sm"
        />
      </div>

      <div className="overflow-x-auto rounded-lg border bg-white">
        <table className="w-full text-sm">
          <thead className="border-b bg-neutral-50 text-left text-neutral-500">
            <tr>
              <th className="px-4 py-2">Raqam</th>
              <th className="px-4 py-2">Xaridor</th>
              <th className="px-4 py-2">Fermer</th>
              <th className="px-4 py-2">Summa</th>
              <th className="px-4 py-2">Holat</th>
              <th className="px-4 py-2">Sana</th>
            </tr>
          </thead>
          <tbody>
            {items.map((o) => (
              <tr
                key={o.id}
                className="border-b last:border-0 hover:bg-neutral-50"
              >
                <td className="px-4 py-2">
                  <Link
                    href={`/orders/${o.id}`}
                    className="font-medium text-green-700 hover:underline"
                  >
                    {o.order_number}
                  </Link>
                </td>
                <td className="px-4 py-2">{o.buyer_company_name}</td>
                <td className="px-4 py-2">{o.farmer_business_name}</td>
                <td className="px-4 py-2">
                  {o.total_amount.toLocaleString()} {o.currency}
                </td>
                <td className="px-4 py-2">
                  <span className="rounded-full bg-neutral-100 px-2 py-0.5 text-xs">
                    {ORDER_STATUS_LABELS[o.status]}
                  </span>
                </td>
                <td className="px-4 py-2 text-neutral-500">
                  {new Date(o.created_at).toLocaleDateString("uz-UZ")}
                </td>
              </tr>
            ))}
            {items.length === 0 && (
              <tr>
                <td
                  colSpan={6}
                  className="px-4 py-6 text-center text-neutral-400"
                >
                  Hech narsa topilmadi
                </td>
              </tr>
            )}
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
