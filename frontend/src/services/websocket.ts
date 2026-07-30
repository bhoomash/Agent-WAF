export const WS_BASE_URL =
  import.meta.env.VITE_WS_BASE_URL ||
  API_BASE_TO_WS(import.meta.env.VITE_API_BASE_URL) ||
  "ws://localhost:8000";

function API_BASE_TO_WS(base?: string): string | undefined {
  if (!base) return undefined;
  try {
    const url = new URL(base);
    url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
    url.pathname = "";
    return url.toString().replace(/\/$/, "");
  } catch {
    return undefined;
  }
}

export type RealtimeMessage<T = unknown> = {
  type: string;
  data: T;
};

interface RealtimeSocketOptions {
  /** initial backoff in ms */
  minDelay?: number;
  /** max backoff in ms */
  maxDelay?: number;
  onOpen?: () => void;
  onClose?: () => void;
  onError?: (ev: Event) => void;
}

/**
 * Opens a resilient WebSocket connection with exponential backoff reconnect.
 * Returns a cleanup function that closes the socket and stops reconnecting.
 */
export function createRealtimeSocket(
  path: string,
  onMessage: (msg: RealtimeMessage) => void,
  options: RealtimeSocketOptions = {}
): () => void {
  const { minDelay = 1000, maxDelay = 15000, onOpen, onClose, onError } = options;
  let socket: WebSocket | null = null;
  let stopped = false;
  let attempt = 0;
  let reconnectTimer: ReturnType<typeof setTimeout> | null = null;

  const url = `${WS_BASE_URL}${path.startsWith("/") ? path : `/${path}`}`;

  function connect() {
    if (stopped) return;
    try {
      socket = new WebSocket(url);
    } catch {
      scheduleReconnect();
      return;
    }

    socket.onopen = () => {
      attempt = 0;
      onOpen?.();
    };

    socket.onmessage = (event) => {
      try {
        const parsed = JSON.parse(event.data);
        onMessage(parsed);
      } catch {
        // ignore malformed messages
      }
    };

    socket.onerror = (ev) => {
      onError?.(ev);
    };

    socket.onclose = () => {
      onClose?.();
      if (!stopped) scheduleReconnect();
    };
  }

  function scheduleReconnect() {
    if (stopped) return;
    const delay = Math.min(maxDelay, minDelay * Math.pow(2, attempt));
    attempt += 1;
    reconnectTimer = setTimeout(connect, delay);
  }

  connect();

  return () => {
    stopped = true;
    if (reconnectTimer) clearTimeout(reconnectTimer);
    if (socket) {
      socket.onclose = null;
      socket.onerror = null;
      socket.onmessage = null;
      socket.close();
    }
  };
}
