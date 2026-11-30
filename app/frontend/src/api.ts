const API_BASE = (import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

declare global {
  interface Window {
    __TAURI__?: {
      core?: {
        invoke<T>(command: string, args?: Record<string, unknown>): Promise<T>;
      };
    };
  }
}

let apiTokenPromise: Promise<string> | null = null;

async function getApiToken(): Promise<string> {
  const invoke = window.__TAURI__?.core?.invoke;
  if (!invoke) {
    throw new Error("O acesso à API protegida exige o aplicativo desktop NEXUS.");
  }
  if (!apiTokenPromise) {
    apiTokenPromise = invoke<string>("get_api_token").catch((error) => {
      apiTokenPromise = null;
      throw new Error(String(error));
    });
  }
  return apiTokenPromise;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    const token = await getApiToken();
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
        ...init?.headers,
      },
    });
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error(
        `Não foi possível conectar à API do NEXUS em ${API_BASE}. ` +
        "Verifique se o backend FastAPI está iniciado e se a porta 8000 está acessível. " +
        "Se o backend estiver ativo, confira a origem do frontend nas configurações de CORS."
      );
    }
    throw error;
  }
  if (!response.ok) {
    let detail = `Erro HTTP ${response.status}`;
    try { const body = await response.json(); detail = body.detail ?? detail; } catch { /* resposta sem JSON */ }
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}
const json = (body: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(body) });

export type Memory = { id: string; type: string; content: string; source: string; project: string | null; status: string; created_at: string; excerpt?: string };
export type MemoryInput = Pick<Memory, "type" | "content" | "source" | "project">;
export type PlanTask = { id: string; plan_id: string; title: string; description: string; priority: string; status: string; notes?: string | null; recommended_tool?: string | null; tool_recommendation_reason?: string | null; tool_recommendation_score?: number | null; tool_recommendation_samples?: number };
export type Plan = { id: string; objective: string; summary: string; created_at?: string; updated_at?: string; status: "draft" | "active" | "completed" | "paused" | "cancelled"; progress?: { total: number; completed: number; blocked: number; in_progress: number; pending: number; progress_percent: number }; tasks?: PlanTask[] };
export type ExecutionAction = { id: string; task_id: string; tool: string; arguments: string; status: string; result?: string | null; error?: string | null; created_at: string; updated_at: string; duration_seconds?: number | null };
export type Suggestion = { id: string; memory_a_id: string; memory_b_id: string; kind: string; confidence: number; reason: string; status: string; created_at: string };
export type ChatMessage = { role: "user" | "assistant"; content: string };
export type MemoryRelation = { id:string; relation_type:string; description:string|null; direction:string; related_memory_id:string; related_memory_type:string; related_memory_content:string };
export type PlanDetail = { plan:Plan; tasks:PlanTask[]; progress:Plan["progress"] };
export type PlannerLearning = { totals:Record<string,number>; common_blockers:unknown[]; average_completion_times:unknown[]; execution_statistics:unknown[]; recent_execution_failures:unknown[] };
export type RuntimeStatus = { api: string; ollama: { online: boolean; models: string[] }; configured_model: string; offline_mode: boolean; executor: { shell_access: boolean; allowed_areas: string[] } };
export type SystemInventory = {
  collected_at: string;
  scope: string;
  operating_system: { name: string; id: string; version: string; kernel: string; platform: string };
  cpu: { model: string; logical_cores: number; architecture: string };
  memory: { total_bytes: number; available_bytes: number; used_bytes: number };
  gpus: { name: string; vendor_id: string; device_id: string }[];
  storage_devices: { name: string; model: string; size_bytes: number; rotational: boolean | null }[];
  filesystem_usage: Record<string, { path: string; total_bytes: number; used_bytes: number; free_bytes: number }>;
  software: { managers_detected: string[]; installed_count: number; packages: string[]; truncated: boolean };
  processes: { running_count: number; top_processes: { name: string; instances: number }[] };
};

export const nexusApi = {
  toggleFullscreen: () => {
    const invoke=window.__TAURI__?.core?.invoke;
    if(!invoke) return Promise.reject(new Error("Tela cheia disponível somente no aplicativo desktop."));
    return invoke<boolean>("toggle_fullscreen");
  },
  health: () => request<{ status: string }>("/health"),
  runtimeStatus: () => request<RuntimeStatus>("/system/status"),
  systemInventory: () => request<SystemInventory>("/system/inventory"),
  memories: (query = "") => request<Memory[]>(query ? `/memories/search?q=${encodeURIComponent(query)}&limit=30` : "/memories?limit=50"),
  semanticSearch: (query: string) => request<unknown>(`/memories/semantic-search?q=${encodeURIComponent(query)}&limit=20`),
  hybridSearch: (query: string) => request<unknown>(`/memories/hybrid-search?q=${encodeURIComponent(query)}&limit=20`),
  indexAllMemories: () => request<{total:number;indexed:number;failures:unknown[]}>("/memories/index-all", json({})),
  analyzeLatest: () => request<{latest_memory:Memory;candidates_analyzed:number;unrelated_ignored:number;suggestions:unknown[];automatically_saved:boolean}>("/intelligence/analyze-latest", json({})),
  memoryRelations: (id:string) => request<MemoryRelation[]>(`/memories/${encodeURIComponent(id)}/relations`),
  createRelation: (source_memory_id:string,target_memory_id:string,relation_type:string,description:string) => request("/memories/relations",json({source_memory_id,target_memory_id,relation_type,description})),
  createMemory: (data: MemoryInput) => request<{ id: string; message: string }>("/memories", json(data)),
  updateMemory: (id: string, data: MemoryInput) => request<{ id: string; message: string }>(`/memories/${encodeURIComponent(id)}`, { method: "PUT", body: JSON.stringify(data) }),
  deleteMemory: (id: string) => request<{ id: string; message: string }>(`/memories/${encodeURIComponent(id)}`, { method: "DELETE" }),
  suggestions: () => request<Suggestion[]>("/intelligence/suggestions?status=pending&limit=50"),
  runArchivist: () => request<Record<string, unknown>>("/agents/archivist/run", json({})),
  reviewSuggestion: (id: string, action: "approve" | "reject" | "defer") => request(`/intelligence/suggestions/${encodeURIComponent(id)}/review`, json({ action })),
  plans: () => request<Plan[]>("/agents/planner/plans?limit=50"),
  planDetail: (id:string) => request<PlanDetail>(`/agents/planner/plans/${encodeURIComponent(id)}`),
  plannerLearning: () => request<PlannerLearning>("/agents/planner/learning"),
  createPlan: (objective: string) => request<{ plan_id: string; status: string; requires_approval: boolean }>("/agents/planner/plans", json({ objective })),
  approvePlan: (id: string) => request(`/agents/planner/plans/${encodeURIComponent(id)}/approve`, json({})),
  updateTask: (id: string, status: string, notes?: string) => request(`/agents/planner/tasks/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify({ status, notes }) }),
  executableTasks: () => request<PlanTask[]>("/agents/executor/tasks"),
  tools: () => request<{ tools: { name: string; description: string }[]; allowed_areas: string[]; shell_access: boolean }>("/agents/executor/tools"),
  actions: () => request<ExecutionAction[]>("/agents/executor/actions"),
  proposeAction: (taskId: string, tool: string | undefined, arguments_: Record<string, unknown>) => request<{ action_id: string; status: string }>(`/agents/executor/tasks/${encodeURIComponent(taskId)}/propose`, json({ tool, arguments: arguments_ })),
  approveAction: (id: string) => request(`/agents/executor/actions/${encodeURIComponent(id)}/approve`, json({})),
  rejectAction: (id: string) => request(`/agents/executor/actions/${encodeURIComponent(id)}/reject`, json({})),
  monitorOverview: () => request<MonitorOverview>("/monitor/overview"),
  maintenanceReport: () => request<MaintenanceReport>("/maintenance/report"),
  webSettings: () => request<WebSettings>("/web/settings"),
  updateWebSettings: (settings:Omit<WebSettings,"updated_at">) => request<WebSettings>("/web/settings", {method:"PUT",body:JSON.stringify(settings)}),
  searchWeb: (q:string) => request<WebSearchResult>(`/web/search?q=${encodeURIComponent(q)}`),
  researchWeb: (url:string,save_to_memory:boolean) => request<WebSource>("/web/research",json({url,save_to_memory})),
  webSources: () => request<WebSource[]>("/web/sources"),
  workspaceProjects: () => request<WorkspaceProject[]>("/workspace/projects"),
  createWorkspaceProject: (data:Omit<WorkspaceProject,"id"|"status"|"created_at"|"updated_at">) => request<WorkspaceProject>("/workspace/projects",json(data)),
  workspacePages: () => request<WorkspacePage[]>("/workspace/pages"),
  createWorkspacePage: (data:Omit<WorkspacePage,"id"|"created_at"|"updated_at">) => request<WorkspacePage>("/workspace/pages",json(data)),
  updateWorkspacePage: (id:string,data:Omit<WorkspacePage,"id"|"created_at"|"updated_at">) => request<WorkspacePage>(`/workspace/pages/${encodeURIComponent(id)}`,{method:"PUT",body:JSON.stringify(data)}),
  searchWorkspace: (q:string) => request<{pages:WorkspacePage[];projects:WorkspaceProject[]}>(`/workspace/search?q=${encodeURIComponent(q)}`),
  scheduledJobs: (sortBy:"date"|"priority"|"manual"="date") => request<ScheduledJob[]>(`/scheduler/jobs?include_disabled=false&sort_by=${sortBy}`),
  createScheduledJob: (job: ScheduledJobInput) => request<ScheduledJob>("/scheduler/jobs",json(job)),
  setScheduledJobPaused: (id: string, paused: boolean) => request<{id: string; paused: boolean}>(
    `/scheduler/jobs/${encodeURIComponent(id)}/pause`, {method: "PUT", body: JSON.stringify({paused})}
  ),
  cancelScheduledJob: (id:string) => request<{cancelled:boolean;id:string}>(`/scheduler/jobs/${encodeURIComponent(id)}`,{method:"DELETE"}),
  notifications: () => request<NotificationItem[]>("/notifications?unread_only=false"),
  markNotificationRead: (id:string) => request<{read:boolean;id:string}>(`/notifications/${encodeURIComponent(id)}/read`,json({})),
  developerProposals: () => request<DeveloperProposal[]>("/developer/proposals?limit=100"),
  analyzeCode: (file_paths:string[],focus:string) => request<DeveloperProposal|{status:"no_changes";summary:string}>("/developer/analyze",json({file_paths,focus})),
  reviewDeveloperChange: (proposalId:string,changeId:string,decision:"approve"|"reject") => request<DeveloperProposal>(`/developer/proposals/${encodeURIComponent(proposalId)}/changes/${encodeURIComponent(changeId)}/review`,json({decision})),
  chat: (messages: ChatMessage[]) => request<{ role: "assistant"; content: string }>("/chat", json({ messages })),
};
export type DeveloperChange = { id:string; file_path:string; explanation:string; diff:string; status:string; applied_at?:string|null; error?:string|null };
export type DeveloperProposal = { id:string; summary:string; rationale:string; benefit:string; impact:string; risk:string; tests:string[]; status:string; created_at:string; changes:DeveloperChange[] };

export type ScheduledJob = {id:string;title:string;description:string;job_type:"reminder"|"maintenance_check";recurrence:"once"|"daily"|"weekly";next_run_at:string;timezone_name:string;priority:number;manual_order:number;project_id:string|null;enabled:boolean|number;paused?:boolean|number;created_at:string;last_run_at:string|null;run_count:number};
export type NotificationItem = {id:string;job_id:string|null;title:string;message:string;created_at:string;read_at:string|null;severity:"info"|"warning"};

export type MonitorOverview = {checked_at:string;api:string;agents:unknown[];tasks:unknown[];scheduled_jobs:ScheduledJob[];unread_notifications:NotificationItem[];system:SystemInventory};
export type MaintenanceReport = {checked_at:string;distribution:{id:string;name:string};package_manager:string|null;nexus_version:string;desktop_notifications:{available:boolean;provider:string};updates:{check_available:boolean;returncode:number|null;count:number;packages:string[];error:string};nexus_service:{available:boolean;active:boolean;state:string};policy:string};
export type WebSettings = {enabled:boolean;allowed_domains:string[];updated_at:string};
export type WebSource = {id:string;url:string;domain:string;title:string;excerpt:string;content?:string;content_type:string;fetched_at:string;memory_id?:string|null};
export type WorkspaceProject = {id:string;title:string;description:string;status:string;priority:number;due_at:string|null;created_at:string;updated_at:string};
export type WorkspacePage = {id:string;project_id:string|null;title:string;content:string;tags:string[];created_at:string;updated_at:string};

export type WebSearchResult = {query:string;provider:string;searched_at:string;results:{title:string;url:string;snippet:string}[]};

export type ScheduledJobInput = {title:string;description:string;scheduled_at:string;recurrence:"once"|"daily"|"weekly";job_type:"reminder"|"maintenance_check";timezone_name:string;priority:number;manual_order:number;project_id:string|null;desktop_notification?:boolean};
