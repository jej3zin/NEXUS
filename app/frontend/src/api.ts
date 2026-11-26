const API_BASE = (import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  if (!response.ok) {
    let detail = `Erro HTTP ${response.status}`;
    try {
      const body = await response.json();
      detail = body.detail ?? detail;
    } catch { /* resposta sem JSON */ }
    throw new Error(detail);
  }
  return response.json() as Promise<T>;
}

export type Memory = {
  id: string;
  type: string;
  content: string;
  source: string;
  project: string | null;
  created_at: string;
};

export type Plan = {
  id: string;
  objective: string;
  summary: string;
  status: "draft" | "active" | "completed" | "paused" | "cancelled";
  progress?: {
    total: number;
    completed: number;
    blocked: number;
    in_progress: number;
    pending: number;
    progress_percent: number;
  };
};

export const nexusApi = {
  health: () => request<{ status: string }>("/health"),
  memories: (query = "") => request<Memory[]>(
    query ? `/memories/search?q=${encodeURIComponent(query)}&limit=30` : "/memories?limit=50"
  ),
  plans: () => request<Plan[]>("/agents/planner/plans?limit=50"),
};
