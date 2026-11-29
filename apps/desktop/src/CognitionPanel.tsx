import {useState} from "react";
import {invoke} from "@tauri-apps/api/core";

const examples={
 evidence:{records:[{id:"e1",claim:"hypothesis",stance:"supports",source:"Relato A",statement:"Observação favorável"},{id:"e2",claim:"hypothesis",stance:"opposes",source:"Relato B",statement:"Observação contrária"}]},
 simulate:{nodes:[{id:"rain",op:"root",parents:[],value:true},{id:"sprinkler",op:"root",parents:[],value:false},{id:"wet",op:"or",parents:["rain","sprinkler"],value:null}],interventions:{rain:false},observations:{wet:true},assumptions:["Modelo hipotético: chuva e aspersor são as únicas causas de piso molhado."]},
 abstract:{concepts:["animal","bird","sparrow"],relations:[{child:"bird",parent:"animal"},{child:"sparrow",parent:"bird"}],properties:[{concept:"bird",property:"feathers",value:true}],subject:"sparrow",property_name:"feathers"},
 estimate:{prior:0.2,likelihood_true:0.8,likelihood_false:0.1,assumption:"Probabilidades fornecidas apenas para exemplo."}
};
const backtestExample = {
 as_of: "2026-01-10T00:00:00Z",
 cohort: "projetos",
 revoked_sources: [],
 cases: [{
  case_id: "projeto-exemplo", cutoff: "2026-01-01T00:00:00Z", horizon: "2026-01-07T00:00:00Z", probability: 0.7,
  observations: [{source: "registro local", observed_at: "2025-12-31T12:00:00Z", available_at: "2025-12-31T13:00:00Z", value: true}],
  outcome: {value: true, observed_at: "2026-01-07T12:00:00Z"}
 }]
};
type Mode=keyof typeof examples;
export function CognitionPanel(){
 const [mode,setMode]=useState<Mode>("evidence");
 const [input,setInput]=useState(JSON.stringify(examples.evidence,null,2));
 const [backtest,setBacktest]=useState(JSON.stringify(backtestExample,null,2));
 const [question,setQuestion]=useState("");
 const [model,setModel]=useState("");
 const [links,setLinks]=useState("[]");
 const [note,setNote]=useState("");
 const [item,setItem]=useState("");
 const [cohort,setCohort]=useState("local-test");
 const [event,setEvent]=useState("");
 const [prob,setProb]=useState("0.5");
 const [assumption,setAssumption]=useState("");
 const [outcome,setOutcome]=useState("true");
 const [output,setOutput]=useState("");
 const [status,setStatus]=useState("");
 const [busy,setBusy]=useState(false);
 async function analyze(){
  if(busy)return;
  setBusy(true);setOutput("");setStatus("");
  try{
   const result=await invoke<unknown>("backend_cognition",{action:mode,item:"",payload:JSON.parse(input)});
   setOutput(JSON.stringify(result,null,2));
   setStatus("Análise condicional concluída. Revise as premissas e eventuais conflitos.");
  }catch{setStatus("Entrada inválida, análise indisponível ou Guardian bloqueado.");}
  finally{setBusy(false);}
 }
 async function extra(action:string){
  if(busy)return;
  if(["propose","cases","forecasts","resolve","delete"].includes(action)&&!window.confirm("Confirmar "+action+"? A análise não comprova fatos nem aprova tarefas."))return;
  setBusy(true);setStatus("");setOutput("");
  try{
   const payload=action==="backtest"?JSON.parse(backtest):action==="propose"?{question,model,confirmed:true}:action==="cases"?{method:mode,payload:JSON.parse(input),links:JSON.parse(links),note,confirmed:true}:action==="forecasts"?{cohort,event,probability:Number(prob),assumption,confirmed:true}:action==="resolve"?{outcome:outcome==="true",note,confirmed:true}:action==="delete"?{confirmed:true}:{};
   const result=await invoke<unknown>("backend_cognition",{action,item:action==="scores"?cohort:item,payload});
   setOutput(JSON.stringify(result,null,2));
   if(action==="propose"){
    const proposal=(result as {proposal:{method:Mode;payload:unknown}}).proposal;
    setMode(proposal.method);setInput(JSON.stringify(proposal.payload,null,2));
   }
   setStatus("Operação concluída. Resultados condicionais, não verificados.");
  }catch{setStatus("Operação inválida ou indisponível. Confira os dados e o Guardian.");}
  finally{setBusy(false);}
 }
 return <section><h2>Cognição e evidências</h2>
 <p>Simulações locais e estimativas dependem das premissas informadas. Não comprovam causalidade, não verificam fontes e não acionam tarefas ou memórias.</p>
 <label>Método <select value={mode} disabled={busy} onChange={e=>{const next=e.target.value as Mode;setMode(next);setInput(JSON.stringify(examples[next],null,2));setOutput("");setStatus("");}}>
 <option value="evidence">Conflitos de evidência</option><option value="simulate">Simulação causal hipotética</option><option value="abstract">Inferência conceitual</option><option value="estimate">Estimativa bayesiana condicional</option></select></label>
 <label>Premissas e dados (JSON) <textarea maxLength={100000} value={input} disabled={busy} onChange={e=>{setInput(e.target.value);setOutput("");setStatus("");}}/></label>
 <button disabled={busy} onClick={()=>{setInput(JSON.stringify(examples[mode],null,2));setOutput("");setStatus("");}}>Restaurar exemplo</button>
 <button disabled={busy||!input.trim()} onClick={analyze}>{busy?"Analisando…":"Analisar localmente"}</button>
 <h3>Proposta neural local</h3>
 <label>Pergunta <textarea maxLength={2000} disabled={busy} value={question} onChange={e=>setQuestion(e.target.value)}/></label>
 <label>Modelo Ollama <input maxLength={200} disabled={busy} value={model} onChange={e=>setModel(e.target.value)}/></label>
 <button disabled={busy||!question.trim()||!model.trim()} onClick={()=>extra("propose")}>Gerar proposta não revisada</button>
 <h3>Casos revisados e previsões</h3>
 <label>Referências locais (JSON: kind learning ou research, id; pelo menos um aprendizado aprovado) <textarea maxLength={2000} disabled={busy} value={links} onChange={e=>setLinks(e.target.value)}/></label>
 <label>Nota de revisão ou resultado observado <textarea maxLength={1000} disabled={busy} value={note} onChange={e=>setNote(e.target.value)}/></label>
 <button disabled={busy||!note.trim()} onClick={()=>extra("cases")}>Registrar caso revisado</button>
 <button disabled={busy} onClick={()=>extra("records")}>Listar registros</button>
 <label>UUID de caso ou previsão <input maxLength={36} disabled={busy} value={item} onChange={e=>setItem(e.target.value)}/></label>
 <button disabled={busy||item.length!==36} onClick={()=>extra("case")}>Consultar caso</button>
 <button disabled={busy||item.length!==36} onClick={()=>extra("delete")}>Excluir caso</button>
 <label>Coorte comparável <input maxLength={40} disabled={busy} value={cohort} onChange={e=>setCohort(e.target.value)}/></label>
 <label>Evento futuro <input maxLength={500} disabled={busy} value={event} onChange={e=>setEvent(e.target.value)}/></label>
 <label>Probabilidade (0–1) <input type="number" min="0" max="1" step="0.01" disabled={busy} value={prob} onChange={e=>setProb(e.target.value)}/></label>
 <label>Premissa <textarea maxLength={500} disabled={busy} value={assumption} onChange={e=>setAssumption(e.target.value)}/></label>
 <button disabled={busy||!event.trim()||!assumption.trim()||!prob.trim()||!Number.isFinite(Number(prob))||Number(prob)<0||Number(prob)>1} onClick={()=>extra("forecasts")}>Registrar previsão</button>
 <label>Resultado observado <select disabled={busy} value={outcome} onChange={e=>setOutcome(e.target.value)}><option value="true">Ocorreu</option><option value="false">Não ocorreu</option></select></label>
 <button disabled={busy||item.length!==36||!note.trim()} onClick={()=>extra("resolve")}>Registrar resultado uma única vez</button>
 <button disabled={busy||!cohort.trim()} onClick={()=>extra("scores")}>Avaliar Brier e calibração empírica</button>
 <h3>Avaliação retrospectiva</h3>
 <p>Envie previsões e observações com datas. O resultado exclui evidências indisponíveis no momento da previsão e indica quando a amostra é insuficiente.</p>
 <label>Previsões e observações (JSON) <textarea maxLength={200000} disabled={busy} value={backtest} onChange={e=>setBacktest(e.target.value)}/></label>
 <button disabled={busy||!backtest.trim()} onClick={()=>extra("backtest")}>Avaliar previsões anteriores</button>
 <p role="status">{status}</p>
 {output&&<pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{output}</pre>}
 </section>;
}
