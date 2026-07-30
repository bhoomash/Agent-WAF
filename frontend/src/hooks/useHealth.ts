import { useQuery } from "@tanstack/react-query";
import { healthApi } from "@/services/api";

export function useHealth() {
  return useQuery({
    queryKey: ["health"],
    queryFn: healthApi.get,
    refetchInterval: 15_000,
    retry: 1,
  });
}
