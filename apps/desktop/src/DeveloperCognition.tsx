import {useEffect,useRef,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {parseProposal,proposalPaths,validProposalInput,type ProposalInput} from "./developerCognition";

const initial:ProposalInput={source:"",receipt:"",paths:[],goal:"",name:"",digest:"",confirmed:false};
export function DeveloperCognition(){
 const [open,setOpen]=useState(false),[input,setInput]=useState(initial);
 const [result,setResult]=useState<ReturnType<typeof parseProposal>|null>(null);
 const [busy,setBusy]=useState(false),[error,setError]=useState("");
 const alive=useRef(false),serial=useRef(0),inFlight=useRef(false);
 useEffect(()=>{alive.current=true;
 const hide=()=>{if(document.hidden){serial.current++;setResult(null);setInput(initial);setOpen(false);}};
 document.addEventListener("visibilitychange",hide);
 return()=>{alive.current=false;serial.current++;document.removeEventListener("visibilitychange",hide);};},[]);
 function edit<K extends keyof ProposalInput>(key:K,value:ProposalInput[K]){
  setInput(old=>({...old,[key]:value,confirmed:key==="confirmed"?Boolean(value):false}));
  setResult(null);setError("");
 }
 async function generate(){
  if(inFlight.current||document.hidden||!validProposalInput(input))return;
  const current={...input,paths:[...input.paths]};
  const seq=++serial.current;inFlight.current=true;setBusy(true);setResult(null);setError("");
  const valid=()=>alive.current&&seq===serial.current&&!document.hidden;
  try{
   const proposed=parseProposal(await invoke("backend_developer",{action:"proposal",id:null,limit:null,offset:null,payload:current}),current);
   if(valid())setResult(proposed);
  }catch{if(valid())setError("Proposta recusada, modelo indisponível ou saída inválida. Nenhum patch foi aplicado.");}
  finally{inFlight.current=false;if(alive.current){setBusy(false);setInput(old=>({...old,confirmed:false}));}}
 }
 return <div className="timeline-record" aria-label="Propostas cognitivas">
  <button type="button" aria-expanded={open} onClick={()=>{setOpen(!open);if(open){serial.current++;setResult(null);setInput(initial);}}}>Propostas cognitivas locais</button>
  {open&&<>
   <p>Somente rascunho importado e modelo Ollama de código revisado. Não executa testes, não altera fontes e não instala atualizações.</p>
   <label>Nome do rascunho <input disabled={busy} maxLength={64} value={input.source} onChange={e=>edit("source",e.target.value)}/></label>
   <label>SHA-256 do recibo <input disabled={busy} maxLength={64} value={input.receipt} onChange={e=>edit("receipt",e.target.value)}/></label>
   <div role="group" aria-label="Arquivos permitidos">{proposalPaths.map(p=><label key={p}><input type="checkbox" disabled={busy||(!input.paths.includes(p)&&input.paths.length>=2)} checked={input.paths.includes(p)} onChange={e=>edit("paths",e.target.checked?[...input.paths,p]:input.paths.filter(x=>x!==p))}/>{p}</label>)}</div>
   <label>Objetivo <textarea disabled={busy} maxLength={1000} value={input.goal} onChange={e=>edit("goal",e.target.value)}/></label>
   <label>Modelo revisado <input disabled={busy} maxLength={200} value={input.name} onChange={e=>edit("name",e.target.value)}/></label>
   <label>Digest do modelo <input disabled={busy} maxLength={64} value={input.digest} onChange={e=>edit("digest",e.target.value)}/></label>
   <label><input type="checkbox" disabled={busy} checked={input.confirmed} onChange={e=>edit("confirmed",e.target.checked)}/>Autorizo uma inferência local usando os arquivos selecionados.</label>
   <button type="button" disabled={busy||!validProposalInput(input)} onClick={()=>void generate()}>Gerar proposta</button>
   {busy&&<p role="status">Modelo local analisando… O Guardian pode revogar a operação.</p>}
   {error&&<p role="status">{error}</p>}
   {result&&<div><h4>Diff proposto — não validado funcionalmente</h4>
    <p>Modelo: {result.model_identity}</p><p>SHA-256 do patch: {result.patch_sha256}</p>
    <p>SHA-256 da resposta original: {result.model_output_sha256}</p>
    {result.output_format==="exact-replacement-v1"&&<p>Diff construído pelo NEXUS a partir de substituições exatas propostas pelo modelo.</p>}
    {result.final_lf_appended&&<p>Uma quebra de linha final foi acrescentada antes da validação. Nenhuma outra edição automática.</p>}
    <p>Identidade da proposta: {result.proposal_sha256}</p><textarea readOnly aria-label="Diff proposto" rows={12} value={result.patch}/>
    <p>Para materializar um rascunho separado, salve o diff exatamente como exibido e use o controlador humano patch-source com seu SHA-256. A revisão e os testes são etapas separadas.</p>
   </div>}
  </>}
 </div>;
}
