import {useState} from "react";
import {invoke} from "@tauri-apps/api/core";
type Memory={id:string;content:string;source:string;layer:string;revision:number;pinned:boolean;review_after:string|null;digest:string};
export function AdvancedMemoryPanel(){
 const [query,setQuery]=useState("");
 const [archived,setArchived]=useState(false);
 const [items,setItems]=useState<Memory[]>([]);
 const [selected,setSelected]=useState<Memory|null>(null);
 const [id,setId]=useState("");
 const [layer,setLayer]=useState("semantic");
 const [pinned,setPinned]=useState(false);
 const [date,setDate]=useState("");
 const [right,setRight]=useState("");
 const [relation,setRelation]=useState("relates");
 const [provenance,setProvenance]=useState("");
 const [output,setOutput]=useState("");
 const [status,setStatus]=useState("");
 const [busy,setBusy]=useState(false);
 async function call<T>(action:string,item="",payload:unknown={}){
  return invoke<T>("backend_advanced_memory",{action,item,payload});
 }
 function choose(record:Memory){
  setSelected(record);setId(record.id);setLayer(record.layer==="unclassified"?"semantic":record.layer);setPinned(record.pinned);setDate(record.review_after??"");
 }
 async function run(action:string,item=""){
  if(busy)return;
  if(["classify","link"].includes(action)&&!window.confirm("Confirmar "+action+"? O conteúdo original da memória não será alterado."))return;
  setBusy(true);setStatus("");setOutput("");
  try{
   if(action==="search"){
    const result=await call<{items:Memory[];candidate_count:number}>("search","",{query,include_archived:archived});
    setItems(result.items);setStatus("Janela analisada: "+result.candidate_count+" registros.");
   }else if(action==="get"){choose(await call<Memory>("get",item||id));}
   else if(action==="classify"&&selected){
    choose(await call<Memory>("classify",selected.id,{layer,pinned,review_after:date||null,expected_revision:selected.revision,confirmed:true}));
    setStatus("Classificação atualizada.");
   }else if(action==="link"&&selected){
    setOutput(JSON.stringify(await call("link","",{left:selected.id,right,relation,provenance,confirmed:true}),null,2));
   }else {
    setOutput(JSON.stringify(await call(action,item),null,2));
   }
  }catch{setStatus("Operação negada, indisponível ou versão desatualizada. Consulte a memória novamente antes de editar.");}
  finally{setBusy(false);}
 }
 return <section><h2>Memória avançada</h2>
 <p>Classificação local, relações declaradas e revisão de retenção. A pesquisa atual combina termos e relações sobre até 500 registros recentes; não comprova causalidade.</p>
 <label>Consulta <input maxLength={500} disabled={busy} value={query} onChange={e=>setQuery(e.target.value)}/></label>
 <label><input type="checkbox" disabled={busy} checked={archived} onChange={e=>setArchived(e.target.checked)}/>Incluir arquivadas na pesquisa avançada</label>
 <button disabled={busy||!query.trim()} onClick={()=>run("search")}>Pesquisar</button>
 <button disabled={busy} onClick={()=>run("review")}>Memórias para revisão</button>
 <button disabled={busy} onClick={()=>run("duplicates")}>Duplicatas exatas</button>
 {items.map(m=><article key={m.id}><p>{m.layer} · {m.content.slice(0,300)}</p><button disabled={busy} onClick={()=>run("get",m.id)}>Selecionar memória</button></article>)}
 <label>UUID da memória <input maxLength={36} disabled={busy} value={id} onChange={e=>{setId(e.target.value);setSelected(null);}}/></label>
 <button disabled={busy||id.length!==36} onClick={()=>run("get")}>Consultar memória</button>
 {selected&&<article><h3>Memória selecionada</h3><p>Origem: {selected.source} · Revisão {selected.revision}</p><pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{selected.content}</pre>
 <label>Camada <select disabled={busy} value={layer} onChange={e=>setLayer(e.target.value)}>{["episodic","semantic","personal","operational","procedural","archived"].map(x=><option key={x}>{x}</option>)}</select></label>
 <label><input type="checkbox" checked={pinned} disabled={busy} onChange={e=>setPinned(e.target.checked)}/>Fixar memória contra arquivamento</label>
 <label>Revisar a partir de <input type="date" value={date} disabled={busy} onChange={e=>setDate(e.target.value)}/></label>
 <button disabled={busy} onClick={()=>run("classify")}>Salvar classificação</button>
 <button disabled={busy} onClick={()=>run("graph",selected.id)}>Consultar relações</button>
 <label>UUID da memória relacionada <input maxLength={36} value={right} disabled={busy} onChange={e=>setRight(e.target.value)}/></label>
 <label>Relação <select value={relation} disabled={busy} onChange={e=>setRelation(e.target.value)}>{["supports","contradicts","relates","duplicates"].map(x=><option key={x}>{x}</option>)}</select></label>
 <label>Proveniência da relação <textarea maxLength={500} value={provenance} disabled={busy} onChange={e=>setProvenance(e.target.value)}/></label>
 <button disabled={busy||right.length!==36||right===selected.id||!provenance.trim()} onClick={()=>run("link")}>Registrar relação</button>
 </article>}
 <p role="status">{status}</p>{output&&<pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{output}</pre>}
 </section>;
}
