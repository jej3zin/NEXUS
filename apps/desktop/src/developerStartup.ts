import {envelope} from "./developerMetadata";

export type StartupState="pending"|"running"|"disabled"|"cancelled"|"passed"|"failed"|"incomplete";
type CheckState="passed"|"failed"|"incomplete";
export type StartupReport={session:string|null;release_sha:string|null;state:StartupState;result:null|{session:string;release_sha:string;state:CheckState;timestamp:string;checks:Record<string,CheckState>}};
const states=["pending","running","disabled","cancelled","passed","failed","incomplete"];
const checkStates=["passed","failed","incomplete"];
const keys=["release_tree","backend","desktop","database"];
export const startupLabels:Record<StartupState,string>={pending:"Aguardando",running:"Verificando",disabled:"Desativada neste perfil",cancelled:"Cancelada ou revogada",passed:"Integridade verificada",failed:"Falha de integridade",incomplete:"Verificação incompleta"};
export function parseStartup(value:unknown):StartupReport{
 const r=envelope(value);
 if((r.session!==null&&(typeof r.session!=="string"||!/^[0-9a-f]{32}$/.test(r.session)))||(r.release_sha!==null&&(typeof r.release_sha!=="string"||!/^[0-9a-f]{40}$/.test(r.release_sha)))||typeof r.state!=="string"||!states.includes(r.state))throw Error("Invalid startup status");
 if(r.state!=="disabled"&&(!r.session||!r.release_sha))throw Error("Missing startup identity");
 if(r.result!==null){
  if(!r.result||typeof r.result!=="object"||Array.isArray(r.result))throw Error("Invalid startup evidence");
  const row=r.result as Record<string,unknown>;
  if(row.session!==r.session||row.release_sha!==r.release_sha||row.state!==r.state||!checkStates.includes(String(row.state))||typeof row.timestamp!=="string"||!Number.isFinite(Date.parse(row.timestamp))||!row.checks||typeof row.checks!=="object"||Array.isArray(row.checks))throw Error("Invalid startup evidence");
  const checks=row.checks as Record<string,unknown>;
  if(Object.keys(checks).length!==keys.length||!keys.every(k=>typeof checks[k]==="string"&&checkStates.includes(String(checks[k]))))throw Error("Invalid startup checks");
  const values=Object.values(checks);
  const expected=values.includes("failed")?"failed":values.every(v=>v==="passed")?"passed":"incomplete";
  if(row.state!==expected)throw Error("Inconsistent startup evidence");
 }else if(r.state==="passed"||r.state==="failed")throw Error("Missing startup result");
 return r as StartupReport;
}
export function startupNotice(report:StartupReport){
 if(!report.session||!["passed","failed","incomplete","cancelled"].includes(report.state))return null;
 return {source:"developer-startup:"+report.session,category:report.state==="passed"?"success" as const:report.state==="failed"?"error" as const:"warning" as const,
 title:"Diagnóstico de inicialização do NEXUS",message:startupLabels[report.state]+". Não substitui testes funcionais nem autoriza atualização."};
}
