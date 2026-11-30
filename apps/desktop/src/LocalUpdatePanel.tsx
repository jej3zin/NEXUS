import React, {useEffect, useState} from "react";
import {invoke} from "@tauri-apps/api/core";

type Monitor = {
 state: "unavailable"|"invalid"|"blocked"|"up_to_date"|"review_required"|"disabled"|"manual_required"|"network_denied";
 checked_at?: string;
 stale?: boolean;
 dirty?: boolean;
 base_sha?: string;
 head_sha?: string;
};
type Status = {local: Monitor; remote: Monitor; automatic_installation_enabled: boolean};
type Entry = {id: number; timestamp: string; actor: "user"|"nexus"; event: string; base_sha: string; head_sha: string};
type Timeline = {days: number; events: Entry[]};
const names: Record<string,string> = {
 unavailable:"Sem relatório",invalid:"Relatório inválido",blocked:"Bloqueado",
 disabled:"Desativado",manual_required:"Aguardando consulta manual",network_denied:"Rede não autorizada",
 up_to_date:"Sem atualização detectada",review_required:"Revisão necessária",
 discovered:"Atualização detectada",approved:"Aprovada",validation_started:"Validação iniciada",
 validation_failed:"Validação falhou",validation_passed:"Validação aprovada",
 backup_created:"Backup criado",deployed:"Versão instalada",rolled_back:"Rollback",
 cancelled:"Cancelada"
};

function MonitorView({title, value}:{title:string;value:Monitor}){
 return <div><h3>{title}</h3>
  <p>{names[value.state] ?? "Estado desconhecido"}{value.stale ? " — relatório desatualizado" : ""}</p>
  {value.checked_at && <p>Última verificação: {new Date(value.checked_at).toLocaleString()}</p>}
  {value.base_sha && value.head_sha && <p><code>{value.base_sha.slice(0,12)}</code> → <code>{value.head_sha.slice(0,12)}</code></p>}
  {value.dirty && <p>Há alterações locais não registradas.</p>}
 </div>;
}

export function LocalUpdatePanel(){
 const [status,setStatus]=useState<Status|null>(null);
 const [timeline,setTimeline]=useState<Timeline|null>(null);
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState("");
 async function refresh(){
  setBusy(true);
  setError("");
  const results=await Promise.allSettled([
   invoke<Status>("backend_local_update",{view:"status"}),
   invoke<Timeline>("backend_local_update",{view:"timeline"})
  ]);
  const [a,b]=results;
  setStatus(a.status==="fulfilled"?a.value:null);
  setTimeline(b.status==="fulfilled"?b.value:null);
  if(a.status==="rejected" || b.status==="rejected")setError("Não foi possível consultar todos os dados do CI local.");
  setBusy(false);
 }
 useEffect(()=>{void refresh();},[]);
 return <section aria-label="CI local e atualizações"><h2>CI local e atualizações</h2>
  <p>Consulta somente leitura. A atualização automática permanece bloqueada.</p>
  <button disabled={busy} onClick={()=>void refresh()}>{busy?"Consultando…":"Atualizar painel"}</button>
  {error && <p role="alert">{error}</p>}
  {status && <><MonitorView title="Monitor local" value={status.local}/><MonitorView title="Monitor remoto" value={status.remote}/></>}
  <h3>Timeline de atualizações — últimos 7 dias</h3>
  {timeline && (timeline.events.length===0?<p>Nenhum evento registrado.</p>:<ol>{timeline.events.map(entry=><li key={entry.id}>
    <time dateTime={entry.timestamp}>{new Date(entry.timestamp).toLocaleString()}</time> · {entry.actor==="user"?"Usuário":"NEXUS"} · {names[entry.event] ?? entry.event} · <code>{entry.head_sha.slice(0,12)}</code>
  </li>)}</ol>)}
 </section>;
}
