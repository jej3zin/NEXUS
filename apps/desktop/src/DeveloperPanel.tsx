import {useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {ConflictEditor} from "./ConflictEditor";
type RecordItem={id:string;kind:string;title:string;body:string;state:string};
export function DeveloperPanel(){
 const [kind,setKind]=useState("issue");
 const [title,setTitle]=useState("");
 const [body,setBody]=useState("");
 const [workspace,setWorkspace]=useState("");
 const [task,setTask]=useState("git-status");
 const [runId,setRunId]=useState("");
 const [baseSha,setBaseSha]=useState("");
 const [headSha,setHeadSha]=useState("");
 const validSha=(value:string)=>/^[0-9a-f]{40}$/.test(value);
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
    if(name==="create"||name==="change"||name==="native-review")setRecords(await invoke<RecordItem[]>("backend_developer",{action:"list",payload:{}}));
   }
  }catch{setOutput("Operação negada ou indisponível.");}finally{setBusy(false);}
 }
 return <section><h2>NEXUS Developer — Programação local</h2><p>GitHub não é necessário. Execuções exigem confirmação. Revisões podem ser aprovadas em diálogo nativo; alterações Git continuam no controlador local.</p>
 <label>Registro <select value={kind} onChange={e=>setKind(e.target.value)}><option value="issue">Issue</option><option value="review">Revisão</option><option value="release">Release</option></select></label>
 <label>Título <input maxLength={200} value={title} onChange={e=>setTitle(e.target.value)}/></label>
 <label>Descrição <textarea maxLength={16000} value={body} onChange={e=>setBody(e.target.value)}/></label>
 <button disabled={busy||!title.trim()} onClick={()=>void action("create",{kind,title,body})}>Criar registro</button>
 <button disabled={busy} onClick={()=>void action("list")}>Atualizar registros</button>
 <button disabled={busy} onClick={()=>void action("export")}>Exibir backup JSON</button>
 {records.map(r=><article key={r.id}><strong>{r.kind}: {r.title}</strong><p>{r.state} — {r.body}</p><button disabled={busy} onClick={()=>void action("history",{key:r.id})}>Histórico</button>{r.state==="draft"&&<button disabled={busy} onClick={()=>void action("change",{key:r.id,action:"open"})}>Abrir</button>}{r.kind==="issue"&&r.state==="open"&&<button disabled={busy} onClick={()=>{if(window.confirm("Fechar issue?"))void action("change",{key:r.id,action:"close",confirmed:true});}}>Fechar</button>}<button disabled={busy} onClick={()=>{const note=window.prompt("Comentário");if(note?.trim())void action("change",{key:r.id,action:"comment",note});}}>Comentar</button></article>)}
 <label>Workspace <input value={workspace} onChange={e=>setWorkspace(e.target.value)}/></label>
 <label>Tarefa <select value={task} onChange={e=>setTask(e.target.value)}>{["git-status","git-branches","git-log","git-diff","python-tests"].map(t=><option key={t}>{t}</option>)}</select></label>
 <button disabled={busy||!workspace.trim()} onClick={()=>{if(task==="python-tests"||window.confirm("Autorizar consulta local isolada?"))void action("execute",{workspace,task,confirmed:true});}}>Executar</button>
 <fieldset><legend>Revisão humana nativa</legend>
 <p>Informe os commits exatos. Uma janela do sistema mostrará as diferenças e solicitará confirmação. Não realiza merge.</p>
 <label>Commit base <input value={baseSha} maxLength={40} onChange={e=>setBaseSha(e.target.value)}/></label>
 <label>Commit candidato <input value={headSha} maxLength={40} onChange={e=>setHeadSha(e.target.value)}/></label>
 <button disabled={busy||!/^[a-zA-Z0-9_-]{1,64}$/.test(workspace)||!validSha(baseSha)||!validSha(headSha)||baseSha===headSha} onClick={()=>void action("native-review",{workspace,base_sha:baseSha,head_sha:headSha})}>Solicitar revisão nativa</button>
 </fieldset>
 <ConflictEditor key={workspace} workspace={workspace} disabled={busy}/>
 <p>Testes Python exigem confirmação nativa e checkout limpo. Sem contagem positiva de testes, a execução não é marcada como aprovada. Logs não constituem atestado independente de cobertura.</p>
 <button disabled={busy} onClick={()=>void action("runs")}>Histórico de testes</button>
 <label>ID da execução <input maxLength={36} value={runId} onChange={e=>setRunId(e.target.value)}/></label>
 <button disabled={busy||runId.length!==36} onClick={()=>void action("run-detail",{key:runId})}>Consultar log</button>
 <pre role="status">{output}</pre></section>;
}
