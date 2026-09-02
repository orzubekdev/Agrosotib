"use client";

import { useEffect, useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { StatCard } from "@/components/StatCard";
import { isDriverLogisticsEnabled } from "@/lib/featureFlags";
import { apiFetch } from "@/lib/api";
import type {
  DriverAnalytics,
  DriverLeaderboardItem,
  FarmerAnalytics,
  FunnelAnalytics,
  LogisticsAnalytics,
  MonthlyCohort,
  OverviewAnalytics,
  ProductAnalytics,
  RegionAnalyticsItem,
  RetentionCohort,
  SalesAnalytics,
  UserAnalytics,
} from "@/types/analytics";

type Tab =
  | "overview"
  | "sales"
  | "users"
  | "drivers"
  | "farmers"
  | "products"
  | "logistics"
  | "funnel"
  | "retention"
  | "regions"
  | "leaderboard"
  | "cohort";

const TABS: { key: Tab; label: string; driverOnly?: boolean }[] = [
  { key: "overview", label: "Umumiy ko'rinish" },
  { key: "sales", label: "Savdo" },
  { key: "users", label: "Foydalanuvchilar" },
  { key: "drivers", label: "Haydovchilar", driverOnly: true },
  { key: "farmers", label: "Sotuvchilar" },
  { key: "products", label: "Mahsulotlar" },
  { key: "logistics", label: "Logistika", driverOnly: true },
  { key: "regions", label: "Hududlar" },
  { key: "leaderboard", label: "Reyting", driverOnly: true },
  { key: "funnel", label: "Voronka" },
  { key: "retention", label: "Ushlab qolish" },
  { key: "cohort", label: "Oylik kohort" },
];

function ComparisonCard({
  label,
  comparison,
  unit,
}: {
  label: string;
  comparison: { current: number; previous: number; change_percent: number | null };
  unit?: string;
}) {
  const positive = (comparison.change_percent ?? 0) >= 0;
  return (
    <div className="rounded-lg border bg-white p-4">
      <p className="text-sm text-neutral-500">{label}</p>
      <p className="mt-1 text-2xl font-bold text-neutral-900">
        {comparison.current.toLocaleString()} {unit}
      </p>
      {comparison.change_percent !== null && (
        <p
          className={`mt-1 text-sm font-medium ${positive ? "text-green-700" : "text-red-600"}`}
        >
          {positive ? "+" : ""}
          {comparison.change_percent.toFixed(1)}% oldingi davrga nisbatan
        </p>
      )}
    </div>
  );
}

function pct(v: number | null): string {
  return v === null ? "—" : `${(v * 100).toFixed(1)}%`;
}

export default function AnalyticsPage() {
  const [tab, setTab] = useState<Tab>("sales");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [cohortDate, setCohortDate] = useState(
    new Date().toISOString().slice(0, 10),
  );

  const [sales, setSales] = useState<SalesAnalytics | null>(null);
  const [users, setUsers] = useState<UserAnalytics | null>(null);
  const [drivers, setDrivers] = useState<DriverAnalytics | null>(null);
  const [farmers, setFarmers] = useState<FarmerAnalytics | null>(null);
  const [products, setProducts] = useState<ProductAnalytics | null>(null);
  const [logistics, setLogistics] = useState<LogisticsAnalytics | null>(null);
  const [funnel, setFunnel] = useState<FunnelAnalytics | null>(null);
  const [retention, setRetention] = useState<RetentionCohort | null>(null);
  const [overview, setOverview] = useState<OverviewAnalytics | null>(null);
  const [regions, setRegions] = useState<RegionAnalyticsItem[]>([]);
  const [leaderboard, setLeaderboard] = useState<DriverLeaderboardItem[]>([]);
  const [cohortMonth, setCohortMonth] = useState(
    new Date().toISOString().slice(0, 7) + "-01",
  );
  const [cohort, setCohort] = useState<MonthlyCohort | null>(null);

  function range() {
    const params = new URLSearchParams();
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);
    return params.toString();
  }

  useEffect(() => {
    const qs = range();
    if (tab === "overview")
      apiFetch<OverviewAnalytics>(`/admin/analytics/overview?${qs}`).then(
        setOverview,
      );
    if (tab === "regions")
      apiFetch<RegionAnalyticsItem[]>(`/admin/analytics/regions?${qs}`).then(
        setRegions,
      );
    if (tab === "leaderboard")
      apiFetch<DriverLeaderboardItem[]>(
        `/admin/analytics/leaderboard/drivers?${qs}`,
      ).then(setLeaderboard);
    if (tab === "cohort")
      apiFetch<MonthlyCohort>(
        `/admin/analytics/cohort/monthly?cohort_month=${cohortMonth}&months=4`,
      ).then(setCohort);
    if (tab === "sales")
      apiFetch<SalesAnalytics>(`/admin/analytics/sales?${qs}`).then(setSales);
    if (tab === "users")
      apiFetch<UserAnalytics>(`/admin/analytics/users?${qs}`).then(setUsers);
    if (tab === "drivers")
      apiFetch<DriverAnalytics>(`/admin/analytics/drivers?${qs}`).then(
        setDrivers,
      );
    if (tab === "farmers")
      apiFetch<FarmerAnalytics>(`/admin/analytics/farmers?${qs}`).then(
        setFarmers,
      );
    if (tab === "products")
      apiFetch<ProductAnalytics>(`/admin/analytics/products?${qs}`).then(
        setProducts,
      );
    if (tab === "logistics")
      apiFetch<LogisticsAnalytics>(`/admin/analytics/logistics?${qs}`).then(
        setLogistics,
      );
    if (tab === "funnel")
      apiFetch<FunnelAnalytics>(`/admin/analytics/funnel?${qs}`).then(
        setFunnel,
      );
    if (tab === "retention")
      apiFetch<RetentionCohort>(
        `/admin/analytics/retention?cohort_date=${cohortDate}`,
      ).then(setRetention);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab, dateFrom, dateTo, cohortDate, cohortMonth]);

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-xl font-bold">Analitika</h1>

      <div className="flex flex-wrap gap-2 border-b">
        {TABS.filter((t) => !t.driverOnly || isDriverLogisticsEnabled()).map((t) => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={`px-3 py-2 text-sm font-medium ${
              tab === t.key
                ? "border-b-2 border-green-700 text-green-800"
                : "text-neutral-500"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === "retention" ? (
        <label className="w-fit text-sm">
          Kohort sanasi
          <input
            type="date"
            value={cohortDate}
            onChange={(e) => setCohortDate(e.target.value)}
            className="mt-1 block rounded border px-3 py-2"
          />
        </label>
      ) : (
        <div className="flex flex-wrap gap-2">
          <label className="text-sm">
            Boshlanish
            <input
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
              className="mt-1 block rounded border px-3 py-2"
            />
          </label>
          <label className="text-sm">
            Tugash
            <input
              type="date"
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
              className="mt-1 block rounded border px-3 py-2"
            />
          </label>
        </div>
      )}

      {tab === "overview" && overview && (
        <div className="flex flex-col gap-4">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            <ComparisonCard label="GMV" comparison={overview.gmv} unit="so'm" />
            <ComparisonCard
              label="Daromad"
              comparison={overview.revenue}
              unit="so'm"
            />
            <ComparisonCard label="Buyurtmalar" comparison={overview.orders} />
            <ComparisonCard
              label="Yakunlangan"
              comparison={overview.completed_orders}
            />
            <ComparisonCard
              label="Bekor qilingan"
              comparison={overview.cancelled_orders}
            />
          </div>
          <div className="grid grid-cols-3 gap-3">
            {isDriverLogisticsEnabled() && (
              <StatCard label="Faol haydovchilar" value={overview.active_drivers} />
            )}
            <StatCard label="Yangi fermerlar" value={overview.active_farmers} />
            <StatCard label="Yangi xaridorlar" value={overview.active_buyers} />
          </div>
        </div>
      )}

      {tab === "sales" && sales && (
        <div className="flex flex-col gap-4">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <StatCard label="Buyurtmalar" value={sales.total_orders} />
            <StatCard
              label="Yakunlangan"
              value={sales.total_completed_orders}
            />
            <StatCard
              label="Bekor qilingan"
              value={sales.total_cancelled_orders}
            />
            <StatCard
              label="GMV"
              value={`${sales.gmv.toLocaleString()} so'm`}
            />
            <StatCard
              label="O'rtacha buyurtma"
              value={`${sales.average_order_value.toLocaleString()} so'm`}
            />
            <StatCard
              label="Daromad"
              value={`${sales.revenue.toLocaleString()} so'm`}
            />
          </div>
          {sales.points.length > 0 && (
            <div className="rounded-lg border bg-white p-4">
              <h2 className="mb-2 font-semibold">GMV vaqt bo'yicha</h2>
              <ResponsiveContainer width="100%" height={260}>
                <LineChart data={sales.points}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Line
                    type="monotone"
                    dataKey="gmv"
                    stroke="#15803d"
                    strokeWidth={2}
                    dot={false}
                  />
                  <Line
                    type="monotone"
                    dataKey="orders"
                    stroke="#2563eb"
                    strokeWidth={2}
                    dot={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      )}

      {tab === "regions" && (
        <div className="overflow-x-auto rounded-lg border bg-white">
          <table className="w-full text-sm">
            <thead className="border-b bg-neutral-50 text-left text-neutral-500">
              <tr>
                <th className="px-4 py-2">Hudud</th>
                <th className="px-4 py-2">Buyurtmalar</th>
                <th className="px-4 py-2">GMV</th>
                <th className="px-4 py-2">Daromad</th>
                <th className="px-4 py-2">Yetkazishlar</th>
                <th className="px-4 py-2">Sotuvchilar</th>
                <th className="px-4 py-2">Haydovchilar</th>
              </tr>
            </thead>
            <tbody>
              {regions.map((r) => (
                <tr
                  key={r.region_id}
                  className="border-b last:border-0 hover:bg-neutral-50"
                >
                  <td className="px-4 py-2 font-medium">{r.name}</td>
                  <td className="px-4 py-2">{r.orders}</td>
                  <td className="px-4 py-2">{r.gmv.toLocaleString()} so'm</td>
                  <td className="px-4 py-2">
                    {r.revenue.toLocaleString()} so'm
                  </td>
                  <td className="px-4 py-2">{r.deliveries_count}</td>
                  <td className="px-4 py-2">{r.farmers_count}</td>
                  <td className="px-4 py-2">{r.drivers_count}</td>
                </tr>
              ))}
              {regions.length === 0 && (
                <tr>
                  <td
                    colSpan={7}
                    className="px-4 py-6 text-center text-neutral-400"
                  >
                    Ma&apos;lumot yo&apos;q
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      {tab === "leaderboard" && (
        <div className="overflow-x-auto rounded-lg border bg-white">
          <table className="w-full text-sm">
            <thead className="border-b bg-neutral-50 text-left text-neutral-500">
              <tr>
                <th className="px-4 py-2">Haydovchi</th>
                <th className="px-4 py-2">Yakunlangan</th>
                <th className="px-4 py-2">Daromad</th>
                <th className="px-4 py-2">Baho</th>
                <th className="px-4 py-2">Qabul qilish</th>
              </tr>
            </thead>
            <tbody>
              {leaderboard.map((d) => (
                <tr
                  key={d.driver_id}
                  className="border-b last:border-0 hover:bg-neutral-50"
                >
                  <td className="px-4 py-2 font-medium">{d.full_name}</td>
                  <td className="px-4 py-2">{d.completed_deliveries}</td>
                  <td className="px-4 py-2">
                    {d.earnings.toLocaleString()} so'm
                  </td>
                  <td className="px-4 py-2">{d.rating.toFixed(2)}</td>
                  <td className="px-4 py-2">
                    {d.acceptance_rate?.toFixed(1) ?? "—"}%
                  </td>
                </tr>
              ))}
              {leaderboard.length === 0 && (
                <tr>
                  <td
                    colSpan={5}
                    className="px-4 py-6 text-center text-neutral-400"
                  >
                    Ma&apos;lumot yo&apos;q
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      {tab === "cohort" && (
        <div className="flex flex-col gap-4">
          <label className="w-fit text-sm">
            Kohort oyi
            <input
              type="date"
              value={cohortMonth}
              onChange={(e) => setCohortMonth(e.target.value)}
              className="mt-1 block rounded border px-3 py-2"
            />
          </label>
          {cohort && (
            <div className="rounded-lg border bg-white p-4">
              <p className="mb-2 text-sm text-neutral-500">
                Kohort hajmi: {cohort.cohort_size}
              </p>
              <div className="grid grid-cols-4 gap-3">
                {cohort.retention_by_month.map((count, i) => (
                  <StatCard key={i} label={`Oy ${i}`} value={count} />
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {tab === "users" && users && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <StatCard label="Yangi foydalanuvchilar" value={users.new_users} />
          <StatCard label="Yangi fermerlar" value={users.new_farmers} />
          <StatCard label="Yangi xaridorlar" value={users.new_buyers} />
          <StatCard label="Yangi haydovchilar" value={users.new_drivers} />
          <StatCard label="Faol foydalanuvchilar" value={users.active_users} />
          <StatCard label="Qaytgan xaridorlar" value={users.returning_buyers} />
        </div>
      )}

      {tab === "drivers" && drivers && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <StatCard label="Onlayn" value={drivers.online_drivers} />
          <StatCard label="Band" value={drivers.busy_drivers} />
          <StatCard label="Oflayn" value={drivers.offline_drivers} />
          <StatCard
            label="Yakunlangan yetkazishlar"
            value={drivers.completed_deliveries}
          />
          <StatCard
            label="Qabul qilish darajasi"
            value={pct(drivers.acceptance_rate)}
          />
          <StatCard
            label="Bekor qilish darajasi"
            value={pct(drivers.cancellation_rate)}
          />
          <StatCard
            label="O'rtacha daromad"
            value={`${drivers.average_earnings.toLocaleString()} so'm`}
          />
          <StatCard
            label="Foydalanish darajasi"
            value={pct(drivers.driver_utilization_percent)}
          />
        </div>
      )}

      {tab === "farmers" && farmers && (
        <div className="flex flex-col gap-4">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <StatCard label="Buyurtmalar" value={farmers.orders ?? "—"} />
            <StatCard
              label="Daromad"
              value={
                farmers.revenue
                  ? `${farmers.revenue.toLocaleString()} so'm`
                  : "—"
              }
            />
            <StatCard
              label="O'rtacha buyurtma"
              value={
                farmers.average_order_value
                  ? `${farmers.average_order_value.toLocaleString()} so'm`
                  : "—"
              }
            />
            <StatCard
              label="O'rtacha baho"
              value={farmers.average_rating?.toFixed(2) ?? "—"}
            />
          </div>
          <div className="rounded-lg border bg-white p-4">
            <h2 className="mb-2 font-semibold">Top fermerlar</h2>
            <ul className="flex flex-col gap-1 text-sm">
              {farmers.top_farmers.map((f) => (
                <li
                  key={f.id}
                  className="flex justify-between border-b py-1 last:border-0"
                >
                  <span>{f.business_name}</span>
                  <span>{f.revenue.toLocaleString()} so'm</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}

      {tab === "products" && products && (
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="rounded-lg border bg-white p-4">
            <h2 className="mb-2 font-semibold">Daromad bo'yicha top</h2>
            <ul className="flex flex-col gap-1 text-sm">
              {products.top_products_by_revenue.map((p) => (
                <li
                  key={p.id}
                  className="flex justify-between border-b py-1 last:border-0"
                >
                  <span>{p.name}</span>
                  <span>{p.revenue.toLocaleString()} so'm</span>
                </li>
              ))}
            </ul>
          </div>
          <div className="rounded-lg border bg-white p-4">
            <h2 className="mb-2 font-semibold">Miqdor bo'yicha top</h2>
            <ul className="flex flex-col gap-1 text-sm">
              {products.top_products_by_quantity.map((p) => (
                <li
                  key={p.id}
                  className="flex justify-between border-b py-1 last:border-0"
                >
                  <span>{p.name}</span>
                  <span>{p.quantity_sold}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}

      {tab === "logistics" && logistics && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          <StatCard
            label="O'rtacha tayinlash vaqti"
            value={
              logistics.average_assignment_seconds
                ? `${Math.round(logistics.average_assignment_seconds)} s`
                : "—"
            }
          />
          <StatCard
            label="O'rtacha olib ketish vaqti"
            value={
              logistics.average_pickup_seconds
                ? `${Math.round(logistics.average_pickup_seconds)} s`
                : "—"
            }
          />
          <StatCard
            label="O'rtacha yetkazish vaqti"
            value={
              logistics.average_delivery_seconds
                ? `${Math.round(logistics.average_delivery_seconds)} s`
                : "—"
            }
          />
          <StatCard
            label="O'rtacha masofa"
            value={
              logistics.average_distance_km
                ? `${logistics.average_distance_km.toFixed(1)} km`
                : "—"
            }
          />
          <StatCard
            label="Foydalanish darajasi"
            value={pct(logistics.driver_utilization_percent)}
          />
          <StatCard
            label="Muvaffaqiyat darajasi"
            value={pct(logistics.delivery_success_rate)}
          />
          <StatCard
            label="Bekor qilish darajasi"
            value={pct(logistics.cancellation_rate)}
          />
        </div>
      )}

      {tab === "funnel" && funnel && (
        <div className="rounded-lg border bg-white p-4">
          <table className="w-full text-sm">
            <thead className="text-left text-neutral-500">
              <tr>
                <th className="py-1">Bosqich</th>
                <th className="py-1">Soni</th>
                <th className="py-1">Foiz</th>
              </tr>
            </thead>
            <tbody>
              <tr className="border-t">
                <td className="py-1">Ro'yxatdan o'tgan</td>
                <td className="py-1">{funnel.registered}</td>
                <td className="py-1">100%</td>
              </tr>
              <tr className="border-t">
                <td className="py-1">Xaridorga aylandi</td>
                <td className="py-1">{funnel.became_buyer}</td>
                <td className="py-1">{pct(funnel.became_buyer_rate)}</td>
              </tr>
              <tr className="border-t">
                <td className="py-1">Buyurtma yaratdi</td>
                <td className="py-1">{funnel.order_created}</td>
                <td className="py-1">{pct(funnel.order_created_rate)}</td>
              </tr>
              <tr className="border-t">
                <td className="py-1">To'lov muvaffaqiyatli</td>
                <td className="py-1">{funnel.payment_successful}</td>
                <td className="py-1">{pct(funnel.payment_successful_rate)}</td>
              </tr>
              <tr className="border-t">
                <td className="py-1">Buyurtma yakunlandi</td>
                <td className="py-1">{funnel.order_completed}</td>
                <td className="py-1">{pct(funnel.order_completed_rate)}</td>
              </tr>
              <tr className="border-t">
                <td className="py-1">Takroriy buyurtma</td>
                <td className="py-1">{funnel.repeat_order}</td>
                <td className="py-1">{pct(funnel.repeat_order_rate)}</td>
              </tr>
            </tbody>
          </table>
        </div>
      )}

      {tab === "retention" && retention && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <StatCard label="Kohort hajmi" value={retention.cohort_size} />
          <StatCard
            label="D1"
            value={`${retention.d1_retained} (${pct(retention.d1_rate)})`}
          />
          <StatCard
            label="D7"
            value={`${retention.d7_retained} (${pct(retention.d7_rate)})`}
          />
          <StatCard
            label="D30"
            value={`${retention.d30_retained} (${pct(retention.d30_rate)})`}
          />
        </div>
      )}
    </div>
  );
}
