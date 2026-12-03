import React, {useState} from "react";
import { ComputePlacementPanel } from "./ComputePlacementPanel";
import {invoke} from "@tauri-apps/api/core";
import {SpectralFigure} from "./SpectralViews";
import {formatFree, formatInodes, validCapacity, type Capacity, type Filesystem} from "./resourceTelemetry";
type Resources = {swap?:Capacity|null;temporary_disk?:Filesystem|null;system_tmp?:Filesystem|null;npu?:number|null;cpu:{logical:number|null;load:number[]|null};ram:{total:number;available:number}|null;disk:{total:number;free:number};gpu:{name:string;total_mib:number;used_mib:number;utilization:number}[]};
function FilesystemMetric({label, sample}: {label:string;sample?:Filesystem|null}){
 return <div><dt>{label}</dt><dd>{formatFree(sample)}</dd>
   {validCapacity(sample) && <dd><meter aria-label={label} max={sample.total} value={sample.free}/></dd>}
   <dd>{formatInodes(sample)}</dd></div>;
}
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
 const local = data ? {
  id: "local",
  name: "Este dispositivo",
  cpu: data.cpu.logical,
  npu: data.npu ?? null,
  ramMib: data.ram ? Math.floor(data.ram.available / 1_048_576) : null,
  gpuMib: data.gpu.length ? Math.max(...data.gpu.map(gpu => Math.max(0, gpu.total_mib - gpu.used_mib))) : null,
 } : null;
 return <>
  <section className="spectral-overview"><SpectralFigure kind="pulse"/><div><h2>Recursos do sistema</h2>
    <p role="status">{error||(!data?"Consultando…":"Amostras globais atualizadas a cada 5 segundos.")}</p></div></section>
  {data&&<section><h2>Telemetria local</h2><dl className="spectral-metrics">
    <div><dt>CPU</dt><dd>{data.cpu.logical??"—"} núcleos lógicos</dd>
      <dd>Carga (1, 5 e 15 min) · {data.cpu.load?.map(n=>n.toFixed(2)).join(" / ")??"Indisponível"}</dd></div>
    <div><dt>RAM disponível</dt><dd>{data.ram?gib(data.ram.available)+" / "+gib(data.ram.total)+" GiB":"Indisponível"}</dd>
      {data.ram && data.ram.total > 0 && <dd><meter aria-label="RAM disponível" max={data.ram.total} value={data.ram.available}/></dd>}</div>
    <div><dt>Disco livre</dt><dd>{gib(data.disk.free)} / {gib(data.disk.total)} GiB</dd>
      {data.disk.total > 0 && <dd><meter aria-label="Disco livre" max={data.disk.total} value={data.disk.free}/></dd>}</div>
    <div><dt>Swap livre</dt><dd>{formatFree(data.swap,true)}</dd>
      {validCapacity(data.swap) && <dd><meter aria-label="Swap livre" max={data.swap.total} value={data.swap.free}/></dd>}</div>
    <FilesystemMetric label="Temporário configurado livre" sample={data.temporary_disk}/>
    <FilesystemMetric label="/tmp do sistema livre" sample={data.system_tmp}/>
    <div><dt>NPU detectada</dt><dd>{data.npu ?? "Indisponível"}</dd></div>
    {data.gpu.length===0?<div><dt>GPU NVIDIA</dt><dd>Não detectada ou indisponível.</dd></div>:data.gpu.map((g,i)=>
      <div key={i}><dt>{g.name}</dt><dd>{g.used_mib} / {g.total_mib} MiB VRAM · {g.utilization}% GPU</dd>
        <dd><meter aria-label={`Utilização de ${g.name}`} max={100} value={g.utilization}/></dd></div>)}
  </dl></section>}
  <ComputePlacementPanel local={local}/>
 </>;
}
