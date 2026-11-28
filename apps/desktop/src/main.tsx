import React, {useState} from "react";
import {createRoot} from "react-dom/client";
import {invoke} from "@tauri-apps/api/core";
import {isHealthy} from "./health";
import "./style.css";
function App(){
 const [status,setStatus]=useState("Não verificado");
 const [busy,setBusy]=useState(false);
 async function check(){
  setBusy(true);
  try {setStatus(isHealthy(await invoke("backend_health"))?"Operacional":"Resposta incompatível");}
  catch {setStatus("Backend indisponível");}
  finally {setBusy(false);}
 }
 return <main><small>NEXUS / FOUNDATION</small><h1>Central de controle</h1><section><h2>Backend local</h2><p role="status">{status}</p><button disabled={busy} onClick={check}>{busy?"Verificando…":"Verificar conexão"}</button></section><p>v0.1.0 · Nenhuma ferramenta de execução habilitada.</p></main>;
}
createRoot(document.getElementById("root")!).render(<App/>);
