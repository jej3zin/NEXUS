import React, {useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {SpectralFigure} from "./SpectralViews";
type Resources = {reserve_mib?: number | null;cpu:{logical:number|null;load:number[]|null};ram:{total:number;available:number}|null;disk:{total:number;free:number};gpu:{name:string;total_mib:number;used_mib:number;utilization:number;temperature_c?:number|null;power_w?:number|null}[]};
export function ResourcesPanel({ visible }: { visible: boolean }){
 const [data,setData]=useState<Resources|null>(null);
 const [error,setError]=useState("");
 const [reservationError,setReservationError]=useState("");
 const [reservationBusy,setReservationBusy]=useState(false);
 const [draftReserve,setDraftReserve]=useState("");

 async function applyReservation(event: React.FormEvent) {
  event.preventDefault();
  const reserveMib=Number(draftReserve);
  if (reservationBusy || !Number.isInteger(reserveMib) || !window.confirm(
    `Exigir pelo menos ${reserveMib} MiB livres antes de iniciar uma operação compatível?`
  )) return;
  setReservationBusy(true);
  setReservationError("");
  try {
   const result=await invoke<{reserve_mib:number}>("backend_resource_reservation",{reserveMib});
   setData(previous=>previous&&{...previous,reserve_mib:result.reserve_mib});
   setDraftReserve("");
  } catch (failure) {
   setReservationError(typeof failure==="string"?failure:"Reserva não aplicada.");
  } finally {
   setReservationBusy(false);
  }
 }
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
    {data.gpu.length===0?<div><dt>GPU NVIDIA</dt><dd>Não detectada ou indisponível.</dd></div>:data.gpu.map((g,i)=>
      <div key={i}><dt>{g.name}</dt><dd>{g.used_mib} / {g.total_mib} MiB VRAM · {g.utilization}% GPU</dd>
        <dd><meter aria-label={`Utilização de ${g.name}`} max={100} value={g.utilization}/></dd>
        <dd>Temperatura · {g.temperature_c == null ? "Indisponível" : `${g.temperature_c} °C`}</dd>
        <dd>Potência · {g.power_w == null ? "Indisponível" : `${g.power_w} W`}</dd></div>)}
  </dl></section>}
  {data && <section>
    <h2>Reserva Vital</h2>
    <p>Memória mínima para admitir operações compatíveis · {data.reserve_mib ?? "Indisponível"}{data.reserve_mib != null ? " MiB" : ""}</p>
    {data.ram && data.reserve_mib != null && <p role="status">{
      data.ram.available < data.reserve_mib * 1024**2 ? "Memória disponível abaixo do limite" : "Memória disponível atende ao limite"
    }</p>}
    <form onSubmit={event=>void applyReservation(event)}>
      <label>Nova reserva (MiB) <input required type="number" min={512}
        max={Math.min(32768,Math.floor((data.ram?.total??0)/1024**2))}
        disabled={!data.ram||reservationBusy} value={draftReserve} onChange={event=>setDraftReserve(event.target.value)}/></label>
      <button type="submit" disabled={reservationBusy||!data.ram||!draftReserve}>Aplicar reserva</button>
    </form>
    {reservationError&&<p role="alert">{reservationError}</p>}
  </section>}
 </>;
}
