import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

const BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? "";

async function api<T>(path: string, opts: RequestInit = {}): Promise<T> {
  const res = await fetch(BASE + path, {
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  if (!res.ok) throw new Error(`${res.status}: ${await res.text()}`);
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export interface QueueItem {
  id: number;
  page_id: number;
  path: string;
  title: string | null;
  page_type: string;
  flag_type: string;
  severity: string;
  score: number;
  status: string;
  detected_at: string;
  evidence: Record<string, unknown>;
  latest_suggestion_status: string | null;
}

export interface Flag {
  id: number;
  flag_type: string;
  severity: string;
  score: number;
  status: string;
  evidence: Record<string, unknown>;
  detected_at: string;
  last_evaluated_at: string;
  snooze_until: string | null;
  dismissed_reason: string | null;
}

export interface Recommendation {
  type: string;
  priority: string;
  detail: string;
  target_queries?: string[];
}

export interface Suggestion {
  id: number;
  flag_id: number | null;
  version: number;
  status: string;
  suggested_title: string | null;
  suggested_meta: string | null;
  summary: string | null;
  recommendations: Recommendation[] | null;
  internal_link_targets: unknown[] | null;
  edited_title: string | null;
  edited_meta: string | null;
  edited_payload: Record<string, unknown> | null;
  model: string | null;
  cost_usd: number | null;
  generated_at: string | null;
}

export interface ReviewEvent {
  id: number;
  entity_type: string;
  entity_id: number;
  user_email: string;
  action: string;
  from_status: string | null;
  to_status: string | null;
  detail: Record<string, unknown> | null;
  created_at: string;
}

export interface Page {
  id: number;
  canonical_url: string;
  path: string;
  page_type: string;
  title: string | null;
  meta_description: string | null;
  h1: string | null;
  word_count: number | null;
  published_at: string | null;
  last_updated_at: string | null;
}

export interface MetricPoint {
  date: string;
  value: number;
}

export interface PageDetail {
  page: Page;
  metrics: Record<string, MetricPoint[]>;
  flags: Flag[];
  suggestions: Suggestion[];
  events: ReviewEvent[];
}

export interface QueueFilters {
  status?: string[];
  flag_type?: string;
  min_score?: number;
  sort?: string;
}

function qs(filters: QueueFilters): string {
  const p = new URLSearchParams();
  filters.status?.forEach((s) => p.append("status", s));
  if (filters.flag_type) p.set("flag_type", filters.flag_type);
  if (filters.min_score != null) p.set("min_score", String(filters.min_score));
  if (filters.sort) p.set("sort", filters.sort);
  return p.toString();
}

export function useFlags(filters: QueueFilters) {
  return useQuery({
    queryKey: ["flags", filters],
    queryFn: () => api<QueueItem[]>(`/flags?${qs(filters)}`),
  });
}

export function usePage(id: number) {
  return useQuery({
    queryKey: ["page", id],
    queryFn: () => api<PageDetail>(`/pages/${id}`),
  });
}

function usePageMutation<T>(pageId: number, fn: (vars: T) => Promise<unknown>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["page", pageId] });
      qc.invalidateQueries({ queryKey: ["flags"] });
    },
  });
}

export function useDismissFlag(pageId: number) {
  return usePageMutation(pageId, (vars: { id: number; reason: string }) =>
    api(`/flags/${vars.id}/dismiss`, { method: "POST", body: JSON.stringify({ reason: vars.reason }) }),
  );
}

export function useSnoozeFlag(pageId: number) {
  return usePageMutation(pageId, (vars: { id: number; until: string }) =>
    api(`/flags/${vars.id}/snooze`, { method: "POST", body: JSON.stringify({ until: vars.until }) }),
  );
}

export function useReviewFlag(pageId: number) {
  return usePageMutation(pageId, (vars: { id: number }) =>
    api(`/flags/${vars.id}/review`, { method: "POST" }),
  );
}

export function useApproveSuggestion(pageId: number) {
  return usePageMutation(pageId, (vars: { id: number }) =>
    api(`/suggestions/${vars.id}/approve`, { method: "POST" }),
  );
}

export function useEditSuggestion(pageId: number) {
  return usePageMutation(pageId, (vars: { id: number; title?: string; meta?: string }) =>
    api(`/suggestions/${vars.id}/edit`, {
      method: "POST",
      body: JSON.stringify({ title: vars.title, meta: vars.meta }),
    }),
  );
}

export function useDismissSuggestion(pageId: number) {
  return usePageMutation(pageId, (vars: { id: number }) =>
    api(`/suggestions/${vars.id}/dismiss`, { method: "POST" }),
  );
}

export function useRegenerate(pageId: number) {
  return usePageMutation<void>(pageId, () =>
    api(`/pages/${pageId}/regenerate`, { method: "POST" }),
  );
}
