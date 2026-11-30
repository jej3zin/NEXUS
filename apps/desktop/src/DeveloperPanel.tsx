import {useState} from "react";
import {invoke} from "@tauri-apps/api/core";
type RecordItem={id:string;kind:string;title:string;body:string;state:string};
export function DeveloperPanel(){
 const [kind,setKind]=useState("issue");
 const [title,setTitle]=useState("");
 const [body,setBody]=useState("");
 const [workspace,setWorkspace]=useState("");
 const [task,setTask]=useState("git-status");
 const [runId,setRunId]=useState("");
 const [records,setRecords]=useState<RecordItem[]>([]);
 const [output,setOutput]=useState("");
 const [busy,setBusy]=useState(false);
 async function action(name:string,payload:object={}){
  setBusy(true);setOutput("");
  try{
   if(name==="list")setRecords(await invoke<RecordItem[]>("backend_developer",{action:name,payload}));
   else{
    const result=await invoke("backend_developer",{action:name,payload});
    setOutput(JSON.stringify(result,null,2));
    if(name==="create"||name==="change")setRecords(await invoke<RecordItem[]>("backend_developer",{action:"list",payload:{}}));
   }
  }catch{setOutput("Operação negada ou indisponível.");}finally{setBusy(false);}
 }
 return <section><h2>NEXUS Developer — Programação local</h2><p>GitHub não é necessário. Execuções exigem confirmação. Aprovação de revisão e Git de escrita: controlador local no terminal.</p>
 <label>Registro <select value={kind} onChange={e=>setKind(e.target.value)}><option value="issue">Issue</option><option value="review">Revisão</option><option value="release">Release</option></select></label>
 <label>Título <input maxLength={200} value={title} onChange={e=>setTitle(e.target.value)}/></label>
 <label>Descrição <textarea maxLength={16000} value={body} onChange={e=>setBody(e.target.value)}/></label>
 <button disabled={busy||!title.trim()} onClick={()=>void action("create",{kind,title,body})}>Criar registro</button>
 <button disabled={busy} onClick={()=>void action("list")}>Atualizar registros</button>
 <button disabled={busy} onClick={()=>void action("export")}>Exibir backup JSON</button>
 {records.map(r=><article key={r.id}><strong>{r.kind}: {r.title}</strong><p>{r.state} — {r.body}</p><button disabled={busy} onClick={()=>void action("history",{key:r.id})}>Histórico</button>{r.state==="draft"&&<button disabled={busy} onClick={()=>void action("change",{key:r.id,action:"open"})}>Abrir</button>}{r.kind==="issue"&&r.state==="open"&&<button disabled={busy} onClick={()=>{if(window.confirm("Fechar issue?"))void action("change",{key:r.id,action:"close",confirmed:true});}}>Fechar</button>}<button disabled={busy} onClick={()=>{const note=window.prompt("Comentário");if(note?.trim())void action("change",{key:r.id,action:"comment",note});}}>Comentar</button></article>)}
 <label>Workspace <input value={workspace} onChange={e=>setWorkspace(e.target.value)}/></label>
 <label>Tarefa <select value={task} onChange={e=>setTask(e.target.value)}>{["git-status","git-branches","git-log","git-diff","python-tests"].map(t=><option key={t}>{t}</option>)}</select></label>
 <button disabled={busy||!workspace.trim()} onClick={()=>{if(window.confirm("Autorizar execução local isolada?"))void action("execute",{workspace,task,confirmed:true});}}>Executar</button>
 <p>Testes registrados exigem checkout limpo e guardam o log localmente. O código de saída não comprova cobertura ou quantidade de testes.</p>
 <button disabled={busy} onClick={()=>void action("runs")}>Histórico de testes</button>
 <label>ID da execução <input maxLength={36} value={runId} onChange={e=>setRunId(e.target.value)}/></label>
 <button disabled={busy||runId.length!==36} onClick={()=>void action("run-detail",{key:runId})}>Consultar log</button>
 <pre role="status">{output}</pre></section>;
}
