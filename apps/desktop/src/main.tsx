import {DatabaseCheckPanel} from "./DatabaseCheckPanel";
import {AgendaPanel} from "./AgendaPanel";
import {WorkspaceNotesPanel} from "./WorkspaceNotesPanel";
import {ImageMetadataPanel} from "./ImageMetadataPanel";
import {VoicePreviewPanel} from "./VoicePreviewPanel";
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
import React, {useState} from "react";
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
function App(){
 const [model,setModel]=useState("");
 const [routing,setRouting]=useState<ChatRoute|null>(null);
 const [status,setStatus]=useState("Não verificado");
 const [busy,setBusy]=useState(false);
 async function check(){
  setBusy(true);
  try {setStatus(isHealthy(await invoke("backend_health"))?"Operacional":"Resposta incompatível");}
  catch {setStatus("Backend indisponível");}
  finally {setBusy(false);}
 }
 return <main><small>NEXUS / INTELLIGENCE</small><h1>Central de controle</h1><AvatarPanel/><VoicePreviewPanel/><ImageMetadataPanel/><section><h2>Backend local</h2><p role="status">{status}</p><button disabled={busy} onClick={check}>{busy?"Verificando…":"Verificar conexão"}</button></section><ChatPanel model={model} setModel={setModel} routing={routing} clearRouting={()=>setRouting(null)}/><ModelRouterPanel onApply={r=>{setModel(r.model);setRouting(r);}}/><AgentControlsPanel/><AgentPanel model={model}/><GuardianPanel/><MemoryPanel/><AdvancedMemoryPanel/><LearningPanel/><ResearchPanel/><SkillsPanel/><ProjectsPanel/><WorkspaceNotesPanel/><AgendaPanel/><AutonomyPreviewPanel/><CognitionPanel/><CreativeIdeationPanel/><MetacognitionPanel/><ResourcesPanel/><LinuxDiagnosticsPanel/><DatabaseCheckPanel/><IntegrationPanel/><p>Intelligence experimental · Nenhuma ferramenta de execução habilitada.</p></main>;
}
createRoot(document.getElementById("root")!).render(<App/>);
