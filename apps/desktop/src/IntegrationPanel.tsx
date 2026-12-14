import React, {useState} from "react";
import {invoke} from "@tauri-apps/api/core";
export function IntegrationPanel(){
 const [catalog,setCatalog]=useState<{
  name:string;
  id:string;
  release:string;
  revision:string;
  license_reported:string;
  scope:string;
  strategy:string;
 }[]>([]);

 const [catalogStatus,setCatalogStatus]=useState("");

 async function loadCatalog(){
  setBusy(true);
  setCatalog([]);
  setCatalogStatus("");

  try{
   const data=await invoke<{
    schema_version:number;
    technologies:typeof catalog
   }>("backend_integrations",{
    action:"technologies",
    enabled:false,
    query:""
   });

   if(data.schema_version!==2||!Array.isArray(data.technologies)){
    throw new Error("Invalid catalog");
   }

   setCatalog(data.technologies);
   setCatalogStatus(
    "Inventário histórico. Licenças e segurança ainda não certificadas."
   );
  }catch{
   setCatalogStatus(
    "Catálogo indisponível ou não autorizado."
   );
  }finally{
   setBusy(false);
  }
 }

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
  <summary>Catálogo de tecnologias</summary>
  <p>Inventário informativo, sem instalação ou ativação automática.</p>
  <button disabled={busy} onClick={()=>void loadCatalog()}>
   Consultar tecnologias
  </button>
  <p role="status">{catalogStatus}</p>
  {catalog.map(item=><article key={item.id}>
   <h4>{item.name} · {item.release}</h4>
   <p>{item.scope}</p>
   <p>Licença declarada: {item.license_reported}</p>
   <p>Estratégia: {item.strategy}</p>
   <p>Revisão: <code>{item.revision}</code></p>
  </article>)}
 </details>
<button disabled={busy} onClick={()=>run("list")}>Atualizar plugins</button>{items.map(p=><article key={p.id}><p>{p.id} · {p.version} · {p.protocol} · {p.enabled?"Ativo":"Desativado"}</p>{p.id==="memory-search"&&<button disabled={busy} onClick={()=>{if(p.enabled||window.confirm("Ativar pesquisa local de memória?"))run("toggle",!p.enabled);}}>{p.enabled?"Desativar":"Ativar"}</button>}</article>)}<label>Consulta <input value={query} maxLength={200} onChange={e=>setQuery(e.target.value)}/></label><button disabled={busy||!query.trim()||!items.some(p=>p.id==="memory-search"&&p.enabled)} onClick={()=>run("invoke")}>Pesquisar com plugin</button><button disabled={busy} onClick={()=>{if(window.confirm("Permitir uma consulta HTTPS à API pública do GitHub?"))run("github",true);}}>Consultar GitHub</button><pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{result}</pre></section>;
}
