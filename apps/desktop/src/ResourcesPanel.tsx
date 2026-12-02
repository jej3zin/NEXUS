import React, {useState} from "react";
import {invoke} from "@tauri-apps/api/core";
type Resources = {cpu:{logical:number|null;load:number[]|null};ram:{total:number;available:number}|null;disk:{total:number;free:number};gpu:{name:string;total_mib:number;used_mib:number;utilization:number}[]};
export function ResourcesPanel({ visible }: { visible: boolean }){
 const [data,setData]=useState<Resources|null>(null);
 const [error,setError]=useState("");
 React.useEffect(()=>{
  if(!visible)return;
  let active=true, busy=false;
  async function refresh(){
   if(!active || busy || document.hidden)return;
   busy=true;
   try{const value=await invoke<Resources>("backend_resources");if(active){setData(value);setError("");}}
   catch{if(active){setData(null);setError("Monitoramento indisponível.");}}
   finally{busy=false;}
  }
  void refresh();
  const timer=setInterval(refresh,5000);
  document.addEventListener("visibilitychange",refresh);
  return ()=>{active=false;clearInterval(timer);document.removeEventListener("visibilitychange",refresh);};
 },[visible]);
 const gib=(n:number)=>(n/1073741824).toFixed(1);
 return <section><h2>Recursos locais</h2><p role="status">{error||(!data?"Consultando…":"Atualização a cada 5 segundos")}</p>{data&&<><p>CPU: {data.cpu.logical??"?"} núcleos lógicos · carga: {data.cpu.load?.map(n=>n.toFixed(2)).join(" / ")??"indisponível"}</p><p>RAM disponível: {data.ram?gib(data.ram.available)+" / "+gib(data.ram.total)+" GiB":"indisponível"}</p><p>Disco livre: {gib(data.disk.free)} / {gib(data.disk.total)} GiB</p>{data.gpu.length===0?<p>GPU NVIDIA não detectada ou indisponível.</p>:data.gpu.map((g,i)=><p key={i}>{g.name}: {g.used_mib} / {g.total_mib} MiB VRAM · {g.utilization}% GPU</p>)}</>}</section>;
}
