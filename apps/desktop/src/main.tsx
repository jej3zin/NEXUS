import {AgentControlsPanel} from "./AgentControlsPanel";
import {AvatarPanel} from "./AvatarPanel";
import {AutonomyPreviewPanel} from "./AutonomyPreviewPanel";
import {CreativeIdeationPanel} from "./CreativeIdeationPanel";
import {LinuxDiagnosticsPanel} from "./LinuxDiagnosticsPanel";
import {MemoryPanel} from "./MemoryPanel";
import {GuardianPanel} from "./GuardianPanel";
import {AgentPanel} from "./AgentPanel";
import {LearningPanel} from "./LearningPanel";
import {ResourcesPanel} from "./ResourcesPanel";
import {IntegrationPanel} from "./IntegrationPanel";
import {ModelRouterPanel, type ChatRoute} from "./ModelRouterPanel";
import {AdvancedMemoryPanel} from "./AdvancedMemoryPanel";
import {useEffect, useLayoutEffect, useState} from "react";
import { BookOpen, FolderKanban, Globe2, House, ListTodo, Maximize2, Monitor, Settings2, Shield, Sparkles, Wifi, WifiOff } from "lucide-react";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { Home } from "./Home";
import {createRoot} from "react-dom/client";
import {invoke} from "@tauri-apps/api/core";
import {isHealthy} from "./health";
import {ResearchPanel} from "./ResearchPanel";
import {SkillsPanel} from "./SkillsPanel";
import {ProjectsPanel} from "./ProjectsPanel";
import {CognitionPanel} from "./CognitionPanel";
import {MetacognitionPanel} from "./MetacognitionPanel";
import "./style.css";
import {ChatPanel} from "./ChatPanel";
const pages = [
  { id: "tasks", label: "Tarefas", icon: ListTodo },
  { id: "workspace", label: "Workspace", icon: FolderKanban },
  { id: "home", label: "Início", icon: House },
  { id: "knowledge", label: "Conhecimento", icon: BookOpen },
  { id: "research", label: "Pesquisa", icon: Globe2 },
  { id: "cognition", label: "Cognição", icon: Sparkles },
  { id: "guardian", label: "Guardian", icon: Shield },
  { id: "monitor", label: "Monitor", icon: Monitor },
] as const;

type Page = (typeof pages)[number]["id"] | "settings";

const SCALE_KEY = "nexus-ui-scale";

function readScale() {
  try {
    const value = Number(window.localStorage.getItem(SCALE_KEY));
    if (value >= 80 && value <= 130 && value % 5 === 0) return value;
  } catch {
    // Storage can be unavailable in the WebView.
  }
  return 100;
}

function App() {
  const [{ page, visited }, setNavigation] = useState<{ page: Page; visited: ReadonlySet<Page> }>(
    () => ({ page: "home", visited: new Set(["home"]) }),
  );
  const [model, setModel] = useState("");
  const [routing, setRouting] = useState<ChatRoute | null>(null);
  const [health, setHealth] = useState<boolean | null>(null);
  const [status, setStatus] = useState("Não verificado");
  const [busy, setBusy] = useState(false);
  const [windowError, setWindowError] = useState("");
  const [scale, setScale] = useState(readScale);
  const [networkOnline, setNetworkOnline] = useState(() => navigator.onLine);

  async function check() {
    setBusy(true);
    try {
      const healthy = isHealthy(await invoke("backend_health"));
      setHealth(healthy);
      setStatus(healthy ? "Operacional" : "Resposta incompatível");
    } catch {
      setHealth(false);
      setStatus("Backend indisponível");
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    const update = () => setNetworkOnline(navigator.onLine);
    window.addEventListener("online", update);
    window.addEventListener("offline", update);
    void check();
    return () => {
      window.removeEventListener("online", update);
      window.removeEventListener("offline", update);
    };
  }, []);

  useEffect(() => {
    document.documentElement.style.zoom = String(scale / 100);
    try {
      window.localStorage.setItem(SCALE_KEY, String(scale));
    } catch {
      // The selected scale still applies to this session.
    }
  }, [scale]);

  useLayoutEffect(() => { window.scrollTo(0, 0); }, [page]);

  function navigate(next: Page) {
    setNavigation(previous => previous.page === next ? previous : {
      page: next,
      visited: previous.visited.has(next) ? previous.visited : new Set([...previous.visited, next]),
    });
  }

  async function toggleFullscreen() {
    setWindowError("");
    try {
      const window = getCurrentWindow();
      await window.setFullscreen(!await window.isFullscreen());
    } catch {
      setWindowError("Tela cheia indisponível.");
    }
  }

  const views = {
    tasks: <><AgentControlsPanel/><AgentPanel model={model}/><AutonomyPreviewPanel/></>,
    workspace: <ProjectsPanel/>,
    knowledge: <><MemoryPanel/><AdvancedMemoryPanel/><LearningPanel/></>,
    research: <><ResearchPanel/><SkillsPanel/></>,
    cognition: <><CognitionPanel/><CreativeIdeationPanel/><MetacognitionPanel/></>,
    guardian: <GuardianPanel/>,
    monitor: <><ResourcesPanel visible={page === "monitor"}/><LinuxDiagnosticsPanel/></>,
    settings: <><section className="scale-setting"><h2>Aparência</h2>
      <label>Escala da interface <input aria-label="Escala da interface" type="range" min={80} max={130}
        step={5} value={scale} onChange={event => setScale(Number(event.target.value))}/></label>
      <output>{scale}%</output><button onClick={() => setScale(100)}>Padrão</button>
    </section><AvatarPanel/><section><h2>Backend local</h2><p role="status">{status}</p>
      <button disabled={busy} onClick={check}>{busy ? "Verificando…" : "Verificar conexão"}</button>
    </section><IntegrationPanel/><ModelRouterPanel onApply={route => { setModel(route.model); setRouting(route); }}/></>,
  };

  return <main className="app-shell"><div className="main-column">
    <header className="topbar">
      <button className={page === "settings" ? "settings-trigger selected" : "settings-trigger"}
        aria-label="Configurações" data-tooltip="Configurações"
        aria-current={page === "settings" ? "page" : undefined} onClick={() => navigate("settings")}>
        <Settings2 size={19} aria-hidden="true"/>
      </button>
      <nav className="main-nav" aria-label="Navegação principal">
        {pages.map(({id, label, icon: Icon}) => <button key={id}
          className={page === id ? "selected" : undefined} aria-label={label} data-tooltip={label}
          aria-current={page === id ? "page" : undefined} onClick={() => navigate(id)}>
          <Icon size={19} aria-hidden="true"/>
        </button>)}
      </nav>
      <div className="topbar-right">
        <button className="fullscreen-trigger" aria-label="Alternar tela cheia" title="Alternar tela cheia"
          onClick={toggleFullscreen}><Maximize2 size={16} aria-hidden="true"/></button>
        <span className="connection"><span className={"status-dot " + (health === true ? "online" : health === false ? "offline" : "checking")}/>
          API {health === true ? "ONLINE" : health === false ? "OFFLINE" : "…"}
        </span>
        <span className="network-status" role="img" aria-label={networkOnline ? "Rede disponível" : "Sem rede"}>
          {networkOnline ? <Wifi size={16} aria-hidden="true"/> : <WifiOff size={16} aria-hidden="true"/>}
        </span>
      </div>
    </header>
    {windowError && <p className="window-error" role="alert">{windowError}</p>}
    <div className="content-area">
      <div hidden={page !== "home"}><Home api={health}/></div>
      {(Object.keys(views) as (keyof typeof views)[]).filter(id => visited.has(id)).map(id => <div key={id} hidden={page !== id}
        className="workspace-view">
        <div className="page-title-row"><h1>{id === "settings" ? "Configurações" : pages.find(item => item.id === id)?.label}</h1></div>
        <div className="foundation-panels">{views[id]}</div>
      </div>)}
    </div>
    <ChatPanel model={model} setModel={setModel} routing={routing} clearRouting={() => setRouting(null)}/>
  </div></main>;
}

createRoot(document.getElementById("root")!).render(<App/>);
