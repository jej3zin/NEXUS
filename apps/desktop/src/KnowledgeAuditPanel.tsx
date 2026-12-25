import React,{useRef,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {memoryChanged} from "./memoryChanged";
import {auditReasons,checkAudit,checkHistory,checkPreference,validId,type Audit,type History,type Edge,type Choice,type Preference,type Reason} from "./knowledgeAudit";
import type {ReviewSchedule} from "./knowledgeSchedule";

const reasons:Record<Reason,string>={unknown_review_date:"Data de revisão incerta",review_due:"Revisão sugerida",missing_reported_source:"Fonte declarada ausente",missing_reported_event_date:"Data do evento ausente",unknown_reported_status:"Estado declarado desconhecido"};
const choices:Record<Choice,string>={previous:"Priorizar versão anterior",replacement:"Priorizar substituição",neutral:"Sem preferência"};
const call=(action:string,item="",payload:Record<string,unknown>={})=>invoke<unknown>("backend_learning",{action,item,payload});
export function KnowledgeAuditPanel({schedule=null}:{schedule?:ReviewSchedule|null}){
 const [audit,setAudit]=useState<Audit|null>(null);
 const [id,setId]=useState("");
 const [history,setHistory]=useState<History|null>(null);
 const [edge,setEdge]=useState<Edge|null>(null);
 const [preference,setPreference]=useState<Preference|null>(null);
 const [choice,setChoice]=useState<Choice>("neutral");
 const [note,setNote]=useState("");
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState("");
 const [status,setStatus]=useState("");
 const working=useRef(false);
 function clearPreference(){setPreference(null);setEdge(null);setNote("");setChoice("neutral");}
 async function run(operation:()=>Promise<void>){
  if(working.current)return;
  working.current=true;setBusy(true);setError("");setStatus("");
  try{await operation();}catch{setError("Operação não confirmada. Confira permissões, limites e estado atual no backend. Reconsulte antes de repetir uma alteração.");}
  finally{working.current=false;setBusy(false);}
 }
 async function loadAudit(){await run(async()=>{setAudit(null);setAudit(checkAudit(await call("import-audit")));});}
 async function loadHistory(target:string){
  if(!validId(target)||working.current)return;
  setId(target);setHistory(null);clearPreference();
  await run(async()=>{setHistory(checkHistory(await call("knowledge-history",target),target));});
 }
 async function loadPreference(selected:Edge,before?:number){
  if(working.current)return;
  clearPreference();setEdge(selected);
  await run(async()=>{
   const p=checkPreference(await call("knowledge-preference",selected.previous_id,before===undefined?{}:{before_revision:before}),selected);
   setPreference(p);setChoice(p.current.choice);
  });
 }
 async function savePreference(){
  if(!edge||!preference||busy||!note.trim()||choice===preference.current.choice||preference.current.revision>2147483645)return;
  if(!window.confirm(choices[choice]+" neste vínculo? O histórico será preservado. A decisão não comprova a veracidade do conteúdo."))return;
  const current=preference;
  await run(async()=>{
   setPreference(null);
   const raw=await call("knowledge-preference-set",edge.previous_id,{choice,expected_revision:current.current.revision,note:note.trim(),confirmed:true}) as {previous_id?:string;replacement_id?:string;revision?:number;choice?:Choice;deleted?:boolean;verified?:boolean};
   if(raw.previous_id!==edge.previous_id||raw.replacement_id!==edge.replacement_id||raw.revision!==current.current.revision+1||raw.choice!==choice||raw.deleted!==false||raw.verified!==false)throw new Error("Resposta inesperada.");
   memoryChanged();setNote("");
   const next=checkPreference(await call("knowledge-preference",edge.previous_id),edge);
   setPreference(next);setChoice(next.current.choice);setStatus("Decisão registrada. Conteúdos originais preservados.");
  });
 }
 const scheduled=schedule?.report?.status==="ok"?schedule.report.import_review:undefined;
 return <article>
  <h3>Auditoria de conhecimentos importados</h3>
  <p>Consulta offline de até 2.000 registros aprovados. Divergências são indícios para comparação, não prova de falsidade. Nenhuma fonte é consultada externamente.</p>
  {scheduled&&<p>Auditoria agendada: {scheduled.status==="ok"?scheduled.scanned+" registros; "+scheduled.priority_count+" prioridades; "+scheduled.variant_group_count+" grupos para comparar.":scheduled.status==="pending"?"Aguardando etapa de auditoria.":scheduled.status==="limit_exceeded"?"Limite de auditoria excedido.":"Indisponível."}</p>}
  <button disabled={busy} onClick={()=>void loadAudit()}>Auditar importações</button>
  {audit&&<div>
   <p>{audit.scanned} registros examinados: {audit.structured} estruturados e {audit.generic} genéricos. {audit.priority_count} prioridades e {audit.variant_group_count} grupos de versões.</p>
   {auditReasons.map(r=><p key={r}>{reasons[r]}: {audit.reason_counts[r]}</p>)}
   <h4>Prioridades ({audit.priorities.length} de {audit.priority_count})</h4>
   {audit.priorities.map(r=><div key={r.id}><p>{r.reasons.map(reason=>reasons[reason]).join(" · ")}</p><button disabled={busy} onClick={()=>void loadHistory(r.id)}>{r.id}</button></div>)}
   <h4>Comparar versões ({audit.variant_groups.length} de {audit.variant_group_count})</h4>
   {audit.variant_groups.map(g=><details key={g.reported_record_id}><summary>{g.reported_record_id} — {g.distinct_projections} projeções, {g.record_count} registros</summary><p>Exibindo {g.record_ids.length} de {g.record_count} identificadores.</p>{g.record_ids.map(v=><p key={v}><button disabled={busy} onClick={()=>void loadHistory(v)}>{v}</button></p>)}</details>)}
   {(audit.priority_count>25||audit.variant_group_count>25)&&<p>Exibindo apenas as primeiras 25 prioridades e grupos; os totais são do snapshot.</p>}
  </div>}
  <h3>Histórico de conhecimento</h3>
  <label>ID do registro <input value={id} maxLength={36} disabled={busy} onChange={e=>{setId(e.target.value);setHistory(null);clearPreference();}}/></label>
  <button disabled={busy||!validId(id)} onClick={()=>void loadHistory(id)}>Consultar histórico</button>
  {history&&<div>
   <p>Revisado em {history.record.reviewed_at}</p><small style={{overflowWrap:"anywhere"}}>{history.record.source}</small>
   <pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere",maxHeight:"24rem",overflowY:"auto"}}>{history.record.content}</pre>
   {!history.previous&&!history.replacement&&<p>Nenhum vínculo de substituição registrado.</p>}
   {[history.previous,history.replacement].filter((e):e is Edge=>e!==null).map(e=><div key={e.previous_id}>
    <p>{e.previous_id===history.record.id?"Substituição registrada":"Versão anterior"} · {e.recorded_at}</p><p>{e.note}</p>
    <button disabled={busy} onClick={()=>void loadHistory(e.previous_id===history.record.id?e.replacement_id:e.previous_id)}>Abrir versão vinculada</button>
    <button disabled={busy} onClick={()=>void loadPreference(e)}>Consultar preferência do vínculo</button>
   </div>)}
  </div>}
  {edge&&<div><h4>Preferência revisável</h4><p>Anterior: {edge.previous_id}</p><p>Substituição: {edge.replacement_id}</p>
   <button disabled={busy} onClick={()=>void loadPreference(edge)}>Atualizar preferência</button>
   {preference&&<div>
    <p>Revisão {preference.current.revision}: {choices[preference.current.choice]}</p>
    <label>Decisão <select disabled={busy} value={choice} onChange={e=>setChoice(e.target.value as Choice)}>{(Object.keys(choices) as Choice[]).map(c=><option key={c} value={c}>{choices[c]}</option>)}</select></label>
    <label>Justificativa <textarea maxLength={2000} disabled={busy} value={note} onChange={e=>setNote(e.target.value)}/></label>
    <button disabled={busy||!note.trim()||choice===preference.current.choice||preference.current.revision>2147483645} onClick={()=>void savePreference()}>Confirmar preferência</button>
    <h4>Decisões registradas</h4>
    {preference.events.map(e=><p key={e.revision}>#{e.revision} · {choices[e.choice]} · {e.recorded_at}: {e.note}</p>)}
    {preference.next_before_revision!==null&&<button disabled={busy} onClick={()=>void loadPreference(edge,preference.next_before_revision??undefined)}>Decisões anteriores</button>}
   </div>}
  </div>}
  <p role="status">{busy?"Consultando backend local…":status}</p><p role="alert">{error}</p>
 </article>;
}
