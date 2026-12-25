import React,{useRef,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {checkEmbeddingSetting,type EmbeddingSetting} from "./knowledgeSettings";
import {checkIndexStatus,savedIndexRequest,type IndexStatus} from "./knowledgeUse";

const call=(action:string,payload:unknown={})=>invoke<unknown>("backend_advanced_memory",{action,item:"",payload});
const labels:Record<string,string>={waiting:"Aguardando",waiting_for_idle:"Aguardando recursos livres",indexing:"Indexando",yielded_to_chat:"Pausou para o chat",ok:"Último lote processado",unavailable:"Modelo ou recurso indisponível",revoked:"Autorização ou preferência revogada",failed:"Falha de indexação",paused:"Pausado"};
export function KnowledgeIndexPanel(){
 const [setting,setSetting]=useState<EmbeddingSetting|null>(null);
 const [status,setStatus]=useState<IndexStatus|null>(null);
 const [dimensions,setDimensions]=useState("");
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState("");
 const running=useRef(false);
 let canStart=false;
 try{savedIndexRequest(setting,Number(dimensions));canStart=!!status?.available&&!status.active;}catch{}
 async function run(operation:()=>Promise<void>){
  if(running.current)return;
  running.current=true;setBusy(true);setError("");
  try{await operation();}catch{setError("Operação não confirmada. Consulte novamente o estado e a preferência antes de repetir.");}
  finally{running.current=false;setBusy(false);}
 }
 async function refresh(){
  await run(async()=>{setStatus(null);setStatus(checkIndexStatus(await call("index-schedule")));});
 }
 async function read(){
  await run(async()=>{setSetting(null);setSetting(checkEmbeddingSetting(await call("embedding-preference")));});
 }
 async function start(){
  if(!canStart||running.current)return;
  const request=savedIndexRequest(setting,Number(dimensions));
  if(!window.confirm("Iniciar indexação local em segundo plano nesta sessão, usando a revisão "+request.revision+" e "+request.dimensions+" dimensões? O chat tem prioridade. A preferência não será trocada automaticamente."))return;
  await run(async()=>{
   setStatus(null);
   const result=checkIndexStatus(await call("index-schedule-start-saved",request));
   if(!result.active||result.scope!=="chunks")throw new Error("Inicialização não confirmada.");
   setStatus(result);
  });
 }
 async function pause(){
  await run(async()=>{
   setStatus(null);
   const result=checkIndexStatus(await call("index-schedule-pause"));
   if(result.active||result.report?.state!=="paused")throw new Error("Pausa não confirmada.");
   setStatus(result);
  });
 }
 const report=status?.report;
 return <article>
  <h3>Indexação semântica local</h3>
  <p>Indexação incremental de trechos com o modelo salvo, um item por lote. A autorização vale apenas na sessão do backend; o chat tem prioridade. A alteração da preferência interrompe novos lotes. Preserva outros espaços de índice. O percurso considera identificadores UUID canônicos; registros antigos com texto vazio ou fora do limite são ignorados, sem excluir a memória.</p>
  <button disabled={busy} onClick={()=>void read()}>Carregar preferência de embeddings</button>
  {setting&&<p>Revisão {setting.revision}: {setting.preference?setting.preference.provider+" / "+setting.preference.model+" · "+setting.preference.context_tokens+" tokens":"Nenhuma preferência salva."}</p>}
  <label>Dimensões do vetor (conforme o modelo) <input type="number" min={1} max={2048} value={dimensions} disabled={busy||!!status?.active} onChange={e=>setDimensions(e.target.value)}/></label>
  <button disabled={busy} onClick={()=>void refresh()}>Consultar estado / atualizar progresso</button>
  <button disabled={busy||!canStart} onClick={()=>void start()}>Iniciar indexação</button>
  <button disabled={busy||status?.active===false} onClick={()=>void pause()}>Pausar indexação</button>
  {status&&<div><p>{status.available?"Disponível":"Indisponível neste modo"} · {status.active?"Agendador ativo":"Agendador inativo"}</p>
   {report&&<p>{labels[report.state]??report.state}</p>}
   {report?.state==="ok"&&status.scope==="chunks"&&<p>Último lote: {report.processed} vetores processados, {report.reused} reutilizados, {report.completed_memories} memórias concluídas, {report.skipped_memories??0} textos inválidos ignorados. {report.done?"Fim do percurso atual; novas verificações poderão ocorrer.":"Percurso em andamento."}</p>}
   {report?.state==="ok"&&status.scope==="window"&&<p>Janela: {report.indexed} indexados de {report.eligible}; {report.remaining} restantes.</p>}
  </div>}
  <p role="status">{busy?"Consultando backend local…":""}</p><p role="alert">{error}</p>
 </article>;
}
