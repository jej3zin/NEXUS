import {TechnologyRegistryPanel} from "./TechnologyRegistryPanel";
import {GridSimulationPanel} from "./GridSimulationPanel";
import {DeviceCapabilitiesPanel} from "./DeviceCapabilitiesPanel";
import {FederationExchangePanel} from "./FederationExchangePanel";
import React, {useState} from "react";
import {invoke} from "@tauri-apps/api/core";
export function IntegrationPanel(){
 const [devicesOpen,setDevicesOpen]=useState(false);
 const [items,setItems]=useState<{id:string;version:string;protocol:string;enabled:boolean}[]>([]);
 const [query,setQuery]=useState("");
 const [result,setResult]=useState("");
 const [busy,setBusy]=useState(false);
 async function run(action:string,enabled=false){
  setBusy(true);setResult("");
  try{
   if(action!=="list"){const data=await invoke("backend_integrations",{action,enabled,query});if(action==="invoke"||action==="github")setResult(JSON.stringify(data,null,2));}
   setItems(await invoke<typeof items>("backend_integrations",{action:"list",enabled:false,query:""}));
  }catch{setResult("Integração indisponível ou não autorizada.");}
  finally{setBusy(false);}
 }
 return <section><h2>Integrações</h2>
    <details>
      <summary>Intercâmbio entre instâncias</summary>
      <FederationExchangePanel/>
    </details>
 <details><summary>Catálogo de tecnologias</summary><TechnologyRegistryPanel/></details>
<details>
 <summary>Simulador de robótica</summary>
 <p>Ambiente exclusivamente virtual, sem controle de dispositivos físicos.</p>
 <GridSimulationPanel/>
</details>
<details onToggle={e=>setDevicesOpen(e.currentTarget.open)}>
 <summary>Dispositivos e capacidades</summary>
 {devicesOpen&&<DeviceCapabilitiesPanel visible={true}/>}
</details>
<button disabled={busy} onClick={()=>run("list")}>Atualizar plugins</button>{items.map(p=><article key={p.id}><p>{p.id} · {p.version} · {p.protocol} · {p.enabled?"Ativo":"Desativado"}</p>{p.id==="memory-search"&&<button disabled={busy} onClick={()=>{if(p.enabled||window.confirm("Ativar pesquisa local de memória?"))run("toggle",!p.enabled);}}>{p.enabled?"Desativar":"Ativar"}</button>}</article>)}<label>Consulta <input value={query} maxLength={200} onChange={e=>setQuery(e.target.value)}/></label><button disabled={busy||!query.trim()||!items.some(p=>p.id==="memory-search"&&p.enabled)} onClick={()=>run("invoke")}>Pesquisar com plugin</button><button disabled={busy} onClick={()=>{if(window.confirm("Permitir uma consulta HTTPS à API pública do GitHub?"))run("github",true);}}>Consultar GitHub</button><pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{result}</pre></section>;
}
