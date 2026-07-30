import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { auditApi } from "@/services/api";
import { createRealtimeSocket } from "@/services/websocket";
import type { AuditLog } from "@/types";

export function useAuditLogs(page: number, pageSize = 25) {
  return useQuery({
    queryKey: ["audit", page, pageSize],
    queryFn: () => auditApi.list(page, pageSize),
    placeholderData: (prev) => prev,
  });
}

/** Live-appending audit feed via the /ws/logs socket, layered on top of the paginated REST list. */
export function useRealtimeAuditLogs(page: number, pageSize = 25) {
  const query = useAuditLogs(page, pageSize);
  const [liveEntries, setLiveEntries] = useState<AuditLog[]>([]);
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    if (page !== 1) return () => undefined;
    const cleanup = createRealtimeSocket(
      "/ws/logs",
      (msg) => {
        if (msg.type === "log_entry" && msg.data) {
          const entry = msg.data as AuditLog;
          setLiveEntries((prev) => [entry, ...prev].slice(0, 200));
        }
      },
      {
        onOpen: () => setConnected(true),
        onClose: () => setConnected(false),
      }
    );
    return cleanup;
  }, [page]);

  return { ...query, liveEntries, connected };
}
