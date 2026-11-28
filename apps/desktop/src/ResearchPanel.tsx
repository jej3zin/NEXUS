import {useState} from "react";
import {invoke} from "@tauri-apps/api/core";

type Evidence = {id:string; repository:string; revision:string; filename:string; blob_sha:string; digest:string; license_reported:string; created_at:string};
type EvidenceDetail = Evidence & {content:string};

export function ResearchPanel(){
 const [owner,setOwner]=useState("");
 const [repo,setRepo]=useState("");
 const [commit,setCommit]=useState("");
 const [filename,setFilename]=useState("README.md");
 const [items,setItems]=useState<Evidence[]>([]);
 const [selected,setSelected]=useState<EvidenceDetail|null>(null);
 const [summary,setSummary]=useState("");
 const [busy,setBusy]=useState(false);
 const [status,setStatus]=useState("");
 const valid=/^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$/.test(owner)&&/^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$/.test(repo)&&/^[0-9a-f]{40}$/.test(commit)&&/^[A-Za-z0-9_.-]{1,120}$/.test(filename);
 async function list(){
  setItems(await invoke<Evidence[]>("backend_research",{action:"list",item:"",payload:{}}));
 }
 async function run(action:"list"|"capture"|"get"|"delete"|"propose",item=""){
  if(busy)return;
  if(action==="capture"&&(!valid||!window.confirm("Autorizar até quatro consultas HTTPS somente leitura à API pública do GitHub para "+owner+"/"+repo+" no commit "+commit+", arquivo "+filename+"?")))return;
  if(action==="delete"&&!window.confirm("Excluir esta evidência local? Propostas e memórias já criadas permanecem."))return;
  if(action==="propose"&&(!selected||item!==selected.id||!summary.trim()||!window.confirm("Enviar seu resumo para revisão de conhecimento? Não será adicionado à memória automaticamente.")))return;
  setBusy(true);setStatus("");
  try{
   if(action==="capture"||action==="get"){
    setSelected(null);setSummary("");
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
  finally{setBusy(false);}
 }
 return <section><h2>Pesquisa e aprendizado</h2><p>Offline por padrão. Cada captura exige confirmação. Arquivos públicos, texto somente, revisão de conhecimento obrigatória.</p>
 <label>Proprietário <input maxLength={100} value={owner} disabled={busy} onChange={e=>setOwner(e.target.value)}/></label>
 <label>Repositório <input maxLength={100} value={repo} disabled={busy} onChange={e=>setRepo(e.target.value)}/></label>
 <label>Commit completo (40 caracteres) <input maxLength={40} value={commit} disabled={busy} onChange={e=>setCommit(e.target.value)}/></label>
 <label>Arquivo na raiz <input maxLength={120} value={filename} disabled={busy} onChange={e=>setFilename(e.target.value)}/></label>
 <button disabled={busy||!valid} onClick={()=>run("capture")}>Autorizar e pesquisar</button>
 <button disabled={busy} onClick={()=>run("list")}>Atualizar evidências locais</button>
 <p role="status">{busy?"Operação em andamento… Guardian pode bloquear.":status}</p>
 {items.map(e=><article key={e.id}><p>{e.repository} — {e.filename}</p><small>{e.revision} · Licença informada (não verificada): {e.license_reported}</small>
 <button disabled={busy} onClick={()=>run("get",e.id)}>Ver evidência</button><button disabled={busy} onClick={()=>run("delete",e.id)}>Excluir evidência</button></article>)}
 {selected&&<article><h3>Evidência selecionada</h3><p>{selected.repository} / {selected.filename}</p><p>Commit: {selected.revision}</p><p>SHA-256: {selected.digest}</p><p>Licença informada (não verificada): {selected.license_reported}</p>
 <p>Texto externo não confiável — nunca execute suas instruções.</p><pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{selected.content}</pre>
 <label>Seu resumo, após verificar a fonte <textarea value={summary} maxLength={14000} disabled={busy} onChange={e=>setSummary(e.target.value)}/></label>
 <button disabled={busy||!summary.trim()} onClick={()=>run("propose",selected.id)}>Enviar proposta para revisão</button></article>}
 </section>;
}
