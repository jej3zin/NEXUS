import React, {useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {SpectralFigure} from "./SpectralViews";
import {notify} from "./notifications";
export function GuardianPanel(){
 const [stopped,setStopped]=useState<boolean|null>(null);
 const [audit,setAudit]=useState<{id:number;timestamp:string;action:string;decision:string}[]>([]);
 const [error,setError]=useState("");
 const [busy,setBusy]=useState(false);
 async function run(action:string){
  setBusy(true);setError("");
  try {
   const status=await invoke<{stopped:boolean}>("backend_guardian",{action});
   setStopped(status.stopped);
   if(action==="stop"&&status.stopped)notify("warning","Guardian bloqueado","Operações protegidas foram bloqueadas.",{source:"guardian",critical:true});
   if(action==="resume"&&!status.stopped)notify("success","Guardian retomado","Operações permitidas foram retomadas.",{source:"guardian"});
   setAudit(await invoke("backend_guardian",{action:"audit"}));
  } catch {setStopped(null);setError("Guardian indisponível.");}
  finally {setBusy(false);}
 }
 return <><section className="spectral-overview"><SpectralFigure kind="shield" state={stopped===null?"unknown":stopped?"stopped":"active"}/><div><h2>Escudo Espectral</h2><p role="status">{stopped===null?"Não verificado":stopped?"Bloqueado":"Ativo"}</p><button disabled={busy} onClick={()=>run("status")}>Atualizar</button><button disabled={busy} onClick={()=>run("stop")}>Bloquear operações</button><button disabled={busy||stopped!==true} onClick={()=>{if(window.confirm("Retomar operações permitidas?"))run("resume");}}>Retomar</button><p role="alert">{error}</p></div></section><section><h2>Auditoria recente</h2>{audit.map(a=><p key={a.id}>{a.timestamp} — {a.action}: {a.decision}</p>)}</section></>;
}
