import {useState} from "react";
import {invoke} from "@tauri-apps/api/core";

type Summary={id:string;objective:string;state:string};
type Task={key:string;state:string;attempts:number;ready:boolean;definition:{key:string;title:string;acceptance:string;depends_on:string[];kind:"manual"|"skill";arguments:Record<string,unknown>};result:unknown};
type Project=Summary&{tasks:Task[];completed:number;total:number;progress_percent:number};
type Event={id:number;task_key:string|null;action:string;timestamp:string};
const initialTasks=JSON.stringify([{key:"prepare",title:"Preparar requisitos",acceptance:"Requisitos conferidos",depends_on:[],kind:"manual",arguments:{}},{key:"review",title:"Revisar entrega",acceptance:"Entrega validada",depends_on:["prepare"],kind:"manual",arguments:{}}],null,2);

export function ProjectsPanel(){
 const [objective,setObjective]=useState("");
 const [definition,setDefinition]=useState(initialTasks);
 const [projects,setProjects]=useState<Summary[]>([]);
 const [selected,setSelected]=useState<Project|null>(null);
 const [events,setEvents]=useState<Event[]>([]);
 const [note,setNote]=useState("");
 const [status,setStatus]=useState("");
 const [busy,setBusy]=useState(false);
 async function call<T>(action:string,project="",key="",payload:unknown={}){
  return invoke<T>("backend_projects",{action,project,key,payload});
 }
 async function load(id:string){
  setSelected(await call<Project>("get",id));
  setEvents(await call<Event[]>("audit",id));
 }
 async function run(action:string,id="",key=""){
  if(busy)return;
  if(["approve","pause","resume","cancel","run","accept","retry"].includes(action)&&!window.confirm("Confirmar "+action+" para o projeto selecionado"+(key?" / "+key:"")+"?"))return;
  setBusy(true);setStatus("");
  try {
   if(action==="create"){
    const created=await call<Project>("create","","",{objective,tasks:JSON.parse(definition)});
    setSelected(created);setEvents(await call<Event[]>("audit",created.id));
   }else if(action==="get"){await load(id);}
   else if(action!=="list"){
    await call(action,id,key,action==="accept"?{confirmed:true,note}:{confirmed:true});
    await load(id);
    if(action==="accept")setNote("");
   }
   setProjects(await call<Summary[]>("list"));setStatus("Operação concluída.");
  }catch{
   setStatus("Operação indisponível ou negada. Atualize o projeto para verificar o estado real antes de repetir.");
   if(id){try{await load(id);}catch{/* preserve last known state */}}
  }finally{setBusy(false);}
 }
 return <section><h2>Projetos e planejamento estratégico</h2><p>Projetos locais com dependências, aprovação explícita e execução supervisionada. Nenhuma tarefa é executada em segundo plano.</p>
 <label>Objetivo <textarea maxLength={2000} value={objective} disabled={busy} onChange={e=>setObjective(e.target.value)}/></label>
 <label>Grafo de tarefas (JSON, até 30) <textarea maxLength={50000} value={definition} disabled={busy} onChange={e=>setDefinition(e.target.value)}/></label>
 <button disabled={busy||!objective.trim()} onClick={()=>run("create")}>Criar projeto em rascunho</button>
 <button disabled={busy} onClick={()=>run("list")}>Atualizar projetos</button>
 <p role="status">{status}</p>
 {projects.map(p=><p key={p.id}><button disabled={busy} onClick={()=>run("get",p.id)}>{p.objective} — {p.state}</button></p>)}
 {selected&&<article><h3>{selected.objective}</h3><p>{selected.state} · {selected.completed}/{selected.total} tarefas aceitas ({selected.progress_percent}%)</p><progress value={selected.completed} max={selected.total}/>
 <button disabled={busy||selected.state!=="draft"} onClick={()=>run("approve",selected.id)}>Aprovar plano</button>
 <button disabled={busy||selected.state!=="active"} onClick={()=>run("pause",selected.id)}>Pausar</button>
 <button disabled={busy||selected.state!=="paused"} onClick={()=>run("resume",selected.id)}>Retomar</button>
 <button disabled={busy||!["draft","active","paused"].includes(selected.state)} onClick={()=>run("cancel",selected.id)}>Cancelar projeto</button>
 <label>Nota de aceitação <textarea maxLength={1000} disabled={busy} value={note} onChange={e=>setNote(e.target.value)}/></label>
 {selected.tasks.map(t=><article key={t.key}><h4>{t.definition.title}</h4><p>{t.key} · {t.state} · {t.attempts}/2 tentativas</p><p>Critério: {t.definition.acceptance}</p><p>Dependências: {t.definition.depends_on.join(", ")||"nenhuma"}</p><p>{t.ready?"Pronta":t.state==="pending"?"Aguardando dependências ou aprovação":""}</p>
 {t.definition.kind==="skill"&&<pre>{JSON.stringify(t.definition.arguments,null,2)}</pre>}
 {t.result!==null&&<pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{JSON.stringify(t.result,null,2)}</pre>}
 <button disabled={busy||!t.ready||t.definition.kind!=="skill"} onClick={()=>run("run",selected.id,t.key)}>Executar habilidade</button>
 <button disabled={busy||selected.state!=="active"||!note.trim()||!(t.state==="awaiting_review"||(t.ready&&t.definition.kind==="manual"))} onClick={()=>run("accept",selected.id,t.key)}>Aceitar resultado</button>
 <button disabled={busy||!["active","paused"].includes(selected.state)||!["failed","interrupted"].includes(t.state)||t.attempts>=2} onClick={()=>run("retry",selected.id,t.key)}>Autorizar nova tentativa</button>
 </article>)}
 <h4>Histórico recente</h4>{events.map(e=><p key={e.id}>{e.timestamp} · {e.task_key||"projeto"} · {e.action}</p>)}</article>}
 </section>;
}
