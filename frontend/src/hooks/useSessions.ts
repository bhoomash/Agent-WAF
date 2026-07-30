import { useQuery } from "@tanstack/react-query";
import { sessionsApi } from "@/services/api";

export function useSessions() {
  return useQuery({
    queryKey: ["sessions"],
    queryFn: sessionsApi.list,
    refetchInterval: 20_000,
  });
}
