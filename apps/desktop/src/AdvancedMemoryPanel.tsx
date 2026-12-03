import {memoryChanged} from "./memoryChanged";
import {useEffect,useRef,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
type EmbeddingProfile={identity:string;profile:{name:string;digest:string;context_tokens:number;tasks:string[]}};
type Memory={id:string;content:string;source:string;layer:string;revision:number;pinned:boolean;review_after:string|null;digest:string};
export function AdvancedMemoryPanel({selection,visible=true}:{selection?:{id:string;seq:number};visible?:boolean}={}){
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
 const handledSelection=useRef(0);
 const [model,setModel]=useState("");
 const [embeddingProvider,setEmbeddingProvider]=useState("ollama");
 const [embeddingDigest,setEmbeddingDigest]=useState("");
 const [embeddingContext,setEmbeddingContext]=useState("4096");
 const [embeddingProfiles,setEmbeddingProfiles]=useState<EmbeddingProfile[]>([]);
 const embeddingValid=/^(sha256:)?[0-9a-f]{64}$/.test(embeddingDigest)&&Number.isInteger(Number(embeddingContext))&&Number(embeddingContext)>=256&&Number(embeddingContext)<=1048576;
 const [legacyIndex,setLegacyIndex]=useState(false);
 const embeddingOptions=legacyIndex?{model}:{model,provider:embeddingProvider,digest:embeddingDigest,context_tokens:Number(embeddingContext)};
 const indexValid=legacyIndex||embeddingValid;
 const [content,setContent]=useState("");
 const [note,setNote]=useState("");
 const [entity,setEntity]=useState("");
 const [base,setBase]=useState("");
 const [preview,setPreview]=useState<{memory_id:string;base_digest:string;note_digest:string;revision:number;status:string;content:string}|null>(null);
 async function call<T>(action:string,item="",payload:unknown={}){
  return invoke<T>("backend_advanced_memory",{action,item,payload});
 }
 function choose(record:Memory){
  setSelected(record);setContent(record.content);setBase(record.digest);setPreview(null);setId(record.id);setLayer(record.layer==="unclassified"?"semantic":record.layer);setPinned(record.pinned);setDate(record.review_after??"");
 }
 useEffect(()=>{if(!visible||busy||!selection||selection.seq===handledSelection.current)return;handledSelection.current=selection.seq;setSelected(null);setContent("");setNote("");setPreview(null);setId(selection.id);void run("get",selection.id);},[selection,visible,busy]);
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
    memoryChanged();setStatus("Classificação atualizada.");
   }else if(action==="link"&&selected){
    setOutput(JSON.stringify(await call("link","",{left:selected.id,right,relation,provenance,confirmed:true}),null,2));memoryChanged();
   }else {
    setOutput(JSON.stringify(await call(action,item),null,2));
   }
  }catch{setStatus("Operação negada, indisponível ou versão desatualizada. Consulte a memória novamente antes de editar.");}
  finally{setBusy(false);}
 }
 async function loadEmbeddingProfiles(){
  if(busy)return;
  setBusy(true);setStatus("");setEmbeddingProfiles([]);
  try{
   const data=await invoke<{installed:{name:string;digest:string}[];profiles:EmbeddingProfile[]}>("backend_model_router",{action:"catalog",payload:{provider:embeddingProvider}});
   const installed=new Set(data.installed.map(p=>p.name+"@"+p.digest));
   setEmbeddingProfiles(data.profiles.filter(p=>installed.has(p.identity)&&p.profile.tasks.includes("embedding")));
   setStatus("Perfis revisados carregados.");
  }catch{setStatus("Catálogo local indisponível ou acesso negado.");}
  finally{setBusy(false);}
 }
 async function extended(action:string){
  if(busy)return;
  const readOnly=["history","exports"].includes(action);
  if(!readOnly&&!window.confirm(action==="delete"?"Excluir memória e histórico local? As cópias Markdown rastreadas precisam ser removidas antes.":action==="clear"?"Remover todos os índices vetoriais derivados, inclusive o cache legado? As memórias originais serão preservadas.":"Confirmar "+action+"? Confira o escopo e os dados selecionados."))return;
  setBusy(true);setOutput("");setStatus("");
  try{
   if(action==="rebuild"||action==="clear"){
    setOutput(JSON.stringify(await call(action,"",action==="rebuild"?{...embeddingOptions,confirmed:true}:{confirmed:true}),null,2));
   }else if(action==="hybrid"){
    const result=await call<{items:Memory[];cached_candidates:number}>("hybrid","",{query,...embeddingOptions,limit:20,confirmed:true});
    setItems(result.items);setStatus("Índice compatível: "+result.cached_candidates+" candidatos; consulta não inclui arquivadas.");
   }else if(selected){
    const expected={expected_digest:selected.digest,expected_revision:selected.revision,confirmed:true};
    let payload:unknown={};
    if(action==="used")payload={confirmed:true};
    else if(action==="revise")payload={...expected,content,note};
    else if(action==="delete")payload=expected;
    else if(action==="consolidate")payload={...expected,keep:right,duplicate:selected.id,note};
    else if(action==="unlink")payload={left:selected.id,right,relation,confirmed:true};
    else if(action==="entity-add"||action==="entity-remove")payload={name:entity,provenance,remove:action==="entity-remove",confirmed:true};
    else if(["export","preview","acknowledge"].includes(action))payload={base_digest:base,confirmed:true};
    else if(action==="import"&&preview)payload={base_digest:preview.base_digest,expected_note:preview.note_digest,revision:preview.revision,note,confirmed:true};
    const result=await call<unknown>(action.startsWith("entity-")?"entity":action,selected.id,payload);
    if(["used","revise","delete","consolidate","unlink","entity-add","entity-remove","import"].includes(action))memoryChanged();
    setOutput(JSON.stringify(result,null,2));
    if(action==="preview")setPreview(result as NonNullable<typeof preview>);
    if(action==="revise"||action==="import"){choose(result as Memory);}
    if(action==="consolidate"){choose(await call<Memory>("get",selected.id));}
    if(action==="delete"){setItems(old=>old.filter(m=>m.id!==selected.id));setSelected(null);setId("");setContent("");setPreview(null);}
   }
   setStatus(old=>old||"Operação concluída.");
  }catch{setStatus("Operação negada, indisponível ou conflitante. Atualize os dados e confirme a versão.");}
  finally{setBusy(false);}
 }
 return <section><h2>Memória avançada</h2>
 <p>Classificação local, relações declaradas e revisão de retenção. Busca textual e relacional sobre até 500 registros recentes, com opção vetorial local; resultados não comprovam causalidade.</p>
 <label>Consulta <input maxLength={500} disabled={busy} value={query} onChange={e=>setQuery(e.target.value)}/></label>
 <label><input type="checkbox" disabled={busy} checked={archived} onChange={e=>setArchived(e.target.checked)}/>Incluir arquivadas na pesquisa avançada</label>
 <button disabled={busy||!query.trim()} onClick={()=>run("search")}>Pesquisar texto e relações</button>
 <label><input type="checkbox" checked={legacyIndex} disabled={busy} onChange={e=>{setLegacyIndex(e.target.checked);setEmbeddingProvider("ollama");setModel("");setEmbeddingDigest("");setEmbeddingProfiles([]);}}/>Usar índice legado Ollama (sem perfil revisado)</label>
 <label>Provedor de embeddings <select disabled={busy||legacyIndex} value={embeddingProvider} onChange={e=>{setEmbeddingProvider(e.target.value);setEmbeddingDigest("");setModel("");setEmbeddingProfiles([]);}}><option value="ollama">Ollama</option><option value="llamacpp">llama.cpp</option><option value="localai">LocalAI</option></select></label>
 <button disabled={busy||legacyIndex} onClick={loadEmbeddingProfiles}>Buscar perfis de embeddings revisados</button>
 <label>Perfil revisado <select disabled={busy||legacyIndex} value={embeddingProfiles.find(p=>p.profile.name===model&&p.profile.digest===embeddingDigest)?.identity??""} onChange={e=>{const p=embeddingProfiles.find(x=>x.identity===e.target.value);setModel(p?.profile.name??"");setEmbeddingDigest(p?.profile.digest??"");if(p)setEmbeddingContext(String(Math.min(4096,p.profile.context_tokens)));}}><option value="">Selecione ou informe manualmente</option>{embeddingProfiles.map(p=><option key={p.identity} value={p.identity}>{p.identity}</option>)}</select></label>
 <label>Digest do perfil revisado <input maxLength={71} disabled={busy||legacyIndex} value={embeddingDigest} onChange={e=>setEmbeddingDigest(e.target.value)}/></label>
 <label>Contexto do índice <input type="number" min={256} max={1048576} disabled={busy||legacyIndex} value={embeddingContext} onChange={e=>setEmbeddingContext(e.target.value)}/></label>
 <label>Modelo de embeddings local instalado <input maxLength={200} disabled={busy} value={model} onChange={e=>setModel(e.target.value)}/></label>
 <button disabled={busy||!model.trim()||!indexValid} onClick={()=>extended("rebuild")}>Reconstruir índice local (64 registros recentes)</button>
 <button disabled={busy||!model.trim()||!indexValid||!query.trim()||archived} onClick={()=>extended("hybrid")}>Pesquisar híbrido</button>
 <button disabled={busy} onClick={()=>extended("clear")}>Limpar índice derivado</button>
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
 <button disabled={busy||selected.layer==="archived"} onClick={()=>extended("used")}>Registrar uso relevante (adiar revisão)</button>
 <label>UUID da memória relacionada <input maxLength={36} value={right} disabled={busy} onChange={e=>setRight(e.target.value)}/></label>
 <label>Relação <select value={relation} disabled={busy} onChange={e=>setRelation(e.target.value)}>{["supports","contradicts","relates","duplicates"].map(x=><option key={x}>{x}</option>)}</select></label>
 <label>Proveniência da relação <textarea maxLength={500} value={provenance} disabled={busy} onChange={e=>setProvenance(e.target.value)}/></label>
 <button disabled={busy||right.length!==36||right===selected.id||!provenance.trim()} onClick={()=>run("link")}>Registrar relação</button>
 <button disabled={busy||right.length!==36} onClick={()=>extended("unlink")}>Remover relação selecionada</button>
 <label>Entidade ou conceito <input maxLength={100} disabled={busy} value={entity} onChange={e=>setEntity(e.target.value)}/></label>
 <button disabled={busy||!entity.trim()||!provenance.trim()} onClick={()=>extended("entity-add")}>Associar entidade</button>
 <button disabled={busy||!entity.trim()||!provenance.trim()} onClick={()=>extended("entity-remove")}>Remover associação</button>
 <h4>Revisão de conteúdo</h4>
 <label>Novo conteúdo <textarea maxLength={16000} disabled={busy||selected.pinned||selected.source.toLowerCase().startsWith("learning:")} value={content} onChange={e=>setContent(e.target.value)}/></label>
 <label>Justificativa <textarea maxLength={500} disabled={busy} value={note} onChange={e=>setNote(e.target.value)}/></label>
 <button disabled={busy||!content.trim()||!note.trim()||content===selected.content||selected.pinned||selected.source.toLowerCase().startsWith("learning:")} onClick={()=>extended("revise")}>Salvar revisão preservando histórico</button>
 <button disabled={busy} onClick={()=>extended("history")}>Consultar histórico</button>
 <button disabled={busy||!note.trim()||right.length!==36||right===selected.id} onClick={()=>extended("consolidate")}>Arquivar duplicata selecionada, manter UUID relacionado</button>
 <h4>Obsidian — Vault/NEXUS-managed</h4>
 <p>Abra a pasta indicada pela exportação no Obsidian. O NEXUS nunca sobrescreve notas editadas. Importe somente a prévia exata sem conflito. Para excluir, retire as cópias rastreadas manualmente.</p>
 <label>Hash da versão exportada <input maxLength={64} disabled={busy} value={base} onChange={e=>{setBase(e.target.value);setPreview(null);}}/></label>
 <button disabled={busy||base!==selected.digest} onClick={()=>extended("export")}>Exportar versão atual</button>
 <button disabled={busy} onClick={()=>extended("exports")}>Listar exportações rastreadas</button>
 <button disabled={busy||!/^[0-9a-f]{64}$/.test(base)} onClick={()=>extended("preview")}>Prévia de edição externa</button>
 <button disabled={busy||preview?.status!=="import_available"||preview.memory_id!==selected.id||!note.trim()} onClick={()=>extended("import")}>Importar edição revisada</button>
 <button disabled={busy||!/^[0-9a-f]{64}$/.test(base)} onClick={()=>extended("acknowledge")}>Confirmar retirada manual da nota</button>
 <button disabled={busy||selected.pinned||selected.source.toLowerCase().startsWith("learning:")} onClick={()=>extended("delete")}>Excluir memória e histórico local</button>
 </article>}
 <p role="status">{status}</p>{output&&<pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{output}</pre>}
 </section>;
}
