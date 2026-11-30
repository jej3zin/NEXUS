import {encodeAttachment, type Attachment} from "./attachment";
import {LocalDictation} from "./LocalDictation";
import {VoicePreviewPanel} from "./VoicePreviewPanel";
import {ArrowUp, Paperclip, Sparkles} from "lucide-react";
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
export function ChatPanel({attachment,setAttachment,attachmentError,onAttachFile,model,setModel,routing,clearRouting,onActivityChange,showTranscript=true}:{showTranscript?:boolean;onActivityChange?:(state:{thinking:boolean;listening:boolean;conversation:boolean})=>void;attachment:Attachment|null;setAttachment:React.Dispatch<React.SetStateAction<Attachment|null>>;attachmentError:string;onAttachFile:(file:File)=>void;model:string;setModel:React.Dispatch<React.SetStateAction<string>>;routing:ChatRoute|null;clearRouting:()=>void}){
 const [style,setStyle]=useState<ChatStyle>(readStyle);
 const [models,setModels]=useState<string[]>([]);
 const [modelStatus,setModelStatus]=useState("");
 const [message,setMessage]=useState(()=>{try{return (localStorage.getItem("nexus.chat.draft.v1")??"").slice(0,16000);}catch{return "";}});
 useEffect(()=>{try{localStorage.setItem("nexus.chat.draft.v1",message);}catch{/* session-only */}},[message]);
 const [answer,setAnswer]=useState("");
 const [history,setHistory]=useState<ChatTurn[]>([]);
 const nextTurnId=useRef(0);
 const fileInput=useRef<HTMLInputElement>(null);
 const textareaRef=useRef<HTMLTextAreaElement>(null);
 useEffect(()=>{const el=textareaRef.current;if(el){el.style.height="auto";el.style.height=Math.min(el.scrollHeight,180)+"px";}},[message]);
 const [motion,setMotion]=useState(readMotion);
 const [useMemory,setUseMemory]=useState(false);
 const [memoryQuery,setMemoryQuery]=useState("");
 const [excerpts,setExcerpts]=useState<MemoryExcerpt[]>([]);
 const [error,setError]=useState("");
 const [generating,setGenerating]=useState(false);
 const [dictating,setDictating]=useState(false);
 useEffect(()=>{onActivityChange?.({thinking:generating,listening:dictating,conversation:history.length>0||generating||!!answer});},[onActivityChange,generating,dictating,history.length,answer]);
 const [nativeVoice,setNativeVoice]=useState<{dictation:boolean;synthesis:boolean;dictationMissing?:string[];microphones?:{id:string;label:string}[]}>({dictation:false,synthesis:false});
 const [voiceCheck,setVoiceCheck]=useState<"checking" | "ready" | "error">("checking");
 const voiceCheckInFlight=useRef(false);
 async function checkVoice(){
  if(voiceCheckInFlight.current)return;
  voiceCheckInFlight.current=true;
  setVoiceCheck("checking");
  try {
   const capabilities=await invoke<typeof nativeVoice>("voice_capabilities");
   if(typeof capabilities?.dictation!=="boolean" || typeof capabilities.synthesis!=="boolean")throw Error();
   setNativeVoice(capabilities);
   setVoiceCheck("ready");
  } catch {
   setVoiceCheck("error");
  } finally {
   voiceCheckInFlight.current=false;
  }
 }
 useEffect(() => { void checkVoice(); }, []);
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
 async function refresh(initial = false){
  setLoading(true);setModelStatus("");
  try {
   const result=await invoke<{models:string[]}>("backend_models");
   if(!Array.isArray(result.models)||!result.models.every(m=>typeof m==="string")) throw Error();
   setModels(result.models);if(!routing)setModel(old=>old && (initial || result.models.includes(old)) ? old : result.models[0] ?? "");
   if(!result.models.length)setModelStatus("Nenhum modelo instalado no Ollama.");
  } catch {setModelStatus("Ollama ou backend indisponível. Verifique os serviços e tente novamente.");setModels([]);if(!routing&&!initial)setModel("");}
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
  let complete=false;
  let terminal=false;
  let finishDelivery=()=>{};
  let deliveryTimer: number | undefined;
  const delivery = new Promise<void>(resolve => { finishDelivery=resolve; });
  let paintTimer: number | undefined;
  function cancelPaint(){
   if(paintTimer!==undefined)window.clearTimeout(paintTimer);
   paintTimer=undefined;
  }
  const channel=new Channel<Chunk>();
  channel.onmessage=chunk=>{
   if(terminal)return;
   if(chunk.effective_context)setContextStatus(`Modelo ${model}; contexto efetivo ${chunk.effective_context} tokens.`);
   if(chunk.memory_excerpts)setExcerpts(chunk.memory_excerpts);
   if(chunk.reason==="guardian_stop")setError("Geração interrompida pelo Guardian.");
   else if(chunk.reason==="context_mismatch")setError("O provedor informou contexto diferente do solicitado.");
   else if(chunk.error)setError("Falha na geração local.");
   if(chunk.error)setMessage(user);
   if(typeof chunk.content==="string")reply+=chunk.content;
   if(chunk.done || chunk.error){
    terminal=true;
    cancelPaint();
    if(!chunk.error&&reply.trim()){
     complete=true;
     const id=++nextTurnId.current;
     const assistant=reply;
     setHistory(previous=>[...previous,{id,user,assistant}]);
     setAnswer("");
    } else {
     setAnswer(reply);
     if(!chunk.error){
      setMessage(user);
      setError("O modelo encerrou sem responder.");
     }
    }
    finishDelivery();
   } else if(typeof chunk.content==="string" && paintTimer===undefined) {
    paintTimer=window.setTimeout(() => {
     paintTimer=undefined;
     setAnswer(reply);
    }, 80);
   }
  };
  try {
   const payload=attachment ? await encodeAttachment(attachment) : null;
   await invoke("backend_chat",{
    model,message:user,onChunk:channel,style,attachment:payload,
    history:history.slice(-3).map(turn=>({user:turn.user.slice(-1000),assistant:turn.assistant.slice(-1000)})),
    memoryQuery:useMemory?memoryQuery.trim():null,
    routing:selectedRoute?{digest:selectedRoute.digest,context_tokens:selectedRoute.context_tokens,task:selectedRoute.task,preference:selectedRoute.preference}:null,
   });
   if(!terminal){
    await Promise.race([
     delivery,
     new Promise<never>((_, reject) => {
      deliveryTimer=window.setTimeout(() => reject(new Error("Resposta incompleta")), 5000);
     }),
    ]);
   }
   if(complete&&attachment)setAttachment(current=>current===attachment?null:current);
  } catch (e) {
   setMessage(user);
   const failure=String(e);
   if(failure.includes("HTTP 409"))setError("Recomendação indisponível ou recursos alterados. Reavalie o roteador.");
   else if(attachment&&failure.includes("HTTP 415"))setError(
    attachment.kind==="png" || attachment.kind==="jpeg"
      ? "Escolha um modelo Ollama local com suporte a imagens."
      : "Escolha um modelo Ollama local para ler o documento."
   );
   else if(attachment&&failure.includes("HTTP 422"))setError("Arquivo inválido, fora dos limites ou sem texto legível.");
   else if(attachment?.kind==="pdf"&&failure.includes("HTTP 503"))setError("PDF indisponível. Confira o backend, o Ollama e a instalação do Poppler.");
   else setError("Geração interrompida ou indisponível.");
  }
  finally {
   cancelPaint();
   if(deliveryTimer!==undefined)window.clearTimeout(deliveryTimer);
   channel.onmessage=()=>{};
   if(!complete)setAnswer(reply);
   setGenerating(false);
  }
 }
 useEffect(() => { void refresh(true); }, []);
 function clearChat(){
  setAttachment(null);setHistory([]);setExcerpts([]);setMessage("");setAnswer("");setError("");setMemoryQuery("");
 }
 return <section className={motion ? "chat-dock chat-motion" : "chat-dock"} aria-label="Chat local" data-generating={generating}>
 <div className="chat-context"><Sparkles size={14} aria-hidden="true"/><span>CONVERSAR COM O NEXUS</span></div>
 <details className="chat-settings"><summary>Configurações do chat</summary>
 <div className="chat-settings-fields"><label><input type="checkbox" checked={motion} onChange={e=>changeMotion(e.target.checked)}/> Animações do chat</label><button disabled={loading||generating} onClick={() => void refresh()}>Buscar modelos</button>{routing&&<p>Recomendação: {routing.model} · {routing.context_tokens} tokens solicitados (contexto efetivo não confirmado). <button disabled={generating} onClick={clearRouting}>Voltar à seleção manual</button></p>}<label>Estilo de resposta <select aria-label="Estilo de resposta" value={style} disabled={generating} onChange={e=>changeStyle(e.target.value as ChatStyle)}><option value="standard">Padrão (personalização desativada)</option><option value="concise">Resumido</option><option value="step_by_step">Passo a passo</option></select></label><button disabled={generating || dictating} onClick={clearChat}>Nova conversa</button><p>Contexto da sessão: até três turnos anteriores, com até 1.000 caracteres por mensagem.</p><label><input type="checkbox" checked={useMemory} disabled={generating} onChange={e=>setUseMemory(e.target.checked)}/>Buscar memória local para a próxima resposta</label>{useMemory&&<label>Buscar trechos de memória <input value={memoryQuery} maxLength={500} disabled={generating} onChange={e=>setMemoryQuery(e.target.value)}/></label>}</div></details>
 {(history.length > 0 || generating || answer) && <div className="chat-transcript" hidden={!showTranscript} aria-label="Conversa">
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
 {(generating || answer) && <div className="chat-message assistant"><span>NEXUS</span><p>{answer || "NEXUS está respondendo…"}</p></div>}
 </div>}
 {excerpts.length > 0 && <details><summary>Trechos usados na última resposta ({excerpts.length})</summary><ul>{excerpts.map(item=><li key={item.id}>{item.text}</li>)}</ul></details>}
 {generating && <span role="status">Gerando resposta local…</span>}
 {contextStatus && <p role="status">{contextStatus}</p>}
 {error && <p className="chat-error" role="alert">{error}</p>}
 <details className="chat-settings"><summary>Prévia de voz</summary>
   <VoicePreviewPanel reply={history.at(-1)?.assistant} replyId={history.at(-1)?.id} nativeAvailable={nativeVoice.synthesis} disabled={dictating}/>
 </details>
 {!model && <div className="chat-settings">
   <span role="status">{loading ? "Buscando modelos locais…" : modelStatus || "Escolha um modelo para enviar."}</span>
   {!loading && <button type="button" disabled={generating} onClick={() => void refresh()}>Tentar buscar modelos</button>}
 </div>}
 {attachmentError && <p className="chat-error" role="alert">{attachmentError}</p>}
 {attachment && <p className="chat-settings" role="status">
   Arquivo anexado: {attachment.file.name}.
   <button type="button" disabled={generating} onClick={() => setAttachment(null)}>Remover arquivo</button>
 </p>}
 <form className="chat-input-wrap" onSubmit={event => { event.preventDefault(); void send(); }}>
   <textarea ref={textareaRef} aria-label="Mensagem para o NEXUS" placeholder="Escreva uma mensagem..." rows={2}
     aria-describedby="chat-send-shortcut"
     value={message} maxLength={16000} disabled={generating} onChange={event => setMessage(event.target.value)}
     onKeyDown={event => {
       if(event.key!=="Enter" || event.shiftKey || event.altKey || event.ctrlKey || event.metaKey ||
          event.nativeEvent.isComposing || event.nativeEvent.keyCode===229)return;
       event.preventDefault();
       if(!event.repeat)event.currentTarget.form?.requestSubmit();
     }}/>
   <input ref={fileInput} type="file" accept=".png,.jpg,.jpeg,.txt,.md,.pdf" hidden
     onChange={event => {
       const file=event.target.files?.[0];
       if(file)onAttachFile(file);
       event.target.value="";
     }}/>
   <button type="button" className="chat-attach" aria-label="Anexar arquivo" title="Anexar arquivo"
     onClick={() => fileInput.current?.click()}><Paperclip size={19} aria-hidden="true"/></button>
   <select className="chat-model" aria-label="Modelo do chat" value={model} disabled={generating||loading} onChange={e=>{clearRouting();setModel(e.target.value);}}><option value="" disabled>Modelo local</option>{Array.from(new Set([...models,...(model?[model]:[])])).map(m=><option key={m} value={m}>{m}</option>)}</select>
 <LocalDictation nativeAvailable={nativeVoice.dictation} missing={nativeVoice.dictationMissing} microphones={nativeVoice.microphones} checkStatus={voiceCheck} onCheck={checkVoice} disabled={generating} recording={dictating} setRecording={setDictating}
   onTranscript={text=>setMessage(previous=>[previous,text].filter(Boolean).join("\n").slice(0,16000))}/>
   <button type="submit" className="send-button" aria-label="Enviar mensagem"
     disabled={generating || dictating || !model || !message.trim() || (useMemory && !memoryQuery.trim())}>
     <ArrowUp size={17} aria-hidden="true"/>
   </button>
 </form>
 <p id="chat-send-shortcut" className="chat-shortcut">Enter envia · Shift+Enter quebra linha · Arraste um arquivo para anexar</p>
 </section>;
}
