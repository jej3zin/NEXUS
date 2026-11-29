import {LocalDictation} from "./LocalDictation";
import {VoicePreviewPanel} from "./VoicePreviewPanel";
import {ArrowUp, Sparkles} from "lucide-react";
import React, {useEffect, useRef, useState} from "react";
import {invoke, Channel} from "@tauri-apps/api/core";
import {reactions, setReaction, type ChatTurn, type MessageSide} from "./chatReactions";
import type {ChatRoute} from "./ModelRouterPanel";
const STYLE_KEY = "nexus.chat.style.v1";
type ChatStyle = "standard" | "concise" | "step_by_step";

function readStyle(): ChatStyle {
 try {
  const stored = window.localStorage.getItem(STYLE_KEY);
  if (stored === "concise" || stored === "step_by_step") return stored;
 } catch {
  // Storage may be unavailable in the current webview.
 }
 return "standard";
}

const MOTION_KEY = "nexus.chat.motion.v1";
const messageSides: MessageSide[] = ["user", "assistant"];

function readMotion(): boolean {
 try { return window.localStorage.getItem(MOTION_KEY) !== "off"; }
 catch { return true; }
}
type MemoryExcerpt = {id: string; text: string};
type Chunk = {content?: string; done?: boolean; error?: string; reason?: string; effective_context?: number; memory_excerpts?: MemoryExcerpt[]};
export function ChatPanel({model,setModel,routing,clearRouting}:{model:string;setModel:React.Dispatch<React.SetStateAction<string>>;routing:ChatRoute|null;clearRouting:()=>void}){
 const [style,setStyle]=useState<ChatStyle>(readStyle);
 const [models,setModels]=useState<string[]>([]);
 const [message,setMessage]=useState("");
 const [answer,setAnswer]=useState("");
 const [history,setHistory]=useState<ChatTurn[]>([]);
 const nextTurnId=useRef(0);
 const [motion,setMotion]=useState(readMotion);
 const [useMemory,setUseMemory]=useState(false);
 const [memoryQuery,setMemoryQuery]=useState("");
 const [excerpts,setExcerpts]=useState<MemoryExcerpt[]>([]);
 const [error,setError]=useState("");
 const [generating,setGenerating]=useState(false);
 const [dictating,setDictating]=useState(false);
 const [nativeVoice,setNativeVoice]=useState({dictation:false,synthesis:false});
 useEffect(() => {
  let active = true;
  invoke<{dictation:boolean;synthesis:boolean}>("voice_capabilities")
   .then(capabilities => { if (active && capabilities) setNativeVoice(capabilities); })
   .catch(() => {});
  return () => { active = false; };
 }, []);
 const [loading,setLoading]=useState(false);
 const [contextStatus,setContextStatus]=useState("");
 function changeStyle(next: ChatStyle){
  setStyle(next);
  try {
   if (next === "standard") window.localStorage.removeItem(STYLE_KEY);
   else window.localStorage.setItem(STYLE_KEY, next);
  } catch {
   // Changing style still works for this session.
  }
 }
 function changeMotion(enabled: boolean){
  setMotion(enabled);
  try {
   if (enabled) window.localStorage.removeItem(MOTION_KEY);
   else window.localStorage.setItem(MOTION_KEY, "off");
  } catch {
   // The choice still applies in this session.
  }
 }
 async function refresh(){
  setLoading(true);setError("");
  try {
   const result=await invoke<{models:string[]}>("backend_models");
   if(!Array.isArray(result.models)||!result.models.every(m=>typeof m==="string")) throw Error();
   setModels(result.models);if(!routing)setModel(old=>result.models.includes(old)?old:result.models[0]??"");
  } catch {setError("Ollama ou backend indisponível.");setModels([]);if(!routing)setModel("");}
  finally {setLoading(false);}
 }
 async function send(){
  if(generating||dictating||!model||!message.trim()||(useMemory&&!memoryQuery.trim()))return;
  const user=message;
  if(routing&&routing.model!==model){setError("Modelo divergente da recomendação. Revise a seleção.");return;}
  const selectedRoute=routing;
  if(selectedRoute)clearRouting();
  setContextStatus(selectedRoute?`Modelo ${model}; contexto solicitado ${selectedRoute.context_tokens}; efetivo não informado.`:"");
  setMessage("");setGenerating(true);setAnswer("");setError("");setExcerpts([]);
  let reply="";
  const channel=new Channel<Chunk>();
  channel.onmessage=chunk=>{
   if(chunk.effective_context)setContextStatus(`Modelo ${model}; contexto efetivo ${chunk.effective_context} tokens.`);
   if(chunk.memory_excerpts)setExcerpts(chunk.memory_excerpts);
   if(chunk.reason==="guardian_stop")setError("Geração interrompida pelo Guardian.");
   else if(chunk.reason==="context_mismatch")setError("O provedor informou contexto diferente do solicitado.");
   else if(chunk.error)setError("Falha na geração local.");
   if(chunk.error)setMessage(user);
   if(typeof chunk.content==="string"){
    reply+=chunk.content;
    setAnswer(reply);
   }
   if(chunk.done&&!chunk.error&&reply.trim()){
    const id=++nextTurnId.current;
    setHistory(previous=>[...previous,{id,user,assistant:reply}].slice(-3));
    setAnswer("");
   }
  };
  try {
   await invoke("backend_chat",{
    model,message:user,onChunk:channel,style,
    history:history.map(turn=>({user:turn.user.slice(-1000),assistant:turn.assistant.slice(-1000)})),
    memoryQuery:useMemory?memoryQuery.trim():null,
    routing:selectedRoute?{digest:selectedRoute.digest,context_tokens:selectedRoute.context_tokens,task:selectedRoute.task,preference:selectedRoute.preference}:null,
   });
  } catch (e) {setMessage(user);setError(String(e).includes("HTTP 409")?"Recomendação indisponível ou recursos alterados. Reavalie o roteador.":"Geração interrompida ou indisponível.");}
  finally {setGenerating(false);}
 }
 function clearChat(){
  setHistory([]);setExcerpts([]);setMessage("");setAnswer("");setError("");setMemoryQuery("");
 }
 return <section className={motion ? "chat-dock chat-motion" : "chat-dock"} aria-label="Chat local">
 <div className="chat-context"><Sparkles size={14} aria-hidden="true"/><span>CONVERSAR COM O NEXUS</span></div>
 <details className="chat-settings"><summary>Configurações do chat</summary>
 <div className="chat-settings-fields"><label><input type="checkbox" checked={motion} onChange={e=>changeMotion(e.target.checked)}/> Animações do chat</label><button disabled={loading||generating} onClick={refresh}>Buscar modelos</button><label>Modelo <select value={model} disabled={generating||loading} onChange={e=>{clearRouting();setModel(e.target.value);}}><option value="" disabled>Selecione um modelo</option>{Array.from(new Set([...models,...(model?[model]:[])])).map(m=><option key={m} value={m}>{m}</option>)}</select></label>{routing&&<p>Recomendação: {routing.model} · {routing.context_tokens} tokens solicitados (contexto efetivo não confirmado). <button disabled={generating} onClick={clearRouting}>Voltar à seleção manual</button></p>}<label>Estilo de resposta <select aria-label="Estilo de resposta" value={style} disabled={generating} onChange={e=>changeStyle(e.target.value as ChatStyle)}><option value="standard">Padrão (personalização desativada)</option><option value="concise">Resumido</option><option value="step_by_step">Passo a passo</option></select></label><button disabled={generating || dictating} onClick={clearChat}>Nova conversa</button><p>Contexto da sessão: até três turnos anteriores, com até 1.000 caracteres por mensagem.</p><label><input type="checkbox" checked={useMemory} disabled={generating} onChange={e=>setUseMemory(e.target.checked)}/>Buscar memória local para a próxima resposta</label>{useMemory&&<label>Buscar trechos de memória <input value={memoryQuery} maxLength={500} disabled={generating} onChange={e=>setMemoryQuery(e.target.value)}/></label>}</div></details>
 {(history.length > 0 || generating || answer) && <div className="chat-transcript" aria-label="Conversa">
 {history.map((turn,index)=><article key={turn.id} className="chat-turn">
 {messageSides.map(side=>{
  const author=side==="user"?"Você":"NEXUS";
  return <div key={side} className={`chat-message ${side}`}>
   <span>{author}</span><p>{turn[side]}</p>
   <label> Sua reação
    <select aria-label={`Sua reação à mensagem de ${author}, turno ${index+1}`} value={turn.reactions?.[side]??""} onChange={event=>{
     const selected=reactions.find(item=>item.emoji===event.target.value);
     setHistory(previous=>setReaction(previous,turn.id,side,selected?.emoji));
    }}>
     <option value="">Sem reação</option>
     {reactions.map(item=><option key={item.emoji} value={item.emoji}>{item.emoji} {item.label}</option>)}
    </select>
   </label>
   {turn.reactions?.[side]&&<span key={turn.reactions[side]} className="chat-reaction" aria-hidden="true"> {turn.reactions[side]}</span>}
  </div>;
 })}
 </article>)}
 {(generating || answer) && <div className="chat-message assistant" role="status"><span>NEXUS</span><p>{answer || "NEXUS está respondendo…"}</p></div>}
 </div>}
 {excerpts.length > 0 && <details><summary>Trechos usados na última resposta ({excerpts.length})</summary><ul>{excerpts.map(item=><li key={item.id}>{item.text}</li>)}</ul></details>}
 {contextStatus && <p role="status">{contextStatus}</p>}
 {error && <p className="chat-error" role="alert">{error}</p>}
 <details className="chat-settings"><summary>Prévia de voz</summary>
   <VoicePreviewPanel reply={history.at(-1)?.assistant} replyId={history.at(-1)?.id} nativeAvailable={nativeVoice.synthesis} disabled={dictating}/>
 </details>
 <form className="chat-input-wrap" onSubmit={event => { event.preventDefault(); void send(); }}>
   <textarea aria-label="Mensagem para o NEXUS" placeholder="Escreva uma mensagem..." rows={1}
     value={message} maxLength={16000} disabled={generating} onChange={event => setMessage(event.target.value)}/>
 <LocalDictation nativeAvailable={nativeVoice.dictation} disabled={generating} recording={dictating} setRecording={setDictating}
   onTranscript={text=>setMessage(previous=>[previous,text].filter(Boolean).join("\n").slice(0,16000))}/>
   <button type="submit" className="send-button" aria-label="Enviar mensagem"
     disabled={generating || dictating || !model || !message.trim() || (useMemory && !memoryQuery.trim())}>
     <ArrowUp size={17} aria-hidden="true"/>
   </button>
 </form>
 </section>;
}
