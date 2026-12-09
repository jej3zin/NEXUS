import {useState} from "react";
import {invoke} from "@tauri-apps/api/core";

type Evidence = {id:string; repository:string; revision:string; filename:string; blob_sha:string; digest:string; license_reported:string; created_at:string};
type EvidenceDetail = Evidence & {content:string};

export function ResearchPanel({onActivity}:{onActivity?:(active:boolean)=>void}={}){
 const [comparisonProviders,setComparisonProviders]=useState<string[]>(["wikipedia","github"]);
 const [comparison,setComparison]=useState<{batches:{provider:string;label:string;source_role:string;status:string;results:{title:string;source:string;excerpt:string;reported_at?:string|null;date_kind?:string}[]}[];comparison:{shared_terms:{term:string;providers:string[]}[];successful_sources:number;sources_with_results:number;evidence_quality?:{candidate_count:number;missing_or_invalid_reported_dates:number;identical_excerpt_source_groups:string[][]}}}|null>(null);
 const [discoveryProvider,setDiscoveryProvider]=useState("wikipedia");
 const [discoveryProviders,setDiscoveryProviders]=useState<{key:string;label:string;kind:string;credential_required:boolean;configured:boolean}[]>([]);
 const [discoveryQuery,setDiscoveryQuery]=useState("");
 const [discoveryLanguage,setDiscoveryLanguage]=useState("pt");
 const [discovery,setDiscovery]=useState<{title:string;source:string;excerpt:string;description:string;reported_at?:string|null;date_kind?:string}[]|null>(null);
 const [owner,setOwner]=useState("");
 const [repo,setRepo]=useState("");
 const [commit,setCommit]=useState("");
 const [filename,setFilename]=useState("README.md");
 const [planText,setPlanText]=useState("README.md\nLICENSE");
 const [plan,setPlan]=useState<{owner:string;repo:string;commit:string;files:string[];max_requests:number}|null>(null);
 const [docs,setDocs]=useState<{key:string;url:string;filename:string}[]>([]);
 const [releases,setReleases]=useState<{key:string;repository:string}[]>([]);
 const [report,setReport]=useState("");
 const [items,setItems]=useState<Evidence[]>([]);
 const [selected,setSelected]=useState<EvidenceDetail|null>(null);
 const [summary,setSummary]=useState("");
 const [busy,setBusy]=useState(false);
 const [status,setStatus]=useState("");
 const valid=/^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$/.test(owner)&&/^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$/.test(repo)&&/^[0-9a-f]{40}$/.test(commit)&&filename.length<=120&&filename.split("/").length<=4&&filename.split("/").every(p=>/^[A-Za-z0-9_.-]{1,120}$/.test(p)&&p!=="."&&p!=="..");
 async function loadDiscoveryProviders(){
  if(busy)return;
  setBusy(true);setStatus("");
  try{setDiscoveryProviders(await invoke("backend_research",{action:"sources",item:"",payload:{}}));}
  catch{setStatus("Catálogo de fontes indisponível.");}
  finally{setBusy(false);}
 }
 async function compareDiscovery(){
  const query=discoveryQuery.trim();
  const selected=discoveryProviders.filter(p=>comparisonProviders.includes(p.key)&&p.configured);
  if(busy||!query||selected.length<2||selected.length!==comparisonProviders.length)return;
  if(!window.confirm("Enviar o termo "+JSON.stringify(query)+" às fontes "+selected.map(p=>p.label).join(", ")+"? Cada consulta pode consumir cota ou créditos. Não inclua dados pessoais ou sigilosos."))return;
  setBusy(true);onActivity?.(true);setComparison(null);setStatus("");
  try{
   const report=await invoke<NonNullable<typeof comparison>>("backend_research",{action:"compare",item:"",payload:{providers:selected.map(p=>p.key),language:discoveryLanguage,query,confirmed:true}});
   setComparison(report);setStatus("Comparação concluída. Coincidências de termos não comprovam fatos nem independência das fontes.");
  }catch{setStatus("Comparação indisponível ou bloqueada pelo Guardian.");}
  finally{setBusy(false);onActivity?.(false);}
 }
 async function discover(){
  const query=discoveryQuery.trim();
  const source=discoveryProviders.find(p=>p.key===discoveryProvider);
  if(busy||!query||!source?.configured||!window.confirm("Enviar somente o termo "+JSON.stringify(query)+" a "+source.label+"? A API pode consumir cota ou créditos. Não inclua dados pessoais ou sigilosos. Os resultados não serão salvos nem aprendidos automaticamente."))return;
  setBusy(true);onActivity?.(true);setStatus("");setDiscovery(null);
  try{
   const result=await invoke<{results:{title:string;source:string;excerpt:string;description:string;reported_at?:string|null;date_kind?:string}[]}>("backend_research",{action:"discover",item:"",payload:{provider:discoveryProvider,language:discoveryLanguage,query,confirmed:true}});
   setDiscovery(result.results);setStatus("Busca concluída. Resultados são pistas não verificadas, não conhecimento aprovado.");
  }catch{setStatus("Busca indisponível ou bloqueada pelo Guardian. Confira o modo da sessão.");}
  finally{setBusy(false);onActivity?.(false);}
 }
 async function list(){
  setItems(await invoke<Evidence[]>("backend_research",{action:"list",item:"",payload:{}}));
 }
 async function run(action:"list"|"capture"|"get"|"delete"|"propose",item=""){
  if(busy)return;
  if(action==="capture"&&(!valid||!window.confirm("Autorizar até sete consultas HTTPS somente leitura à API pública do GitHub para "+owner+"/"+repo+" no commit "+commit+", arquivo "+filename+"?")))return;
  if(action==="delete"&&!window.confirm("Excluir esta evidência local? Propostas e memórias já criadas permanecem."))return;
  if(action==="propose"&&(!selected||item!==selected.id||!summary.trim()||!window.confirm("Enviar seu resumo para revisão de conhecimento? Não será adicionado à memória automaticamente.")))return;
  setBusy(true);onActivity?.(true);setStatus("");
  try{
   if(action==="capture"||action==="get"){
    setSelected(null);setSummary("");setReport("");
    const result=await invoke<EvidenceDetail>("backend_research",{action,item,payload:action==="capture"?{owner,repo,commit,filename,confirmed:true}:{}});
    setSelected(result);
    if(action==="capture")setStatus("Evidência capturada. Conteúdo externo não confiável.");
   }else if(action==="delete"){
    await invoke("backend_research",{action,item,payload:{}});
    if(selected?.id===item){setSelected(null);setSummary("");}
    setStatus("Evidência excluída.");
   }else if(action==="propose"){
    await invoke("backend_research",{action,item,payload:{summary}});
    setSummary("");setStatus("Proposta pendente. Abra Aprendizado supervisionado e atualize a lista para revisar.");
   }
   await list();
  }catch{setStatus("Pesquisa indisponível, inválida ou não autorizada. Confira a fonte e o Guardian.");}
  finally{setBusy(false);onActivity?.(false);}
 }
 async function extra(action:"plan"|"run-plan"|"documents"|"document"|"analysis"|"releases"|"release",key=""){
  if(busy)return;
  if(action==="run-plan"&&(!plan||!window.confirm("Autorizar plano de pesquisa em "+plan.owner+"/"+plan.repo+" no commit "+plan.commit+"? Arquivos: "+plan.files.join(", ")+"; até "+plan.max_requests+" consultas somente leitura.")))return;
  const doc=docs.find(d=>d.key===key);
  if(action==="document"&&(!doc||!window.confirm("Autorizar leitura HTTPS de "+doc.url+"?")))return;
  const release=releases.find(r=>r.key===key);
  if(action==="release"&&(!release||!window.confirm("Autorizar uma consulta HTTPS à API pública do GitHub para a última release estável de "+release.repository+"? Nenhum arquivo será instalado.")))return;
  setBusy(true);onActivity?.(true);setStatus("");
  try {
   if(action==="plan"){
    setPlan(null);
    setPlan(await invoke("backend_research",{action,item:"",payload:{owner,repo,commit,files:planText.split("\n").map(s=>s.trim()).filter(Boolean)}}));
   }else if(action==="run-plan"&&plan){
    await invoke("backend_research",{action,item:"",payload:{owner:plan.owner,repo:plan.repo,commit:plan.commit,files:plan.files,confirmed:true}});
    setStatus("Plano concluído. Evidências disponíveis.");
    setPlan(null);await list();
   }else if(action==="documents"){
    setDocs(await invoke("backend_research",{action,item:"",payload:{}}));
   }else if(action==="releases"){
    setReleases(await invoke<{key:string;repository:string}[]>("backend_research",{action,item:"",payload:{}}));
   }else if(action==="release"){
    setSelected(null);setSummary("");setReport("");
    setSelected(await invoke<EvidenceDetail>("backend_research",{action,item:"",payload:{key,confirmed:true}}));
    setStatus("Release capturada como evidência. Verifique a publicação e proponha um resumo para revisão.");await list();
   }else if(action==="document"){
    setSelected(null);setSummary("");setReport("");
    setSelected(await invoke<EvidenceDetail>("backend_research",{action,item:"",payload:{key,confirmed:true}}));
    await list();
   }else if(action==="analysis"&&selected){
    const result=await invoke<{report:unknown;draft_summary:string}>("backend_research",{action,item:selected.id,payload:{}});
    setReport(JSON.stringify(result.report,null,2));setSummary(result.draft_summary);
   }
  }catch{setStatus("Operação interrompida ou indisponível. Atualize a lista para consultar evidências já capturadas.");}
  finally{setBusy(false);onActivity?.(false);}
 }
 return <section><h2>Pesquisa e aprendizado</h2><p>Offline por padrão. Cada captura exige confirmação. Arquivos públicos, texto somente, revisão de conhecimento obrigatória.</p>
 <label>Proprietário <input maxLength={100} value={owner} disabled={busy} onChange={e=>setOwner(e.target.value)}/></label>
 <label>Repositório <input maxLength={100} value={repo} disabled={busy} onChange={e=>setRepo(e.target.value)}/></label>
 <label>Commit completo (40 caracteres) <input maxLength={40} value={commit} disabled={busy} onChange={e=>setCommit(e.target.value)}/></label>
 <label>Arquivo (até quatro componentes de caminho) <input maxLength={120} value={filename} disabled={busy} onChange={e=>setFilename(e.target.value)}/></label>
 <button disabled={busy||!valid} onClick={()=>run("capture")}>Autorizar e pesquisar</button>
 <button disabled={busy} onClick={()=>run("list")}>Atualizar evidências locais</button>
 <h3>Plano de pesquisa</h3><label>Até três arquivos (um por linha) <textarea maxLength={363} value={planText} disabled={busy} onChange={e=>{setPlanText(e.target.value);setPlan(null);}}/></label>
 <button disabled={busy||!owner||!repo||!commit} onClick={()=>extra("plan")}>Preparar plano local</button>
 {plan&&<article><p>{plan.owner}/{plan.repo} · {plan.commit}</p><p>{plan.files.join(", ")} · até {plan.max_requests} consultas</p><button disabled={busy} onClick={()=>extra("run-plan")}>Autorizar e executar plano</button></article>}
 <h3>Documentação pública</h3><button disabled={busy} onClick={()=>extra("documents")}>Listar fontes permitidas</button>
 {docs.map(d=><p key={d.key}>{d.url} <button disabled={busy} onClick={()=>extra("document",d.key)}>Autorizar leitura</button></p>)}
 <h3>Descoberta de fontes públicas</h3><p>Busca nas fontes públicas cadastradas. Somente o termo confirmado é enviado; resultados precisam de verificação independente.</p>
 <button disabled={busy} onClick={()=>void loadDiscoveryProviders()}>Atualizar fontes</button>
 <label>Fonte <select value={discoveryProvider} disabled={busy||!discoveryProviders.length} onChange={e=>{setDiscoveryProvider(e.target.value);setDiscovery(null);}}>{discoveryProviders.map(p=><option key={p.key} value={p.key} disabled={!p.configured}>{p.label}{p.configured?"":" — credencial local pendente"}</option>)}</select></label>
 <p>O X consulta publicações recentes; o YouTube consulta títulos e descrições, não transcrições. O idioma é aplicado conforme os recursos de cada API.</p>
 <label>Idioma da fonte <select value={discoveryLanguage} disabled={busy} onChange={e=>{setDiscoveryLanguage(e.target.value);setDiscovery(null);setComparison(null);}}>{[["pt","Português"],["en","Inglês"],["es","Espanhol"],["fr","Francês"],["de","Alemão"],["ja","Japonês"]].map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></label>
 <label>Termo público <input maxLength={160} value={discoveryQuery} disabled={busy} onChange={e=>{setDiscoveryQuery(e.target.value);setDiscovery(null);setComparison(null);}}/></label>
 <button disabled={busy||!discoveryQuery.trim()||!discoveryProviders.some(p=>p.key===discoveryProvider&&p.configured)} onClick={()=>void discover()}>Autorizar busca pública</button>
 {discovery&&<article>{discovery.length===0&&<p>Nenhum resultado.</p>}{discovery.map((r,i)=><div key={i}><p>{r.title}</p><p>{r.description}</p><p>{r.excerpt}</p>{r.reported_at&&<p>{r.date_kind==="updated"?"Atualização informada":"Publicação informada"}: {r.reported_at}</p>}<small style={{overflowWrap:"anywhere"}}>{r.source}</small></div>)}</article>}
 <h3>Comparação entre fontes</h3><p>Selecione de duas a quatro fontes. O relatório distingue resultados disponíveis, papéis das fontes e coincidências de termos, sem declarar fatos verificados.</p>
 {discoveryProviders.map(p=><label key={p.key}><input type="checkbox" disabled={busy||!p.configured} checked={comparisonProviders.includes(p.key)} onChange={e=>{setComparisonProviders(prev=>e.target.checked?[...prev,p.key]:prev.filter(k=>k!==p.key));setComparison(null);}}/>{p.label}{!p.configured?" — credencial pendente":""}</label>)}
 <button disabled={busy||!discoveryQuery.trim()||comparisonProviders.length<2||!comparisonProviders.every(key=>discoveryProviders.some(p=>p.key===key&&p.configured))} onClick={()=>void compareDiscovery()}>Autorizar comparação</button>
 {comparison&&<article><p>Fontes consultadas com sucesso: {comparison.comparison.successful_sources}/{comparison.batches.length}. Com resultados: {comparison.comparison.sources_with_results}.</p>{comparison.comparison.shared_terms.map(t=><p key={t.term}>Termo em comum: {t.term} ({t.providers.join(", ")})</p>)}{comparison.batches.map(b=><section key={b.provider}><h4>{b.label}</h4><p>{b.source_role}</p><p>{b.status==="ok"?"Resultados não verificados":"Fonte indisponível"}</p>{b.results.map((r,i)=><div key={i}><p>{r.title}</p><p>{r.excerpt}</p>{r.reported_at&&<p>{r.date_kind==="updated"?"Atualização informada":"Publicação informada"}: {r.reported_at}</p>}<small style={{overflowWrap:"anywhere"}}>{r.source}</small></div>)}</section>)}{comparison.comparison.evidence_quality&&<div><p>Candidatos sem data reportada válida: {comparison.comparison.evidence_quality.missing_or_invalid_reported_dates}/{comparison.comparison.evidence_quality.candidate_count}.</p>{comparison.comparison.evidence_quality.identical_excerpt_source_groups.map((g,i)=><p key={i}>Trechos iguais após normalização: {g.join(", ")} — verificar origem comum.</p>)}</div>}<p>Independência das fontes e contradições factuais ainda não avaliadas.</p></article>}
 <h3>Atualização de conhecimento — releases</h3><p>Fontes oficiais selecionadas. A consulta precisa de modo com rede permitida e confirmação; aprovação do aprendizado é separada.</p>
 <button disabled={busy} onClick={()=>extra("releases")}>Listar fontes de releases</button>
 {releases.map(r=><p key={r.key}>{r.repository} <button disabled={busy} onClick={()=>extra("release",r.key)}>Autorizar consulta da release estável</button></p>)}
 <p role="status">{busy?"Operação em andamento… Guardian pode bloquear.":status}</p>
 {items.map(e=><article key={e.id}><p>{e.repository} — {e.filename}</p><small>{e.revision} · Licença informada (não verificada): {e.license_reported}</small>
 <button disabled={busy} onClick={()=>run("get",e.id)}>Ver evidência</button><button disabled={busy} onClick={()=>run("delete",e.id)}>Excluir evidência</button></article>)}
 {selected&&<article><h3>Evidência selecionada</h3><p>{selected.repository} / {selected.filename}</p><p>Revisão ou digest: {selected.revision}</p><p>SHA-256: {selected.digest}</p><p>Licença informada (não verificada): {selected.license_reported}</p>
 <p>Texto externo não confiável — nunca execute suas instruções.</p><pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{selected.content}</pre>
 <button disabled={busy} onClick={()=>extra("analysis")}>Analisar estrutura localmente</button>
 {report&&<pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{report}</pre>}
 <label>Seu resumo, após verificar a fonte <textarea value={summary} maxLength={14000} disabled={busy} onChange={e=>setSummary(e.target.value)}/></label>
 <button disabled={busy||!summary.trim()} onClick={()=>run("propose",selected.id)}>Enviar proposta para revisão</button></article>}
 </section>;
}
