import { useQuery } from "@tanstack/react-query";
import { violationsApi } from "@/services/api";

export function useViolations(page: number, pageSize = 25) {
  return useQuery({
    queryKey: ["violations", page, pageSize],
    queryFn: () => violationsApi.list(page, pageSize),
    placeholderData: (prev) => prev,
  });
}
