import { Component, lazy, Suspense, useCallback, useEffect, useRef, useState, type ReactNode, type SetStateAction } from "react";
import { Camera, Bell, BookOpen, Fingerprint, GitPullRequest, Palette, ChevronUp, ChevronDown, History, Plus, Search, FolderKanban, Globe2, House, ListTodo, MessageCircle, Music2, Maximize2, Monitor, Settings2, Shield, Sparkles, Wifi, WifiOff } from "lucide-react";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { Home } from "./Home";
import { Header } from "./Header";
import {ControlAtlas,SpectralOverview} from "./SpectralViews";
import {NotificationCenter} from "./NotificationCenter";
import {notify} from "./notifications";
import {LocalUpdateStatusPanel} from "./LocalUpdateStatusPanel";
import {parseStartup,startupNotice,type StartupReport} from "./developerStartup";
import {LocalMusic} from "./LocalMusic";
import {publishSpectrum,publishVoiceLevel} from "./audioSpectrum";
import {listen} from "@tauri-apps/api/event";
import {resolveActivity,resolveUpdatePhase,labels as activityLabels,type UpdatePhase} from "./spectralState";
import {createRoot} from "react-dom/client";
import {invoke} from "@tauri-apps/api/core";
import {isHealthy} from "./health";
import {animationScale, type AnimationSample} from "./resourceTelemetry";
import "./style.css";
import {ChatPanel} from "./ChatPanel";
import {readConversations} from "./conversations";
import {replaceSessionAttachments,removeSessionAttachments,attachmentBytes,maxTotalBytes,type SessionAttachments} from "./sessionAttachments";
import { inspectAttachment, attachmentKind, type Attachment } from "./attachment";
import {validAttachmentSelection,attachmentLimitMessage} from "./chatAttachmentLimits";
import type { ChatRoute } from "./ModelRouterPanel";

import { useAgendaReminders } from "./AgendaSessionReminders";
import {useKnowledgeSchedule} from "./knowledgeSchedule";
const DatabaseCheckPanel = lazy(() => import("./DatabaseCheckPanel").then(module => ({ default: module.DatabaseCheckPanel })));
const AgendaPanel = lazy(() => import("./AgendaPanel").then(module => ({ default: module.AgendaPanel })));
const UnifiedCapabilitiesPanel = lazy(() => import("./UnifiedCapabilitiesPanel").then(module => ({ default: module.UnifiedCapabilitiesPanel })));
const AgentControlsPanel = lazy(() => import("./AgentControlsPanel").then(module => ({ default: module.AgentControlsPanel })));
const AvatarPanel = lazy(() => import("./AvatarPanel").then(module => ({ default: module.AvatarPanel })));
const AutonomyPreviewPanel = lazy(() => import("./AutonomyPreviewPanel").then(module => ({ default: module.AutonomyPreviewPanel })));
const CreativeIdeationPanel = lazy(() => import("./CreativeIdeationPanel").then(module => ({ default: module.CreativeIdeationPanel })));
const LinuxDiagnosticsPanel = lazy(() => import("./LinuxDiagnosticsPanel").then(module => ({ default: module.LinuxDiagnosticsPanel })));
const MemoryPanel = lazy(() => import("./MemoryPanel").then(module => ({ default: module.MemoryPanel })));
const GuardianPanel = lazy(() => import("./GuardianPanel").then(module => ({ default: module.GuardianPanel })));
const AgentPanel = lazy(() => import("./AgentPanel").then(module => ({ default: module.AgentPanel })));
const DeveloperPanel = lazy(() => import("./DeveloperPanel").then(module => ({ default: module.DeveloperPanel })));
const LearningPanel = lazy(() => import("./LearningPanel").then(module => ({ default: module.LearningPanel })));
const ResourcesPanel = lazy(() => import("./ResourcesPanel").then(module => ({ default: module.ResourcesPanel })));
const IntegrationPanel = lazy(() => import("./IntegrationPanel").then(module => ({ default: module.IntegrationPanel })));
const ModelRouterPanel = lazy(() => import("./ModelRouterPanel").then(module => ({ default: module.ModelRouterPanel })));
const ResearchPanel = lazy(() => import("./ResearchPanel").then(module => ({ default: module.ResearchPanel })));
const SkillsPanel = lazy(() => import("./SkillsPanel").then(module => ({ default: module.SkillsPanel })));
const WorkspacePanel = lazy(() => import("./WorkspacePanel").then(module => ({ default: module.WorkspacePanel })));
const CognitionPanel = lazy(() => import("./CognitionPanel").then(module => ({ default: module.CognitionPanel })));
const MetacognitionPanel = lazy(() => import("./MetacognitionPanel").then(module => ({ default: module.MetacognitionPanel })));

const CameraPanel = lazy(() => import("./CameraPanel").then(module => ({ default: module.CameraPanel })));
const FileAttachmentPanel = lazy(() => import("./FileAttachmentPanel").then(module => ({ default: module.FileAttachmentPanel })));

const pages = [
  { id: "media", label: "Câmera e arquivos", icon: Camera },
  { id: "tasks", label: "Órbita Operacional", icon: ListTodo },
  { id: "workspace", label: "Workspace", icon: FolderKanban },
  { id: "home", label: "Início", icon: House },
  { id: "knowledge", label: "Conhecimento", icon: BookOpen },
  { id: "research", label: "Pesquisa", icon: Globe2 },
  { id: "cognition", label: "Núcleo Evolutivo", icon: Sparkles },
  { id: "guardian", label: "Guardian", icon: Shield },
  { id: "monitor", label: "Pulso Vital", icon: Monitor },
  { id: "identity", label: "Estúdio de Identidade", icon: Palette },
  { id: "forge", label: "Forja Evolutiva", icon: GitPullRequest },
  { id: "portal", label: "Portal Espectral", icon: Globe2 },
  { id: "seal", label: "Impressão Espectral", icon: Fingerprint },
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
  const agendaReminders = useAgendaReminders();
  const knowledgeSchedule=useKnowledgeSchedule();
  const [{ page, visited }, setNavigation] = useState<{ page: Page; visited: ReadonlySet<Page> }>(
    () => ({ page: "home", visited: new Set(["home"]) }),
  );
  const [settingsGroup,setSettingsGroup]=useState("general");
  const [headerSettings,setHeaderSettings]=useState<HTMLDivElement|null>(null);
  const [spectralSettings,setSpectralSettings]=useState<HTMLDivElement|null>(null);
  const [chatSettings,setChatSettings]=useState<HTMLDivElement|null>(null);
  const [voiceSettings,setVoiceSettings]=useState<HTMLDivElement|null>(null);
  function openSettings(group:string){setSettingsGroup(group);navigate("settings");}
  const [chatActivity,setChatActivity] = useState({thinking:false,listening:false,conversation:false});
  const [conversationOpen,setConversationOpen]=useState(false);
  const [chatCommand,setChatCommand]=useState<{action:"history"|"new"|"first"|"last"|"search";seq:number}>();
  const chatSeq=useRef(0);
  function chatAction(action:"history"|"new"|"first"|"last"|"search"){navigate("home");setConversationOpen(true);setChatCommand({action,seq:++chatSeq.current});}
  const [startup,setStartup]=useState<StartupReport|null>(null);
  useEffect(()=>{
    let alive=true,busy=false;const notified=new Set<string>();
    async function poll(){
      if(!alive||busy||document.hidden)return;
      busy=true;
      try{
        const report=parseStartup(await invoke("backend_developer",{action:"startup",id:null,limit:null,offset:null,payload:null}));
        if(!alive||document.hidden)return;
        setStartup(report);
        const notice=startupNotice(report);
        if(notice&&!notified.has(notice.source)){
          notified.add(notice.source);
          let seen=false;
          try{seen=localStorage.getItem("nexus.startup.last-notice.v1")===notice.source;localStorage.setItem("nexus.startup.last-notice.v1",notice.source);}catch{}
          if(!seen)notify(notice.category,notice.title,notice.message,{source:notice.source});
        }
      }catch{if(alive)setStartup(null);}
      finally{busy=false;}
    }
    void poll();const timer=window.setInterval(poll,5000);
    document.addEventListener("visibilitychange",poll);
    return()=>{alive=false;clearInterval(timer);document.removeEventListener("visibilitychange",poll);};
  },[]);
  const [noticesOpen,setNoticesOpen]=useState(false);
  const [unread,setUnread]=useState(0);
  const [musicOpen,setMusicOpen]=useState(false);
  const [musicPlaying,setMusicPlaying]=useState(false);
  const onMusic=useCallback((playing:boolean,bands:readonly number[])=>{publishSpectrum(playing?bands:[]);setMusicPlaying(playing);},[]);
  const [speaking,setSpeaking]=useState(false);
  useEffect(()=>{let alive=true;const update=(e:{payload:{level?:number}})=>{if(alive&&typeof e.payload.level==="number"&&Number.isFinite(e.payload.level))publishVoiceLevel(e.payload.level);};const subs=[listen<{level?:number}>("nexus-voice-input",update),listen<{level?:number}>("nexus-voice-output",update)];return()=>{alive=false;for(const sub of subs)void sub.then(fn=>fn()).catch(()=>{});};},[]);
  const [researching,setResearching]=useState(false);
  const [updatePhase,setUpdatePhase]=useState<UpdatePhase>("idle");
  const [updateEvents,setUpdateEvents]=useState<{id:number;timestamp:string;actor:string;event:string;base_sha:string;head_sha:string}[]>([]);
  const [updateAvailable,setUpdateAvailable]=useState(false);
  const [resourceScale,setResourceScale]=useState(.5);
  useEffect(()=>{
    let alive=true,busy=false;
    let last=0;try{last=Number(localStorage.getItem("nexus.update.last-seen.v1"))||0;}catch{}
    async function poll(){
      if(!alive||busy||document.hidden)return;busy=true;
      try{
        const data=await invoke<{days:number;events:typeof updateEvents}>("backend_update_timeline");
        if(!alive)return;
        const events=data.events.filter(e=>Number.isSafeInteger(e.id)&&typeof e.event==="string"&&Number.isFinite(Date.parse(e.timestamp))&&["user","nexus"].includes(e.actor)&&/^[0-9a-f]{40}$/.test(e.head_sha));
        setUpdateEvents(events);setUpdateAvailable(true);setUpdatePhase(previous=>resolveUpdatePhase(events,previous));
        const latest=events.filter(e=>e.event==="deployed"&&e.id>last&&Date.now()-Date.parse(e.timestamp)<600000&&Date.now()>=Date.parse(e.timestamp)&&!events.some(x=>x.id>e.id&&x.event==="rolled_back"&&x.head_sha===e.head_sha)).sort((a,b)=>b.id-a.id)[0];
        if(latest){notify("evolution","Atualização concluída",latest.actor==="user"?"Atualização manual registrada.":"Atualização do NEXUS registrada.",{source:"local-update:"+latest.id});}
        last=events.reduce((max,e)=>Math.max(max,e.id),last);
        try{localStorage.setItem("nexus.update.last-seen.v1",String(last));}catch{}
      }catch{if(alive)setUpdateAvailable(false);}
      finally{busy=false;}
    }
    void poll();const timer=window.setInterval(poll,5000);
    document.addEventListener("visibilitychange",poll);
    return()=>{alive=false;clearInterval(timer);document.removeEventListener("visibilitychange",poll);};
  },[]);
  useEffect(()=>{
    if(page!=="home")return;
    let alive=true,busy=false;
    setResourceScale(.5);
    async function poll(){if(!alive||busy||document.hidden)return;busy=true;try{const r=await invoke<AnimationSample>("backend_resources");if(alive)setResourceScale(animationScale(r));}catch{if(alive)setResourceScale(.5);}finally{busy=false;}}
    void poll();const timer=window.setInterval(poll,15000);
    document.addEventListener("visibilitychange",poll);
    return()=>{alive=false;clearInterval(timer);document.removeEventListener("visibilitychange",poll);};
  },[page]);
  const onChatActivity=useCallback((state:{thinking:boolean;listening:boolean;conversation:boolean})=>setChatActivity(state),[]);
  useEffect(()=>{if(chatActivity.thinking)setConversationOpen(true);},[chatActivity.thinking]);
  const [model, setModel] = useState("");
  const [initialConversations]=useState(readConversations);
  const [activeSession,setActiveSession]=useState(initialConversations.active);
  const [sessionFiles,setSessionFiles]=useState<SessionAttachments>({});
  const [sessionErrors,setSessionErrors]=useState<Record<string,string>>({});
  const attachments=sessionFiles[activeSession]??[];
  const attachmentError=sessionErrors[activeSession]??"";
  const setAttachments=(value:SetStateAction<Attachment[]>)=>setSessionFiles(old=>replaceSessionAttachments(old,activeSession,value));
  const setAttachmentError=(value:string)=>setSessionErrors(old=>({...old,[activeSession]:value}));
  const removeSessionFiles=useCallback((id:string)=>{attachmentRequest.current[id]=(attachmentRequest.current[id]??0)+1;setSessionFiles(old=>removeSessionAttachments(old,id));setSessionErrors(old=>{const next={...old};delete next[id];return next;});},[]);
  const [fileDrag, setFileDrag] = useState(false);
  const attachmentRequest = useRef<Record<string,number>>({});
  const [routing, setRouting] = useState<ChatRoute | null>(null);
  const [health, setHealth] = useState<boolean | null>(null);
  const [status, setStatus] = useState("Não verificado");
  const [busy, setBusy] = useState(false);
  const [windowError, setWindowError] = useState("");
  useEffect(()=>{let alive=true;const sub=listen<string>("nexus-managed-close-error",e=>{if(alive)setWindowError(e.payload);});return()=>{alive=false;void sub.then(fn=>fn()).catch(()=>{});};},[]);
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
      notify("error","Backend indisponível","Verifique os serviços locais.",{source:"health"});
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
    if(chatActivity.thinking){setAttachmentError("Aguarde a geração atual antes de anexar.");return;}
    attachmentRequest.current[activeSession]=(attachmentRequest.current[activeSession]??0)+1;
    setAttachmentError("");
    if(Object.values(sessionFiles).reduce((n,a)=>n+attachmentBytes(a),0)+next.file.size>maxTotalBytes){setAttachmentError("Limite global de anexos atingido. Remova arquivos de outras conversas.");return;}
    if(!validAttachmentSelection([...attachments,next])){setAttachmentError(attachmentLimitMessage);return;}
    setAttachments(old=>validAttachmentSelection([...old,next])?[...old,next]:old);
    navigate("home");
  }

  async function attachFiles(files: File[]) {
    const request = (attachmentRequest.current[activeSession]??0)+1;
    attachmentRequest.current[activeSession]=request;
    setAttachmentError("");
    if(chatActivity.thinking){setAttachmentError("Aguarde a geração atual antes de anexar.");return;}
    const prior=attachments;
    if(Object.values(sessionFiles).reduce((n,a)=>n+attachmentBytes(a),0)+files.reduce((n,f)=>n+f.size,0)>maxTotalBytes){setAttachmentError("Limite global de anexos atingido. Remova arquivos de outras conversas.");return;}
    if(!validAttachmentSelection([...prior,...files.map(file=>({file,kind:attachmentKind(file.name)??""}))])){setAttachmentError(attachmentLimitMessage);return;}
    try {
      const inspected=await Promise.all(files.map(inspectAttachment));
      if(request===attachmentRequest.current[activeSession])setAttachments(old=>{
        const next=[...old,...inspected.map(x=>x.attachment)];
        return validAttachmentSelection(next)?next:old;
      });
    } catch (error) {
      if (request === attachmentRequest.current[activeSession]) setAttachmentError(error instanceof Error ? error.message : "Não foi possível anexar os arquivos.");
    }
  }

  const [selectedAgent,setSelectedAgent]=useState<{name:string;seq:number}|undefined>();
  const agentSelectionSeq=useRef(0);
  const views = {
    media: <><CameraPanel visible={page === "media"}/><FileAttachmentPanel onAttach={attachSelected}/></>,
    tasks: <>{page==="tasks"&&<UnifiedCapabilitiesPanel onModels={()=>navigate("cognition")} onSkills={()=>navigate("research")} onAgent={name=>setSelectedAgent({name,seq:++agentSelectionSeq.current})}/>}<AgentControlsPanel model={routing?.provider&&routing.provider!=="ollama"?"":model} visible={page==="tasks"} onSelect={name=>setSelectedAgent({name,seq:++agentSelectionSeq.current})} onGuardian={()=>navigate("guardian")} onKnowledge={()=>navigate("knowledge")} onResources={()=>navigate("monitor")}/><AgentPanel model={routing?.provider&&routing.provider!=="ollama"?"":model} selection={selectedAgent} visible={page==="tasks"}/>{page === "tasks" && <DeveloperPanel startup={startup}/>}<AutonomyPreviewPanel/><AgendaPanel visible={page === "tasks"} remindersControl={agendaReminders}/></>,
    workspace: <WorkspacePanel visible={page === "workspace"}/>,
    knowledge: <><MemoryPanel visible={page==="knowledge"}/><LearningPanel schedule={knowledgeSchedule.status} onSchedule={knowledgeSchedule.accept}/></>,
    research: <><ResearchPanel onActivity={setResearching}/><SkillsPanel/></>,
    cognition: <><SpectralOverview kind="evolution" title="Inteligência e modelos">
      <p>Backend local · {status}</p>
      <p>Geração NX e evidências de promoção indisponíveis.</p>
    </SpectralOverview><ModelRouterPanel onApply={route => { setModel(route.model); setRouting(route); }}/><CognitionPanel/><CreativeIdeationPanel/><MetacognitionPanel/></>,
    guardian: <GuardianPanel/>,
    monitor: <><ResourcesPanel visible={page === "monitor"}/><LinuxDiagnosticsPanel/><DatabaseCheckPanel visible={page === "monitor"}/></>,
    identity: <AvatarPanel/>,
    forge: <><SpectralOverview kind="forge" title="Câmara de Experimentação">
      <dl className="spectral-metrics">
        <div><dt>Ambiente operacional</dt><dd>{status}</dd></div>
        <div><dt>Ambiente experimental</dt><dd>Isolamento ainda não verificado.</dd></div>
      </dl>
    </SpectralOverview><LocalUpdateStatusPanel visible={page==="forge"}/><section><h2>Registro de atualizações</h2>
      {!updateAvailable && <p role="status">Registro local indisponível.</p>}
      {updateAvailable && !updateEvents.length && <p>Nenhuma atualização registrada na última semana.</p>}
      {updateEvents.map(event=><details key={event.id} className="timeline-record" data-category="update">
        <summary><time dateTime={event.timestamp}>{new Date(event.timestamp).toLocaleString("pt-BR")}</time> · {event.event}</summary>
        <p>{event.actor === "user" ? "Usuário" : "NEXUS"} · <code>{event.head_sha}</code></p>
      </details>)}
    </section></>,
    portal: <><SpectralOverview kind="portal" title="Fronteira Digital">
      <p>Consultas externas disponíveis exigem confirmação pelo Guardian.</p>
      <button type="button" onClick={()=>navigate("guardian")}>Abrir Guardian</button>
    </SpectralOverview><IntegrationPanel/></>,
    seal: <SpectralOverview kind="seal" title="Selo de Origem">
      <dl className="spectral-metrics">
        <div><dt>Identidade pública</dt><dd>Indisponível nesta instalação.</dd></div>
        <div><dt>Linhagem espectral</dt><dd>Nenhum vínculo verificado.</dd></div>
      </dl>
      <p>A verificação do selo ainda não está disponível no desktop.</p>
    </SpectralOverview>,
    settings: <ControlAtlas selected={settingsGroup} onSelect={setSettingsGroup} groups={[
      {id:"general",label:"Geral",content:<section><h2>Backend local</h2><p role="status">{status}</p>
        <button disabled={busy} onClick={check}>{busy ? "Verificando…" : "Verificar conexão"}</button></section>},
      {id:"appearance",label:"Personalização",content:<><section><h2>Identidade e sons</h2>
        <button type="button" onClick={()=>navigate("identity")}>Abrir Estúdio de Identidade</button>
        <button type="button" onClick={()=>setNoticesOpen(true)}>Central de notificações</button></section><section><h2>Espectro</h2><div ref={setSpectralSettings}/></section><section><h2>Cabeçalho</h2><div ref={setHeaderSettings}/></section></>},
      {id:"chat",label:"Chat e histórico",content:<section><h2>Chat e histórico</h2><div ref={setChatSettings}/><button type="button" onClick={()=>chatAction("history")}>Gerenciar histórico de conversas</button></section>},
      {id:"voice",label:"Voz e ditado",content:<div ref={setVoiceSettings}/>},
      {id:"media",label:"Multimídia",content:<section><h2>Câmera e música</h2><button type="button" onClick={()=>navigate("media")}>Prévia da câmera e arquivos</button><button type="button" onClick={()=>setMusicOpen(true)}>Abrir música local</button></section>},
      {id:"updates",label:"Atualizações",content:<section><h2>Atualizações locais</h2><p role="status">{updateAvailable?updatePhase==="updating"?"Atualização em andamento":updatePhase==="failed"?"Atualização não concluída":"Nenhuma instalação em andamento":"Registro indisponível"}</p><button type="button" onClick={()=>navigate("forge")}>Registro de atualizações</button></section>},
      {id:"autonomy",label:"Autonomia",content:<section><h2>Propostas de autonomia</h2>
        <button type="button" onClick={()=>navigate("tasks")}>Abrir Órbita Operacional</button></section>},
      {id:"privacy",label:"Privacidade",content:<section><h2>Permissões e integrações</h2>
        <button type="button" onClick={()=>navigate("guardian")}>Abrir Guardian</button>
        <button type="button" onClick={()=>navigate("portal")}>Abrir Portal Espectral</button></section>},
      {id:"storage",label:"Armazenamento",content:<section><h2>Armazenamento local</h2>
        <p>SQLite · nexus/foundation/nexus.db</p>
        <p>O desktop ainda não oferece agendamento de backups.</p></section>},
      {id:"startup",label:"Inicialização",content:<section><h2>Inicialização</h2>
        <p>A inicialização automática não é configurável pelo Foundation.</p></section>},
      {id:"maintenance",label:"Manutenção",content:<section><h2>Diagnóstico local</h2>
        <button type="button" onClick={()=>navigate("monitor")}>Abrir Pulso Vital</button></section>},
      {id:"accessibility",label:"Acessibilidade",content:<section className="scale-setting"><h2>Escala da interface</h2>
        <label>Escala <input aria-label="Escala da interface" type="range" min={80} max={130}
          step={5} value={scale} onChange={event => setScale(Number(event.target.value))}/></label>
        <output>{scale}%</output><button onClick={() => setScale(100)}>Padrão</button>
         <label><input type="checkbox" checked={desktopMotion}
           onChange={event => changeDesktopMotion(event.target.checked)}/> Animações do aplicativo</label>
         {motionStatus && <p role="status">{motionStatus}</p>}</section>},
    ]}/>,
  };

  return <main className="app-shell" data-home={page === "home"} data-chat-open={page==="home"&&conversationOpen} data-motion={desktopMotion ? "system" : "off"} data-file-drag={fileDrag}
    onDragOver={event => {
      if (!Array.from(event.dataTransfer.types).includes("Files")) return;
      event.preventDefault();
      event.dataTransfer.dropEffect = "copy";
      setFileDrag(page === "home");
    }}
    onDragLeave={event => {
      if (!(event.relatedTarget instanceof Node) || !event.currentTarget.contains(event.relatedTarget)) setFileDrag(false);
    }}
    onDrop={event => {
      setFileDrag(false);
      if (!Array.from(event.dataTransfer.types).includes("Files")) return;
      event.preventDefault();
      const files = event.dataTransfer.files;
      if(page === "home" && files.length)void attachFiles(Array.from(files));
    }} style={scale === 100 ? undefined : { zoom: scale / 100, minHeight: `${10000 / scale}vh`, height:page==="home"&&conversationOpen?`${10000 / scale}vh`:undefined }}><div className="main-column">
    <Header settingsTarget={headerSettings} onCustomize={()=>openSettings("appearance")} items={[
      ...pages.map(item=>({...item,selected:page===item.id&&(item.id!=="home"||!conversationOpen),action:()=>{if(item.id==="home")setConversationOpen(false);navigate(item.id);}})),
      {id:"conversation",label:"Retomar conversa",icon:MessageCircle,selected:page==="home"&&conversationOpen,action:()=>{navigate("home");setConversationOpen(true);}},
      {id:"history",label:"Histórico",icon:History,action:()=>chatAction("history")},
      {id:"new-chat",label:"Nova conversa",icon:Plus,action:()=>chatAction("new")},
      {id:"first-message",label:"Primeira mensagem",icon:ChevronUp,action:()=>chatAction("first")},
      {id:"last-message",label:"Última mensagem",icon:ChevronDown,action:()=>chatAction("last")},
      {id:"find-message",label:"Buscar na conversa",icon:Search,action:()=>chatAction("search")},
      {id:"music",label:"Música local",icon:Music2,action:()=>setMusicOpen(v=>!v)},
      {id:"notifications",label:unread?"Notificações ("+unread+")":"Notificações",icon:Bell,badge:unread,action:()=>setNoticesOpen(v=>!v)},
      {id:"settings",label:"Configurações",icon:Settings2,selected:page==="settings",action:()=>openSettings("general")},
      {id:"fullscreen",label:"Alternar tela cheia",icon:Maximize2,action:()=>void toggleFullscreen()}
    ]}>
      <span className="connection" title={status}><span className={"status-dot " + (health === true ? "online" : health === false ? "offline" : "checking")}/>
        API {health === true ? "ONLINE" : health === false ? "OFFLINE" : "…"}
      </span>
      <span className="network-status" role="img" aria-label={networkOnline ? "Rede disponível" : "Sem rede"}>
        {networkOnline ? <Wifi size={16} aria-hidden="true"/> : <WifiOff size={16} aria-hidden="true"/>}
      </span>
    </Header>
    {windowError && <p className="window-error" role="alert">{windowError}</p>}
    <div className="content-area">
      <div className="spectral-home-wrap" hidden={page!=="home"||conversationOpen}><Home mediaBusy={musicOpen||musicPlaying||speaking||chatActivity.listening} active={page==="home"&&!conversationOpen} settingsTarget={spectralSettings} api={health} activity={resolveActivity({...chatActivity,speaking,researching,music:musicPlaying})} resourceScale={resourceScale} updatePhase={updatePhase} updateAvailable={updateAvailable} conversation={conversationOpen&&chatActivity.conversation}/></div>
      {(Object.keys(views) as (keyof typeof views)[]).filter(id => id==="settings"||visited.has(id)).map(id => <div key={id} hidden={page !== id}
        className="workspace-view">
        <div className="page-title-row"><h1>{id === "settings" ? "Atlas de Controle" : pages.find(item => item.id === id)?.label}</h1></div>
        <div className="foundation-panels">
          <PanelBoundary onHome={() => navigate("home")}>
            <Suspense fallback={<p role="status">Carregando painel…</p>}>{views[id]}</Suspense>
          </PanelBoundary>
        </div>
      </div>)}
    </div>
    <LocalMusic open={musicOpen} onClose={()=>setMusicOpen(false)} onActivity={onMusic}/>
    <NotificationCenter open={noticesOpen} onClose={()=>setNoticesOpen(false)} onUnread={setUnread} music={musicPlaying} communication={speaking||chatActivity.listening} updateEvents={updateEvents} updateAvailable={updateAvailable} onGuardian={()=>{setNoticesOpen(false);navigate("guardian");}}/>
    <ChatPanel settingsTarget={chatSettings} voiceTarget={voiceSettings} soundSuppressed={musicPlaying||speaking||chatActivity.listening} initialStore={initialConversations} onSessionChange={setActiveSession} onDeleteSession={removeSessionFiles} command={chatCommand} onOpenMusic={()=>setMusicOpen(true)} onOpenConversation={()=>{navigate("home");setConversationOpen(true);}} onSpeaking={setSpeaking} onActivityChange={onChatActivity} visible={page==="home"} showTranscript={page==="home"&&conversationOpen} activityLabel={health===false?"API offline":health===null?"Verificando API":activityLabels[resolveActivity({...chatActivity,speaking,researching,music:musicPlaying})]} attachments={attachments} setAttachments={setAttachments} attachmentError={attachmentError} onAttachFiles={attachFiles} model={model} setModel={setModel} routing={routing} clearRouting={() => {if(routing?.provider&&routing.provider!=="ollama")setModel("");setRouting(null);}}/>
  </div></main>;
}

createRoot(document.getElementById("root")!).render(<App/>);
