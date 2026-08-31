"use client";

import { useEffect, useState } from "react";

import { StatCard } from "@/components/StatCard";
import { apiFetch } from "@/lib/api";
import type {
  ExportFormat,
  FinancialReport,
  ReportExportRead,
  ReportFrequency,
  ReportType,
  ScheduledReport,
} from "@/types/reports";
import {
  EXPORT_STATUS_LABELS,
  REPORT_FREQUENCY_LABELS,
  REPORT_TYPE_LABELS,
} from "@/types/reports";
import type { Page } from "@/types/common";

const REPORT_TYPES: ReportType[] = [
  "orders",
  "payments",
  "transactions",
  "payouts",
  "deliveries",
  "users",
  "sales_report",
  "delivery_report",
  "driver_report",
  "farmer_report",
  "financial_report",
  "region_report",
];

export default function ReportsPage() {
  const [report, setReport] = useState<FinancialReport | null>(null);
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  const [exports, setExports] = useState<Page<ReportExportRead> | null>(null);
  const [exportType, setExportType] = useState<ReportType>("orders");
  const [exportFormat, setExportFormat] = useState<ExportFormat>("CSV");
  const [requesting, setRequesting] = useState(false);

  const [schedules, setSchedules] = useState<ScheduledReport[]>([]);
  const [scheduleType, setScheduleType] = useState<ReportType>("sales_report");
  const [scheduleFormat, setScheduleFormat] = useState<ExportFormat>("CSV");
  const [scheduleFrequency, setScheduleFrequency] =
    useState<ReportFrequency>("DAILY");
  const [scheduling, setScheduling] = useState(false);

  function loadReport() {
    const params = new URLSearchParams();
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);
    apiFetch<FinancialReport>(`/admin/reports/finance?${params}`).then(
      setReport,
    );
  }

  function loadExports() {
    apiFetch<Page<ReportExportRead>>(
      "/admin/reports/export?page=1&page_size=20",
    ).then(setExports);
  }

  function loadSchedules() {
    apiFetch<ScheduledReport[]>("/admin/scheduled-reports").then(setSchedules);
  }

  useEffect(loadReport, [dateFrom, dateTo]);
  useEffect(loadExports, []);
  useEffect(loadSchedules, []);

  async function requestExport() {
    setRequesting(true);
    try {
      await apiFetch("/admin/reports/export", {
        method: "POST",
        body: {
          report_type: exportType,
          format: exportFormat,
          date_from: dateFrom || null,
          date_to: dateTo || null,
        },
      });
      loadExports();
    } finally {
      setRequesting(false);
    }
  }

  async function createSchedule() {
    setScheduling(true);
    try {
      await apiFetch("/admin/scheduled-reports", {
        method: "POST",
        body: {
          report_type: scheduleType,
          format: scheduleFormat,
          frequency: scheduleFrequency,
          deliver_email: false,
        },
      });
      loadSchedules();
    } finally {
      setScheduling(false);
    }
  }

  async function deactivateSchedule(id: string) {
    await apiFetch(`/admin/scheduled-reports/${id}`, { method: "DELETE" });
    loadSchedules();
  }

  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-xl font-bold">Hisobotlar</h1>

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

      {report && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <StatCard label="GMV" value={`${report.gmv.toLocaleString()} so'm`} />
          <StatCard
            label="Daromad"
            value={`${report.revenue.toLocaleString()} so'm`}
          />
          <StatCard
            label="Komissiya"
            value={`${report.commission.toLocaleString()} so'm`}
          />
          <StatCard
            label="Yetkazish daromadi"
            value={`${report.delivery_revenue.toLocaleString()} so'm`}
          />
          <StatCard
            label="Fermer daromadi"
            value={`${report.farmer_earnings.toLocaleString()} so'm`}
          />
          <StatCard
            label="Haydovchi daromadi"
            value={`${report.driver_earnings.toLocaleString()} so'm`}
          />
          <StatCard
            label="Qaytarishlar"
            value={`${report.refunds.toLocaleString()} so'm`}
          />
          <StatCard
            label="To'lovlar (yechish)"
            value={`${report.payouts.toLocaleString()} so'm`}
          />
        </div>
      )}

      <div className="rounded-lg border bg-white p-4">
        <h2 className="mb-3 font-semibold">Eksport so'rash</h2>
        <div className="flex flex-wrap items-end gap-2">
          <label className="text-sm">
            Turi
            <select
              value={exportType}
              onChange={(e) => setExportType(e.target.value as ReportType)}
              className="mt-1 block rounded border px-3 py-2"
            >
              {REPORT_TYPES.map((t) => (
                <option key={t} value={t}>
                  {REPORT_TYPE_LABELS[t]}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            Format
            <select
              value={exportFormat}
              onChange={(e) => setExportFormat(e.target.value as ExportFormat)}
              className="mt-1 block rounded border px-3 py-2"
            >
              <option value="CSV">CSV</option>
              <option value="XLSX">XLSX</option>
              <option value="PDF">PDF</option>
            </select>
          </label>
          <button
            onClick={requestExport}
            disabled={requesting}
            className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white hover:bg-green-800 disabled:opacity-50"
          >
            {requesting ? "Yuborilmoqda..." : "So'rash"}
          </button>
        </div>
      </div>

      <div className="overflow-x-auto rounded-lg border bg-white">
        <table className="w-full text-sm">
          <thead className="border-b bg-neutral-50 text-left text-neutral-500">
            <tr>
              <th className="px-4 py-2">Turi</th>
              <th className="px-4 py-2">Format</th>
              <th className="px-4 py-2">Holat</th>
              <th className="px-4 py-2">Fayl</th>
              <th className="px-4 py-2">So'ralgan</th>
            </tr>
          </thead>
          <tbody>
            {(exports?.items ?? []).map((e) => (
              <tr key={e.id} className="border-b last:border-0">
                <td className="px-4 py-2">
                  {REPORT_TYPE_LABELS[e.report_type as ReportType] ??
                    e.report_type}
                </td>
                <td className="px-4 py-2">{e.format}</td>
                <td className="px-4 py-2">{EXPORT_STATUS_LABELS[e.status]}</td>
                <td className="px-4 py-2">
                  {e.file_url ? (
                    <a
                      href={e.file_url}
                      className="text-green-700 hover:underline"
                    >
                      Yuklab olish
                    </a>
                  ) : (
                    "—"
                  )}
                  {e.error && <p className="text-xs text-red-600">{e.error}</p>}
                </td>
                <td className="px-4 py-2 text-neutral-500">
                  {new Date(e.created_at).toLocaleString("uz-UZ")}
                </td>
              </tr>
            ))}
            {(exports?.items.length ?? 0) === 0 && (
              <tr>
                <td
                  colSpan={5}
                  className="px-4 py-6 text-center text-neutral-400"
                >
                  Eksportlar yo'q
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <div className="rounded-lg border bg-white p-4">
        <h2 className="mb-3 font-semibold">Rejalashtirilgan hisobotlar</h2>
        <div className="flex flex-wrap items-end gap-2">
          <label className="text-sm">
            Turi
            <select
              value={scheduleType}
              onChange={(e) => setScheduleType(e.target.value as ReportType)}
              className="mt-1 block rounded border px-3 py-2"
            >
              {REPORT_TYPES.map((t) => (
                <option key={t} value={t}>
                  {REPORT_TYPE_LABELS[t]}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            Format
            <select
              value={scheduleFormat}
              onChange={(e) =>
                setScheduleFormat(e.target.value as ExportFormat)
              }
              className="mt-1 block rounded border px-3 py-2"
            >
              <option value="CSV">CSV</option>
              <option value="XLSX">XLSX</option>
              <option value="PDF">PDF</option>
            </select>
          </label>
          <label className="text-sm">
            Chastota
            <select
              value={scheduleFrequency}
              onChange={(e) =>
                setScheduleFrequency(e.target.value as ReportFrequency)
              }
              className="mt-1 block rounded border px-3 py-2"
            >
              {(Object.keys(REPORT_FREQUENCY_LABELS) as ReportFrequency[]).map(
                (f) => (
                  <option key={f} value={f}>
                    {REPORT_FREQUENCY_LABELS[f]}
                  </option>
                ),
              )}
            </select>
          </label>
          <button
            onClick={createSchedule}
            disabled={scheduling}
            className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white hover:bg-green-800 disabled:opacity-50"
          >
            {scheduling ? "Rejalashtirilmoqda..." : "Rejalashtirish"}
          </button>
        </div>

        <table className="mt-4 w-full text-sm">
          <thead className="border-b text-left text-neutral-500">
            <tr>
              <th className="py-2">Turi</th>
              <th className="py-2">Format</th>
              <th className="py-2">Chastota</th>
              <th className="py-2">Keyingi ishga tushirish</th>
              <th className="py-2">Holat</th>
              <th className="py-2"></th>
            </tr>
          </thead>
          <tbody>
            {schedules.map((s) => (
              <tr key={s.id} className="border-b last:border-0">
                <td className="py-2">
                  {REPORT_TYPE_LABELS[s.report_type as ReportType] ??
                    s.report_type}
                </td>
                <td className="py-2">{s.format}</td>
                <td className="py-2">
                  {REPORT_FREQUENCY_LABELS[s.frequency]}
                </td>
                <td className="py-2 text-neutral-500">
                  {new Date(s.next_run_at).toLocaleString("uz-UZ")}
                </td>
                <td className="py-2">
                  {s.is_active ? "Faol" : "To'xtatilgan"}
                </td>
                <td className="py-2">
                  {s.is_active && (
                    <button
                      onClick={() => deactivateSchedule(s.id)}
                      className="text-sm text-red-600 hover:underline"
                    >
                      To'xtatish
                    </button>
                  )}
                </td>
              </tr>
            ))}
            {schedules.length === 0 && (
              <tr>
                <td colSpan={6} className="py-6 text-center text-neutral-400">
                  Rejalashtirilgan hisobotlar yo&apos;q
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
