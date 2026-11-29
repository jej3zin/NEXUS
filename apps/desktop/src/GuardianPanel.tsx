import React, {useState} from "react";
import {invoke} from "@tauri-apps/api/core";
export function GuardianPanel(){
 const [stopped,setStopped]=useState<boolean|null>(null);
 const [audit,setAudit]=useState<{id:number;timestamp:string;action:string;decision:string}[]>([]);
 const [error,setError]=useState("");
 const [busy,setBusy]=useState(false);
 const [decision,setDecision]=useState("");
 const [auditAction,setAuditAction]=useState("");
 async function run(action:string){
  setBusy(true);setError("");
  try {
   const status=await invoke<{stopped:boolean}>("backend_guardian",{action});
   setStopped(status.stopped);
   setAudit(await invoke("backend_guardian",{action:"audit",decision:decision||null,auditAction:auditAction.trim()||null}));
  } catch {setAudit([]);setStopped(null);setError("Guardian indisponível.");}
  finally {setBusy(false);}
 }
 return <section><h2>Guardian — Segurança</h2><p role="status">{stopped===null?"Não verificado":stopped?"Bloqueado":"Ativo"}</p><button disabled={busy} onClick={()=>run("status")}>Atualizar</button><button disabled={busy} onClick={()=>run("stop")}>Bloquear operações</button><button disabled={busy||stopped!==true} onClick={()=>{if(window.confirm("Retomar operações permitidas?"))run("resume");}}>Retomar</button><p role="alert">{error}</p><h3>Auditoria recente</h3><label>Decisão <select value={decision} onChange={event=>setDecision(event.target.value)}><option value="">Todas</option><option value="allow">Permitida</option><option value="deny">Negada</option><option value="approval_required">Exige aprovação</option><option value="approved">Aprovada</option></select></label><label>Ação exata <input maxLength={80} value={auditAction} onChange={event=>setAuditAction(event.target.value)}/></label><button disabled={busy} onClick={()=>run("status")}>Aplicar filtros</button>{audit.map(a=><p key={a.id}>{a.timestamp} — {a.action}: {a.decision}</p>)}</section>;
}
