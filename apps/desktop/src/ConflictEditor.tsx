import {useState} from "react";
import {invoke} from "@tauri-apps/api/core";

type Snapshot={workspace:string;path:string;head:string;other:string;identity:string;base:string;ours:string;theirs:string};

export function ConflictEditor({workspace,disabled}:{workspace:string;disabled:boolean}){
 const [path,setPath]=useState("");
 const [snapshot,setSnapshot]=useState<Snapshot|null>(null);
 const [resolution,setResolution]=useState("");
 const [busy,setBusy]=useState(false);
 const [status,setStatus]=useState("");
 const valid=/^[a-zA-Z0-9_-]{1,64}$/.test(workspace);
 const size=new TextEncoder().encode(resolution).length;
 async function load(){
  setBusy(true);setStatus("");setSnapshot(null);setResolution("");
  try{
   const result=await invoke<Snapshot>("backend_developer",{action:"conflict-inspect",payload:{workspace,path}});
   setSnapshot(result);setResolution(result.ours);
  }catch{setStatus("Conflito não encontrado, incompatível ou indisponível.");}
  finally{setBusy(false);}
 }
 async function stage(){
  if(!snapshot)return;
  setBusy(true);setStatus("");
  try{
   await invoke("backend_developer",{action:"conflict-resolve",payload:{workspace:snapshot.workspace,path:snapshot.path,identity:snapshot.identity,resolution}});
   setSnapshot(null);setResolution("");setStatus("Resolução preparada somente no índice Git. Confira a árvore de trabalho antes de continuar.");
  }catch{setStatus("Operação negada ou interrompida. Recarregue e confira o índice antes de tentar novamente.");setSnapshot(null);}
  finally{setBusy(false);}
 }
 return <fieldset disabled={disabled||busy}><legend>Editor de conflitos Git</legend>
 <p>Para um merge local já iniciado, abra um arquivo com três versões de texto. A confirmação nativa é obrigatória para preparar a resolução no índice; nenhum merge ou commit é automático.</p>
 <label>Caminho do arquivo <input maxLength={512} value={path} onChange={e=>{setPath(e.target.value);setSnapshot(null);setResolution("");}}/></label>
 <button disabled={!valid||!path.trim()} onClick={()=>void load()}>Carregar versões</button>
 {snapshot&&<><p>HEAD: <code>{snapshot.head}</code> — outro: <code>{snapshot.other}</code></p>
 <div style={{display:"grid",gridTemplateColumns:"repeat(auto-fit,minmax(200px,1fr))",gap:8}}>
 {([["Base",snapshot.base],["Nossa versão",snapshot.ours],["Outra versão",snapshot.theirs]] as const).map(([label,value])=><label key={label}>{label}<textarea readOnly rows={10} value={value}/></label>)}
 </div>
 <button onClick={()=>setResolution(snapshot.ours)}>Usar nossa versão como rascunho</button>
 <button onClick={()=>setResolution(snapshot.theirs)}>Usar outra versão como rascunho</button>
 <label>Resolução editável <textarea rows={14} value={resolution} onChange={e=>setResolution(e.target.value)}/></label>
 <p>{size}/16384 bytes</p>
 <button disabled={size>16384} onClick={()=>void stage()}>Revisar e preparar resolução</button></>}
 <p role="status">{status}</p></fieldset>;
}
