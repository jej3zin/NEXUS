import {useEffect,useRef,useState} from "react";
import {Music2,X} from "lucide-react";
import {frequencyBands} from "./audioSpectrum";

import {nextMusicIndex,shuffleMusicRemaining,type Repeat} from "./musicQueue";
const maxTracks=100;
function audioFile(file:File){return file.type.startsWith("audio/")||/\.(mp3|ogg|opus|wav|flac|m4a|aac|webm)$/i.test(file.name);}
export function LocalMusic({open,onClose,onActivity}:{open:boolean;onClose:()=>void;onActivity:(playing:boolean,bands:readonly number[])=>void}){
 const audio=useRef<HTMLAudioElement>(null);
 const input=useRef<HTMLInputElement>(null);
 const context=useRef<AudioContext|null>(null);
 const analyser=useRef<AnalyserNode|null>(null);
 const url=useRef("");
 const request=useRef(0);
 const tracks=useRef<File[]>([]);
 const current=useRef(-1);
 const [queue,setQueue]=useState<File[]>([]);
 const [index,setIndex]=useState(-1);
 const [error,setError]=useState("");
 const [playing,setPlaying]=useState(false);
 const [interruptions,setInterruptions]=useState(0);
 const [buffering,setBuffering]=useState(false);
 const [analyse,setAnalyse]=useState(false);
 const [repeat,setRepeat]=useState<Repeat>("off");
 const [playerKey,setPlayerKey]=useState(0);
 const [volume,setVolume]=useState(()=>{try{const value=localStorage.getItem("nexus.music.volume.v1");if(value===null)return 0.65;const n=Number(value);return Number.isFinite(n)?Math.min(1,Math.max(0,n)):0.65;}catch{return 0.65;}});
 const name=queue[index]?.name??"";
 function updateQueue(next:File[]){tracks.current=next;setQueue(next);}
 function releaseUrl(){if(url.current){URL.revokeObjectURL(url.current);url.current="";}}
 function reset(){
  request.current++;
  audio.current?.pause();
  if(audio.current){audio.current.removeAttribute("src");audio.current.load();}
  releaseUrl();const ctx=context.current;context.current=null;analyser.current=null;
  if(ctx)void ctx.close().catch(()=>{});
  setPlayerKey(n=>n+1);current.current=-1;setIndex(-1);updateQueue([]);
  setPlaying(false);setBuffering(false);setInterruptions(0);onActivity(false,[]);setError("");
 }
 useEffect(()=>()=>{request.current++;audio.current?.pause();if(url.current)URL.revokeObjectURL(url.current);void context.current?.close().catch(()=>{});},[]);
 useEffect(()=>{if(audio.current)audio.current.volume=volume;try{localStorage.setItem("nexus.music.volume.v1",String(volume));}catch{}},[volume,playerKey]);
 useEffect(()=>{
  if(!playing){onActivity(false,[]);return;}
  onActivity(true,[]);
  if(!analyse)return;
  const node=analyser.current;
  if(!node)return;
  const data=new Uint8Array(node.frequencyBinCount);
  function sample(){const ctx=context.current;if(document.hidden||ctx?.state!=="running")return;node!.getByteFrequencyData(data);onActivity(true,frequencyBands(data,ctx.sampleRate,node!.fftSize));}
  // Avoid a continuous animation-frame loop in a software-rendered WebView.
  const timer=window.setInterval(sample,100);
  const visibility=()=>{if(document.hidden)onActivity(true,[]);};
  document.addEventListener("visibilitychange",visibility);
  return()=>{clearInterval(timer);document.removeEventListener("visibilitychange",visibility);};
 },[playing,analyse,onActivity]);
 async function playAt(position:number){
  const el=audio.current,file=tracks.current[position];if(!el||!file)return;
  const generation=++request.current;
  setError("");setPlaying(false);setBuffering(false);setInterruptions(0);el.pause();releaseUrl();
  current.current=position;setIndex(position);
  try{
   // Direct media-element output is the default. The optional audio graph
   // is created only on explicit selection, never required for playback.
   if(analyse&&!context.current){
    const ctx=new AudioContext();context.current=ctx;
    const node=ctx.createAnalyser();node.fftSize=2048;node.smoothingTimeConstant=.72;
    ctx.createMediaElementSource(el).connect(node).connect(ctx.destination);analyser.current=node;
   }
   if(analyse&&context.current?.state!=="running")await context.current?.resume();
   if(generation!==request.current)return;
   url.current=URL.createObjectURL(file);el.src=url.current;el.volume=volume;
   await el.play();
  }catch{if(generation===request.current){setPlaying(false);setError(analyse?"Falha de reprodução/análise. Feche a fila e tente sem o visualizador.":"Não foi possível reproduzir este arquivo. Verifique o formato e a saída de áudio.");}}
 }
 function add(files:File[]){
  const valid=files.filter(audioFile),previous=tracks.current;
  const next=[...previous,...valid].slice(0,maxTracks);
  updateQueue(next);
  if(!previous.length&&next.length)void playAt(0);
  if(valid.length!==files.length||previous.length+valid.length>maxTracks)setError("Alguns arquivos foram ignorados: formato não reconhecido ou limite de 100 faixas.");
 }
 function step(direction:number,automatic=false){
  const next=nextMusicIndex(tracks.current.length,current.current,direction,repeat,automatic);
  if(next!==null)void playAt(next);
  else if(automatic)setPlaying(false);
 }
 function shuffleRemaining(){
  updateQueue(shuffleMusicRemaining(tracks.current,current.current));
 }
 return <section className="local-music" hidden={!open&&!name} aria-label="Música local">
  <audio key={playerKey} ref={audio} controls={!!name} preload="auto"
   onPlay={()=>setPlaying(true)}
   onPlaying={()=>{setPlaying(true);setBuffering(false);}}
   onPause={()=>{setPlaying(false);setBuffering(false);}}
   onWaiting={e=>{if(!e.currentTarget.paused&&url.current){setBuffering(true);setInterruptions(n=>Math.min(n+1,999));}}}
   onEnded={()=>{setPlaying(false);setBuffering(false);step(1,true);}}
   onVolumeChange={e=>setVolume(e.currentTarget.volume)}
   onError={()=>{if(!url.current)return;setPlaying(false);setError("Áudio local indisponível. Selecione outra faixa.");}}/>
  {name&&<span title={name}>{name}</span>}
  {name&&interruptions>0&&<span role="status" title="Eventos de espera do elemento de áudio; não medem diretamente falhas do PipeWire.">{buffering?"Carregando áudio… · ":""}Espera de áudio: {interruptions}</span>}
  <input ref={input} type="file" accept="audio/*,.flac,.opus,.m4a" multiple hidden onChange={e=>{add(Array.from(e.target.files??[]));e.target.value="";}}/>
  <button type="button" onClick={()=>input.current?.click()}><Music2 size={15}/> {queue.length?"Adicionar faixas":"Abrir música local"}</button>
  <button type="button" aria-label="Fechar música local" onClick={()=>{reset();onClose();}}><X size={15}/></button>
  {open&&<div className="music-queue">
   <label><input type="checkbox" checked={analyse} disabled={queue.length>0} onChange={e=>setAnalyse(e.target.checked)}/> Visualizador musical (opcional; configure antes de abrir a fila)</label>
   <label>Repetir <select value={repeat} onChange={e=>setRepeat(e.target.value as Repeat)}><option value="off">Não</option><option value="all">Fila</option><option value="one">Faixa</option></select></label>
   <button type="button" disabled={!queue.length||(index<=0&&repeat!=="all")} onClick={()=>step(-1)}>Anterior</button>
   <button type="button" disabled={!queue.length||(index>=queue.length-1&&repeat!=="all")} onClick={()=>step(1)}>Próxima</button>
   <button type="button" disabled={queue.length-index<3} onClick={shuffleRemaining}>Embaralhar próximas</button>
   <p>Fila da sessão · {queue.length}/{maxTracks} faixas. Os arquivos não são copiados nem enviados.</p>
   <ol>{queue.map((file,i)=><li key={i}><button type="button" aria-current={i===index?"true":undefined} onClick={()=>void playAt(i)}>{file.name}</button></li>)}</ol>
  </div>}
  {error&&<p role="alert">{error}</p>}
 </section>;
}
