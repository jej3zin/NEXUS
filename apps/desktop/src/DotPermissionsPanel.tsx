import {useState,useRef} from "react";
import {invoke} from "@tauri-apps/api/core";
import {dotPermissionsArgs,dotRevokeArgs,parseDotPermissions,type DotPermission} from "./dotHandoff";

export function DotPermissionsPanel(){
 const [rows,setRows]=useState<DotPermission[]|null>(null),[error,setError]=useState(""),[busy,setBusy]=useState(false);
 const lock=useRef(false);
 async function refresh(id?:string){
  if(lock.current)return;
  if(id&&!window.confirm("Revogar este encaminhamento recorrente, inclusive tarefas ainda em andamento?"))return;
  lock.current=true;setBusy(true);setError("");setRows(null);
  try{
   if(id){
    const result=await invoke<{revoked:boolean}>("backend_agents",dotRevokeArgs(id));
    if(result.revoked!==true)throw Error("Revocation unconfirmed");
   }
   setRows(parseDotPermissions(await invoke("backend_agents",dotPermissionsArgs)));
  }catch{setError("Não foi possível confirmar as autorizações. Atualize a lista; use STOP para bloqueio imediato.");}
  finally{lock.current=false;setBusy(false);}
 }
 return <details><summary>Autorizações recorrentes de Dots</summary>
  <p>Objetivo identificado pelo SHA-256, especialista e modelo exatos. Sem Skills. STOP invalida todas; apenas autorizações persistentes no modo gerenciado sobrevivem ao reinício normal.</p>
  <button type="button" disabled={busy} onClick={()=>void refresh()}>Consultar autorizações</button>
  {error&&<p role="alert">{error}</p>}
  {rows?.length===0&&<p>Nenhuma autorização ativa na consulta.</p>}
  {rows?.map(row=><article key={row.id}>
   <p>{row.persistent?"Persistente":"Sessão"} · {row.agent} · <code>{row.model}</code></p>
   <p>Objetivo SHA-256: <code>{row.goal_sha256}</code></p>
   <button type="button" disabled={busy} onClick={()=>void refresh(row.id)}>Revogar autorização</button>
  </article>)}
 </details>;
}
