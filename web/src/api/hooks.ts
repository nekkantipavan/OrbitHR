import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "./client";
import type {
  BankAccount,
  Contact,
  Designation,
  Me,
  OrgUnit,
  Page,
  Person,
  PersonDocument,
  Plant,
  Roster,
  RotationPattern,
  Shift,
  Statutory,
} from "./types";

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

export function usePerson(id: string) {
  return useQuery({ queryKey: ["person", id], queryFn: () => api<Person>(`/people/${id}`) });
}

export function useContacts(id: string) {
  return useQuery({ queryKey: ["contacts", id], queryFn: () => api<Contact[]>(`/people/${id}/contacts`) });
}
export function useAddContact(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Partial<Contact>) => api<Contact>(`/people/${id}/contacts`, { method: "POST", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["contacts", id] }),
  });
}
export function useRemoveContact(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (contactId: string) => api<void>(`/people/${id}/contacts/${contactId}`, { method: "DELETE" }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["contacts", id] }),
  });
}

export function useStatutory(id: string, enabled: boolean) {
  return useQuery({ queryKey: ["statutory", id], enabled, queryFn: () => api<Statutory>(`/people/${id}/statutory`) });
}
export function useSaveStatutory(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Partial<Statutory>) => api<Statutory>(`/people/${id}/statutory`, { method: "PUT", body }),
    onSuccess: (data) => client.setQueryData(["statutory", id], data),
  });
}

export function useBankAccounts(id: string, enabled: boolean) {
  return useQuery({ queryKey: ["bank", id], enabled, queryFn: () => api<BankAccount[]>(`/people/${id}/bank-accounts`) });
}
export function useAddBankAccount(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => api<BankAccount>(`/people/${id}/bank-accounts`, { method: "POST", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["bank", id] }),
  });
}

export function useDocuments(id: string, enabled: boolean) {
  return useQuery({ queryKey: ["documents", id], enabled, queryFn: () => api<PersonDocument[]>(`/people/${id}/documents`) });
}
export function useUploadDocument(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: FormData) => api<PersonDocument>(`/people/${id}/documents`, { method: "POST", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["documents", id] }),
  });
}
export function useRemoveDocument(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (documentId: string) => api<void>(`/people/${id}/documents/${documentId}`, { method: "DELETE" }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["documents", id] }),
  });
}

export function useOrgLists(enabled: boolean) {
  const units = useQuery({ queryKey: ["org-units"], enabled, staleTime: 5 * 60_000, queryFn: () => api<OrgUnit[]>("/org-units") });
  const designations = useQuery({ queryKey: ["designations"], enabled, staleTime: 5 * 60_000, queryFn: () => api<Designation[]>("/designations") });
  const plants = useQuery({ queryKey: ["plants"], enabled, staleTime: 5 * 60_000, queryFn: () => api<Plant[]>("/plants") });
  return { units: units.data ?? [], designations: designations.data ?? [], plants: plants.data ?? [] };
}

export function useUpdatePerson(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => api<Person>(`/people/${id}`, { method: "PATCH", body }),
    onSuccess: (data) => {
      client.setQueryData(["person", id], data);
      client.invalidateQueries({ queryKey: ["people"] });
    },
  });
}

export function useChangeJob(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => api<Person>(`/people/${id}/employment`, { method: "POST", body }),
    onSuccess: (data) => {
      client.setQueryData(["person", id], data);
      client.invalidateQueries({ queryKey: ["people"] });
    },
  });
}

export function useShifts(enabled = true) {
  return useQuery({ queryKey: ["shifts"], enabled, queryFn: () => api<Shift[]>("/shifts") });
}
export function useSaveShift(id?: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      id ? api<Shift>(`/shifts/${id}`, { method: "PATCH", body }) : api<Shift>("/shifts", { method: "POST", body }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["shifts"] });
      client.invalidateQueries({ queryKey: ["patterns"] });
      client.invalidateQueries({ queryKey: ["roster"] });
    },
  });
}
export function usePatterns(enabled = true) {
  return useQuery({ queryKey: ["patterns"], enabled, queryFn: () => api<RotationPattern[]>("/rotation-patterns") });
}
export function useSavePattern(id?: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      id
        ? api<RotationPattern>(`/rotation-patterns/${id}`, { method: "PATCH", body })
        : api<RotationPattern>("/rotation-patterns", { method: "POST", body }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["patterns"] });
      client.invalidateQueries({ queryKey: ["roster"] });
    },
  });
}

export function useRoster(plant: string, week: string) {
  return useQuery({
    queryKey: ["roster", plant, week],
    enabled: Boolean(plant),
    queryFn: () => api<Roster>(`/roster?plant=${plant}&week=${week}`),
  });
}
export function useSetOverride() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (v: { person: string; date: string; shift: string | null; clear?: boolean }) =>
      v.clear
        ? api<void>(`/roster/overrides?person=${v.person}&date=${v.date}`, { method: "DELETE" })
        : api<unknown>("/roster/overrides", { method: "PUT", body: { person: v.person, date: v.date, shift: v.shift } }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["roster"] }),
  });
}
