import type {ReviewSchedule} from "./knowledgeSchedule";
import {KnowledgeImportPanel} from "./KnowledgeImportPanel";
import {KnowledgeAuditPanel} from "./KnowledgeAuditPanel";
import {KnowledgeSettingsPanel} from "./KnowledgeSettingsPanel";
import {KnowledgeIndexPanel} from "./KnowledgeIndexPanel";
import {memoryChanged} from "./memoryChanged";
import React, {useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {notify} from "./notifications";
type Memory = {id:string;content:string;source:string};
type Proposal = {id:string;kind:string;content:string;source:string;confidence:number;state:string;review_note:string|null;related?:Memory[]};
type KnowledgeReview = {id:string;source:string;reviewed_at:string|null;review_age_days:number|null;review_status:"review_due"|"recently_reviewed"|"unknown"};
type ReviewPlan = {items:KnowledgeReview[];review_interval_days:number;next_offset:number|null;release_families_to_compare_on_page:string[];generated_at:string;network_used:boolean;requires_human_review:boolean;metadata_conflicts_on_page:{source:string;field:string;values:{value:string;record_ids:string[]}[];status:string}[]};
const reviewLabels = {review_due:"Revisão sugerida",recently_reviewed:"Revisado recentemente",unknown:"Data de revisão incerta"};
export function LearningPanel({schedule=null,onSchedule}:{schedule?:ReviewSchedule|null;onSchedule?:(next:ReviewSchedule|null)=>void}={}){
 const [items,setItems]=useState<Proposal[]>([]);
 const [kind,setKind]=useState("feedback");
 const [content,setContent]=useState("");
 const [source,setSource]=useState("user");
 const [confidence,setConfidence]=useState("0.5");
 const [note,setNote]=useState("");
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState("");
 const [reviewPlan,setReviewPlan]=useState<ReviewPlan|null>(null);
 async function changeSchedule(start:boolean){
  if(busy)return;
  if(start&&!window.confirm("Ativar revisão offline a cada seis horas enquanto o backend estiver aberto? Até 50 registros por lote, percorrendo o acervo; não haverá pesquisa online nem alteração de memória."))return;
  setBusy(true);setError("");
  try{
   await invoke("backend_learning",{action:start?"review-schedule-start":"review-schedule-pause",item:"",payload:start?{confirmed:true}:{}});
   if(!start)onSchedule?.(null);
   onSchedule?.(await invoke<ReviewSchedule>("backend_learning",{action:"review-schedule",item:"",payload:{}}));
  }catch{onSchedule?.(null);setError("Não foi possível confirmar o estado da revisão periódica.");}
  finally{setBusy(false);}
 }
 async function loadReviewPlan(offset=0){
  if(busy)return;
  setBusy(true);setError("");setReviewPlan(null);
  try{setReviewPlan(await invoke<ReviewPlan>("backend_learning",{action:"review-plan",item:"",payload:{offset}}));}
  catch{setError("Plano de revisão indisponível ou bloqueado pelo Guardian.");}
  finally{setBusy(false);}
 }
 async function run(action:string,item="",decision=""){
  if(busy)return;
  setBusy(true);setError("");setReviewPlan(null);
  try{
   if(action!=="list")await invoke("backend_learning",{action,item,payload:action==="propose"?{kind,content,source,confidence:Number(confidence)}:{decision,note}});
   setItems(await invoke<Proposal[]>("backend_learning",{action:"list",item:"",payload:{}}));
   if(action==="propose"){setContent("");notify("info","Proposta registrada","Uma proposta de aprendizado foi criada.",{source:"learning"});}
   if(action==="review"){if(decision==="approved")memoryChanged();setNote("");notify("success","Revisão registrada","A decisão de aprendizado foi registrada pelo backend.",{source:"learning:"+item});}
  }catch{setError("Operação de aprendizado indisponível.");}
  finally{setBusy(false);}
 }
 return <section><h2>Aprendizado supervisionado</h2><KnowledgeImportPanel/><KnowledgeAuditPanel schedule={schedule}/><KnowledgeSettingsPanel/><KnowledgeIndexPanel/><label>Tipo <select value={kind} onChange={e=>setKind(e.target.value)}>{["feedback","correction","experience","knowledge"].map(k=><option key={k}>{k}</option>)}</select></label><label>Conteúdo <textarea maxLength={16000} value={content} onChange={e=>setContent(e.target.value)}/></label><label>Fonte <input maxLength={500} value={source} onChange={e=>setSource(e.target.value)}/></label><label>Confiança declarada (0–1) <input type="number" min="0" max="1" step="0.1" value={confidence} onChange={e=>setConfidence(e.target.value)}/></label><button disabled={busy||!content.trim()||!source.trim()||!confidence.trim()||Number(confidence)<0||Number(confidence)>1} onClick={()=>run("propose")}>Propor aprendizado</button><button disabled={busy} onClick={()=>run("list")}>Atualizar</button><label>Justificativa da revisão <textarea maxLength={2000} value={note} onChange={e=>setNote(e.target.value)}/></label><h3>Revisão periódica offline</h3><p>{schedule?.active?"Ativa nesta sessão":schedule?.available===false?"Indisponível neste modo":schedule?"Desativada":"Estado indisponível ou aguardando consulta"}. Novo ciclo seis horas após a conclusão. Até 50 registros por lote, com pausa de pelo menos um minuto entre lotes; não realiza pesquisas externas.</p><button disabled={busy||!schedule?.available||schedule.active} onClick={()=>void changeSchedule(true)}>Ativar nesta sessão</button><button disabled={busy||!schedule?.active} onClick={()=>void changeSchedule(false)}>Pausar revisão</button>{schedule?.report?.status==="ok"&&<p>Revisão: {schedule.report.generated_at} — {schedule.report.checked} registros examinados em {schedule.report.batches??1} lote(s), {schedule.report.review_due} revisões sugeridas, {schedule.report.unknown_date} datas incertas, {schedule.report.metadata_conflicts} inconsistências de metadados. {schedule.report.partial?"Ciclo em andamento; contagem parcial.":"Percurso concluído; alterações concorrentes podem ser revisadas no próximo ciclo."}</p>}{schedule?.report?.status==="unavailable"&&<p>Última revisão indisponível.</p>}<h3>Revisão de conhecimento local</h3><p>Consulta offline de informações aprovadas. A idade da revisão não comprova validade factual.</p><button disabled={busy} onClick={()=>loadReviewPlan()}>Consultar plano de revisão</button>{reviewPlan&&<article><p>Intervalo sugerido: {reviewPlan.review_interval_days} dias.</p><p>Consulta: {reviewPlan.generated_at}</p>{reviewPlan.items.length===0&&<p>Nenhum conhecimento aprovado nesta página.</p>}{reviewPlan.items.map(k=><div key={k.id}><p>{reviewLabels[k.review_status]}{k.review_age_days!==null?" · "+k.review_age_days+" dias desde a revisão":""}</p><small style={{overflowWrap:"anywhere"}}>{k.source}</small><p>ID: {k.id}</p></div>)}{reviewPlan.release_families_to_compare_on_page.length>0&&<p>Versões distintas para comparar nesta página: {reviewPlan.release_families_to_compare_on_page.join(", ")}. Não é prova de contradição.</p>}{(reviewPlan.metadata_conflicts_on_page??[]).map(conflict=><div key={conflict.source+":"+conflict.field}><p>Inconsistência de metadados para revisão: {conflict.field==="version"?"versão":"data de publicação"}</p><small style={{overflowWrap:"anywhere"}}>{conflict.source}</small>{conflict.values.map(v=><p key={v.value}>{v.value} — registros: {v.record_ids.join(", ")}</p>)}</div>)}{reviewPlan.next_offset!==null&&<button disabled={busy} onClick={()=>loadReviewPlan(reviewPlan.next_offset??0)}>Próxima página</button>}</article>}<p role="alert">{error}</p>{items.map(p=><article key={p.id}><p>{p.kind} — {p.state} — {p.confidence}</p><p>{p.content}</p><small>{p.source}</small>{p.related?.map(m=><p key={m.id}>Memória relacionada (revisar): {m.content}</p>)}<p>{p.review_note}</p><button disabled={busy||p.state!=="pending"||!note.trim()} onClick={()=>{if(window.confirm("Aprovar e adicionar à memória sem substituir registros existentes?"))run("review",p.id,"approved");}}>Aprovar</button><button disabled={busy||p.state!=="pending"||!note.trim()} onClick={()=>run("review",p.id,"rejected")}>Rejeitar</button></article>)}</section>;
}
