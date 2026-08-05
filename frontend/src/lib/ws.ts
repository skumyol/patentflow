// One WebSocket connection per authenticated session (spec 007). A module
// singleton is enough here: the whole app shares one socket and any
// component can subscribe to messages it cares about.

import type { WsMessage } from "../types";
import { apiBaseUrl } from "./apiClient";

type Listener = (msg: WsMessage) => void;

let socket: WebSocket | null = null;
const listeners = new Set<Listener>();

export function connectWebSocket(token: string): void {
  if (
    socket &&
    (socket.readyState === WebSocket.OPEN ||
      socket.readyState === WebSocket.CONNECTING)
  ) {
    return;
  }
  // apiBaseUrl() is "" in the same-origin default (ADR-0006), so derive the
  // ws:// origin from the page rather than string-replacing an empty base.
  const base = apiBaseUrl() || window.location.origin;
  const wsUrl = base.replace(/^http/, "ws");
  socket = new WebSocket(`${wsUrl}/ws?token=${encodeURIComponent(token)}`);
  socket.onmessage = (event) => {
    let msg: WsMessage;
    try {
      msg = JSON.parse(event.data);
    } catch {
      return;
    }
    for (const listener of listeners) listener(msg);
  };
  // ponytail: no reconnect/backoff loop; add if dropped connections show up
  // in practice, MVP session lengths don't justify it yet.
}

export function subscribeWebSocket(listener: Listener): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function closeWebSocket(): void {
  socket?.close();
  socket = null;
  listeners.clear();
}
