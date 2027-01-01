import {RecoveryAdvicePanel} from "./RecoveryAdvicePanel";
import {readDelegations,type DotBudget} from "./delegations";
import {DelegationHistory,DotBalances} from "./DelegationHistory";
import {useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {DotHandoffReview} from "./DotHandoffReview";
import {DOT_KEY,parseDots,type Dot} from "./unifiedCapabilities";
import type {ProjectDotProposal} from "./dotHandoff";

export type ProjectSummary={id:string;objective:string;state:string};
type Task={key:string;state:string;attempts:number;ready:boolean;definition:{key:string;title:string;acceptance:string;depends_on:string[];kind:"manual"|"skill"|"agent";arguments:Record<string,unknown>};result:unknown};
type Recovery={state_sha256:string;attempts_remaining:number;completed:string[];awaiting_review:string[];resume:string|null;retry:Record<string,string>};
type Coordination={state_sha256:string;tasks:{key:string;decision:string;missing_dependencies:string[];specialist:string|null;accepted_sources:{task_key:string;agent:string}[];handoff_integrity?:'none'|'digest_match'|'legacy_match'|'invalid';dot_handoff?:ProjectDotProposal}[];suggested_batch:string[];executor_busy:boolean;authorization_to_execute:false};
const decisions:Record<string,string>={completed:"Aceita",cancelled:"Cancelada",running:"Em execução",project_inactive:"Projeto inativo",review_result:"Revisar resultado",review_retry:"Revisar nova tentativa",blocked:"Bloqueada",dependencies:"Aguardando dependências",manual_review:"Revisão manual",budget:"Limite de tentativas",executor_busy:"Executor ocupado",review_execution:"Candidata à revisão de execução",invalid_handoff:"Evidência de repasse inválida"};
type Project=ProjectSummary&{recovery?:Recovery;coordination?:Coordination;tasks:Task[];completed:number;total:number;progress_percent:number;attempts_used:number;plan:{max_attempts:number;dot_tokens?:number;dot_time_seconds?:number;parent:string|null;alternatives:string[];risks:string[];assumptions:string[];reason:string;feedback_id:string|null};milestones:{key:string;completed:boolean}[]};
type Event={id:number;task_key:string|null;action:string;timestamp:string};
export async function listWorkspaceProjects() {
 const projects = await invoke<ProjectSummary[]>("backend_projects", {
  action: "list", project: "", key: "", payload: {},
 });
 if (!Array.isArray(projects) || !projects.every(item =>
  typeof item?.id === "string" && typeof item.objective === "string" && typeof item.state === "string"
 )) throw new Error("Invalid project list");
 return projects;
}
export function getWorkspaceProject(id: string) {
 return invoke<Project>("backend_projects", {action:"get",project:id,key:"",payload:{}});
}

const initialTasks=JSON.stringify([{key:"prepare",title:"Preparar requisitos",acceptance:"Requisitos conferidos",depends_on:[],kind:"manual",arguments:{}},{key:"review",title:"Revisar entrega",acceptance:"Entrega validada",depends_on:["prepare"],kind:"manual",arguments:{}}],null,2);

export function ProjectsPanel({projects,refreshProjects,visible=true}:{visible?:boolean;projects:ProjectSummary[];refreshProjects:()=>Promise<void>}){
 const [objective,setObjective]=useState("");
 const [definition,setDefinition]=useState(initialTasks);
 const [plan,setPlan]=useState("{}");
 const [model,setModel]=useState("");
 const [autoModel,setAutoModel]=useState(false);
 const [autoProvider,setAutoProvider]=useState("ollama");
 const [feedback,setFeedback]=useState("");
 const [cognitionCase,setCognitionCase]=useState("");
 const [batchKeys,setBatchKeys]=useState<string[]>([]);
 const [adviceStale,setAdviceStale]=useState(false);
 const [selected,setSelected]=useState<Project|null>(null);
 const [events,setEvents]=useState<Event[]>([]);
 const [note,setNote]=useState("");
 const [status,setStatus]=useState("");
 const [busy,setBusy]=useState(false);
 const [dotChoice,setDotChoice]=useState<{proposal:ProjectDotProposal;dots:Dot[];budget?:DotBudget}|null>(null);
 const [dotReview,setDotReview]=useState<{proposal:ProjectDotProposal;dot:Dot}|null>(null);
 async function prepareDot(proposal:ProjectDotProposal){
  if(busy)return;
  setBusy(true);
  setDotChoice(null);setDotReview(null);setStatus("");
  try{
   if(proposal.authorization_to_execute!==false||proposal.project_ref.project_id!==selected?.id||proposal.project_ref.checkpoint!==selected?.coordination?.state_sha256)throw Error("Stale project");
   const dots=parseDots(JSON.parse(localStorage.getItem(DOT_KEY)??"[]")).filter(d=>d.agent===proposal.agent&&d.provider==="ollama"&&d.skill===null);
   if(!dots.length){setStatus("Nenhum Dot textual Ollama compatível. Configure uma referência na área de Dots.");return;}
   let budget:DotBudget|undefined;
   if(selected.plan.dot_time_seconds!==undefined||selected.plan.dot_tokens!==undefined){
    const report=readDelegations(await call("delegations",selected.id),{
     kind:"project",project:selected.id,checkpoint:proposal.project_ref.checkpoint});
    if(!report.dot_budget||!report.advisory_budget){setStatus("Saldo indisponível. Atualize a auditoria.");return;}
    budget=report.dot_budget;
    if(budget.tokens&&budget.required_tokens&&budget.required_tokens[proposal.agent]>budget.tokens.remaining){
     setStatus("Saldo de "+budget.tokens.remaining+" tokens. Este perfil exige "+budget.required_tokens[proposal.agent]+".");return;
    }
    if(!report.advisory_budget.remaining||budget.tokens?.remaining===0||budget.wall_us?.remaining===0){
     setStatus("Limite de consultas, tempo ou tokens esgotado. Confira a auditoria de delegações.");return;
    }
   }
   setDotChoice({proposal,dots,budget});
  }catch{setStatus("Referências de Dots indisponíveis ou projeto alterado.");}finally{setBusy(false);}
 }
 async function call<T>(action:string,project="",key="",payload:unknown={}){
  return invoke<T>("backend_projects",{action,project,key,payload});
 }
 async function load(id:string){
  setSelected(await getWorkspaceProject(id));setBatchKeys([]);
  setEvents(await call<Event[]>("audit",id));
  setAdviceStale(false);
 }
 async function run(action:string,id="",key=""){
  if(busy)return;
  if(["approve","pause","resume","cancel","run","accept","retry","batch","preview"].includes(action)&&!window.confirm("Confirmar "+action+" para o projeto selecionado"+(key?" / "+key:"")+"?"))return;
  setBusy(true);setStatus("");setDotChoice(null);setDotReview(null);
  try {
   if(action==="create"){
    const created=await call<Project>("create","","",{objective,tasks:JSON.parse(definition),plan:JSON.parse(plan)});
    await load(created.id);
   }else if(action==="preview"){
    const result=await call<{tasks:unknown;plan:Record<string,unknown>}>("preview","","",{objective,model:autoModel?null:model,provider:autoModel?autoProvider:"ollama",feedback_id:feedback||null,cognition_case_id:cognitionCase||null,confirmed:true});
    const existing=JSON.parse(plan);setDefinition(JSON.stringify(result.tasks,null,2));setPlan(JSON.stringify({...result.plan,dot_time_seconds:existing.dot_time_seconds,dot_tokens:existing.dot_tokens,parent:existing.parent??null,reason:existing.reason??"",feedback_id:feedback||null},null,2));
   }else if(action==="get"){await load(id);}
   else if(action!=="list"){
    await call(action,id,key,action==="accept"?{confirmed:true,note}:action==="batch"?{confirmed:true,keys:batchKeys,expected_checkpoint:selected?.coordination?.state_sha256??selected?.recovery?.state_sha256}:action==="resume"?{confirmed:true,expected_checkpoint:selected?.recovery?.resume}:action==="retry"?{confirmed:true,expected_checkpoint:selected?.recovery?.retry[key]}:{confirmed:true});
    await load(id);
    if(action==="accept")setNote("");
   }
   await refreshProjects();setStatus("Operação concluída.");
  }catch{
   setStatus("Operação indisponível ou negada. Atualize o projeto para verificar o estado real antes de repetir.");
   if(id){try{await load(id);}catch{setSelected(null);setEvents([]);setBatchKeys([]);}}else{setSelected(null);setEvents([]);setBatchKeys([]);}
  }finally{setBusy(false);}
 }
 return <section><h2>Projetos e planejamento estratégico</h2><p>Projetos locais com dependências, aprovação explícita e execução supervisionada. Nenhuma tarefa é executada em segundo plano.</p>
 <label>Objetivo <textarea maxLength={2000} value={objective} disabled={busy} onChange={e=>setObjective(e.target.value)}/></label>
 <label>Grafo de tarefas (JSON, até 30) <textarea maxLength={50000} value={definition} disabled={busy} onChange={e=>setDefinition(e.target.value)}/></label>
 <label><input type="checkbox" checked={autoModel} disabled={busy} onChange={e=>setAutoModel(e.target.checked)}/>Selecionar modelo revisado automaticamente</label>{autoModel&&<label>Provedor local <select disabled={busy} value={autoProvider} onChange={e=>setAutoProvider(e.target.value)}><option value="ollama">Ollama</option><option value="llamacpp">llama.cpp</option><option value="localai">LocalAI</option></select></label>}<label>Modelo Ollama local <input maxLength={200} disabled={busy||autoModel} value={model} onChange={e=>setModel(e.target.value)}/></label>
 <label>UUID de aprendizado aprovado (opcional) <input disabled={busy} value={feedback} onChange={e=>setFeedback(e.target.value)}/></label>
 <label>UUID de caso cognitivo revisado (opcional) <input maxLength={36} disabled={busy} value={cognitionCase} onChange={e=>setCognitionCase(e.target.value)}/></label>
 <button disabled={busy||!objective.trim()||(!autoModel&&!model.trim())} onClick={()=>run("preview")}>Gerar proposta estratégica local</button>
 <p>Limites opcionais por projeto para consultas de Dots. Use números inteiros em dot_time_seconds (1 a 7.200 segundos) e dot_tokens (1 a 276.480 tokens). O perfil padrão reserva 4.608 tokens por consulta. Omita o campo para deixar essa dimensão sem limite acumulado.</p>
 <label>Metadados do plano (JSON: alternatives, risks, assumptions, milestones, max_attempts, dot_time_seconds, dot_tokens, parent, reason, feedback_id) <textarea maxLength={16000} disabled={busy} value={plan} onChange={e=>setPlan(e.target.value)}/></label>
 <button disabled={busy||!objective.trim()} onClick={()=>run("create")}>Criar projeto em rascunho</button>
 <button disabled={busy} onClick={()=>run("list")}>Atualizar projetos</button>
 <p role="status">{status}</p>
 {projects.map(p=><p key={p.id}><button disabled={busy} onClick={()=>run("get",p.id)}>{p.objective} — {p.state}</button></p>)}
 {selected&&<article><h3>{selected.objective}</h3><p>{selected.state} · {selected.completed}/{selected.total} tarefas aceitas ({selected.progress_percent}%)</p><progress value={selected.completed} max={selected.total}/>
 <p>Tentativas utilizadas: {selected.attempts_used}/{selected.plan.max_attempts}</p>
 {(selected.plan.dot_time_seconds!==undefined||selected.plan.dot_tokens!==undefined)&&<p>Limites de Dots · tempo {selected.plan.dot_time_seconds?selected.plan.dot_time_seconds+" s":"sem limite acumulado"} · tokens {selected.plan.dot_tokens??"sem limite acumulado"}</p>}
 {visible&&!busy&&!dotReview&&!dotChoice&&<RecoveryAdvicePanel project={selected} stale={adviceStale} refresh={()=>void run("get",selected.id)}/>}
 {selected.recovery && (selected.state==="paused" || Object.keys(selected.recovery.retry).length>0) && <details open>
 <summary>Estado para retomada</summary><p>Tentativas restantes · {selected.recovery.attempts_remaining}</p>
 <p>Tarefas já concluídas · {selected.recovery.completed.join(", ") || "nenhuma"}</p>
 <p>Resultados aguardando revisão · {selected.recovery.awaiting_review.join(", ") || "nenhum"}</p>
 <p>SHA-256 do estado · <code>{selected.recovery.state_sha256}</code></p></details>}
 {selected.coordination?.authorization_to_execute===false&&<section aria-label="Próximas decisões do projeto">
 <h4>Próximas decisões</h4>
 <p>Propostas locais. Permissões, disponibilidade dos especialistas e recursos são reavaliados antes de executar.</p>
 {selected.coordination.executor_busy&&<p>Há uma tarefa em execução registrada.</p>}
 <ul>{selected.coordination.tasks.map(t=><li key={t.key}>{t.key} · {decisions[t.decision]??"Indisponível"}{t.specialist&&" · "+t.specialist}{t.missing_dependencies.length>0&&" · Aguardando "+t.missing_dependencies.join(", ")}{t.handoff_integrity==="invalid"&&<p role="alert">Revisão bloqueada. O repasse diverge dos registros aceitos.</p>}{t.handoff_integrity==="digest_match"&&<p>Digest do repasse conferido com as fontes registradas.</p>}{t.handoff_integrity==="legacy_match"&&<p>Repasse anterior sem digest. Excerto conferido.</p>}{t.accepted_sources.length>0&&<p>Referências aceitas para repasse: {t.accepted_sources.map(s=>s.agent+" / "+s.task_key).join(", ")}</p>}{t.dot_handoff&&<button type="button" disabled={busy||!!dotReview} onClick={()=>prepareDot(t.dot_handoff!)}>Preparar encaminhamento Dot · {t.key}</button>}</li>)}</ul>
 {dotChoice&&<section aria-label="Selecionar Dot para tarefa"><DotBalances budget={dotChoice.budget}/><p>Selecione explicitamente o Dot para {dotChoice.proposal.project_ref.task_key}.</p>{dotChoice.dots.map(dot=><button type="button" key={dot.id} disabled={busy} onClick={()=>{setDotReview({dot,proposal:dotChoice.proposal});setDotChoice(null);}}>{dot.label} · {dot.model}</button>)}<button type="button" onClick={()=>setDotChoice(null)}>Cancelar seleção</button></section>}
 {dotReview&&<DotHandoffReview key={dotReview.dot.id+dotReview.proposal.project_ref.checkpoint+dotReview.proposal.project_ref.task_key} dot={dotReview.dot} project={dotReview.proposal} onClose={()=>setDotReview(null)}/>}
 {selected.coordination.suggested_batch.length>0&&<p>Ordem sugerida · {selected.coordination.suggested_batch.join(" → ")}. Têm prioridade os marcos e seus pré-requisitos, seguidos pelas tarefas que liberam mais dependências após o aceite.</p>}
 <button disabled={busy||selected.coordination.suggested_batch.length===0} onClick={()=>setBatchKeys([...selected.coordination!.suggested_batch])}>Preparar lote sugerido ({selected.coordination.suggested_batch.length}/3)</button>
 </section>}
 <p>Plano anterior: {selected.plan.parent||"nenhum"}</p>
 {selected.plan.alternatives.map((x,i)=><p key={i}>Alternativa: {x}</p>)}{selected.plan.risks.map((x,i)=><p key={i}>Risco: {x}</p>)}{selected.plan.assumptions.map((x,i)=><p key={i}>Hipótese: {x}</p>)}{selected.milestones.map(m=><p key={m.key}>Marco: {m.key} — {m.completed?"concluído":"pendente"}</p>)}
 <button disabled={busy||selected.state!=="paused"} onClick={()=>{setObjective(selected.objective);setDefinition(JSON.stringify(selected.tasks.map(t=>t.definition),null,2));setPlan(JSON.stringify({alternatives:selected.plan.alternatives,risks:selected.plan.risks,assumptions:selected.plan.assumptions,milestones:selected.milestones.map(m=>m.key),max_attempts:selected.plan.max_attempts,dot_time_seconds:selected.plan.dot_time_seconds,dot_tokens:selected.plan.dot_tokens,parent:selected.id,reason:"",feedback_id:null},null,2));setStatus("Revise o grafo e preencha reason; os resultados antigos não serão aceitos automaticamente.");}}>Preparar revisão vinculada</button>
 <button disabled={busy||batchKeys.length===0||selected.state!=="active"} onClick={()=>run("batch",selected.id)}>Executar lote selecionado ({batchKeys.length}/3)</button>
 <button disabled={busy||selected.state!=="draft"} onClick={()=>run("approve",selected.id)}>Aprovar plano</button>
 <button disabled={busy||selected.state!=="active"} onClick={()=>run("pause",selected.id)}>Pausar</button>
 <button disabled={busy||!selected.recovery?.resume} onClick={()=>run("resume",selected.id)}>Retomar projeto</button>
 <button disabled={busy||!["draft","active","paused"].includes(selected.state)} onClick={()=>run("cancel",selected.id)}>Cancelar projeto</button>
 <label>Nota de aceitação <textarea maxLength={1000} disabled={busy} value={note} onChange={e=>setNote(e.target.value)}/></label>
 {selected.tasks.map(t=><article key={t.key}><h4>{t.definition.title}</h4><p>{t.key} · {t.state} · {t.attempts}/2 tentativas</p><p>Critério: {t.definition.acceptance}</p><p>Dependências: {t.definition.depends_on.join(", ")||"nenhuma"}</p><p>{t.ready?"Pronta":t.state==="pending"?"Aguardando dependências ou aprovação":""}</p>
 {t.definition.kind!=="manual"&&<pre>{JSON.stringify(t.definition.arguments,null,2)}</pre>}
 {t.result!==null&&<pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{JSON.stringify(t.result,null,2)}</pre>}
 <label><input type="checkbox" checked={batchKeys.includes(t.key)} disabled={busy||!t.ready||selected.coordination?.tasks.find(item=>item.key===t.key)?.handoff_integrity==="invalid"||t.definition.kind==="manual"||(!batchKeys.includes(t.key)&&batchKeys.length>=3)} onChange={e=>setBatchKeys(old=>e.target.checked?[...old,t.key]:old.filter(k=>k!==t.key))}/> Incluir no lote</label>
 <button disabled={busy||!t.ready||selected.coordination?.tasks.find(item=>item.key===t.key)?.handoff_integrity==="invalid"||t.definition.kind==="manual"} onClick={()=>run("run",selected.id,t.key)}>Executar tarefa</button>
 <button disabled={busy||selected.coordination?.tasks.find(item=>item.key===t.key)?.handoff_integrity==="invalid"||selected.state!=="active"||!note.trim()||!(t.state==="awaiting_review"||(t.ready&&t.definition.kind==="manual"))} onClick={()=>run("accept",selected.id,t.key)}>Aceitar resultado</button>
 <button disabled={busy||!selected.recovery?.retry[t.key]} onClick={()=>run("retry",selected.id,t.key)}>Autorizar nova tentativa</button>
 </article>)}
 {visible&&!busy&&!dotReview&&!dotChoice&&selected.coordination&&<DelegationHistory onUnavailable={()=>setAdviceStale(true)} scope={{kind:"project",project:selected.id,checkpoint:selected.coordination.state_sha256}}/>}
 <h4>Histórico recente</h4>{events.map(e=><p key={e.id}>{e.timestamp} · {e.task_key||"projeto"} · {e.action}</p>)}</article>}
 </section>;
}
