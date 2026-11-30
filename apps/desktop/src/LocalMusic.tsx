import {useEffect,useRef,useState} from "react";
import {Music2,X} from "lucide-react";
export function LocalMusic({open,onClose,onActivity}:{open:boolean;onClose:()=>void;onActivity:(playing:boolean,bands:readonly number[])=>void}){
 const audio=useRef<HTMLAudioElement>(null);
 const input=useRef<HTMLInputElement>(null);
 const context=useRef<AudioContext|null>(null);
 const analyser=useRef<AnalyserNode|null>(null);
 const url=useRef("");
 const [name,setName]=useState("");
 const [error,setError]=useState("");
 const [playing,setPlaying]=useState(false);
 function stop(){audio.current?.pause();if(audio.current){audio.current.removeAttribute("src");audio.current.load();}if(url.current){URL.revokeObjectURL(url.current);url.current="";}setName("");setPlaying(false);onActivity(false,[]);}
 useEffect(()=>()=>{if(url.current)URL.revokeObjectURL(url.current);void context.current?.close();},[]);
 useEffect(()=>{
  if(!playing){onActivity(false,[]);return;}
  let frame=0,last=0;
  const data=new Uint8Array(analyser.current?.frequencyBinCount??256);
  const read=(now:number)=>{if(now-last>=50){last=now;const node=analyser.current;if(node&&context.current?.state==="running"){node.getByteFrequencyData(data);const bands=Array.from({length:48},(_,i)=>{const start=Math.floor(i*data.length/48),end=Math.floor((i+1)*data.length/48);let peak=0;for(let j=start;j<end;j++)peak=Math.max(peak,data[j]);return peak/255;});onActivity(true,bands);}else onActivity(true,[]);}frame=requestAnimationFrame(read);};
  const update=()=>{cancelAnimationFrame(frame);if(!document.hidden)frame=requestAnimationFrame(read);else onActivity(true,[]);};
  document.addEventListener("visibilitychange",update);update();return()=>{cancelAnimationFrame(frame);document.removeEventListener("visibilitychange",update);};
 },[playing,onActivity]);
 async function choose(file:File){
  if(!audio.current)return;
  stop();setError("");
  if(!file.type.startsWith("audio/")&&!/\.(mp3|ogg|opus|wav|flac|m4a|aac|webm)$/i.test(file.name)){setError("Formato de áudio não reconhecido.");return;}
  try{const el=audio.current;
   if(!context.current){const ctx=new AudioContext();context.current=ctx;const source=ctx.createMediaElementSource(el);const node=ctx.createAnalyser();node.fftSize=512;node.smoothingTimeConstant=.72;source.connect(node).connect(ctx.destination);analyser.current=node;}
   await context.current.resume();
   url.current=URL.createObjectURL(file);el.src=url.current;setName(file.name);await el.play();
  }catch{setError("Não foi possível reproduzir ou analisar este arquivo local.");}
 }
 return <section className="local-music" hidden={!open&&!name} aria-label="Música local">
  <audio ref={audio} controls={!!name} preload="metadata" onPlaying={()=>setPlaying(true)} onPause={()=>setPlaying(false)} onWaiting={()=>setPlaying(false)} onStalled={()=>setPlaying(false)} onEnded={()=>setPlaying(false)} onError={()=>{setPlaying(false);setError("Áudio local indisponível.");}}/>
  {name&&<span title={name}>{name}</span>}
  <input ref={input} type="file" accept="audio/*,.flac,.opus,.m4a" hidden onChange={e=>{const file=e.target.files?.[0];if(file)void choose(file);e.target.value="";}}/>
  <button type="button" onClick={()=>input.current?.click()}><Music2 size={15}/> {name?"Trocar música":"Abrir música local"}</button>
  <button type="button" aria-label="Fechar música local" onClick={()=>{stop();onClose();}}><X size={15}/></button>
  {error&&<p role="alert">{error}</p>}
 </section>;
}
