import React, {useState} from "react";
import {parseMaintenanceReport, type Report} from "./maintenanceReport";

export function MaintenancePanel(){
 const [raw,setRaw]=useState("");
 const [report,setReport]=useState<Report|null>(null);
 const [error,setError]=useState("");
 function inspect(){
  setReport(null);setError("");
  try {setReport(parseMaintenanceReport(raw));}
  catch {setError("Relatório inválido ou incompatível. Nenhum dado foi aplicado.");}
 }
 return <section><h2>Autodesenvolvimento — revisão local</h2>
 <p>Consulta somente leitura. Cole um relatório JSON de proposta, evidências ou catálogo de backups fornecido pelo mantenedor.</p>
 <p role="note">Dados importados não autenticados. Esta tela não verifica resultados de testes, não autoriza alterações e não acessa o banco privado de manutenção.</p>
 <label>Relatório JSON <textarea value={raw} maxLength={1048576} onChange={e=>{setRaw(e.target.value);setReport(null);setError("");}}/></label>
 <button disabled={!raw.trim()} onClick={inspect}>Visualizar relatório</button>
 <button onClick={()=>{setRaw("");setReport(null);setError("");}}>Limpar</button>
 <p role="alert">{error}</p>
 {report&&<article><h3>{report.kind} — informações declaradas</h3><dl>{report.rows.map(([label,value],i)=><React.Fragment key={i}><dt>{label}</dt><dd style={{overflowWrap:"anywhere",whiteSpace:"pre-wrap"}}>{value}</dd></React.Fragment>)}</dl></article>}
 </section>;
}
