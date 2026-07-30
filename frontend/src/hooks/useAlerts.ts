import { useEffect, useState } from "react";
import { createRealtimeSocket } from "@/services/websocket";
import type { WsAlertPayload } from "@/types";

export interface AlertItem extends WsAlertPayload {
  id: string;
}

/** Subscribes to the /ws/alerts feed and keeps a rolling buffer of recent alerts. */
export function useRealtimeAlerts(limit = 50) {
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    const cleanup = createRealtimeSocket(
      "/ws/alerts",
      (msg) => {
        if (msg.type === "alert" && msg.data) {
          const payload = msg.data as WsAlertPayload;
          setAlerts((prev) => [{ ...payload, id: crypto.randomUUID() }, ...prev].slice(0, limit));
        }
      },
      {
        onOpen: () => setConnected(true),
        onClose: () => setConnected(false),
      }
    );
    return cleanup;
  }, [limit]);

  return { alerts, connected };
}
