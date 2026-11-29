import {useState} from "react";
import {invoke} from "@tauri-apps/api/core";

type Session={id:string;round:number;max_rounds:number;risk:string;attention:{status:string;budget_bytes:number;used_bytes:number;omitted:string[];conflicts:string[];missing_sources:string[]};review:{status:string;issues:string[];case_id?:string};correction_id:string|null;context:unknown[]};
const example=JSON.stringify([{id:"e1",text:"Observação favorável",priority:"high",required:true,claim:"hypothesis",value:true,source:"Relato A"},{id:"e2",text:"Observação contrária",priority:"normal",required:false,claim:"hypothesis",value:false,source:null}],null,2);
export function MetacognitionPanel(){
 const [entries,setEntries]=useState(example);
 const [priority,setPriority]=useState("normal");
 const [complexity,setComplexity]=useState("simple");
 const [risk,setRisk]=useState("medium");
 const [caseId,setCaseId]=useState("");
 const [session,setSession]=useState<Session|null>(null);
 const [note,setNote]=useState("");
 const [status,setStatus]=useState("");
 const [busy,setBusy]=useState(false);
 const [baseline,setBaseline]=useState("");
 const [candidate,setCandidate]=useState("");
 const [criteria,setCriteria]=useState('[{"id":"requirement","literal":"resultado","required":true}]');
 const [objective,setObjective]=useState("");
 const [model,setModel]=useState("");
 const [target,setTarget]=useState("");
 const [result,setResult]=useState("");
 async function inspect(action:string){
  if(busy)return;
  if(action==="critique"&&!window.confirm("Enviar objetivo e resposta ao Ollama local para crítica? Não altera a resposta nem executa ações."))return;
  setBusy(true);setResult("");setStatus("");
  try{
   const payload=action==="compare"?{baseline,candidate,criteria:JSON.parse(criteria)}:action==="critique"?{objective,candidate,model,confirmed:true}:{};
   const value=await invoke<unknown>("backend_metacognition",{action,item:target,payload});
   setResult(JSON.stringify(value,null,2));setStatus("Diagnóstico concluído; não é verificação factual.");
  }catch{setStatus("Diagnóstico inválido, negado ou indisponível.");}
  finally{setBusy(false);}
 }
 async function act(action:string){
  if(busy)return;
  if(action==="correction"&&!window.confirm("Enviar esta nota como proposta de correção pendente de revisão?"))return;
  setBusy(true);setStatus("");
  try{
   const payload=action==="start"?{entries:JSON.parse(entries),priority,complexity,risk,case_id:caseId||null}:action==="revise"?{entries:JSON.parse(entries),case_id:caseId||null,expected_round:session?.round}:action==="correction"?{note,confirmed:true}:{};
   const result=await invoke<Session>("backend_metacognition",{action,item:session?.id??"",payload});
   if(action==="discard"){setSession(null);setEntries("[]");setNote("");setCaseId("");}
   else if(action==="correction"){setNote("");setSession(await invoke<Session>("backend_metacognition",{action:"get",item:session?.id??"",payload:{}}));}
   else setSession(result);
   setStatus(action==="correction"?"Correção pendente no Learning Engine.":"Operação local concluída.");
  }catch{setStatus("Revisão inválida, expirada ou negada. Descarte a sessão local antes de iniciar outra.");}
  finally{setBusy(false);}
 }
 return <section><h2>Metacognição e memória de trabalho</h2>
 <p>Revisão funcional de evidências e premissas, não acesso infalível ao raciocínio. Contexto temporário no backend, com expiração de dez minutos.</p>
 <label>Prioridade <select disabled={busy||!!session} value={priority} onChange={e=>setPriority(e.target.value)}><option value="low">Baixa</option><option value="normal">Normal</option><option value="high">Alta</option></select></label>
 <label>Complexidade <select disabled={busy||!!session} value={complexity} onChange={e=>setComplexity(e.target.value)}><option value="simple">Simples</option><option value="complex">Complexa</option></select></label>
 <label>Risco informado <select disabled={busy||!!session} value={risk} onChange={e=>setRisk(e.target.value)}><option value="low">Baixo</option><option value="medium">Médio</option><option value="high">Alto</option></select></label>
 <label>UUID de caso cognitivo revisado (opcional) <input maxLength={36} disabled={busy||!!session} value={caseId} onChange={e=>setCaseId(e.target.value)}/></label>
 <label>Contexto estruturado (JSON, até 30 itens) <textarea maxLength={80000} disabled={busy} value={entries} onChange={e=>setEntries(e.target.value)}/></label>
 <button disabled={busy||!!session} onClick={()=>act("start")}>Iniciar revisão</button>
 {session&&<article><p>Rodada {session.round}/{session.max_rounds} · risco {session.risk} · {session.attention.used_bytes}/{session.attention.budget_bytes} bytes</p>
 <p>Conflitos: {session.attention.conflicts.join(", ")||"nenhum identificado"}</p>
 <p>Omitidos: {session.attention.omitted.join(", ")||"nenhum"}</p>
 <p>Sem fonte: {session.attention.missing_sources.join(", ")||"nenhum"}</p>
 <p>Revisão: {session.review.status} — {session.review.issues.join(", ")}</p>
 <pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{JSON.stringify(session,null,2)}</pre>
 <button disabled={busy||session.round>=session.max_rounds||!!session.correction_id} onClick={()=>act("revise")}>Revisar contexto</button>
 <button disabled={busy} onClick={()=>act("get")}>Atualizar sessão</button>
 <label>Nota de correção <textarea disabled={busy||!!session.correction_id} maxLength={1000} value={note} onChange={e=>setNote(e.target.value)}/></label>
 <button disabled={busy||!note.trim()||!!session.correction_id} onClick={()=>act("correction")}>Propor correção</button>
 <button disabled={busy} onClick={()=>act("discard")}>Descartar no backend</button>
 <button disabled={busy} onClick={()=>{setSession(null);setEntries("[]");setNote("");setCaseId("");setStatus("Cópia da interface limpa. Sessão backend não confirmada como descartada; expira por TTL.");}}>Limpar interface</button>
 </article>}
 <h3>Revisão comparativa de resultados</h3>
 <p>Compare respostas selecionadas manualmente por presença literal de critérios. Não mede verdade ou qualidade semântica.</p>
 <label>Resposta anterior <textarea maxLength={8000} disabled={busy} value={baseline} onChange={e=>setBaseline(e.target.value)}/></label>
 <label>Resposta candidata <textarea maxLength={8000} disabled={busy} value={candidate} onChange={e=>setCandidate(e.target.value)}/></label>
 <label>Critérios (JSON: id, literal, required) <textarea maxLength={4000} disabled={busy} value={criteria} onChange={e=>setCriteria(e.target.value)}/></label>
 <button disabled={busy||!baseline.trim()||!candidate.trim()} onClick={()=>inspect("compare")}>Comparar respostas</button>
 <label>Objetivo da crítica <textarea maxLength={1000} disabled={busy} value={objective} onChange={e=>setObjective(e.target.value)}/></label>
 <label>Modelo Ollama local <input maxLength={200} disabled={busy} value={model} onChange={e=>setModel(e.target.value)}/></label>
 <button disabled={busy||!objective.trim()||!candidate.trim()||candidate.length>4000||!model.trim()} onClick={()=>inspect("critique")}>Solicitar crítica local não verificada</button>
 <h3>Resultados e correções registrados</h3>
 <label>UUID de agente, projeto ou correção <input maxLength={36} disabled={busy} value={target} onChange={e=>setTarget(e.target.value)}/></label>
 <button disabled={busy||target.length!==36} onClick={()=>inspect("agent")}>Avaliar estado do agente</button>
 <button disabled={busy||target.length!==36} onClick={()=>inspect("project")}>Avaliar estado do projeto</button>
 <button disabled={busy||target.length!==36} onClick={()=>inspect("correction-status")}>Consultar revisão da correção</button>
 <button disabled={busy} onClick={()=>{setBaseline("");setCandidate("");setCriteria("[]");setObjective("");setModel("");setTarget("");setResult("");}}>Limpar dados de comparação</button>
 {result&&<pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{result}</pre>}
 <p role="status">{status}</p>
 </section>;
}
