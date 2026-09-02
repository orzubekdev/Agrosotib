/** Phase 25 — mirrors the backend's DRIVER_LOGISTICS_ENABLED setting
 * (app/core/config.py). Next.js's own env-var mechanism (NEXT_PUBLIC_*,
 * inlined at build time) is reused here rather than adding a new
 * config/state layer — same pattern as NEXT_PUBLIC_API_URL etc. already in
 * this file's neighbors. Absent or anything other than the literal string
 * "true" means disabled, matching the backend's default-false. This only
 * controls what the UI shows; the backend enforces the real gate — see
 * docs/PHASE_25_DRIVER_DORMANCY.md. */
export function isDriverLogisticsEnabled(): boolean {
  return process.env.NEXT_PUBLIC_DRIVER_LOGISTICS_ENABLED === "true";
}
