import { useEffect, useState } from "react";
import { nexusApi, type Memory, type Plan } from "./api";
import {
  Activity, ArrowUp, Brain, ChevronRight, Code2, Database, FileText,
  FolderKanban, GitBranch, Layers3, Plus, Search, Shield, Sparkles,
  Workflow, Wifi, WifiOff, House, ListTodo, BookOpen, Settings2,
} from "lucide-react";

type Section = "home" | "tasks" | "knowledge" | "settings";

const agents = [
  { name: "Core", role: "Orquestração", className: "agent-core", icon: Brain },
  { name: "Archivist", role: "Memória", className: "agent-archivist", icon: Database },
  { name: "Planner", role: "Planejamento", className: "agent-planner", icon: Workflow },
  { name: "Researcher", role: "Pesquisa", className: "agent-researcher", icon: Search },
  { name: "Developer", role: "Desenvolvimento", className: "agent-developer", icon: Code2 },
  { name: "Guardian", role: "Segurança", className: "agent-guardian", icon: Shield },
];

const tasks = [
  { title: "Conectar Planner ao Executor", detail: "Usar recomendação de ferramenta ao propor uma ação.", status: "Concluída", tag: "Agentes" },
  { title: "Exibir recomendações na interface", detail: "Mostrar ferramenta, justificativa e nível de confiança.", status: "Próxima", tag: "Interface" },
  { title: "Fluxo de aprovação de ações", detail: "Revisar argumentos e aprovar antes da execução.", status: "Planejada", tag: "Segurança" },
];

const knowledgeNodes = [
  { id: "core", label: "NEXUS Core", x: 50, y: 48, kind: "main" },
  { id: "memory", label: "Memória", x: 23, y: 24, kind: "node" },
  { id: "agents", label: "Agentes", x: 76, y: 20, kind: "node" },
  { id: "planner", label: "Planner", x: 82, y: 66, kind: "node" },
  { id: "vault", label: "Obsidian Vault", x: 22, y: 75, kind: "node" },
  { id: "guardian", label: "Guardian", x: 48, y: 88, kind: "node" },
];

function Home() {
  return (
    <section className="home-view">
      <div className="core-stage" aria-label="Núcleo NEXUS e agentes">
        <div className="ambient ambient-one" />
        <div className="ambient ambient-two" />
        <div className="core-orbit orbit-one" />
        <div className="core-orbit orbit-two" />
        <svg className="agent-connections" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
          <g className="connection-lines">
            <line x1="50" y1="50" x2="50" y2="16" />
            <line x1="50" y1="50" x2="15" y2="33" />
            <line x1="50" y1="50" x2="85" y2="33" />
            <line x1="50" y1="50" x2="15" y2="74" />
            <line x1="50" y1="50" x2="85" y2="78" />
            <line x1="50" y1="50" x2="50" y2="93" />
          </g>
          <ellipse className="orbit-track" cx="50" cy="50" rx="31" ry="27" />
          <g className="orbiting-particle"><circle cx="81" cy="50" r="1.15" /></g>
        </svg>
        <div className="core-halo" />
        <div className="core-sphere"><span>NEXUS</span></div>
        {agents.map((agent, index) => {
          const Icon = agent.icon;
          return (
            <div className={`agent-node ${agent.className}`} key={agent.name} title={agent.role} style={{ "--agent-index": index } as React.CSSProperties}>
              <Icon size={16} strokeWidth={1.7} />
              <span>{agent.name}</span>
            </div>
          );
        })}
      </div>

      <div className="home-status">
        <span><Activity size={14} /> Núcleo aguardando interação</span>
        <span className="status-divider" />
        <span>06 agentes definidos</span>
      </div>
    </section>
  );
}

function Tasks() {
  const [plans, setPlans] = useState<Plan[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    nexusApi.plans().then((data) => { if (active) { setPlans(data); setError(""); } })
      .catch((err: Error) => { if (active) setError(err.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);
  const completed = plans.filter((p) => p.status === "completed").length;
  const activePlans = plans.filter((p) => p.status === "active").length;
  const drafts = plans.filter((p) => p.status === "draft").length;
  const labels: Record<Plan["status"], string> = { draft: "Rascunho", active: "Em andamento", completed: "Concluído", paused: "Pausado", cancelled: "Cancelado" };
  return (
    <section className="workspace-view">
      <div className="page-topline"><span className="eyebrow">WORKSPACE / EXECUÇÃO</span><span className="subtle-count">{plans.length.toString().padStart(2, "0")} PLANOS</span></div>
      <div className="page-title-row"><div><h1>Tarefas</h1><p>Planos e progresso carregados diretamente do backend.</p></div><span className="api-live-label"><span className="live-dot" /> API CONECTADA</span></div>
      <div className="task-summary"><div><span className="summary-number">{completed.toString().padStart(2, "0")}</span><span>Concluídos</span></div><div><span className="summary-number">{activePlans.toString().padStart(2, "0")}</span><span>Em andamento</span></div><div><span className="summary-number">{drafts.toString().padStart(2, "0")}</span><span>Rascunhos</span></div></div>
      <div className="section-label">PLANOS DO NEXUS <span className="line" /></div>
      {loading ? <p className="api-message">Carregando planos...</p> : error ? <p className="api-error">{error}</p> : plans.length === 0 ? <p className="api-message">Ainda não existem planos. Eles aparecerão aqui quando forem criados pelo Planner.</p> : (
        <div className="task-list">{plans.map((plan, i) => <article className="task-card" key={plan.id}><div className="task-index">{String(i + 1).padStart(2, "0")}</div><div className="task-content"><div className="task-title-line"><h3>{plan.objective}</h3><span className={"task-status " + (plan.status === "completed" ? "done" : "")}>{labels[plan.status]}</span></div><p>{plan.summary}</p><div className="plan-progress"><span style={{ width: (plan.progress?.progress_percent ?? 0) + "%" }} /></div><small className="plan-progress-label">{plan.progress?.completed ?? 0} de {plan.progress?.total ?? 0} tarefas concluídas · {plan.progress?.progress_percent ?? 0}%</small></div></article>)}</div>
      )}
      <div className="approval-note"><Shield size={17} /><div><strong>Controle humano ativo</strong><p>Planos e ações continuam sujeitos às aprovações previstas no backend.</p></div></div>
    </section>
  );
}
function Knowledge() {
  const [memories, setMemories] = useState<Memory[]>([]);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    const timer = window.setTimeout(() => {
      setLoading(true);
      nexusApi.memories(query.trim()).then((data) => { if (active) { setMemories(data); setError(""); } })
        .catch((err: Error) => { if (active) setError(err.message); })
        .finally(() => { if (active) setLoading(false); });
    }, query ? 250 : 0);
    return () => { active = false; window.clearTimeout(timer); };
  }, [query]);
  return (
    <section className="workspace-view knowledge-view">
      <div className="page-topline"><span className="eyebrow">KNOWLEDGE / ESTRUTURA</span><span className="subtle-count">MAPA LOCAL</span></div>
      <div className="page-title-row">
        <div><h1>Conhecimento</h1><p>Veja como as partes do NEXUS se conectam.</p></div>
        <button className="quiet-button"><GitBranch size={15} /> Explorar</button>
      </div>
      <div className="graph-panel">
        <div className="graph-toolbar"><span><span className="live-dot" /> MAPA DE CONEXÕES</span><span>Visão geral <ChevronRight size={13} /></span></div>
        <div className="knowledge-graph">
          <svg className="graph-lines" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
            <line x1="50" y1="48" x2="23" y2="24" /><line x1="50" y1="48" x2="76" y2="20" />
            <line x1="50" y1="48" x2="82" y2="66" /><line x1="50" y1="48" x2="22" y2="75" />
            <line x1="50" y1="48" x2="48" y2="88" /><line x1="23" y1="24" x2="22" y2="75" />
            <line x1="76" y1="20" x2="82" y2="66" />
          </svg>
          {knowledgeNodes.map((node) => (
            <div key={node.id} className={`knowledge-node ${node.kind}`} style={{ left: `${node.x}%`, top: `${node.y}%` }}>
              <span className="node-point" />{node.label}
            </div>
          ))}
        </div>
        <div className="graph-footer"><span><span className="legend-dot" /> Núcleo principal</span><span><span className="legend-dot muted" /> Componentes conectados</span><span>06 nós · 07 conexões</span></div>
      </div>
      <div className="section-label">FONTES DO SISTEMA <span className="line" /></div>
      <div className="source-list">
        <div><FileText size={17} /><span><strong>Obsidian Vault</strong><small>Memória narrativa em Markdown</small></span><span className="source-state">LOCAL</span></div>
        <div><Database size={17} /><span><strong>SQLite</strong><small>Estado operacional e histórico</small></span><span className="source-state">LOCAL</span></div>
        <div><Layers3 size={17} /><span><strong>Índice vetorial</strong><small>Busca semântica reconstruível</small></span><span className="source-state">LOCAL</span></div>
      </div>
      <div className="section-label memory-heading">MEMÓRIAS REGISTRADAS <span className="line" /></div>
      <div className="memory-search"><Search size={15} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Buscar nas memórias..." aria-label="Buscar memórias" /></div>
      {loading ? <p className="api-message">Carregando memórias...</p> : error ? <p className="api-error">{error}</p> : memories.length === 0 ? <p className="api-message">Nenhuma memória encontrada.</p> : (
        <div className="memory-list">{memories.map((memory) => <article className="memory-card" key={memory.id}><div className="memory-meta"><span>{memory.type.toUpperCase()}</span><span>{new Date(memory.created_at).toLocaleDateString("pt-BR")}</span></div><p>{memory.content}</p>{memory.project && <small>Projeto: {memory.project}</small>}</article>)}</div>
      )}
    </section>
  );
}
function Settings() {
  const groups = [
    { icon: Brain, title: "Sistema e modelos", detail: "Modelo local, provedor de IA e parâmetros de inferência." },
    { icon: Database, title: "Memória e armazenamento", detail: "Obsidian Vault, banco SQLite e índice vetorial." },
    { icon: Wifi, title: "Rede e privacidade", detail: "Modo offline, acesso à internet e domínios autorizados." },
    { icon: Shield, title: "Agentes e permissões", detail: "Autonomia, ferramentas disponíveis e aprovações humanas." },
  ];
  return (
    <section className="workspace-view settings-view">
      <div className="page-topline"><span className="eyebrow">NEXUS / PREFERÊNCIAS</span><span className="subtle-count">CONFIGURAÇÃO LOCAL</span></div>
      <div className="page-title-row">
        <div><h1>Configurações</h1><p>Centralize o comportamento, a memória e a segurança do NEXUS.</p></div>
      </div>
      <div className="settings-list">
        {groups.map(({ icon: Icon, title, detail }) => (
          <article className="settings-card" key={title}>
            <span className="settings-icon"><Icon size={18} /></span>
            <span className="settings-copy"><strong>{title}</strong><small>{detail}</small></span>
            <span className="settings-status">SEÇÃO PREPARADA</span>
          </article>
        ))}
      </div>
      <p className="settings-footnote">As opções serão ativadas conforme cada módulo de configuração for integrado ao backend.</p>
    </section>
  );
}

function App() {
  const [section, setSection] = useState<Section>("home");
  const [message, setMessage] = useState("");
  const [serverOnline, setServerOnline] = useState<boolean | null>(null);
  const [networkOnline, setNetworkOnline] = useState(() => navigator.onLine);
  useEffect(() => {
    const apiUrl = import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000";
    let active = true;
    const checkServer = async () => {
      try {
        const response = await fetch(apiUrl + "/health", { signal: AbortSignal.timeout(2500) });
        if (active) setServerOnline(response.ok);
      } catch { if (active) setServerOnline(false); }
    };
    const updateNetwork = () => setNetworkOnline(navigator.onLine);
    window.addEventListener("online", updateNetwork);
    window.addEventListener("offline", updateNetwork);
    void checkServer();
    const interval = window.setInterval(checkServer, 10000);
    return () => { active = false; window.clearInterval(interval); window.removeEventListener("online", updateNetwork); window.removeEventListener("offline", updateNetwork); };
  }, []);
  return (
    <main className="app-shell">
      <div className="main-column">
        <header className="topbar">
          <button type="button" className={`settings-trigger ${section === "settings" ? "selected" : ""}`} onClick={() => setSection("settings")} aria-label="Configurações" data-tooltip="Configurações" title="Configurações"><Settings2 size={19} strokeWidth={1.8} /></button>
          <nav className="main-nav" aria-label="Navegação principal">
            <button type="button" className={section === "tasks" ? "selected" : ""} onClick={() => setSection("tasks")} aria-label="Tarefas" data-tooltip="Tarefas" title="Tarefas"><ListTodo size={19} strokeWidth={1.8} /></button>
            <button type="button" className={section === "home" ? "selected" : ""} onClick={() => setSection("home")} aria-label="Início" data-tooltip="Início" title="Início"><House size={19} strokeWidth={1.8} /></button>
            <button type="button" className={section === "knowledge" ? "selected" : ""} onClick={() => setSection("knowledge")} aria-label="Knowledge" data-tooltip="Knowledge" title="Knowledge"><BookOpen size={19} strokeWidth={1.8} /></button>
          </nav>
          <div className="topbar-right">
            <span className="connection" title="Estado do servidor local"><span className={"status-dot " + (serverOnline === true ? "online" : serverOnline === false ? "offline" : "checking")} />SERVIDOR {serverOnline === true ? "ONLINE" : serverOnline === false ? "OFFLINE" : "VERIFICANDO"}</span>
            <span className="network-status" title={networkOnline ? "Conexão de rede disponível" : "Sem conexão de rede"}>{networkOnline ? <Wifi size={17} /> : <WifiOff size={17} />}<span>{networkOnline ? "CONECTADO" : "SEM REDE"}</span></span>
          </div>
        </header>
        <div className="content-area">{section === "home" ? <Home /> : section === "tasks" ? <Tasks /> : section === "knowledge" ? <Knowledge /> : <Settings />}</div>
        <div className="chat-dock">
          <div className="chat-context"><Sparkles size={14} /><span>CONVERSAR COM O NEXUS</span><span className="context-hint">INTERFACE EM PREPARAÇÃO</span></div>
          <form className="chat-input-wrap" onSubmit={(event) => { event.preventDefault(); setMessage(""); }}>
            <input value={message} onChange={(event) => setMessage(event.target.value)} placeholder="Escreva uma mensagem..." aria-label="Mensagem para o NEXUS" />
            <button type="button" className="attach-button" title="Adicionar contexto"><Plus size={17} /></button>
            <button type="submit" className="send-button" aria-label="Enviar mensagem" disabled={!message.trim()}><ArrowUp size={17} /></button>
          </form>
          <p className="chat-footnote">O NEXUS ainda não está conectado a esta caixa de conversa.</p>
        </div>
      </div>
    </main>
  );
}
export default App;