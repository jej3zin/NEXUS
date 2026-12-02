import { Component, lazy, Suspense, useEffect, useRef, useState, type ReactNode } from "react";
import { Camera, BookOpen, FolderKanban, Globe2, House, ListTodo, Maximize2, Monitor, Settings2, Shield, Sparkles, Wifi, WifiOff } from "lucide-react";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { Home } from "./Home";
import {createRoot} from "react-dom/client";
import {invoke} from "@tauri-apps/api/core";
import {isHealthy} from "./health";
import "./style.css";
import {ChatPanel} from "./ChatPanel";
import { inspectAttachment, type Attachment } from "./attachment";
import type { ChatRoute } from "./ModelRouterPanel";

const DeviceCapabilitiesPanel = lazy(() => import("./DeviceCapabilitiesPanel").then(module => ({ default: module.DeviceCapabilitiesPanel })));
const FederationExchangePanel = lazy(() => import("./FederationExchangePanel").then(module => ({ default: module.FederationExchangePanel })));
const DatabaseCheckPanel = lazy(() => import("./DatabaseCheckPanel").then(module => ({ default: module.DatabaseCheckPanel })));
const AgendaPanel = lazy(() => import("./AgendaPanel").then(module => ({ default: module.AgendaPanel })));
const AgentControlsPanel = lazy(() => import("./AgentControlsPanel").then(module => ({ default: module.AgentControlsPanel })));
const AvatarPanel = lazy(() => import("./AvatarPanel").then(module => ({ default: module.AvatarPanel })));
const AutonomyPreviewPanel = lazy(() => import("./AutonomyPreviewPanel").then(module => ({ default: module.AutonomyPreviewPanel })));
const CreativeIdeationPanel = lazy(() => import("./CreativeIdeationPanel").then(module => ({ default: module.CreativeIdeationPanel })));
const LinuxDiagnosticsPanel = lazy(() => import("./LinuxDiagnosticsPanel").then(module => ({ default: module.LinuxDiagnosticsPanel })));
const MemoryPanel = lazy(() => import("./MemoryPanel").then(module => ({ default: module.MemoryPanel })));
const GuardianPanel = lazy(() => import("./GuardianPanel").then(module => ({ default: module.GuardianPanel })));
const AgentPanel = lazy(() => import("./AgentPanel").then(module => ({ default: module.AgentPanel })));
const LearningPanel = lazy(() => import("./LearningPanel").then(module => ({ default: module.LearningPanel })));
const ResourcesPanel = lazy(() => import("./ResourcesPanel").then(module => ({ default: module.ResourcesPanel })));
const IntegrationPanel = lazy(() => import("./IntegrationPanel").then(module => ({ default: module.IntegrationPanel })));
const ModelRouterPanel = lazy(() => import("./ModelRouterPanel").then(module => ({ default: module.ModelRouterPanel })));
const AdvancedMemoryPanel = lazy(() => import("./AdvancedMemoryPanel").then(module => ({ default: module.AdvancedMemoryPanel })));
const ResearchPanel = lazy(() => import("./ResearchPanel").then(module => ({ default: module.ResearchPanel })));
const SkillsPanel = lazy(() => import("./SkillsPanel").then(module => ({ default: module.SkillsPanel })));
const WorkspacePanel = lazy(() => import("./WorkspacePanel").then(module => ({ default: module.WorkspacePanel })));
const CognitionPanel = lazy(() => import("./CognitionPanel").then(module => ({ default: module.CognitionPanel })));
const MetacognitionPanel = lazy(() => import("./MetacognitionPanel").then(module => ({ default: module.MetacognitionPanel })));

const CameraPanel = lazy(() => import("./CameraPanel").then(module => ({ default: module.CameraPanel })));
const FileAttachmentPanel = lazy(() => import("./FileAttachmentPanel").then(module => ({ default: module.FileAttachmentPanel })));

const pages = [
  { id: "media", label: "Câmera e arquivos", icon: Camera },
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
const DESKTOP_MOTION_KEY = "nexus.desktop.motion.v1";

class PanelBoundary extends Component<{ children: ReactNode; onHome: () => void }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return <section>
      <p role="alert">Não foi possível abrir este painel.</p>
      <button onClick={this.props.onHome}>Voltar ao início</button>
    </section>;
  }
}


function readScale() {
  try {
    const value = Number(window.localStorage.getItem(SCALE_KEY));
    if (value >= 80 && value <= 130 && value % 5 === 0) return value;
  } catch {
    // Storage can be unavailable in the WebView.
  }
  return 100;
}

function readDesktopMotion() {
  try {
    return window.localStorage.getItem(DESKTOP_MOTION_KEY) !== "off";
  } catch {
    return true;
  }
}

function App() {
  const [{ page, visited }, setNavigation] = useState<{ page: Page; visited: ReadonlySet<Page> }>(
    () => ({ page: "home", visited: new Set(["home"]) }),
  );
  const [model, setModel] = useState("");
  const [attachment, setAttachment] = useState<Attachment | null>(null);
  const [attachmentError, setAttachmentError] = useState("");
  const [fileDrag, setFileDrag] = useState(false);
  const attachmentRequest = useRef(0);
  const [routing, setRouting] = useState<ChatRoute | null>(null);
  const [health, setHealth] = useState<boolean | null>(null);
  const [status, setStatus] = useState("Não verificado");
  const [busy, setBusy] = useState(false);
  const [windowError, setWindowError] = useState("");
  const [scale, setScale] = useState(readScale);
  const [desktopMotion, setDesktopMotion] = useState(readDesktopMotion);
  const [motionStatus, setMotionStatus] = useState("");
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
    try {
      window.localStorage.setItem(SCALE_KEY, String(scale));
    } catch {
      // The selected scale still applies to this session.
    }
  }, [scale]);

  useEffect(() => {
    const frame = requestAnimationFrame(() => window.scrollTo(0, 0));
    return () => cancelAnimationFrame(frame);
  }, [page]);

  function navigate(next: Page) {
    setNavigation(previous => previous.page === next ? previous : {
      page: next,
      visited: previous.visited.has(next) ? previous.visited : new Set([...previous.visited, next]),
    });
  }

  function changeDesktopMotion(enabled: boolean) {
    setDesktopMotion(enabled);
    try {
      if (enabled) window.localStorage.removeItem(DESKTOP_MOTION_KEY);
      else window.localStorage.setItem(DESKTOP_MOTION_KEY, "off");
      setMotionStatus("");
    } catch {
      setMotionStatus("A preferência vale nesta sessão. O armazenamento local está indisponível.");
    }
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

  function attachSelected(next: Attachment) {
    attachmentRequest.current++;
    setAttachmentError("");
    setAttachment(next);
  }

  async function attachFile(file: File) {
    const request = ++attachmentRequest.current;
    setAttachmentError("");
    try {
      const result = await inspectAttachment(file);
      if (request === attachmentRequest.current) attachSelected(result.attachment);
    } catch (error) {
      if (request === attachmentRequest.current) {
        setAttachmentError(error instanceof Error ? error.message : "Não foi possível anexar o arquivo.");
      }
    }
  }

  const views = {
    media: <><CameraPanel visible={page === "media"}/><FileAttachmentPanel onAttach={attachSelected}/></>,
    tasks: <><AgentControlsPanel/><AgentPanel model={model}/><AutonomyPreviewPanel/><AgendaPanel visible={page === "tasks"}/></>,
    workspace: <WorkspacePanel/>,
    knowledge: <><MemoryPanel/><AdvancedMemoryPanel/><LearningPanel/><FederationExchangePanel/></>,
    research: <><ResearchPanel/><SkillsPanel/></>,
    cognition: <><CognitionPanel/><CreativeIdeationPanel/><MetacognitionPanel/></>,
    guardian: <GuardianPanel/>,
    monitor: <><ResourcesPanel visible={page === "monitor"}/><LinuxDiagnosticsPanel/><DeviceCapabilitiesPanel visible={page === "monitor"}/><DatabaseCheckPanel/></>,
    settings: <><section className="scale-setting"><h2>Aparência</h2>
      <label>Escala da interface <input aria-label="Escala da interface" type="range" min={80} max={130}
        step={5} value={scale} onChange={event => setScale(Number(event.target.value))}/></label>
      <output>{scale}%</output><button onClick={() => setScale(100)}>Padrão</button>
       <label><input type="checkbox" checked={desktopMotion}
         onChange={event => changeDesktopMotion(event.target.checked)}/> Animações do aplicativo</label>
       {motionStatus && <p role="status">{motionStatus}</p>}
    </section><AvatarPanel/><section><h2>Backend local</h2><p role="status">{status}</p>
      <button disabled={busy} onClick={check}>{busy ? "Verificando…" : "Verificar conexão"}</button>
    </section><IntegrationPanel/><ModelRouterPanel onApply={route => { setModel(route.model); setRouting(route); }}/></>,
  };

  return <main className="app-shell" data-motion={desktopMotion ? "system" : "off"} data-file-drag={fileDrag}
    onDragOver={event => {
      if (!Array.from(event.dataTransfer.types).includes("Files")) return;
      event.preventDefault();
      event.dataTransfer.dropEffect = "copy";
      setFileDrag(true);
    }}
    onDragLeave={event => {
      if (!(event.relatedTarget instanceof Node) || !event.currentTarget.contains(event.relatedTarget)) setFileDrag(false);
    }}
    onDrop={event => {
      setFileDrag(false);
      if (!Array.from(event.dataTransfer.types).includes("Files")) return;
      event.preventDefault();
      const files = event.dataTransfer.files;
      if (files.length === 1) void attachFile(files[0]);
      else if (files.length > 1) {
        attachmentRequest.current++;
        setAttachmentError("Solte um arquivo de cada vez.");
      }
    }} style={scale === 100 ? undefined : { zoom: scale / 100, minHeight: `${10000 / scale}vh` }}><div className="main-column">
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
      {page === "home" && <div><Home api={health}/></div>}
      {(Object.keys(views) as (keyof typeof views)[]).filter(id => visited.has(id)).map(id => <div key={id} hidden={page !== id}
        className="workspace-view">
        <div className="page-title-row"><h1>{id === "settings" ? "Configurações" : pages.find(item => item.id === id)?.label}</h1></div>
        <div className="foundation-panels">
          <PanelBoundary onHome={() => navigate("home")}>
            <Suspense fallback={<p role="status">Carregando painel…</p>}>{views[id]}</Suspense>
          </PanelBoundary>
        </div>
      </div>)}
    </div>
    <ChatPanel attachment={attachment} setAttachment={setAttachment} attachmentError={attachmentError} onAttachFile={attachFile} model={model} setModel={setModel} routing={routing} clearRouting={() => setRouting(null)}/>
  </div></main>;
}

createRoot(document.getElementById("root")!).render(<App/>);
