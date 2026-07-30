import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { dashboardApi } from "@/services/api";
import { createRealtimeSocket } from "@/services/websocket";
import type { DashboardResponse, DashboardSummary, RequestTimeseriesPoint } from "@/types";

export const DASHBOARD_QUERY_KEY = ["dashboard"] as const;

export function useDashboard() {
  return useQuery({
    queryKey: DASHBOARD_QUERY_KEY,
    queryFn: dashboardApi.get,
    refetchInterval: 30_000,
  });
}

const MAX_TIMESERIES_POINTS = 120;

/**
 * Combines the REST dashboard snapshot with the live /ws/dashboard feed,
 * merging incoming summary updates into the React Query cache and
 * accumulating a rolling timeseries buffer for the live chart.
 */
export function useRealtimeDashboard() {
  const query = useDashboard();
  const queryClient = useQueryClient();
  const [connected, setConnected] = useState(false);
  const [liveTimeseries, setLiveTimeseries] = useState<RequestTimeseriesPoint[]>([]);
  const seeded = useRef(false);

  useEffect(() => {
    if (!seeded.current && query.data?.requests_timeseries?.length) {
      setLiveTimeseries(query.data.requests_timeseries.slice(-MAX_TIMESERIES_POINTS));
      seeded.current = true;
    }
  }, [query.data]);

  const prevSummaryRef = useRef<DashboardSummary | null>(null);

  useEffect(() => {
    const cleanup = createRealtimeSocket(
      "/ws/dashboard",
      (msg) => {
        if (msg.type === "dashboard_update") {
          const summary = msg.data as DashboardSummary;
          queryClient.setQueryData<DashboardResponse | undefined>(
            DASHBOARD_QUERY_KEY,
            (prev) =>
              prev
                ? { ...prev, summary }
                : {
                    summary,
                    top_agents: [],
                    top_tools: [],
                    top_violations: [],
                    requests_timeseries: [],
                  }
          );

          const prevSummary = prevSummaryRef.current;
          prevSummaryRef.current = summary;
          if (prevSummary) {
            const now = new Date().toISOString();
            const newPoints: RequestTimeseriesPoint[] = [];
            const dAllowed = summary.allowed - prevSummary.allowed;
            const dBlocked = summary.blocked - prevSummary.blocked;
            const dConfirm =
              summary.confirmations_required - prevSummary.confirmations_required;
            if (dAllowed > 0)
              newPoints.push({ timestamp: now, decision: "allow", risk_score: 15 });
            if (dConfirm > 0)
              newPoints.push({ timestamp: now, decision: "confirm", risk_score: 55 });
            if (dBlocked > 0)
              newPoints.push({ timestamp: now, decision: "block", risk_score: 85 });
            if (newPoints.length) {
              setLiveTimeseries((prev) => [...prev, ...newPoints].slice(-MAX_TIMESERIES_POINTS));
            }
          }
        }
      },
      {
        onOpen: () => setConnected(true),
        onClose: () => setConnected(false),
      }
    );
    return cleanup;
  }, [queryClient]);

  return { ...query, connected, liveTimeseries };
}
