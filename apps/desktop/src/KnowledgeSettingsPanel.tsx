import React,{useRef,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {memoryChanged} from "./memoryChanged";
import {validId} from "./knowledgeAudit";
import {checkEmbeddingSetting,embeddingOptions,embeddingUpdate,checkEmbeddingReceipt,linkCandidate,linkUpdate,checkLinkReceipt,maxRevision,type Provider,type EmbeddingSetting,type EmbeddingOption,type LinkCandidate} from "./knowledgeSettings";

const memoryCall=(action:string,payload:unknown={})=>invoke<unknown>("backend_advanced_memory",{action,item:"",payload});
const learningCall=(action:string,item="",payload:unknown={})=>invoke<unknown>("backend_learning",{action,item,payload});

export function KnowledgeSettingsPanel(){
 const [setting,setSetting]=useState<EmbeddingSetting|null>(null);
 const [provider,setProvider]=useState<Provider>("ollama");
 const [options,setOptions]=useState<EmbeddingOption[]>([]);
 const [selected,setSelected]=useState("");
 const [context,setContext]=useState("4096");
 const [previousId,setPreviousId]=useState("");
 const [replacementId,setReplacementId]=useState("");
 const [comparison,setComparison]=useState<{previous:LinkCandidate;replacement:LinkCandidate}|null>(null);
 const [note,setNote]=useState("");
 const [busy,setBusy]=useState(false);
 const [status,setStatus]=useState("");
 const [error,setError]=useState("");
 const lock=useRef(false);
 const option=options.find(o=>o.identity===selected);
 let canSave=false,canLink=false;
 try{if(setting&&option){embeddingUpdate(setting,option,Number(context));canSave=true;}}catch{}
 try{if(comparison){linkUpdate(comparison.previous,comparison.replacement,note);canLink=true;}}catch{}
 async function run(operation:()=>Promise<void>){
  if(lock.current)return;
  lock.current=true;setBusy(true);setError("");setStatus("");
  try{await operation();}
  catch{setError("Operação não confirmada. Verifique o Guardian e o estado atual; consulte novamente antes de repetir.");}
  finally{lock.current=false;setBusy(false);}
 }
 async function readSetting(){
  await run(async()=>{
   setSetting(null);
   const result=checkEmbeddingSetting(await memoryCall("embedding-preference"));
   setSetting(result);setOptions([]);setSelected("");
   if(result.preference){setProvider(result.preference.provider);setContext(String(result.preference.context_tokens));}
  });
 }
 async function catalog(){
  await run(async()=>{
   setOptions([]);setSelected("");
   const list=embeddingOptions(await invoke<unknown>("backend_model_router",{action:"catalog",payload:{provider}}),provider);
   setOptions(list);setStatus(list.length+" perfis locais instalados e revisados para embeddings.");
  });
 }
 async function save(clear=false){
  if(!setting||lock.current||(!clear&&!canSave)||(clear&&setting.preference===null))return;
  const request=embeddingUpdate(setting,clear?null:option!,Number(context));
  if(!window.confirm(clear?"Remover a preferência de embeddings? Nenhum modelo ou índice será excluído.":"Salvar este modelo local como preferência? Nenhuma inferência será iniciada."))return;
  await run(async()=>{
   setSetting(null);
   if(!clear){
    // Recheck the exact installed/reviewed profile just before saving.
    const list=embeddingOptions(await invoke<unknown>("backend_model_router",{action:"catalog",payload:{provider}}),provider);
    const fresh=list.find(o=>o.identity===selected);
    if(!fresh||JSON.stringify(embeddingUpdate(setting,fresh,Number(context)).preference)!==JSON.stringify(request.preference))throw new Error("Perfil alterado.");
   }
   const result=checkEmbeddingReceipt(await memoryCall("embedding-preference-set",request),request);
   setSetting(result);setStatus(clear?"Preferência removida.":"Preferência salva. Nenhuma inferência iniciada.");
  });
 }
 async function compare(){
  if(!validId(previousId)||!validId(replacementId)||previousId===replacementId||lock.current)return;
  await run(async()=>{
   setComparison(null);setNote("");
   const previous=linkCandidate(await learningCall("knowledge-history",previousId),previousId);
   const replacement=linkCandidate(await learningCall("knowledge-history",replacementId),replacementId);
   linkUpdate(previous,replacement,"Pré-validação local");
   setComparison({previous,replacement});
  });
 }
 async function link(){
  if(!comparison||!canLink||lock.current)return;
  const request=linkUpdate(comparison.previous,comparison.replacement,note);
  if(!window.confirm("Registrar a substituição entre os dois registros revisados? Nenhum conteúdo será apagado, e a preferência de recuperação não mudará automaticamente."))return;
  await run(async()=>{
   setComparison(null);
   checkLinkReceipt(await learningCall("knowledge-link","",request),request);
   memoryChanged();setNote("");setStatus("Vínculo registrado. Consulte o histórico para verificar e definir a preferência separadamente.");
  });
 }
 return <article>
  <h3>Configuração de embeddings</h3>
  <p>A preferência identifica um modelo local pelo nome, digest e contexto. Não autoriza inferência nem inicia indexação.</p>
  <button disabled={busy} onClick={()=>void readSetting()}>Consultar configuração salva</button>
  {setting&&<div>
   <p>Revisão {setting.revision}: {setting.preference?setting.preference.provider+" · "+setting.preference.model+" · "+setting.preference.context_tokens+" tokens":"Nenhuma preferência"}</p>
   {setting.preference&&<small style={{overflowWrap:"anywhere"}}>SHA-256: {setting.preference.digest}</small>}
   <button disabled={busy||!setting.preference||setting.revision===maxRevision} onClick={()=>void save(true)}>Remover preferência</button>
  </div>}
  <label>Provedor local <select disabled={busy} value={provider} onChange={e=>{setProvider(e.target.value as Provider);setOptions([]);setSelected("");}}><option value="ollama">Ollama</option><option value="llamacpp">llama.cpp</option><option value="localai">LocalAI</option></select></label>
  <button disabled={busy} onClick={()=>void catalog()}>Consultar perfis de embeddings</button>
  <label>Perfil instalado e revisado <select disabled={busy} value={selected} onChange={e=>{const p=options.find(o=>o.identity===e.target.value);setSelected(e.target.value);if(p)setContext(String(Math.min(4096,p.preference.context_tokens)));}}><option value="">Selecione</option>{options.map(o=><option key={o.identity} value={o.identity}>{o.identity}</option>)}</select></label>
  <label>Contexto (tokens) <input disabled={busy||!option} type="number" min={256} max={option?.preference.context_tokens??1048576} value={context} onChange={e=>setContext(e.target.value)}/></label>
  <button disabled={busy||!canSave} onClick={()=>void save()}>Salvar preferência</button>
  <h3>Registrar substituição de conhecimento</h3>
  <p>Use os UUIDs exibidos na auditoria. Compare dois registros estruturados, aprovados, ativos e com o mesmo identificador declarado. O backend revalida os hashes e os vínculos antes do registro.</p>
  <label>UUID anterior <input maxLength={36} disabled={busy} value={previousId} onChange={e=>{setPreviousId(e.target.value);setComparison(null);setNote("");}}/></label>
  <label>UUID da substituição <input maxLength={36} disabled={busy} value={replacementId} onChange={e=>{setReplacementId(e.target.value);setComparison(null);setNote("");}}/></label>
  <button disabled={busy||!validId(previousId)||!validId(replacementId)||previousId===replacementId} onClick={()=>void compare()}>Comparar registros</button>
  {comparison&&<div>
   {([["Anterior",comparison.previous],["Substituição",comparison.replacement]] as const).map(([label,c])=><section key={c.history.record.id}><h4>{label}</h4><p>Identificador declarado: {c.reportedId}</p><small style={{overflowWrap:"anywhere"}}>{c.history.record.source}</small><pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere",maxHeight:"24rem",overflowY:"auto"}}>{c.history.record.content}</pre><small style={{overflowWrap:"anywhere"}}>SHA-256: {c.history.record.digest}</small></section>)}
   <label>Justificativa <textarea maxLength={2000} disabled={busy} value={note} onChange={e=>setNote(e.target.value)}/></label>
   <button disabled={busy||!canLink} onClick={()=>void link()}>Confirmar vínculo</button>
  </div>}
  <p role="status">{busy?"Consultando backend local…":status}</p><p role="alert">{error}</p>
 </article>;
}
