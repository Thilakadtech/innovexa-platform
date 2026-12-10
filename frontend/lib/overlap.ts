// Client for the duplicate & overlap detection API (/api/overlap).
import { apiFetch } from "@/lib/api";

export type Level = "duplicate" | "overlapping" | "related";
// Per-dimension similarity, 0..1; null = not stated on one side.
export interface Dimensions { problem: number | null; solution: number | null; users: number | null; outcome: number | null }

export interface Match {
  idea_id: string; title: string; department: string; status: string;
  similarity: number; level: Level; reasons: string[]; shared_aspects: string[];
  overlap_type?: "same_problem" | "overlapping_solution" | "complementary"; strength?: string;
  suggested_action?: string; differences?: string[]; dimensions?: Dimensions; semantic?: number;
}
export interface Pair { a: string; b: string; similarity: number; level: Level | "unrelated"; already_linked?: boolean; dimensions?: Dimensions }
export interface Cluster {
  idea_ids: string[]; titles: Record<string, string>; max_similarity: number;
  details: Record<string, { department: string; description: string; status: string }>;
  pairs: Pair[]; shared_aspects: string[]; suggested_action: string;
}
export interface ClustersResponse { provider: string | null; thresholds: Record<string, number>; clusters: Cluster[] }
export interface Explanation {
  idea_ids: string[]; explanation_source: string; embedding_provider: string; pairwise: Pair[];
  relationship: "duplicate" | "overlapping" | "complementary" | "distinct"; common_goal: string;
  overlaps: { aspect: string; detail: string; idea_ids: string[] }[];
  differences: { idea_id: string; unique_contribution: string }[];
  conflicts: string[]; recommendation: "merge" | "link" | "keep_separate"; rationale: string;
}
export interface MergeDraft {
  source_ids: string[]; draft_source: string; contributors: string[]; warnings: string[];
  title: string; department: string; description: string; expected_impact: string;
  kept_from: { idea_id: string; contribution: string }[]; impact_note: string;
}
export interface EngineStatus {
  embedding_provider: "gemini" | "openai" | "local" | string; model: string | null; ok: boolean; error: string | null;
  dimensions?: number;
}
export interface IdeaFields { title: string; department: string; description: string; expected_impact: string }
export interface LinkItem {
  link_id: number; idea_id: string; similarity: number | null; note: string | null;
  status?: "confirmed" | "requested"; confirmed_by?: string | null; created_by?: string | null; relation?: string | null;
}
export interface LinksView { idea_id: string; related: LinkItem[]; merged_into: LinkItem | null; merged_from: LinkItem[] }

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res: unknown = await apiFetch(`/api/overlap${path}`, {
    ...init, headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  // apiFetch may return a Response or already-parsed JSON; support both.
  if (res instanceof Response) {
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error((body as { detail?: string }).detail ?? res.statusText);
    return body as T;
  }
  return res as T;
}
const post = <T,>(path: string, body: unknown) => call<T>(path, { method: "POST", body: JSON.stringify(body) });

export const overlapApi = {
  config: () => call<{ embedding_provider: string; llm_provider: string; thresholds: Record<string, number> }>("/config"),
  check: (f: IdeaFields & { exclude_id?: string; details?: Record<string, string | null | undefined> }) => post<{ matches: Match[] }>("/check", f),
  similar: (id: string) => call<{ matches: Match[] }>(`/ideas/${id}/similar`),
  clusters: () => call<ClustersResponse>("/clusters"),
  status: () => call<EngineStatus>("/status"),
  explain: (ids: string[]) => post<Explanation>("/explain", { idea_ids: ids }),
  mergePreview: (ids: string[]) => post<MergeDraft>("/merge/preview", { idea_ids: ids }),
  merge: (ids: string[], f: IdeaFields, merged_by?: string) =>
    post<{ merged_idea_id: string; source_ids: string[]; contributors: string }>("/merge", { idea_ids: ids, ...f, merged_by }),
  link: (source_id: string, target_id: string, note?: string, created_by?: string) =>
    post<{ link_id: number; status: string }>("/links", { source_id, target_id, note, created_by }),
  confirm: (link_id: number) => post<{ link_id: number; status: string }>(`/links/${link_id}/confirm`, {}),
  unlink: (link_id: number) => call<{ deleted: number }>(`/links/${link_id}`, { method: "DELETE" }),
  links: (id: string) => call<LinksView>(`/ideas/${id}/links`),
};

export const pct = (x: number) => `${Math.round(x * 100)}%`;
export const levelClass: Record<string, string> = {
  duplicate: "bg-orange-100 text-orange-800 border-orange-200",
  overlapping: "bg-amber-100 text-amber-800 border-amber-200",
  related: "bg-blue-100 text-blue-800 border-blue-200",
  complementary: "bg-blue-100 text-blue-800 border-blue-200",
  distinct: "bg-green-100 text-green-800 border-green-200",
  unrelated: "bg-muted text-muted-foreground",
};
