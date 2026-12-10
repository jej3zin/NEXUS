import {useEffect,useRef,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {startupLabels,type StartupReport} from "./developerStartup";
import {DeveloperCognition} from "./DeveloperCognition";
import {DeveloperEndurance} from "./DeveloperEndurance";
import {PAGE_SIZE,allowedChanges,envelope,parseDetail,parseHistory,parsePage,parseRecord,parseRun} from "./developerMetadata";
import type {Change,HistoryRow,Kind,Page,Priority,RecordRow,RunDetail,RunRow} from "./developerMetadata";

const stateLabels:Record<string,string>={draft:"Rascunho",open:"Aberto",changes_requested:"Alterações solicitadas",approved:"Aprovado (histórico)",closed:"Fechado",running:"Em execução",passed:"Aprovado",failed:"Falhou"};
const priorityLabels:Record<Priority,string>={low:"Baixa",normal:"Normal",high:"Alta",critical:"Crítica"};
const changeLabels:Record<Change,string>={open:"Abrir registro",comment:"Comentar",request_changes:"Solicitar alterações",reopen:"Reabrir revisão"};
const kindLabels:Record<Kind,string>={issue:"Issue",review:"Revisão",release:"Release (rascunho)"};
const read=(action:"records"|"runs"|"history"|"run-detail",id?:string,offset?:number)=>invoke<unknown>("backend_developer",{action,id:id??null,limit:offset===undefined?null:PAGE_SIZE,offset:offset??null,payload:null});
function Pager({offset,more,disabled,onChange,label}:{offset:number;more:boolean;disabled:boolean;onChange:(offset:number)=>void;label:string}){
 return <div role="group" aria-label={label}><button type="button" disabled={disabled||offset===0} onClick={()=>onChange(offset-PAGE_SIZE)}>Anterior</button><span> Página {offset/PAGE_SIZE+1} </span><button type="button" disabled={disabled||!more||offset+PAGE_SIZE>10000} onClick={()=>onChange(offset+PAGE_SIZE)}>Próxima</button></div>;
}
export function DeveloperPanel({startup=null}:{startup?:StartupReport|null}){
 const [tab,setTab]=useState<"records"|"runs">("records");
 const [offset,setOffset]=useState(0),[historyOffset,setHistoryOffset]=useState(0);
 const [selected,setSelected]=useState("");
 const [records,setRecords]=useState<Page<RecordRow>|null>(null),[runs,setRuns]=useState<Page<RunRow>|null>(null);
 const [history,setHistory]=useState<Page<HistoryRow>|null>(null),[detail,setDetail]=useState<RunDetail|null>(null);
 const [kind,setKind]=useState<Kind>("issue"),[title,setTitle]=useState(""),[body,setBody]=useState(""),[note,setNote]=useState("");
 const [reading,setReading]=useState(true),[writing,setWriting]=useState(false),[revision,setRevision]=useState(0);
 const [error,setError]=useState(""),[writeMessage,setWriteMessage]=useState("");
 const alive=useRef(false),generation=useRef(0),writeLock=useRef(false);
 const currentRecord=records?.items.find(r=>r.id===selected);
 const currentRun=runs?.items.find(r=>r.id===selected);
 useEffect(()=>{alive.current=true;return()=>{alive.current=false;generation.current++;};},[]);
 function clearData(){setRecords(null);setRuns(null);setHistory(null);setDetail(null);}
 function resetSelection(){setSelected("");setHistoryOffset(0);setHistory(null);setDetail(null);setNote("");}
 function changeTab(next:"records"|"runs"){generation.current++;clearData();resetSelection();setOffset(0);setTab(next);setReading(true);setError("");}
 function changePage(next:number){generation.current++;clearData();resetSelection();setOffset(next);setReading(true);}
 function select(id:string){generation.current++;setSelected(id);setHistoryOffset(0);setHistory(null);setDetail(null);setNote("");setReading(true);}
 function changeHistory(next:number){generation.current++;setHistory(null);setHistoryOffset(next);setReading(true);}
 function refresh(){generation.current++;clearData();setReading(true);setRevision(v=>v+1);}
 useEffect(()=>{
  let active=true,pending=false;
  const clear=()=>{generation.current++;clearData();setReading(true);};
  async function poll(){
   if(!active||document.hidden||pending||writeLock.current)return;
   pending=true;const seq=++generation.current;
   const valid=()=>active&&alive.current&&generation.current===seq&&!document.hidden&&!writeLock.current;
   try{
    if(tab==="records"){
     const page=parsePage(await read("records",undefined,offset),offset,parseRecord);
     if(!valid())return;
     let events:Page<HistoryRow>|null=null;
     if(selected&&page.items.some(r=>r.id===selected)){
      events=parsePage(await read("history",selected,historyOffset),historyOffset,parseHistory);
      if(events.items.some(e=>e.record_id!==selected))throw Error("Invalid record history identity");
     }
     if(!valid())return;setRecords(page);setRuns(null);setHistory(events);setDetail(null);
    }else{
     const page=parsePage(await read("runs",undefined,offset),offset,parseRun);
     if(!valid())return;
     const item=selected&&page.items.some(r=>r.id===selected)?parseDetail(await read("run-detail",selected),selected):null;
     if(!valid())return;setRuns(page);setRecords(null);setHistory(null);setDetail(item);
    }
    setError("");
   }catch{if(valid()){clearData();setError("Developer indisponível, acesso revogado ou resposta inválida. Consulte o Guardian e atualize.");}}
   finally{pending=false;if(valid())setReading(false);}
  }
  function visibility(){if(document.hidden)clear();else void poll();}
  void poll();const timer=window.setInterval(()=>void poll(),5000);
  document.addEventListener("visibilitychange",visibility);
  return()=>{active=false;generation.current++;clearInterval(timer);document.removeEventListener("visibilitychange",visibility);};
 },[tab,offset,selected,historyOffset,revision]);
 async function write(action:"create"|"change"|"priority",change?:Change,priority?:Priority){
  if(writeLock.current||reading||document.hidden||!records||error)return;
  if(action==="create"&&(!title.trim()||title.length>200||body.length>16000))return;
  if(action==="change"&&(!currentRecord||!change||!allowedChanges(currentRecord).includes(change)||note.length>16000||(change==="comment"&&!note.trim())))return;
  if(action==="priority"&&(!currentRecord?.issue||!priority||!["draft","open"].includes(currentRecord.state)))return;
  writeLock.current=true;generation.current++;setWriting(true);setWriteMessage("");
  try{
   const payload=action==="create"?{kind,title,body}:action==="priority"?{priority,expected_revision:currentRecord!.issue!.revision}:{action:change,expected_state:currentRecord!.state,note};
   const response=envelope(await invoke<unknown>("backend_developer",{action,id:action==="create"?null:currentRecord!.id,limit:null,offset:null,payload}));
   if(typeof response.id!=="string"||(action==="create"&&response.state!=="draft")||(action!=="create"&&response.id!==currentRecord!.id))throw Error("Unconfirmed record");
   if(!alive.current)return;
   setWriteMessage("Alteração de metadados confirmada. Nenhuma autorização de execução foi concedida.");
   if(action==="create"){setTitle("");setBody("");setOffset(0);resetSelection();}else if(action==="change")setNote("");
  }catch{if(alive.current)setWriteMessage("Alteração negada ou não confirmada. Confira registros e histórico antes de tentar novamente; não houve reenvio automático.");}
  finally{writeLock.current=false;if(alive.current){setWriting(false);refresh();}}
 }
 const busy=reading||writing;
 return <section aria-label="Developer" className="developer-panel">
  <h2>Developer — registros e evidências</h2>
  <article className="timeline-record" aria-label="Autovalidação na inicialização"><h3>Autovalidação na inicialização</h3><p role="status">{startup?startupLabels[startup.state]:"Status indisponível"}</p>{startup?.result&&<><time>{startup.result.timestamp}</time><p>Release: {startup.release_sha}</p><ul>{Object.entries(startup.result.checks).map(([key,value])=><li key={key}>{({release_tree:"Integridade da release",backend:"Arquivo backend",desktop:"Executável desktop",database:"Banco SQLite"} as Record<string,string>)[key]}: {startupLabels[value]}</li>)}</ul></>}<p>Diagnóstico local, não substitui testes funcionais nem autoriza atualização.</p></article>
  <p>Metadados locais. Aprovações históricas e integridade de logs não autorizam execução, instalação ou merge.</p>
  {!error&&(records||runs)&&<><DeveloperCognition/><DeveloperEndurance/></>}
  <details><summary>Editor de conflitos e revisão humana (janela independente)</summary><p>No terminal da instalação gerenciada revisada, abra o controlador gráfico. Exige confirmação humana e Tk/display disponíveis; não é iniciado pela WebView.</p><pre>python -m nexus.developer_operator_gui --help</pre><p>Use resolve para comparar três rascunhos ou review para revisar o diff Git exato. Merge continua separado.</p></details>
  <div role="group" aria-label="Área do Developer">
   <button type="button" disabled={writing||tab==="records"} aria-pressed={tab==="records"} onClick={()=>changeTab("records")}>Registros</button>
   <button type="button" disabled={writing||tab==="runs"} aria-pressed={tab==="runs"} onClick={()=>changeTab("runs")}>Execuções registradas</button>
   <button type="button" disabled={writing} onClick={refresh}>Atualizar</button>
  </div>
  {reading&&<p role="status">Consultando dados locais…</p>}
  {error&&<p role="alert">{error}</p>}
  {writeMessage&&<p role="status">{writeMessage}</p>}
  {tab==="records"&&records&&<>
   <form onSubmit={e=>{e.preventDefault();void write("create");}}>
    <h3>Criar rascunho</h3>
    <label>Tipo <select disabled={busy} value={kind} onChange={e=>setKind(e.target.value as Kind)}>{Object.entries(kindLabels).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></label>
    <label>Título <input required maxLength={200} disabled={busy} value={title} onChange={e=>setTitle(e.target.value)}/></label>
    <label>Descrição <textarea maxLength={16000} disabled={busy} value={body} onChange={e=>setBody(e.target.value)}/></label>
    <button type="submit" disabled={busy||!title.trim()}>Criar rascunho</button>
   </form>
   {records.items.length?<ul className="task-list">{records.items.map(r=><li key={r.id}><button type="button" disabled={writing||r.id===selected} aria-pressed={r.id===selected} onClick={()=>select(r.id)}>{kindLabels[r.kind]} · {stateLabels[r.state]} · {r.issue&&priorityLabels[r.issue.priority]+" · "}{r.title}</button></li>)}</ul>:<p>Nenhum registro nesta página.</p>}
   <Pager offset={offset} more={records.has_more} disabled={busy} onChange={changePage} label="Páginas de registros"/>
   {currentRecord&&<article className="timeline-record">
    <h3>{currentRecord.title}</h3><p>{stateLabels[currentRecord.state]}</p><p>{currentRecord.body}</p><p>ID: {currentRecord.id}</p><time>{currentRecord.created_at}</time>
    {currentRecord.workspace&&<p>Workspace: {currentRecord.workspace}</p>}{currentRecord.base_sha&&<p>Base: {currentRecord.base_sha}</p>}{currentRecord.head_sha&&<p>Head: {currentRecord.head_sha}</p>}
    {currentRecord.issue&&<div><h4>Prioridade: {priorityLabels[currentRecord.issue.priority]}</h4><label>Alterar prioridade <select value={currentRecord.issue.priority} disabled={busy||!["draft","open"].includes(currentRecord.state)} onChange={e=>void write("priority",undefined,e.target.value as Priority)}>{Object.entries(priorityLabels).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></label><h4>Commits vinculados (histórico)</h4>{currentRecord.issue.commit_links.length?<ul>{currentRecord.issue.commit_links.map(link=><li key={link.workspace+":"+link.commit_sha}>{link.workspace} · {link.commit_sha}</li>)}</ul>:<p>Nenhum commit vinculado.</p>}<p>Vinculação Git e fechamento exigem confirmação humana no terminal. O vínculo não certifica a resolução.</p></div>}
    <label>Nota <textarea maxLength={16000} disabled={busy} value={note} onChange={e=>setNote(e.target.value)}/></label>
    {allowedChanges(currentRecord).map(action=><button key={action} type="button" disabled={busy||(action==="comment"&&!note.trim())} onClick={()=>void write("change",action)}>{action==="reopen"&&currentRecord.kind==="issue"?"Reabrir issue":changeLabels[action]}</button>)}
    <h4>Histórico</h4>
    {history&&<>{history.items.length?<ul>{history.items.map(event=><li key={event.id}><time>{event.created_at}</time><pre>{event.event}</pre></li>)}</ul>:<p>Nenhum evento.</p>}<Pager offset={historyOffset} more={history.has_more} disabled={busy} onChange={changeHistory} label="Páginas de histórico"/></>}
   </article>}
  </>}
  {tab==="runs"&&runs&&<>
   {runs.items.length?<ul className="task-list">{runs.items.map(r=><li key={r.id}><button type="button" disabled={r.id===selected} aria-pressed={r.id===selected} onClick={()=>select(r.id)}>{stateLabels[r.state]??r.state} · {r.workspace} · {r.started_at}</button></li>)}</ul>:<p>Nenhuma execução registrada nesta página.</p>}
   <Pager offset={offset} more={runs.has_more} disabled={busy} onChange={changePage} label="Páginas de execuções"/>
   {currentRun&&detail&&detail.id===currentRun.id&&<article className="timeline-record"><h3>{detail.workspace}</h3><p>Estado: {stateLabels[detail.state]??detail.state}</p><p>Commit: {detail.commit_sha}</p><p>Duração: {detail.duration_ms??"—"} ms · Saída: {detail.exit_code??"—"}</p><h4>Manifesto registrado</h4><pre>{detail.manifest}</pre><p>{detail.log_integrity_verified?"Integridade do log verificada pelo backend (não certifica sucesso).":"Sem log verificado."}</p>{detail.log_sha256&&<p>SHA-256: {detail.log_sha256}</p>}{detail.log!==null&&<pre>{detail.log}</pre>}</article>}
  </>}
 </section>;
}
