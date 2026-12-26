import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "./client";
import type { Me, Page, Person, Plant } from "./types";

export function useMe() {
  return useQuery({
    queryKey: ["me"],
    retry: false,
    staleTime: 60_000,
    queryFn: async () => {
      try {
        return await api<Me>("/auth/me");
      } catch (error) {
        // Not signed in is an answer, not a failure.
        if (error instanceof ApiError && (error.status === 401 || error.status === 403)) return null;
        throw error;
      }
    },
  });
}

export function useLogin() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { tenant: string; username: string; password: string }) =>
      api<Me>("/auth/login", { method: "POST", body }),
    onSuccess: (me) => client.setQueryData(["me"], me),
  });
}

export function useLogout() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => api<void>("/auth/logout", { method: "POST" }),
    onSuccess: () => {
      client.clear();
      client.setQueryData(["me"], null);
    },
  });
}

export function usePeople(search: string, page: number) {
  return useQuery({
    queryKey: ["people", search, page],
    placeholderData: keepPreviousData,
    queryFn: () => {
      const params = new URLSearchParams({ page: String(page) });
      if (search) params.set("search", search);
      return api<Page<Person>>(`/people?${params}`);
    },
  });
}

export function usePlants() {
  return useQuery({ queryKey: ["plants"], staleTime: 5 * 60_000, queryFn: () => api<Plant[]>("/plants") });
}
