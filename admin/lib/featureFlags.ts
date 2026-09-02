/** Phase 25 — mirrors the backend's DRIVER_LOGISTICS_ENABLED setting
 * (app/core/config.py). Same NEXT_PUBLIC_* mechanism as the main frontend's
 * lib/featureFlags.ts. This only controls what the admin UI shows; the
 * backend enforces the real gate — see docs/PHASE_25_DRIVER_DORMANCY.md. */
export function isDriverLogisticsEnabled(): boolean {
  return process.env.NEXT_PUBLIC_DRIVER_LOGISTICS_ENABLED === "true";
}
