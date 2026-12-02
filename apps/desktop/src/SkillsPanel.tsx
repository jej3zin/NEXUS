import {useState} from "react";
import {invoke} from "@tauri-apps/api/core";

type Skill = {slug:string;version:number;description:string;operation:string;learning_id:string;source_digest:string;state:string;active:boolean;dependencies_ready:boolean;capabilities:string[];evaluation:{passed:number;total:number;suite:string}|null;review_note:string|null;dependencies:{slug:string;version:number}[];fixtures:{text:string;expected:unknown}[]};
type Learning = {id:string;state:string;kind:string;content:string};
type Event = {id:number;slug:string;version:number;action:string;timestamp:string};
export function SkillsPanel(){
 const [items,setItems]=useState<Skill[]>([]);
 const [sources,setSources]=useState<Learning[]>([]);
 const [events,setEvents]=useState<Event[]>([]);
 const [slug,setSlug]=useState("");
 const [description,setDescription]=useState("");
 const [kind,setKind]=useState("text.normalize");
 const [learning,setLearning]=useState("");
 const [dependencies,setDependencies]=useState("[]");
 const [fixtures,setFixtures]=useState("[]");
 const [baseline,setBaseline]=useState("1");
 const [model,setModel]=useState("");
 const [note,setNote]=useState("");
 const [input,setInput]=useState("");
 const [output,setOutput]=useState("");
 const [status,setStatus]=useState("");
 const [busy,setBusy]=useState(false);

 async function call<T>(action:string,item?:Skill,payload:unknown={}){
  return invoke<T>("backend_skills",{action,slug:item?.slug??"",version:item?.version??0,payload});
 }
 async function refresh(){
  setItems(await call<Skill[]>("list"));
  setEvents(await call<Event[]>("audit"));
 }
 async function run(action:string,item?:Skill,decision?:"approved"|"rejected"){
  if(busy)return;
  if(["review","activate","deactivate"].includes(action)){
   if(!item||!window.confirm("Confirmar "+action+" da habilidade "+item.slug+" v"+item.version+"? "+(action==="activate"?"Substitui a versão ativa, se houver.":"")))return;
  }
  setBusy(true);setStatus("");setOutput("");
  try{
   if(action==="sources"){
    const proposals=await invoke<Learning[]>("backend_learning",{action:"list",item:"",payload:{}});
    setSources(proposals.filter(p=>p.state==="approved"));
   }else if(action==="suggest"){
    const suggestion=await call<{kind:string;description:string}>("suggest",undefined,{learning_id:learning,model});
    setKind(suggestion.kind);setDescription(suggestion.description);setStatus("Sugestão local; revise antes de criar o rascunho.");
   }else if(action==="propose"){
    await call("propose",undefined,{slug,description,kind,learning_id:learning,dependencies:JSON.parse(dependencies),fixtures:JSON.parse(fixtures)});
    setStatus("Nova versão criada em rascunho.");
    await refresh();
   }else if(action==="list"){
    await refresh();
   }else if(item){
    const payload=action==="review"?{decision,note,confirmed:true}:action==="run"?{text:input}:action==="compare"?{baseline:Number(baseline)}:["activate","deactivate"].includes(action)?{confirmed:true}:{};
    const result=await call(action,item,payload);
    if(action==="run"||action==="compare")setOutput(JSON.stringify(result,null,2));
    if(action==="review")setNote("");
    await refresh();
    setStatus("Operação concluída.");
   }
  }catch{setStatus("Operação indisponível ou negada. Verifique o Guardian, a origem e o estado da habilidade.");}
  finally{setBusy(false);}
 }
 return <section><h2>Habilidades e evolução supervisionada</h2>
 <p>Habilidades declarativas locais. Aprovação e ativação são etapas distintas. Nenhuma habilidade concede permissões.</p>
 <button disabled={busy} onClick={()=>run("sources")}>Buscar aprendizados aprovados</button>
 <label>Origem revisada <select disabled={busy} value={learning} onChange={e=>setLearning(e.target.value)}><option value="">Selecione</option>{sources.map(s=><option key={s.id} value={s.id}>{s.kind}: {s.content.slice(0,100)}</option>)}</select></label>
 <label>Identificador <input disabled={busy} maxLength={40} value={slug} onChange={e=>setSlug(e.target.value)}/></label>
 <label>Descrição <textarea disabled={busy} maxLength={500} value={description} onChange={e=>setDescription(e.target.value)}/></label>
 <label>Operação <select disabled={busy} value={kind} onChange={e=>setKind(e.target.value)}><option value="text.normalize">Normalizar texto</option><option value="text.lower">Minúsculas</option><option value="text.upper">Maiúsculas</option><option value="text.words">Contar palavras</option><option value="memory.count">Contar até cinco correspondências na memória</option></select></label>
 <label>Modelo Ollama local <input disabled={busy} maxLength={200} value={model} onChange={e=>setModel(e.target.value)}/></label>
 <button disabled={busy||!learning||!model.trim()} onClick={()=>{if(window.confirm("Enviar trecho do aprendizado aprovado ao modelo local, somente para sugestão?"))run("suggest");}}>Sugerir habilidade com IA</button>
 <label>Dependências fixadas (JSON, até 3; campos slug e version) <textarea disabled={busy} maxLength={1000} value={dependencies} onChange={e=>setDependencies(e.target.value)}/></label>
 <label>Casos de avaliação (JSON, até 8; exemplo: entrada text e saída expected) <textarea disabled={busy} maxLength={8000} value={fixtures} onChange={e=>setFixtures(e.target.value)}/></label>
 <button disabled={busy||!learning||!description.trim()||!/^[a-z][a-z0-9-]{0,39}$/.test(slug)} onClick={()=>run("propose")}>Propor nova versão</button>
 <button disabled={busy} onClick={()=>run("list")}>Atualizar catálogo</button>
 <label>Justificativa da revisão <textarea disabled={busy} maxLength={1000} value={note} onChange={e=>setNote(e.target.value)}/></label>
 <label>Entrada para execução <textarea disabled={busy} maxLength={200} value={input} onChange={e=>setInput(e.target.value)}/></label>
 <label>Versão de referência <input type="number" min="1" max="100" value={baseline} disabled={busy} onChange={e=>setBaseline(e.target.value)}/></label>
 <p role="status">{status}</p>
 {items.map(item=><article key={item.slug+":"+item.version}><h3>{item.slug} v{item.version} — {item.active?(item.dependencies_ready?"Ativa":"Ativa — dependência indisponível"):item.state}</h3><p>{item.description}</p><p>{item.operation} · Capacidades: {item.capabilities.join(", ")||"nenhuma adicional"}</p><small>Aprendizado: {item.learning_id} · SHA-256: {item.source_digest}</small>
 {item.evaluation&&<p>Avaliação simulada: {item.evaluation.passed}/{item.evaluation.total} ({item.evaluation.suite})</p>}{item.review_note&&<p>Revisão: {item.review_note}</p>}
 <p>Dependências: {item.dependencies.map(d=>d.slug+" v"+d.version).join(", ")||"nenhuma"}</p><p>Casos personalizados: {item.fixtures.length}</p>
 <button disabled={busy||!item.fixtures.length||Number(baseline)===item.version||!Number.isInteger(Number(baseline))||Number(baseline)<1||Number(baseline)>100} onClick={()=>run("compare",item)}>Comparar versões</button>
 <button disabled={busy||item.state!=="draft"} onClick={()=>run("evaluate",item)}>Avaliar</button>
 <button disabled={busy||item.state!=="validated"||!note.trim()} onClick={()=>run("review",item,"approved")}>Aprovar</button>
 <button disabled={busy||item.state!=="validated"||!note.trim()} onClick={()=>run("review",item,"rejected")}>Rejeitar</button>
 <button disabled={busy||item.state!=="approved"||item.active} onClick={()=>run("activate",item)}>Ativar / restaurar versão</button>
 <button disabled={busy||!item.active} onClick={()=>run("deactivate",item)}>Desativar</button>
 <button disabled={busy||!item.active||!item.dependencies_ready||!input.trim()} onClick={()=>run("run",item)}>Executar</button></article>)}
 {output&&<pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{output}</pre>}
 <h3>Histórico recente</h3>{events.map(e=><p key={e.id}>{e.timestamp} · {e.slug} v{e.version}: {e.action}</p>)}
 </section>;
}
