"use client";

import { useEffect, useState } from "react";

import { Pagination } from "@/components/Pagination";
import { apiFetch } from "@/lib/api";
import type { Page } from "@/types/common";
import {
  ALERT_METRICS,
  ALERT_OPERATOR_LABELS,
  ALERT_SEVERITY_LABELS,
  type AlertOperator,
  type AlertRule,
  type AlertSeverity,
  type AnalyticsAlert,
} from "@/types/analytics_alert";

export default function AlertsPage() {
  const [rules, setRules] = useState<AlertRule[]>([]);
  const [alerts, setAlerts] = useState<Page<AnalyticsAlert> | null>(null);
  const [page, setPage] = useState(1);
  const [showForm, setShowForm] = useState(false);
  const [metric, setMetric] = useState<string>(ALERT_METRICS[0]);
  const [operator, setOperator] = useState<AlertOperator>("GT");
  const [threshold, setThreshold] = useState("15");
  const [severity, setSeverity] = useState<AlertSeverity>("WARNING");
  const [busy, setBusy] = useState(false);

  function loadRules() {
    apiFetch<AlertRule[]>("/admin/alerts/rules").then(setRules);
  }

  function loadAlerts() {
    apiFetch<Page<AnalyticsAlert>>(
      `/admin/alerts?page=${page}&page_size=20`,
    ).then(setAlerts);
  }

  useEffect(loadRules, []);
  useEffect(loadAlerts, [page]);

  async function createRule() {
    setBusy(true);
    try {
      await apiFetch("/admin/alerts/rules", {
        method: "POST",
        body: { metric, operator, threshold: Number(threshold), severity },
      });
      setShowForm(false);
      loadRules();
    } finally {
      setBusy(false);
    }
  }

  async function toggleRule(rule: AlertRule) {
    await apiFetch(
      `/admin/alerts/rules/${rule.id}?enabled=${!rule.enabled}`,
      { method: "PATCH" },
    );
    loadRules();
  }

  async function acknowledge(alertId: string) {
    await apiFetch(`/admin/alerts/${alertId}/acknowledge`, {
      method: "POST",
    });
    loadAlerts();
  }

  const severityColor: Record<AlertSeverity, string> = {
    INFO: "bg-blue-100 text-blue-800",
    WARNING: "bg-amber-100 text-amber-800",
    CRITICAL: "bg-red-100 text-red-800",
  };

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-bold">Analytics Alerts</h1>
        <button
          onClick={() => setShowForm((v) => !v)}
          className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white hover:bg-green-800"
        >
          {showForm ? "Cancel" : "New rule"}
        </button>
      </div>

      {showForm && (
        <div className="flex flex-wrap items-end gap-2 rounded-lg border bg-white p-4">
          <label className="text-sm">
            Metric
            <select
              value={metric}
              onChange={(e) => setMetric(e.target.value)}
              className="mt-1 block rounded border px-3 py-2"
            >
              {ALERT_METRICS.map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            Operator
            <select
              value={operator}
              onChange={(e) => setOperator(e.target.value as AlertOperator)}
              className="mt-1 block rounded border px-3 py-2"
            >
              {(Object.keys(ALERT_OPERATOR_LABELS) as AlertOperator[]).map(
                (o) => (
                  <option key={o} value={o}>
                    {ALERT_OPERATOR_LABELS[o]}
                  </option>
                ),
              )}
            </select>
          </label>
          <label className="text-sm">
            Threshold
            <input
              type="number"
              value={threshold}
              onChange={(e) => setThreshold(e.target.value)}
              className="mt-1 block w-28 rounded border px-3 py-2"
            />
          </label>
          <label className="text-sm">
            Severity
            <select
              value={severity}
              onChange={(e) => setSeverity(e.target.value as AlertSeverity)}
              className="mt-1 block rounded border px-3 py-2"
            >
              {(Object.keys(ALERT_SEVERITY_LABELS) as AlertSeverity[]).map(
                (s) => (
                  <option key={s} value={s}>
                    {ALERT_SEVERITY_LABELS[s]}
                  </option>
                ),
              )}
            </select>
          </label>
          <button
            onClick={createRule}
            disabled={busy}
            className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            {busy ? "Saving..." : "Create"}
          </button>
        </div>
      )}

      <div className="rounded-lg border bg-white p-4">
        <h2 className="mb-3 font-semibold">Rules</h2>
        <table className="w-full text-sm">
          <thead className="border-b text-left text-neutral-500">
            <tr>
              <th className="py-2">Metric</th>
              <th className="py-2">Condition</th>
              <th className="py-2">Severity</th>
              <th className="py-2">Status</th>
              <th className="py-2"></th>
            </tr>
          </thead>
          <tbody>
            {rules.map((r) => (
              <tr key={r.id} className="border-b last:border-0">
                <td className="py-2">{r.metric}</td>
                <td className="py-2">
                  {ALERT_OPERATOR_LABELS[r.operator]} {r.threshold}
                </td>
                <td className="py-2">
                  <span
                    className={`rounded-full px-2 py-0.5 text-xs ${severityColor[r.severity]}`}
                  >
                    {ALERT_SEVERITY_LABELS[r.severity]}
                  </span>
                </td>
                <td className="py-2">{r.enabled ? "Enabled" : "Disabled"}</td>
                <td className="py-2">
                  <button
                    onClick={() => toggleRule(r)}
                    className="text-sm text-neutral-600 hover:underline"
                  >
                    {r.enabled ? "Disable" : "Enable"}
                  </button>
                </td>
              </tr>
            ))}
            {rules.length === 0 && (
              <tr>
                <td colSpan={5} className="py-6 text-center text-neutral-400">
                  No alert rules yet
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <div className="rounded-lg border bg-white p-4">
        <h2 className="mb-3 font-semibold">Fired alerts</h2>
        <div className="flex flex-col gap-2">
          {(alerts?.items ?? []).map((a) => (
            <div
              key={a.id}
              className="flex items-center justify-between rounded border px-3 py-2 text-sm"
            >
              <div>
                <span
                  className={`mr-2 rounded-full px-2 py-0.5 text-xs ${severityColor[a.severity]}`}
                >
                  {ALERT_SEVERITY_LABELS[a.severity]}
                </span>
                {a.message}
                <span className="ml-2 text-xs text-neutral-400">
                  {new Date(a.created_at).toLocaleString("uz-UZ")}
                </span>
              </div>
              {a.acknowledged_at ? (
                <span className="text-xs text-neutral-400">Acknowledged</span>
              ) : (
                <button
                  onClick={() => acknowledge(a.id)}
                  className="rounded bg-neutral-800 px-3 py-1 text-xs font-medium text-white"
                >
                  Acknowledge
                </button>
              )}
            </div>
          ))}
          {(alerts?.items.length ?? 0) === 0 && (
            <p className="text-sm text-neutral-400">No alerts fired yet</p>
          )}
        </div>
      </div>

      {alerts && (
        <Pagination
          page={alerts.page}
          pages={alerts.pages}
          total={alerts.total}
          onChange={setPage}
        />
      )}
    </div>
  );
}
