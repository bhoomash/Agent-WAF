import { useMutation } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { authApi } from "@/services/api";
import { useAppDispatch, useAppSelector } from "@/store/hooks";
import { logout as logoutAction, setCredentials } from "@/store/authSlice";
import type { LoginPayload } from "@/types";

export function useAuth() {
  const dispatch = useAppDispatch();
  const navigate = useNavigate();
  const auth = useAppSelector((s) => s.auth);

  const loginMutation = useMutation({
    mutationFn: (payload: LoginPayload) => authApi.login(payload),
    onSuccess: (data, variables) => {
      dispatch(
        setCredentials({
          accessToken: data.access_token,
          refreshToken: data.refresh_token,
          user: { id: "", email: "", username: variables.username },
        })
      );
      navigate("/dashboard", { replace: true });
    },
  });

  function logout() {
    dispatch(logoutAction());
    navigate("/login", { replace: true });
  }

  return {
    ...auth,
    login: loginMutation.mutateAsync,
    isLoggingIn: loginMutation.isPending,
    loginError: loginMutation.error as Error | null,
    logout,
  };
}
