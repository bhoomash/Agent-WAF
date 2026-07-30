import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { rulesApi } from "@/services/api";

export function useRules() {
  return useQuery({
    queryKey: ["rules"],
    queryFn: rulesApi.list,
  });
}

export function useReloadRules() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: rulesApi.reload,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["rules"] });
    },
  });
}
