"use client";

/** Realtime WebSocket client (Phase 9 spec §54-57) — connects to the
 * generic `/api/v1/ws` endpoint, subscribes to the given channels at
 * connect time, and reconnects with exponential backoff (1s, 2s, 4s, 8s,
 * 16s, capped at 30s) whenever the connection drops. Server time is
 * authoritative for anything time-sensitive (offer countdowns use
 * `expires_at` from the API response, never a client-side timer alone) —
 * this hook only delivers events, it doesn't interpret them.
 */

import { useEffect, useRef } from "react";

import { getAccessToken } from "./auth";

const WS_URL = process.env.NEXT_PUBLIC_WS_URL ?? "ws://localhost:8000/api/v1/ws";
const MAX_BACKOFF_SECONDS = 30;

export interface RealtimeEvent {
  event: string;
  [key: string]: unknown;
}

/** Subscribes to `channels` (e.g. `["order:<id>"]`) for the lifetime of the
 * calling component. `onMessage` is called for every frame the server
 * sends — pass a stable identity if you want to avoid extra churn, but a
 * fresh function each render is fine too (the latest one is always used,
 * via a ref, without tearing down the socket). */
export function useRealtimeSocket(channels: string[], onMessage: (data: RealtimeEvent) => void) {
  const onMessageRef = useRef(onMessage);
  onMessageRef.current = onMessage;
  const channelKey = channels.join(",");

  useEffect(() => {
    const token = getAccessToken();
    if (!token || !channelKey) return undefined;

    let socket: WebSocket | null = null;
    let attempt = 0;
    let stopped = false;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;

    function connect() {
      const url = `${WS_URL}?token=${encodeURIComponent(token as string)}&channels=${encodeURIComponent(channelKey)}`;
      socket = new WebSocket(url);

      socket.onopen = () => {
        attempt = 0;
      };
      socket.onmessage = (event) => {
        try {
          onMessageRef.current(JSON.parse(event.data));
        } catch {
          // Malformed/non-JSON frame — ignore rather than crash the page.
        }
      };
      socket.onclose = () => {
        if (stopped) return;
        const delaySeconds = Math.min(2 ** attempt, MAX_BACKOFF_SECONDS);
        attempt += 1;
        reconnectTimer = setTimeout(connect, delaySeconds * 1000);
      };
      socket.onerror = () => {
        socket?.close();
      };
    }

    connect();

    return () => {
      stopped = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      socket?.close();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- onMessage is read via ref
  }, [channelKey]);
}
