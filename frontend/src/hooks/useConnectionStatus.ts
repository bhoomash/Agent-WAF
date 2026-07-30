import { useEffect, useState } from "react";
import { createRealtimeSocket } from "@/services/websocket";

/**
 * Tracks connectivity of the primary dashboard websocket for the topbar indicator.
 * Kept lightweight and independent from the data-consuming hooks so the indicator
 * mounts once in the layout rather than duplicating sockets per page.
 */
export function useConnectionStatus() {
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    const cleanup = createRealtimeSocket(
      "/ws/dashboard",
      () => undefined,
      {
        onOpen: () => setConnected(true),
        onClose: () => setConnected(false),
      }
    );
    return cleanup;
  }, []);

  return connected;
}
