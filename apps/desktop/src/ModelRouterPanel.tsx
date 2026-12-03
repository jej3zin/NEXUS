import {useState} from "react";
import {invoke} from "@tauri-apps/api/core";
type Installed={name:string;digest:string;size_bytes:number;quantization_reported:string;family_reported:string};
type Profile={name:string;digest:string;tasks:string[];context_tokens:number;quantization:string;device:string;ram_mib:number;vram_mib:number;quality:number;latency:number};
type Catalog={installed:Installed[];profiles:{identity:string;profile:Profile;revision:number}[];revisions:Record<string,number>};
const tasks=["chat","planning","coding","reasoning","embedding","vision"];
export type ChatRoute={provider?:string;model:string;digest:string;context_tokens:number;task:string;preference:string};
export function ModelRouterPanel({onApply}:{onApply:(route:ChatRoute)=>void}){
 const [recommendation,setRecommendation]=useState<ChatRoute|null>(null);
 const [catalog,setCatalog]=useState<Catalog|null>(null);
 const [provider,setProvider]=useState("ollama");
 const [prompt,setPrompt]=useState("");
 const [attempts,setAttempts]=useState("1");
 const [selected,setSelected]=useState("");
 const [draft,setDraft]=useState("");
 const [revision,setRevision]=useState(0);
 const [task,setTask]=useState("chat");
 const [context,setContext]=useState("2048");
 const [preference,setPreference]=useState("balanced");
 const [output,setOutput]=useState("");
 const [status,setStatus]=useState("");
 const [busy,setBusy]=useState(false);
 async function call<T>(action:string,payload:Record<string,unknown>={}){
  return invoke<T>("backend_model_router",{action,payload:{...payload,provider}});
 }
 function choose(id:string,data=catalog){
  setSelected(id);setOutput("");
  const installed=data?.installed.find(m=>m.name+"@"+m.digest===id);
  const saved=data?.profiles.find(m=>m.identity===id);
  setRevision(saved?.revision??data?.revisions[id]??0);
  if(saved)setDraft(JSON.stringify(saved.profile,null,2));
  else if(installed)setDraft(JSON.stringify({name:installed.name,digest:installed.digest,tasks:[],context_tokens:2048,quantization:installed.quantization_reported,device:"cpu",ram_mib:0,vram_mib:0,quality:0,latency:0},null,2));
  else setDraft("");
 }
 async function refresh(){
  const data=await call<Catalog>("catalog");
  setCatalog(data);choose(selected,data);
 }
 async function act(action:string){
  if(busy)return;
  if(["save","remove"].includes(action)&&!window.confirm(action==="save"?"Confirmar capacidades e estimativas revisadas? Elas não são medições nem garantias contra falta de memória.":"Remover somente o perfil? O modelo e os dados locais permanecem."))return;
  if(["generate","embed"].includes(action)&&!window.confirm("Executar inferência local com os perfis revisados? Nenhum modelo será instalado."))return;
  setBusy(true);setStatus("");setOutput("");setRecommendation(null);
  try{
   if(action==="catalog")await refresh();
   else if(action==="save"){
    const profile=JSON.parse(draft) as Profile;
    if(profile.name+"@"+profile.digest!==selected)throw Error();
    await call("save",{profile,expected_revision:revision,confirmed:true});await refresh();
   }else if(action==="remove"){
    const saved=catalog?.profiles.find(m=>m.identity===selected);
    if(!saved)throw Error();
    await call("remove",{name:saved.profile.name,digest:saved.profile.digest,expected_revision:revision,confirmed:true});await refresh();
   }else if(action==="generate"){
    setOutput(JSON.stringify(await call("generate",{prompt,task,context_tokens:Number(context),output_tokens:Math.min(256,Number(context)-1),preference,max_attempts:Number(attempts),confirmed:true}),null,2));
   }else if(action==="embed"){
    const saved=catalog?.profiles.find(m=>m.identity===selected);
    if(!saved)throw Error();
    setOutput(JSON.stringify(await call("embed",{name:saved.profile.name,digest:saved.profile.digest,text:prompt,context_tokens:Number(context),confirmed:true}),null,2));
   }else{
    const result=await call<{selected:{profile:Profile}|null;context_tokens:number;task:string;preference:string}>("preview",{task,context_tokens:Number(context),preference});
    setOutput(JSON.stringify(result,null,2));
    if(result.selected)setRecommendation({provider,model:result.selected.profile.name,digest:result.selected.profile.digest,context_tokens:result.context_tokens,task:result.task,preference:result.preference});
   }
   setStatus("Operação concluída.");
  }catch{setStatus("Catálogo indisponível, perfil inválido, permissão negada ou versão desatualizada. Atualize e revise os dados.");}
  finally{setBusy(false);}
 }
 return <section><h2>Roteador de modelos locais</h2>
 <p>Seleção baseada em perfis revisados e recursos disponíveis. Inferência somente mediante confirmação. Modelos nunca são instalados pelo painel. Qualidade e velocidade são estimativas ordinais fornecidas pelo usuário.</p>
 <label>Provedor local <select disabled={busy} value={provider} onChange={e=>{setProvider(e.target.value);setCatalog(null);setSelected("");setDraft("");setRevision(0);setOutput("");setRecommendation(null);setStatus("");}}><option value="ollama">Ollama</option><option value="llamacpp">llama.cpp</option><option value="localai">LocalAI</option></select></label>
 {provider!=="ollama"&&<p>Requer servidor local e manifesto privado de identidades. Contexto efetivo depende do servidor. Chat alternativo entrega a resposta ao concluir.</p>}
 <button disabled={busy} onClick={()=>act("catalog")}>Atualizar catálogo</button>
 <label>Modelo instalado ou perfil anterior <select disabled={busy} value={selected} onChange={e=>choose(e.target.value)}><option value="">Selecione</option>{Array.from(new Set([...(catalog?.installed.map(x=>x.name+"@"+x.digest)??[]),...(catalog?.profiles.map(x=>x.identity)??[])])).map(x=><option key={x} value={x}>{x}</option>)}</select></label>
 {selected&&<article><p>Revisão: {revision}</p><p>Preencha capacidades, contexto, quantização e estimativas de RAM/VRAM em MiB. Qualidade e velocidade: 0 a 5; 5 é melhor. CPU exige VRAM 0. Estimativas iniciais vazias/inválidas precisam ser preenchidas.</p>
 <textarea aria-label="Perfil JSON" maxLength={8000} disabled={busy} value={draft} onChange={e=>setDraft(e.target.value)}/>
 <button disabled={busy||!draft.trim()} onClick={()=>act("save")}>Salvar perfil revisado</button>
 <button disabled={busy||!catalog?.profiles.some(x=>x.identity===selected)} onClick={()=>act("remove")}>Remover perfil</button></article>}
 <h3>Prévia de seleção</h3>
 <label>Tarefa <select disabled={busy} value={task} onChange={e=>{setTask(e.target.value);setRecommendation(null);}}>{tasks.map(t=><option key={t}>{t}</option>)}</select></label>
 <label>Contexto necessário (tokens estimados) <input type="number" min="1" max="1048576" disabled={busy} value={context} onChange={e=>{setContext(e.target.value);setRecommendation(null);}}/></label>
 <label>Preferência <select disabled={busy} value={preference} onChange={e=>{setPreference(e.target.value);setRecommendation(null);}}><option value="balanced">Equilíbrio</option><option value="quality">Qualidade</option><option value="speed">Velocidade</option></select></label>
 <button disabled={busy||!Number.isInteger(Number(context))||Number(context)<1||Number(context)>1048576} onClick={()=>act("preview")}>Avaliar seleção</button>
 {recommendation&&["chat","planning","coding","reasoning"].includes(recommendation.task)&&<button disabled={busy} onClick={()=>{if(window.confirm(`Aplicar ${recommendation.provider??"ollama"} / ${recommendation.model}, ${recommendation.context_tokens} tokens ao próximo chat?`))onApply(recommendation);}}>Aplicar recomendação ao chat</button>}
 <h3>Executar e medir inferência local</h3>
 <label>Texto <textarea maxLength={16000} value={prompt} disabled={busy} onChange={e=>setPrompt(e.target.value)}/></label>
 <label>Tentativas máximas <select disabled={busy} value={attempts} onChange={e=>setAttempts(e.target.value)}><option value="1">1 — sem fallback</option><option value="2">2</option><option value="3">3</option></select></label>
 <button disabled={busy||!prompt.trim()||!["chat","planning","coding","reasoning"].includes(task)||!Number.isInteger(Number(context))||Number(context)<256||Number(context)>1048576} onClick={()=>act("generate")}>Gerar resposta local</button>
 <button disabled={busy||!prompt.trim()||!catalog?.profiles.some(x=>x.identity===selected&&x.profile.tasks.includes("embedding"))||!Number.isInteger(Number(context))||Number(context)<256||Number(context)>1048576} onClick={()=>act("embed")}>Gerar embedding no espaço selecionado</button>
 <p role="status">{status}</p>{output&&<pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{output}</pre>}
 </section>;
}
