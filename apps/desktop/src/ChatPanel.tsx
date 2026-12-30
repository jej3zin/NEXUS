import {askOffline, offlineBlock} from "./offlineQuestion";
import {memoryChanged} from "./memoryChanged";
import {selectChatEmbedding,chatEmbeddingRequest,type ChatEmbeddingSelection} from "./knowledgeUse";
import {attachmentAccept,encodeAttachment, type Attachment} from "./attachment";
import {validAttachmentSelection,attachmentLimitMessage} from "./chatAttachmentLimits";
import {transferChat,TransferCanceled,type ChatUploadCall} from "./chatTransfer";
import {snapshotUploadSelection,matchesUploadSelection,availabilityFor,uploadSendAllowed,type UploadSelection,type UploadAvailability} from "./chatUploadSelection";
const chatUploadCall:ChatUploadCall=(action,args)=>invoke("backend_chat_upload",{action,...args});
import {LocalDictation} from "./LocalDictation";
import {ChatPresence} from "./ChatPresence";
import "./chatLayout.css";
import {ChatMarkdown} from "./ChatMarkdown";
import {DeveloperHandoff} from "./DeveloperHandoff";
import {DeveloperTaskTracker} from "./DeveloperTaskTracker";
import {developerChatRoute,developerChatBlock} from "./developerChatRoute";
import {spokenText} from "./spokenText";
import {authorizeInput,verifyInput,watchInput,type InputObservation} from "./localInputGuard";
import {conversationVoice,activeProfile,readAvatar,isNativeVoice} from "./avatarPreferences";
import {VoicePreviewPanel,readPreferences} from "./VoicePreviewPanel";
import {ArrowUp, Paperclip, Sparkles, Square} from "lucide-react";
import {createPortal} from "react-dom";
import React, {useEffect, useRef, useState, type CSSProperties} from "react";
import {invoke, Channel} from "@tauri-apps/api/core";
import {reactions, setReaction, type ChatTurn, type MessageSide} from "./chatReactions";
import {notify} from "./notifications";
import {defaultChatSound,parseChatSound,playChatSound,type ChatSoundPreferences} from "./chatSounds";
import {addConversation,branchConversation,newConversation,patchConversation,storageKey,switchConversation,developerRecordIds,linkDeveloperRecord,type ConversationStore} from "./conversations";
import type {ChatRoute} from "./ModelRouterPanel";
import {voiceTurnAllowed,type VoiceTurn} from "./voiceTurn";
const STYLE_KEY = "nexus.chat.style.v1";
type BarPreferences={width:number;transparency:number;preview:boolean;sound:ChatSoundPreferences};
const barDefaults:BarPreferences={width:82,transparency:30,preview:true,sound:{...defaultChatSound}};
function readBar():BarPreferences{try{const p=JSON.parse(localStorage.getItem("nexus.chat.bar.v1")??"null");return {width:typeof p?.width==="number"&&Number.isFinite(p.width)?Math.min(100,Math.max(40,p.width)):82,transparency:typeof p?.transparency==="number"&&Number.isFinite(p.transparency)?Math.min(90,Math.max(0,p.transparency)):30,preview:p?.preview!==false,sound:parseChatSound(p?.sound)};}catch{return {...barDefaults};}}
function AttachmentPreview({file}:{file:File}){const [url,setUrl]=useState("");useEffect(()=>{const next=URL.createObjectURL(file);setUrl(next);return()=>URL.revokeObjectURL(next);},[file]);return url?<img className="attachment-preview" src={url} alt={"Prévia de "+file.name}/>:null;}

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
export function ChatPanel({settingsTarget,voiceTarget,initialStore,onSessionChange,onDeleteSession,soundSuppressed=false,attachments,setAttachments,attachmentError,onAttachFiles,model,setModel,routing,clearRouting,onActivityChange,onSpeaking,command,onOpenMusic,onOpenConversation,visible=true,showTranscript=true,activityLabel="Ativo"}:{settingsTarget:HTMLElement|null;voiceTarget:HTMLElement|null;initialStore:ConversationStore;onSessionChange:(id:string)=>void;onDeleteSession:(id:string)=>void;soundSuppressed?:boolean;command?:{action:"history"|"new"|"first"|"last"|"search";seq:number};onOpenMusic?:()=>void;onOpenConversation?:()=>void;onSpeaking?:(speaking:boolean)=>void;visible?:boolean;showTranscript?:boolean;activityLabel?:string;onActivityChange?:(state:{thinking:boolean;listening:boolean;conversation:boolean})=>void;attachments:Attachment[];setAttachments:React.Dispatch<React.SetStateAction<Attachment[]>>;attachmentError:string;onAttachFiles:(files:File[])=>void;model:string;setModel:React.Dispatch<React.SetStateAction<string>>;routing:ChatRoute|null;clearRouting:()=>void}){
 const [style,setStyle]=useState<ChatStyle>(readStyle);
 const [bar,setBar]=useState(readBar);
 const cue=(kind:Parameters<typeof playChatSound>[0])=>playChatSound(kind,bar.sound,soundSuppressed||dictating||reading);
 const [attachMenu,setAttachMenu]=useState(false);
 const [unsupported,setUnsupported]=useState("");
 useEffect(()=>{try{localStorage.setItem("nexus.chat.bar.v1",JSON.stringify(bar));}catch{}},[bar]);
 const [models,setModels]=useState<string[]>([]);
 const [modelStatus,setModelStatus]=useState("");
 const [store,setStore]=useState(initialStore);
 React.useLayoutEffect(()=>onSessionChange(store.active),[store.active,onSessionChange]);
 const active=store.sessions.find(s=>s.id===store.active)!;
 const history=active.turns,message=active.draft;
 const [developerSource,setDeveloperSource]=useState<{source:string;session:string}|null>(null);
 const openDeveloper=(source:string)=>setDeveloperSource({source,session:active.id});
 const attachment=attachments[0]??null;
 const requestId=useRef<string|null>(null);
 const cancelIntent=useRef(false);
 const preparing=useRef(false);
 const [uploadChoice,setUploadChoice]=useState<UploadSelection|null>(null);
 const [uploadProgress,setUploadProgress]=useState("");
 const [uploadObservation,setUploadObservation]=useState<UploadAvailability|null>(null);
 const blockTransfer=uploadChoice!==null;
 const uploadAvailable=availabilityFor(uploadObservation,active.id,attachments);
 const uploadSelectionChanged=blockTransfer&&!matchesUploadSelection(uploadChoice,active.id,attachments);
 React.useLayoutEffect(()=>{setUploadChoice(null);setUploadProgress("");},[active.id]);
 useEffect(()=>{
  if(!attachments.length){setUploadChoice(null);setUploadObservation(null);return;}
  let live=true;
  const selection=snapshotUploadSelection(active.id,attachments);
  setUploadObservation(null);
  void chatUploadCall("capabilities",{}).then(raw=>{
   const r=raw as {available?:unknown;session_only?:unknown};
   if(live){const available=r?.session_only===true&&r.available===true;setUploadObservation({selection,available});}
  }).catch(()=>{if(live){setUploadObservation({selection,available:false});}});
  return()=>{live=false;};
 },[attachments,active.id]);
 const [cancelRequested,setCancelRequested]=useState(false);
 const [cancelStatus,setCancelStatus]=useState("");
 async function cancelGeneration(){const id=requestId.current;if(!id||cancelRequested)return;cancelIntent.current=true;cue("cancel");setCancelRequested(true);setCancelStatus("Solicitando interrupção…");if(preparing.current){setCancelStatus("Interrupção do envio solicitada; aguardando o bloco atual.");return;}try{const response=await invoke<{requested:boolean}>("backend_chat_cancel",{requestId:id});if(requestId.current!==id)return;if(response.requested!==true)throw Error();setCancelStatus("Interrupção solicitada. Aguardando confirmação local.");}catch{if(requestId.current===id){setCancelRequested(false);setCancelStatus("Ainda não foi possível solicitar a interrupção. Tente novamente.");}}}
 const [storageError,setStorageError]=useState("");
 useEffect(()=>{try{localStorage.setItem(storageKey,JSON.stringify(store));setStorageError("");}catch{setStorageError("Não foi possível salvar as conversas localmente. Exporte seus dados antes de fechar.");}},[store]);
 const setMessage=(value:React.SetStateAction<string>)=>setStore(old=>patchConversation(old,active.id,s=>({...s,draft:typeof value==="function"?value(s.draft):value,updated:Date.now()})));
 const setHistory=(value:React.SetStateAction<ChatTurn[]>)=>setStore(old=>patchConversation(old,active.id,s=>{const turns=typeof value==="function"?value(s.turns):value;return {...s,turns,title:s.title==="Nova conversa"&&turns.length?turns[0].user.slice(0,70):s.title,updated:Date.now()};}));
 const [answer,setAnswer]=useState("");
 const [initialTurnId]=useState(()=>store.sessions.reduce((max,s)=>s.turns.reduce((m,t)=>Math.max(m,t.id),max),Date.now()));
 const nextTurnId=useRef(initialTurnId);
 const scrollSaveTimer=useRef<number|undefined>(undefined);
 const lastScroll=useRef<{id:string;offset:number;loaded:number}|null>(null);
 useEffect(()=>()=>{if(scrollSaveTimer.current!==undefined)clearTimeout(scrollSaveTimer.current);},[]);
 const [historyOpen,setHistoryOpen]=useState(false);
 const [query,setQuery]=useState("");
 const [findText,setFindText]=useState("");
 const findRef=useRef<HTMLInputElement>(null);
 const lastCommand=useRef(0);
 const [limit,setLimit]=useState(active.loadedTurns??50);
 const [newBelow,setNewBelow]=useState(false);
 const [pendingUser,setPendingUser]=useState("");
 const [jobSession,setJobSession]=useState<string|null>(null);
 const visibleJob=jobSession===active.id;
 const scrollRef=useRef<HTMLDivElement>(null);
 const follow=useRef(true);
 const position=useRef(active.scroll);
 useEffect(()=>{setLimit(active.loadedTurns??50);position.current=active.scroll;follow.current=false;setNewBelow(false);setFindText("");},[active.id]);
 useEffect(()=>{if(!showTranscript)return;const el=scrollRef.current;if(el){el.scrollTop=position.current;follow.current=el.scrollHeight-el.scrollTop-el.clientHeight<32;}},[active.id,showTranscript]);
 useEffect(()=>{if(!showTranscript)return;const el=scrollRef.current;if(!el)return;if(follow.current)el.scrollTop=el.scrollHeight;else setNewBelow(true);},[history.length,visibleJob?answer:"",showTranscript]);
 function goEnd(){setFindText("");setLimit(50);follow.current=true;setNewBelow(false);requestAnimationFrame(()=>{if(scrollRef.current)scrollRef.current.scrollTop=scrollRef.current.scrollHeight;});}
 function goStart(){setFindText("");setLimit(history.length||50);follow.current=false;setNewBelow(false);requestAnimationFrame(()=>{if(scrollRef.current)scrollRef.current.scrollTop=0;});}
 function exportChat(){const url=URL.createObjectURL(new Blob([JSON.stringify(active,null,2)],{type:"application/json"}));const a=document.createElement("a");a.href=url;a.download="nexus-conversa-"+active.id+".json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
 function flushReadingPosition(){const pending=lastScroll.current;if(!pending)return;if(scrollSaveTimer.current!==undefined)clearTimeout(scrollSaveTimer.current);lastScroll.current=null;setStore(old=>patchConversation(old,pending.id,s=>s.scroll===pending.offset&&s.loadedTurns===pending.loaded?s:{...s,scroll:pending.offset,loadedTurns:pending.loaded}));}
 function selectSession(id:string){if(dictating||capturing)return;flushReadingPosition();setUseMemory(false);setMemoryQuery("");setError("");setStore(old=>switchConversation(old,id));}
 function fork(turn:ChatTurn,edit:boolean){if(dictating||capturing)return;flushReadingPosition();setUseMemory(false);setMemoryQuery("");setError("");setStore(old=>branchConversation(old,active.id,turn.id,turn.user));if(edit)requestAnimationFrame(()=>textareaRef.current?.focus());}

 const fileInput=useRef<HTMLInputElement>(null);
 const folderInput=useRef<HTMLInputElement>(null);
 const [capturing,setCapturing]=useState(false);
 const [reading,setReading]=useState(false);
 const [voiceExchange,setVoiceExchange]=useState(false);
 const [pendingVoice,setPendingVoice]=useState<VoiceTurn|null>(null);
 const consumedVoice=useRef<VoiceTurn|null>(null);
 const voiceOutputGeneration=useRef(0);
 const voiceContext=useRef({visible,session:active.id});
 voiceContext.current={visible,session:active.id};
 const [preparedInput,setPreparedInput]=useState<{action:"screen.capture"|"folder.select";observation:InputObservation;session:string;expires:number}|null>(null);
 const preparation=useRef(0);
 const captureSession=useRef(active.id);captureSession.current=active.id;
 const captureStop=useRef<(()=>void)|null>(null);
 const folderRequest=useRef<{observation:InputObservation;session:string}|null>(null);
 useEffect(()=>{preparation.current++;setPreparedInput(null);folderRequest.current=null;},[active.id]);
 useEffect(()=>{if(!preparedInput)return;const timer=window.setTimeout(()=>setPreparedInput(null),Math.max(0,preparedInput.expires-Date.now()));const stop=watchInput(preparedInput.action,preparedInput.observation,()=>{setPreparedInput(null);setUnsupported("Autorização revogada pelo Guardian.");});return()=>{clearTimeout(timer);stop();};},[preparedInput]);
 useEffect(()=>()=>{preparation.current++;captureStop.current?.();folderRequest.current=null;},[]);
 async function prepareInput(action:"screen.capture"|"folder.select"){
  if(capturing||generating)return;
  if(action==="screen.capture"&&!navigator.mediaDevices?.getDisplayMedia){setUnsupported("Captura de tela indisponível neste WebView. Anexe uma captura PNG local.");return;}
  if(!window.confirm(action==="screen.capture"?"Autorizar uma única captura da tela ou janela que você selecionar?":"Autorizar a seleção local de uma pasta, sem acesso permanente?"))return;
  const ticket=++preparation.current,session=active.id;
  try{const observation=await authorizeInput(action);if(ticket!==preparation.current||captureSession.current!==session)return;setPreparedInput({action,observation,session,expires:Date.now()+15000});setUnsupported("Autorizado. Clique novamente para abrir o seletor do sistema.");}
  catch{if(ticket===preparation.current)setUnsupported("Entrada bloqueada ou Guardian indisponível.");}
 }
 async function captureScreen(){
  const prepared=preparedInput;
  if(!prepared||prepared.action!=="screen.capture"||prepared.session!==active.id||prepared.expires<=Date.now()){void prepareInput("screen.capture");return;}
  if(capturing||generating)return;
  setPreparedInput(null);setCapturing(true);
  let stream:MediaStream|undefined,video:HTMLVideoElement|undefined;
  let revoked=false;
  const revoke=()=>{revoked=true;stream?.getTracks().forEach(t=>t.stop());if(video){video.pause();video.srcObject=null;}};
  captureStop.current=revoke;
  const stop=watchInput("screen.capture",prepared.observation,revoke);
  try{
   // Must invoke the native chooser synchronously from this second user gesture.
   stream=await navigator.mediaDevices.getDisplayMedia({video:true,audio:false});
   if(revoked||!await verifyInput("screen.capture",prepared.observation)||captureSession.current!==prepared.session)throw Error("Autorização revogada.");
   video=document.createElement("video");video.muted=true;video.srcObject=stream;
   const element=video;
   let timeout:number|undefined;
   try{await Promise.race([element.play(),new Promise<never>((_,reject)=>{timeout=window.setTimeout(()=>reject(Error("A captura não respondeu.")),5000);})]);}finally{if(timeout!==undefined)clearTimeout(timeout);}
   if(!element.videoWidth||!element.videoHeight||revoked)throw Error("Captura sem imagem ou revogada.");
   const scale=Math.min(1,1920/element.videoWidth,1080/element.videoHeight);
   const canvas=document.createElement("canvas");canvas.width=Math.max(1,Math.floor(element.videoWidth*scale));canvas.height=Math.max(1,Math.floor(element.videoHeight*scale));
   const ctx=canvas.getContext("2d");if(!ctx)throw Error("Captura indisponível.");
   ctx.drawImage(element,0,0,canvas.width,canvas.height);
   stream.getTracks().forEach(t=>t.stop());element.pause();element.srcObject=null;
   const blob=await new Promise<Blob>((resolve,reject)=>canvas.toBlob(b=>b?resolve(b):reject(Error("Captura inválida.")),"image/jpeg",.8));
   if(revoked||!await verifyInput("screen.capture",prepared.observation)||captureSession.current!==prepared.session)throw Error("Captura descartada pelo Guardian.");
   onAttachFiles([new File([blob],"captura-de-tela.jpg",{type:"image/jpeg"})]);setAttachMenu(false);setUnsupported("");
  }catch(e){setUnsupported("Captura não concluída: "+(e instanceof Error?e.message:"permissão negada ou recurso indisponível."));}
  finally{stop();revoke();captureStop.current=null;setCapturing(false);}
 }
 function openFolder(){
  const prepared=preparedInput;
  if(!prepared||prepared.action!=="folder.select"||prepared.session!==active.id||prepared.expires<=Date.now()){void prepareInput("folder.select");return;}
  if(capturing||generating)return;
  const input=folderInput.current;
  if(!input||!("webkitdirectory" in input)){setPreparedInput(null);setUnsupported("Seleção de pastas indisponível neste WebView.");return;}
  setPreparedInput(null);folderRequest.current={observation:prepared.observation,session:prepared.session};
  input.click();
 }
 async function attachFolder(selected:File[]){
  const request=folderRequest.current;folderRequest.current=null;
  if(!selected.length||!request||request.session!==active.id||generating)return;
  if(selected.length>4){setUnsupported("Selecione uma pasta com até quatro arquivos; nenhum conteúdo foi anexado.");return;}
  if(!window.confirm("Anexar somente estes arquivos selecionados?\n"+selected.map(f=>f.webkitRelativePath||f.name).join("\n")))return;
  setCapturing(true);
  try{if(!await verifyInput("folder.select",request.observation)||captureSession.current!==request.session){setUnsupported("Seleção descartada pelo Guardian.");return;}onAttachFiles(selected);setAttachMenu(false);setUnsupported("");}finally{setCapturing(false);}
 }
 async function readMessage(text:string,conversation=false){
  if(reading||dictating||!nativeVoice.synthesis){if(conversation)setVoiceExchange(false);return;}
  const ticket=++voiceOutputGeneration.current;
  setReading(true);
  try{
   const g=await invoke<{stopped:boolean}>("backend_guardian",{action:"status"});
   if(g.stopped!==false)throw Error("Guardian bloqueado.");
   if(ticket!==voiceOutputGeneration.current)return;
   if(conversation&&(!voiceContext.current.visible||document.hidden||voiceContext.current.session!==active.id))return;
   const profile=activeProfile(),avatar=readAvatar(profile),prefs=readPreferences(profile,avatar.preset);
   const selected=prefs.voice.startsWith("native:")?prefs.voice.slice(7):"";
   const voice=conversationVoice({...avatar,voice:avatar.voice??(isNativeVoice(selected)?selected:undefined)});
   if(prefs.volume===0)return;
   const spoken=spokenText(text);
   if(!spoken)return;
   onSpeaking?.(true);
   await invoke("voice_speak",{voice,rate:Math.round(prefs.rate*100),volume:prefs.volume,text:spoken});
  }catch{setError("Voz local indisponível, ocupada ou bloqueada.");}
  finally{setReading(false);onSpeaking?.(false);if(conversation)setVoiceExchange(false);}
 }
 async function saveMessage(text:string){if(!window.confirm("Salvar esta mensagem na memória permanente local?"))return;try{await invoke("backend_memory",{action:"add",query:text.slice(0,16000),model:""});memoryChanged();notify("success","Memória registrada","Mensagem salva na memória local.",{source:"memory"});}catch{setError("Não foi possível salvar a mensagem.");}}
 const textareaRef=useRef<HTMLTextAreaElement>(null);
 useEffect(()=>{const el=textareaRef.current;if(el){el.style.height="auto";el.style.height=Math.min(el.scrollHeight,180)+"px";}},[message]);
 const [motion,setMotion]=useState(readMotion);
 const [useMemory,setUseMemory]=useState(false);
 const [embeddingSelection,setEmbeddingSelection]=useState<ChatEmbeddingSelection|null>(null);
 const [embeddingLoading,setEmbeddingLoading]=useState(false);
 const embeddingLoad=useRef(false);
 const embeddingSession=useRef(active.id);
 const embeddingSessionGeneration=useRef(0);
 React.useLayoutEffect(()=>{embeddingSession.current=active.id;embeddingSessionGeneration.current++;setEmbeddingSelection(null);},[active.id]);
 async function chooseEmbedding(){
  if(embeddingLoad.current||requestId.current||attachments.length)return;
  const session=active.id,generation=embeddingSessionGeneration.current;
  embeddingLoad.current=true;setEmbeddingLoading(true);setEmbeddingSelection(null);setError("");
  try{
   const next=selectChatEmbedding(await invoke("backend_advanced_memory",{action:"embedding-preference",item:"",payload:{}}),session);
   if(embeddingSession.current!==session||embeddingSessionGeneration.current!==generation||requestId.current)return;
   if(window.confirm("Solicitar recuperação semântica local na próxima resposta, se elegível? "+next.label)){
    setEmbeddingSelection(next);
   }
  }catch{if(embeddingSession.current===session&&embeddingSessionGeneration.current===generation)setError("Preferência de embeddings indisponível. Configure-a no painel de conhecimento.");}
  finally{embeddingLoad.current=false;setEmbeddingLoading(false);}
 }
 const [memoryQuery,setMemoryQuery]=useState("");
 const [excerpts,setExcerpts]=useState<MemoryExcerpt[]>([]);
 const [error,setError]=useState("");
 const [generating,setGenerating]=useState(false);
 const [dictating,setDictating]=useState(false);
 useEffect(()=>{onActivityChange?.({thinking:generating,listening:dictating,conversation:history.length>0||generating||!!(visibleJob&&answer)});},[onActivityChange,generating,dictating,history.length,answer,visibleJob]);
 const [nativeVoice,setNativeVoice]=useState<{dictation:boolean;synthesis:boolean;neuralVoices?:string[];dictationMissing?:string[];microphones?:{id:string;label:string}[]}>({dictation:false,synthesis:false});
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
 const musicCommand=!!(!attachments.length&&!useMemory&&onOpenMusic&&/^(tocar (uma )?música|reproduzir música local)[.!]?$/i.test(message.trim()));
 const activeEmbedding=embeddingSelection?.session===active.id?embeddingSelection:null;
 const developerRoute=developerChatRoute(message);
 const explicitDeveloper=developerRoute?.kind==="explicit";
 const draftBlock=developerRoute?developerChatBlock(developerRoute,{
  busy:embeddingLoading||generating||dictating||capturing,reviewOpen:developerSource!==null,
  attachments:attachments.length,memory:useMemory,embedding:!!activeEmbedding
 }):"";
 const sendBlock=explicitDeveloper?draftBlock:embeddingLoading?"Conclua a consulta de embeddings.":activeEmbedding&&attachments.length?"Remova os anexos ou desative a seleção semântica.":generating?"Uma resposta está sendo gerada.":dictating?"Conclua ou cancele o ditado.":capturing?"Conclua ou cancele a captura.":useMemory&&!memoryQuery.trim()?"Informe o que buscar na memória ou desative a busca.":!model&&!musicCommand&&loading?"Aguarde a consulta de modelos.":!model&&!musicCommand?offlineBlock(message,attachments.length,useMemory,!!activeEmbedding,!!routing):"";
 async function send(voiceText?:string){
  const user=voiceText??message;
  if(requestId.current||!user.trim())return;
  if(sendBlock){setError(sendBlock);return;}
  if(voiceText===undefined&&developerRoute?.kind==="explicit"){
   setError("");openDeveloper(developerRoute.source);return;
  }
  if(!voiceText&&musicCommand){onOpenMusic?.();setMessage("");return;}
  if(voiceText)setMessage(user);
  if(!validAttachmentSelection(attachments)){setError(attachmentLimitMessage);return;}
  if(attachments.filter(a=>["wav","mp3","ogg","flac","mp4","webm"].includes(a.kind)).length>1){setError("Envie apenas um arquivo de áudio ou vídeo por solicitação.");return;}
  const id=crypto.randomUUID();
  if(routing&&routing.model!==model){setError("Modelo divergente da recomendação. Revise a seleção.");return;}
  if(routing?.provider&&routing.provider!=="ollama"&&attachments.length){setError("Anexos exigem um modelo Ollama. Remova os anexos ou altere o provedor.");return;}
  if(!uploadSendAllowed(uploadChoice,uploadObservation,active.id,attachments)){setError("Seleção de anexos ou disponibilidade alterada. Revise o modo de envio e confirme novamente.");return;}
  const uploaded=blockTransfer&&attachments.length>0;
  const selectedEmbedding=chatEmbeddingRequest(activeEmbedding,active.id,attachments.length);
  setEmbeddingSelection(null);
  const selectedRoute=routing;
  if(selectedRoute)clearRouting();
  setContextStatus(selectedRoute?`Modelo ${model}; contexto solicitado ${selectedRoute.context_tokens}; efetivo não informado.`:"");
  if(voiceText)setVoiceExchange(true);
  else cue("send");
  setJobSession(active.id);requestId.current=id;preparing.current=true;setUploadProgress("");cancelIntent.current=false;setCancelRequested(false);setCancelStatus("");
  setPendingUser(user);follow.current=true;setGenerating(true);setAnswer("");setError("");setExcerpts([]);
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
  const receiveChunk=(chunk:Chunk)=>{
   if(terminal)return;
   if(chunk.effective_context)setContextStatus(`Modelo ${model}; contexto efetivo ${chunk.effective_context} tokens.`);
   if(chunk.memory_excerpts)setExcerpts(chunk.memory_excerpts);
   if(chunk.reason==="user_cancel"){setError("Geração interrompida pelo backend.");setCancelStatus("Interrupção confirmada.");}
   else if(chunk.reason==="guardian_stop")setError("Geração interrompida pelo Guardian.");
   else if(chunk.reason==="context_mismatch")setError("O provedor informou contexto diferente do solicitado.");
   else if(chunk.reason==="output_truncated")setError("Resposta incompleta: limite de geração atingido.");
   else if(chunk.reason==="empty_response")setError("O modelo não produziu uma resposta visível.");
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
  channel.onmessage=receiveChunk;
  try {
   if(!model){
    const answer=await askOffline(user,question=>invoke<unknown>("backend_operational_facts",{question}),
     ()=>cancelIntent.current||requestId.current!==id);
    if(answer===null)throw new TransferCanceled("Consulta interrompida.");
    receiveChunk({content:answer,done:true});
    setContextStatus("Consulta operacional local · sem inferência");
    setMessage("");
    return;
   }
   let payload:Awaited<ReturnType<typeof encodeAttachment>>[]=[];
   if(uploaded){
    setUploadProgress("Verificando integridade dos anexos…");
    await transferChat(id,attachments,chatUploadCall,()=>cancelIntent.current,(received,total)=>setUploadProgress(`Transferência local: ${Math.floor(received*100/total)}% (${received.toLocaleString("pt-BR")} de ${total.toLocaleString("pt-BR")} bytes)`));
   }else payload=await Promise.all(attachments.map(encodeAttachment));
   if(cancelIntent.current)throw new TransferCanceled("Envio interrompido.");
   preparing.current=false;
   if(uploaded)setUploadProgress("Anexos transferidos; aguardando processamento local.");
   await invoke("backend_chat",{
    model,message:user,onChunk:channel,style,attachments:payload,uploadedAttachments:uploaded,requestId:id,
    history:history.slice(-8).map(turn=>({user:turn.user.slice(-1000),assistant:turn.assistant.slice(-1000)})),
    memoryQuery:useMemory?memoryQuery.trim():null,
    savedKnowledgeEmbedding:selectedEmbedding,
    routing:selectedRoute?{provider:selectedRoute.provider??"ollama",digest:selectedRoute.digest,context_tokens:selectedRoute.context_tokens,task:selectedRoute.task,preference:selectedRoute.preference}:null,
   });
   if(!terminal){
    await Promise.race([
     delivery,
     new Promise<never>((_, reject) => {
      deliveryTimer=window.setTimeout(() => reject(new Error("Resposta incompleta")), 5000);
     }),
    ]);
   }
   if(complete){setMessage("");notify("success","Resposta concluída","A resposta local está disponível.",{source:"chat"});setAttachments(current=>current.filter(a=>!attachments.includes(a)));}
  } catch (e) {
   setMessage(user);
   if(e instanceof TransferCanceled||(preparing.current&&cancelIntent.current)){setCancelStatus("Envio interrompido antes da geração.");setError("");return;}
   const failure=String(e);
   notify("error","Falha na geração","Não foi possível concluir a resposta local.",{source:"chat"});
   if(!model&&failure.includes("HTTP 422"))setError("Pergunta fora do escopo operacional. Selecione um modelo para conversar.");
   else if(!model&&failure.includes("HTTP 403"))setError("Consulta operacional bloqueada pelo Guardian.");
   else if(!model)setError("Consulta operacional indisponível. Verifique o backend local.");
   else if(failure.includes("HTTP 409"))setError("Recomendação indisponível ou recursos alterados. Reavalie o roteador.");
   else if(attachment&&failure.includes("HTTP 415"))setError(
    attachment.kind==="png" || attachment.kind==="jpeg"
      ? "Escolha um modelo Ollama local com suporte a imagens."
      : "Escolha um modelo Ollama local para ler o documento."
   );
   else if(attachment&&failure.includes("HTTP 422"))setError("Arquivo inválido, fora dos limites ou sem texto legível.");
   else if(attachment?.kind==="pdf"&&failure.includes("HTTP 503"))setError("PDF indisponível. Confira o backend, o Ollama e a instalação do Poppler.");
   else if(failure.includes("HTTP 403"))setError("Geração bloqueada pelo Guardian ou pela autorização do modelo.");
   else if(failure.includes("HTTP 429"))setError("O mecanismo local está ocupado. Conclua a operação atual antes de tentar novamente.");
   else if(failure.includes("HTTP 503"))setError("Geração local indisponível. Verifique o Ollama, o modelo e os recursos do sistema.");
   else if(failure.includes("HTTP 422"))setError("Solicitação inválida. Revise a mensagem, o modelo e os anexos.");
   else if(failure.includes("Attachment upload unavailable"))setError("Transferência em blocos indisponível. Revise o modo, permissões e recursos; nenhuma troca automática para o envio inline ocorreu.");
   else if(failure.includes("Backend unavailable"))setError("Não foi possível comunicar com o backend local.");
   else setError("Geração interrompida ou indisponível.");
  }
  finally {
   // Freeze delivery before any awaited cleanup; late frames must not commit a turn.
   terminal=true;
   channel.onmessage=()=>{};
   cancelPaint();
   if(deliveryTimer!==undefined)window.clearTimeout(deliveryTimer);
   if(uploaded){
    try{const receipt=await chatUploadCall("discard",{requestId:id}) as {discarded?:boolean};if(receipt?.discarded!==true)throw Error();setUploadProgress("");}
    catch{setUploadProgress("Descarte não confirmado; o backend expira anexos temporários.");}
   }
   preparing.current=false;
   setUploadChoice(null);
   if(!complete)setAnswer(reply);
   const speakReply=!!voiceText&&complete&&!cancelIntent.current&&voiceContext.current.visible&&!document.hidden&&voiceContext.current.session===active.id;
   requestId.current=null;cancelIntent.current=false;setCancelRequested(false);setGenerating(false);setPendingUser("");
   if(speakReply)void readMessage(reply,true);
   else if(voiceText)setVoiceExchange(false);
  }
 }
 useEffect(()=>{
  if(!pendingVoice||dictating||consumedVoice.current===pendingVoice)return;
  const turn=pendingVoice;
  consumedVoice.current=turn;
  setPendingVoice(null);
  if(!voiceTurnAllowed(turn,{visible:visible&&!document.hidden,session:active.id,model,routing,
     busy:generating||!!requestId.current||reading||capturing,draft:message,attachments:attachments.length,useMemory,synthesis:nativeVoice.synthesis})){
   setStore(old=>patchConversation(old,turn.session,s=>({...s,draft:[s.draft,turn.text].filter(Boolean).join("\n").slice(0,16000),updated:Date.now()})));
   setError("Fala preservada no rascunho. O contexto mudou; revise antes de enviar.");
   return;
  }
  void send(turn.text);
 },[pendingVoice,dictating,visible,active.id,model,routing,generating,reading,capturing,message,attachments,useMemory,nativeVoice.synthesis]);
 function stopVoiceReply(){
  voiceOutputGeneration.current++;
  void invoke("voice_control",{finish:false}).catch(()=>setError("Não foi possível interromper a voz."));
 }
 useEffect(()=>{
  function check(){if(voiceExchange&&reading&&(!visible||document.hidden))stopVoiceReply();}
  check();
  document.addEventListener("visibilitychange",check);
  return()=>document.removeEventListener("visibilitychange",check);
 },[visible,voiceExchange,reading]);
 useEffect(() => { void refresh(true); }, []);
 useEffect(()=>{if(!command||command.seq===lastCommand.current)return;lastCommand.current=command.seq;switch(command.action){case "history":setHistoryOpen(true);break;case "new":clearChat();break;case "first":goStart();break;case "last":goEnd();break;case "search":requestAnimationFrame(()=>findRef.current?.focus());break;}},[command,showTranscript]);
 function clearChat(){
  if(dictating||capturing)return;flushReadingPosition();setStore(old=>addConversation(old,newConversation()));setUseMemory(false);setMemoryQuery("");setError("");
 }
 return <section className={motion ? "chat-dock chat-motion" : "chat-dock"} aria-label="Chat local" hidden={!visible} data-expanded={showTranscript} data-generating={generating} style={{"--chat-width":bar.width+"%","--chat-opacity":Math.max(.3,1-bar.transparency/100)} as CSSProperties}>
 {showTranscript&&<aside className="chat-sessions" aria-label="Conversas">
  <h2>Conversas</h2><button type="button" className="chat-new-session" disabled={dictating||capturing} onClick={clearChat}>Nova conversa</button>
  <label className="chat-session-search"><span>Buscar chats</span><input aria-label="Buscar chats" placeholder="Buscar chats" value={query} onChange={e=>setQuery(e.target.value)}/></label>
  <div className="chat-session-list">{[...store.sessions].filter(s=>!s.archived&&s.title.toLocaleLowerCase().includes(query.toLocaleLowerCase())).sort((a,b)=>Number(b.pinned)-Number(a.pinned)||b.updated-a.updated).map(s=><button type="button" title={s.title} key={s.id} data-session-id={s.id} disabled={dictating||capturing} aria-current={s.id===active.id?"true":undefined} onClick={()=>selectSession(s.id)}>{s.title}</button>)}</div>
  <button type="button" onClick={()=>setHistoryOpen(v=>!v)} aria-expanded={historyOpen}>Histórico</button>
 </aside>}
 <div className="chat-center">
 {storageError&&<p role="alert" className="chat-error">{storageError}</p>}
 <div className="chat-context"><Sparkles size={14} aria-hidden="true"/><span>CONVERSAR COM O NEXUS</span></div>
 <div className="conversation-tools" hidden={!showTranscript}>
  <span className="chat-current-title" title={active.title}>{active.title}</span>
  <button type="button" onClick={goStart}>Primeira</button><button type="button" onClick={goEnd}>Última</button>
  <input ref={findRef} aria-label="Buscar na conversa" placeholder="Buscar na conversa" value={findText} onChange={e=>setFindText(e.target.value)}/>
 </div>
 {historyOpen&&<section className="conversation-history" aria-label="Histórico de conversas">
  <button type="button" onClick={()=>setHistoryOpen(false)}>Fechar histórico</button>
  <input aria-label="Pesquisar histórico" placeholder="Pesquisar histórico" value={query} onChange={e=>setQuery(e.target.value)}/>
  {[...store.sessions].filter(s=>(s.title+" "+s.turns.map(t=>t.user+" "+t.assistant).join(" ")).toLocaleLowerCase().includes(query.toLocaleLowerCase())).sort((a,b)=>Number(b.pinned)-Number(a.pinned)||b.updated-a.updated).map(s=><article key={s.id}>
   <button type="button" disabled={dictating||capturing||s.archived} onClick={()=>selectSession(s.id)} aria-current={s.id===active.id?"true":undefined}>{s.title}{s.archived?" (arquivada)":""}</button>
   <button type="button" onClick={()=>{const title=window.prompt("Renomear conversa",s.title)?.trim();if(title)setStore(old=>patchConversation(old,s.id,x=>({...x,title:title.slice(0,120)})));}}>Renomear</button>
   <button type="button" onClick={()=>setStore(old=>patchConversation(old,s.id,x=>({...x,pinned:!x.pinned})))}>{s.pinned?"Desafixar":"Fixar"}</button>
   <button type="button" disabled={s.id===active.id||(generating&&s.id===jobSession)} onClick={()=>setStore(old=>patchConversation(old,s.id,x=>({...x,archived:!x.archived})))}>{s.archived?"Restaurar":"Arquivar"}</button>
   <button type="button" disabled={s.id===active.id||(generating&&s.id===jobSession)} onClick={()=>{if(window.confirm("Excluir permanentemente esta conversa local?")){onDeleteSession(s.id);setStore(old=>({...old,sessions:old.sessions.filter(x=>x.id!==s.id)}));}}}>Excluir</button>
  </article>)}
  <button type="button" onClick={exportChat}>Exportar conversa atual</button>
  {attachment&&<p>Anexos mantidos nesta sessão enquanto o aplicativo permanecer aberto.</p>}
 </section>}
 {settingsTarget&&createPortal(<div className="chat-settings-fields"><label>Largura da barra <input type="range" min={40} max={100} value={bar.width} onChange={e=>setBar(p=>({...p,width:Number(e.target.value)}))}/></label><label>Transparência <input type="range" min={0} max={90} value={bar.transparency} onChange={e=>setBar(p=>({...p,transparency:Number(e.target.value)}))}/></label><label><input type="checkbox" checked={bar.preview} onChange={e=>setBar(p=>({...p,preview:e.target.checked}))}/>Prévia dos anexos</label><label><input type="checkbox" checked={bar.sound.enabled} onChange={e=>setBar(p=>({...p,sound:{...p.sound,enabled:e.target.checked}}))}/>Sons da Chatbar</label><label>Volume dos sons <input type="range" min={0} max={100} value={bar.sound.volume} onChange={e=>setBar(p=>({...p,sound:{...p.sound,volume:Number(e.target.value)}}))}/></label><button type="button" onClick={()=>setBar({...barDefaults})}>Restaurar barra</button><label><input type="checkbox" checked={motion} onChange={e=>changeMotion(e.target.checked)}/> Animações do chat</label><button disabled={loading||generating} onClick={() => void refresh()}>Buscar modelos</button>{routing&&<p>Recomendação: {routing.provider??"ollama"} / {routing.model} · {routing.context_tokens} tokens solicitados (contexto efetivo não confirmado). <button disabled={generating} onClick={clearRouting}>Voltar à seleção manual</button></p>}<label>Estilo de resposta <select aria-label="Estilo de resposta" value={style} disabled={generating} onChange={e=>changeStyle(e.target.value as ChatStyle)}><option value="standard">Padrão (personalização desativada)</option><option value="concise">Resumido</option><option value="step_by_step">Passo a passo</option></select></label><button disabled={dictating || capturing} onClick={clearChat}>Nova conversa</button><button type="button" disabled={generating||embeddingLoading||attachments.length>0} onClick={()=>{onOpenConversation?.();void chooseEmbedding();}}>Selecionar embedding salvo</button>{activeEmbedding&&<button type="button" disabled={generating} onClick={()=>setEmbeddingSelection(null)}>Desativar seleção semântica</button>}<button type="button" disabled={!message.trim()||generating||dictating||capturing||developerSource!==null||!!draftBlock} onClick={()=>{openDeveloper(developerRoute?.source??message);onOpenConversation?.();}}>Revisar rascunho com Developer</button><p>Contexto da sessão: até oito turnos anteriores, conforme espaço disponível, com até 1.000 caracteres por mensagem. Imagens podem limitar o histórico.</p><label><input type="checkbox" checked={useMemory} disabled={generating} onChange={e=>setUseMemory(e.target.checked)}/>Buscar memória local para a próxima resposta</label>{useMemory&&<label>Buscar trechos de memória <input value={memoryQuery} maxLength={500} disabled={generating} onChange={e=>setMemoryQuery(e.target.value)}/></label>}</div>,settingsTarget)}
 {(showTranscript || history.length > 0 || (visibleJob&&(generating||answer))) && <div ref={scrollRef} className="chat-transcript" hidden={!showTranscript} aria-label="Conversa" onScroll={e=>{const el=e.currentTarget;position.current=el.scrollTop;follow.current=el.scrollHeight-el.scrollTop-el.clientHeight<32;if(follow.current)setNewBelow(false);lastScroll.current={id:active.id,offset:el.scrollTop,loaded:limit};if(scrollSaveTimer.current!==undefined)clearTimeout(scrollSaveTimer.current);scrollSaveTimer.current=window.setTimeout(flushReadingPosition,150);}}>
 {showTranscript&&!history.length&&!(visibleJob&&(generating||answer))&&<p className="chat-empty">Como posso ajudar?</p>}
 {history.length>limit&&!findText&&<button type="button" onClick={()=>{const el=scrollRef.current;const height=el?.scrollHeight??0,top=el?.scrollTop??0;setLimit(x=>x+50);requestAnimationFrame(()=>{if(el)el.scrollTop=top+el.scrollHeight-height;});}}>Carregar mensagens anteriores</button>}
 {(findText?history.filter(t=>(t.user+" "+t.assistant).toLocaleLowerCase().includes(findText.toLocaleLowerCase())):history.slice(-limit)).map((turn,index)=><article key={turn.id} className="chat-turn">
 {messageSides.map(side=>{
  const author=side==="user"?"Você":"NEXUS";
  return <div key={side} className={`chat-message ${side}`}>
   <span>{author}</span>{side==="assistant"?<ChatMarkdown text={turn[side]}/>:<p>{turn[side]}</p>}
   <div className="chat-message-controls">
    <select className="chat-reaction-select" aria-label={`Sua reação à mensagem de ${author}, turno ${index+1}`} value={turn.reactions?.[side]??""} onChange={event=>{
     const selected=reactions.find(item=>item.emoji===event.target.value);
     setHistory(previous=>setReaction(previous,turn.id,side,selected?.emoji));
    }}>
     <option value="">Sem reação</option>
     {reactions.map(item=><option key={item.emoji} value={item.emoji}>{item.emoji} {item.label}</option>)}
    </select>
   <div className="message-actions"><button type="button" onClick={()=>void navigator.clipboard.writeText(turn[side]).catch(()=>setError("Não foi possível copiar."))}>Copiar</button><button type="button" disabled={reading||dictating||!nativeVoice.synthesis} onClick={()=>void readMessage(turn[side])}>Ouvir trecho</button><button type="button" onClick={()=>void saveMessage(turn[side])}>Salvar na memória</button>{side==="user"&&<><button type="button" disabled={dictating||capturing} onClick={()=>fork(turn,true)}>Editar em ramificação</button><details className="chat-message-extra"><summary>Mais ações</summary><button type="button" disabled={generating||dictating||capturing||developerSource!==null||!turn.user.trim()} onClick={()=>openDeveloper(turn.user)}>Revisar com Developer</button></details></>}{side==="assistant"&&<button type="button" disabled={dictating||capturing} onClick={()=>fork(turn,false)}>Refazer em ramificação</button>}</div>
   </div>
  </div>;
 })}
 </article>)}
 {visibleJob&&generating&&pendingUser&&<div className="chat-message user"><span>Você</span><p>{pendingUser}</p></div>}
 {visibleJob&&(generating || answer) && <div className="chat-message assistant"><span>NEXUS</span><ChatMarkdown text={answer || "NEXUS está respondendo…"}/></div>}
 </div>}
 {showTranscript&&newBelow&&<button type="button" className="chat-new-messages" onClick={goEnd}>Novas mensagens ↓</button>}
 {visibleJob&&excerpts.length > 0 && <details><summary>Trechos usados na última resposta ({excerpts.length})</summary><ul>{excerpts.map(item=><li key={item.id}>{item.text}</li>)}</ul></details>}
 {generating && <span role="status">{visibleJob?"Gerando resposta local…":"Uma resposta está sendo gerada em outra conversa."}</span>}
 {cancelStatus&&<p role="status">{cancelStatus}</p>}
 {visibleJob&&contextStatus && <p role="status">{contextStatus}</p>}
 {error && <p className="chat-error" role="alert">{error}</p>}
 {voiceTarget&&createPortal(<><section><h2>Ditado local</h2><p role="status">{voiceCheck==="checking"?"Verificando…":nativeVoice.dictation?"Ditado disponível":"Ditado local indisponível"}</p>{nativeVoice.dictationMissing?.length?<ul>{nativeVoice.dictationMissing.map((item,i)=><li key={i}>{item}</li>)}</ul>:null}<button type="button" disabled={voiceCheck==="checking"} onClick={()=>void checkVoice()}>Verificar voz e microfone</button></section>
   <VoicePreviewPanel reply={history.at(-1)?.assistant} replyId={history.at(-1)?.id} conversationId={active.id} nativeAvailable={nativeVoice.synthesis} neuralVoices={nativeVoice.neuralVoices} disabled={dictating||voiceExchange||reading} onActivity={onSpeaking}/></>,voiceTarget)}
 {model&&modelStatus&&!routing&&<p className="chat-error" role="status">{modelStatus} <button type="button" disabled={loading||generating} onClick={()=>void refresh()}>Atualizar modelos</button></p>}
  {!model && <div className="chat-settings">
   <span role="status">{loading ? "Buscando modelos locais…" : "Sem modelo, pergunte sobre o funcionamento do NEXUS. Exemplo: Você tem voz?"}</span>
   {!loading && <button type="button" disabled={generating} onClick={() => void refresh()}>Tentar buscar modelos</button>}
 </div>}
 {attachmentError && <p className="chat-error" role="alert">{attachmentError}</p>}
 {attachments.length>0&&<div className="chat-settings" aria-label="Anexos selecionados"><label><input type="checkbox" checked={blockTransfer} disabled={generating||(!blockTransfer&&uploadAvailable!==true)} onChange={e=>setUploadChoice(e.target.checked?snapshotUploadSelection(active.id,attachments):null)}/> Transferir em blocos nesta solicitação (arquivos temporários locais)</label>{uploadSelectionChanged&&<p role="alert">Os anexos mudaram. Desmarque e confirme novamente o modo de transferência antes de enviar.</p>}{uploadAvailable===false&&<p>Transferência em blocos indisponível; envio inline preservado.</p>}{uploadProgress&&<p role="status">{uploadProgress}</p>}{attachments.map((a,i)=><p key={i} role="status">{bar.preview&&(a.kind==="png"||a.kind==="jpeg")&&<AttachmentPreview file={a.file}/>} {a.file.name} · {Math.ceil(a.file.size/1024)} KiB <button type="button" disabled={generating} onClick={()=>{cue("remove");setAttachments(old=>old.filter((_,n)=>n!==i));}}>Remover</button></p>)}</div>}
 {useMemory&&<div className="chat-memory-request">
    <label>Buscar memória nesta resposta <input aria-label="Consulta de memória da mensagem" value={memoryQuery} maxLength={500} disabled={generating} onChange={e=>setMemoryQuery(e.target.value)}/></label>
    <button type="button" disabled={generating} onClick={()=>{setUseMemory(false);setMemoryQuery("");setError("");}}>Desativar busca</button>
  </div>}
 {activeEmbedding&&<p role="status" className="chat-memory-request">Seleção semântica local: {activeEmbedding.label}. <button type="button" disabled={generating} onClick={()=>setEmbeddingSelection(null)}>Desativar</button></p>}
  {sendBlock&&!generating&&<p className="chat-send-block" role="status">{sendBlock}</p>}
  {voiceExchange&&reading&&<p role="status">NEXUS respondendo por voz <button type="button" onClick={stopVoiceReply}>Parar áudio</button></p>}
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
   <input ref={fileInput} type="file" accept={attachmentAccept} multiple hidden
     onChange={event => {
       const files=Array.from(event.target.files??[]);
       if(files.length)onAttachFiles(files);
       event.target.value="";
     }}/>
   <input ref={el=>{folderInput.current=el;el?.setAttribute("webkitdirectory","");}} type="file" multiple hidden onChange={e=>{const selected=Array.from(e.target.files??[]);e.target.value="";void attachFolder(selected);}}/>
   <button type="button" className="chat-attach" aria-label="Anexar arquivo" title="Anexar arquivo"
     disabled={generating} aria-expanded={attachMenu} onClick={() => {cue("attach");setAttachMenu(v=>!v);}}><Paperclip size={19} aria-hidden="true"/></button>
   <select className="chat-model" aria-label="Modelo do chat" value={model} disabled={generating||loading||!!(routing?.provider&&routing.provider!=="ollama")} onChange={e=>{clearRouting();setModel(e.target.value);}}><option value="">Sem modelo · Consultas operacionais</option>{Array.from(new Set([...models,...(model?[model]:[])])).map(m=><option key={m} value={m}>{m}</option>)}</select>
 <LocalDictation nativeAvailable={nativeVoice.dictation} missing={nativeVoice.dictationMissing} microphones={nativeVoice.microphones} checkStatus={voiceCheck} onCheck={checkVoice} disabled={generating||reading||voiceExchange||!visible} recording={dictating} setRecording={setDictating} visible={visible}
   conversationAvailable={visible&&nativeVoice.dictation&&nativeVoice.synthesis&&!!model&&!message.trim()&&!attachments.length&&!useMemory&&!capturing&&!generating&&!reading&&!voiceExchange}
   onConversation={text=>setPendingVoice({text:text.trim().slice(0,4000),session:active.id,model,routing})}
   onTranscript={text=>setMessage(previous=>[previous,text].filter(Boolean).join("\n").slice(0,16000))}/>
   {generating?<button type="button" className="send-button" aria-label="Interromper geração" disabled={cancelRequested} onClick={()=>void cancelGeneration()}><Square size={17} aria-hidden="true"/></button>:<button type="submit" className="send-button" aria-label={explicitDeveloper?"Revisar tarefa Developer":"Enviar mensagem"}
     title={sendBlock||(!message.trim()?"Escreva uma mensagem":explicitDeveloper?"Revisar tarefa Developer":"Enviar mensagem")} disabled={!!sendBlock||!message.trim()}>
     <ArrowUp size={17} aria-hidden="true"/>
   </button>}
 </form>
 {developerRoute?.kind==="suggested"&&message.trim()&&<button type="button" disabled={generating||dictating||capturing||developerSource!==null||!!draftBlock} onClick={()=>openDeveloper(developerRoute.source)}>Revisar tarefa com Developer</button>}
 {developerRoute?.kind==="suggested"&&<p role="status">{draftBlock||"Developer pode preparar esta tarefa. Enviar continua sendo conversa normal."}</p>}
 {explicitDeveloper&&!draftBlock&&<p role="status">Enter abre a revisão Developer; não envia ao modelo nem executa a tarefa. O texto original fica no campo de mensagem.</p>}
 {developerSource!==null&&<div hidden={developerSource.session!==active.id}><DeveloperHandoff source={developerSource.source} onClose={()=>setDeveloperSource(null)} onCreated={id=>setStore(old=>linkDeveloperRecord(old,developerSource.session,id))}/></div>}
 {developerSource!==null&&developerSource.session!==active.id&&<p role="status">Revisão Developer aberta em outra conversa. Volte à conversa de origem para concluí-la.</p>}
 {visible&&<DeveloperTaskTracker key={active.id} ids={developerRecordIds(active.developerRecordIds)}/>}
 {attachMenu&&<section className="attachment-menu" aria-label="Tipos de anexos">
  <button type="button" onClick={()=>{setAttachMenu(false);fileInput.current?.click();}}>Documentos, imagens e código</button>
  <button type="button" onClick={()=>{setAttachMenu(false);fileInput.current?.click();}}>Áudio ou vídeo</button>
  <button type="button" disabled={capturing||generating} onClick={openFolder}>{preparedInput?.action==="folder.select"?"Abrir seletor de pasta autorizado":"Pasta local"}</button>
  <button type="button" disabled={capturing||generating} onClick={()=>void captureScreen()}>{preparedInput?.action==="screen.capture"?"Abrir seletor de tela autorizado":"Captura de tela"}</button>
  <button type="button" onClick={()=>{setAttachMenu(false);setPreparedInput(null);preparation.current++;setUnsupported("");}}>Fechar</button>
  {unsupported&&<p role="status">{unsupported}</p>}<small>Áudio: amostra inicial de 15 s. Vídeo: primeiro quadro e amostra de áudio. Dependem de ferramentas locais.</small>
 </section>}
 <p id="chat-send-shortcut" className="chat-shortcut">Enter envia · Shift+Enter quebra linha · Arraste arquivos para anexar</p>
 </div>
 {showTranscript&&<ChatPresence activityLabel={activityLabel}/>}
 </section>;
}
