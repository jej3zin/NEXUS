import {useState} from "react";
import {invoke} from "@tauri-apps/api/core";

const examples={
 evidence:{records:[{id:"e1",claim:"hypothesis",stance:"supports",source:"Relato A",statement:"Observação favorável"},{id:"e2",claim:"hypothesis",stance:"opposes",source:"Relato B",statement:"Observação contrária"}]},
 simulate:{nodes:[{id:"rain",op:"root",parents:[],value:true},{id:"sprinkler",op:"root",parents:[],value:false},{id:"wet",op:"or",parents:["rain","sprinkler"],value:null}],interventions:{rain:false},observations:{wet:true},assumptions:["Modelo hipotético: chuva e aspersor são as únicas causas de piso molhado."]},
 estimate:{prior:0.2,likelihood_true:0.8,likelihood_false:0.1,assumption:"Probabilidades fornecidas apenas para exemplo."}
};
type Mode=keyof typeof examples;
export function CognitionPanel(){
 const [mode,setMode]=useState<Mode>("evidence");
 const [input,setInput]=useState(JSON.stringify(examples.evidence,null,2));
 const [output,setOutput]=useState("");
 const [status,setStatus]=useState("");
 const [busy,setBusy]=useState(false);
 async function analyze(){
  if(busy)return;
  setBusy(true);setOutput("");setStatus("");
  try{
   const result=await invoke<unknown>("backend_cognition",{action:mode,payload:JSON.parse(input)});
   setOutput(JSON.stringify(result,null,2));
   setStatus("Análise condicional concluída. Revise as premissas e eventuais conflitos.");
  }catch{setStatus("Entrada inválida, análise indisponível ou Guardian bloqueado.");}
  finally{setBusy(false);}
 }
 return <section><h2>Cognição e evidências</h2>
 <p>Simulações locais e estimativas dependem das premissas informadas. Não comprovam causalidade, não verificam fontes e não acionam tarefas ou memórias.</p>
 <label>Método <select value={mode} disabled={busy} onChange={e=>{const next=e.target.value as Mode;setMode(next);setInput(JSON.stringify(examples[next],null,2));setOutput("");setStatus("");}}>
 <option value="evidence">Conflitos de evidência</option><option value="simulate">Simulação causal hipotética</option><option value="estimate">Estimativa bayesiana condicional</option></select></label>
 <label>Premissas e dados (JSON) <textarea maxLength={100000} value={input} disabled={busy} onChange={e=>{setInput(e.target.value);setOutput("");setStatus("");}}/></label>
 <button disabled={busy} onClick={()=>{setInput(JSON.stringify(examples[mode],null,2));setOutput("");setStatus("");}}>Restaurar exemplo</button>
 <button disabled={busy||!input.trim()} onClick={analyze}>{busy?"Analisando…":"Analisar localmente"}</button>
 <p role="status">{status}</p>
 {output&&<pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{output}</pre>}
 </section>;
}
