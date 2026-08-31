"use client";

/** Lightweight delivery map — an embedded OpenStreetMap view (no API key,
 * no new npm dependency) rather than a full Leaflet/MapLibre integration.
 * Shows pickup/destination/driver as a bounding box with the driver (or
 * destination, if no live driver fix yet) as the marker. This is the
 * straight-line, no-real-routing model `SimpleRoutingProvider` already
 * uses on the backend — good enough for "where roughly is my order," not a
 * turn-by-turn navigation view. */

interface Point {
  lat: number;
  lng: number;
}

function bbox(points: Point[], paddingDeg = 0.01): string {
  const lats = points.map((p) => p.lat);
  const lngs = points.map((p) => p.lng);
  const minLat = Math.min(...lats) - paddingDeg;
  const maxLat = Math.max(...lats) + paddingDeg;
  const minLng = Math.min(...lngs) - paddingDeg;
  const maxLng = Math.max(...lngs) + paddingDeg;
  return `${minLng},${minLat},${maxLng},${maxLat}`;
}

export default function LiveMap({
  pickup,
  destination,
  driver,
}: {
  pickup?: Point | null;
  destination?: Point | null;
  driver?: Point | null;
}) {
  const points = [pickup, destination, driver].filter(
    (p): p is Point => p != null,
  );
  if (points.length === 0) return null;

  const marker = driver ?? destination ?? pickup;
  const src =
    `https://www.openstreetmap.org/export/embed.html?bbox=${bbox(points)}` +
    (marker ? `&marker=${marker.lat},${marker.lng}` : "") +
    `&layer=mapnik`;

  return (
    <div className="overflow-hidden rounded-lg border">
      <iframe
        title="Yetkazib berish xaritasi"
        src={src}
        className="h-56 w-full"
        loading="lazy"
      />
    </div>
  );
}
