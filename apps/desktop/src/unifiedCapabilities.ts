/** References to existing catalogs; no inference, writes to backend or authority. */
const agents=["planner","archivist","reviewer","developer"] as const;
export type AgentName=typeof agents[number];
export type Provider="ollama"|"llamacpp"|"localai";
export function isProvider(value:unknown):value is Provider{return value==="ollama"||value==="llamacpp"||value==="localai";}
type Agent={name:AgentName;effective:boolean;implemented:boolean};
type Model={name:string;digest:string;id:string;reviewed:boolean};
type Skill={slug:string;version:number;id:string;ready:boolean};
export type CapabilityCatalog={provider:Provider;agents:Agent[];models:Model[];skills:Skill[]};
export type Dot={id:string;label:string;agent:AgentName;provider:Provider;model:string;skill:string|null};
export const DOT_KEY="nexus.dots.references.v1";
export const DOT_LIMIT=12;
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
function object(v:unknown):Record<string,unknown>{
 if(!v||typeof v!=="object"||Array.isArray(v))throw Error("Invalid catalog object");
 return v as Record<string,unknown>;
}
function rows(v:unknown,max:number):unknown[]{
 if(!Array.isArray(v)||v.length>max)throw Error("Invalid catalog bounds");
 return v;
}
function agentName(v:unknown):v is AgentName{return typeof v==="string"&&(agents as readonly string[]).includes(v);}
function modelId(name:unknown,digest:unknown):string{
 if(typeof name!=="string"||!/^[A-Za-z0-9][A-Za-z0-9._:/-]{0,199}$/.test(name)||name.includes("..")||name.includes("://")||
    typeof digest!=="string"||!/^[0-9a-f]{64}$/.test(digest))throw Error("Invalid model identity");
 return name+"@"+digest;
}
function validModelId(v:unknown):v is string{
 if(typeof v!=="string")return false;
 const parts=v.split("@");
 try{return parts.length===2&&modelId(parts[0],parts[1])===v;}catch{return false;}
}
function skillId(slug:unknown,version:unknown):string{
 if(typeof slug!=="string"||!/^[a-z][a-z0-9-]{0,39}$/.test(slug)||typeof version!=="number"||!Number.isInteger(version)||version<1||version>100)throw Error("Invalid skill identity");
 return slug+"@"+version;
}
function validSkillId(v:unknown):v is string{
 if(typeof v!=="string")return false;
 const parts=v.split("@");
 try{return parts.length===2&&skillId(parts[0],Number(parts[1]))===v;}catch{return false;}
}
function unique<T>(values:T[],key:(x:T)=>string):T[]{
 if(new Set(values.map(key)).size!==values.length)throw Error("Duplicate catalog identity");
 return values;
}
export function parseCapabilityCatalog(availability:unknown,models:unknown,skills:unknown,provider:Provider):CapabilityCatalog{
 const areas=rows(object(availability).areas,4);
 const a=unique(areas.flatMap(area=>rows(object(area).agents,4).map(value=>{
  const row=object(value);
  if(!agentName(row.name)||typeof row.effective!=="boolean"||typeof row.implemented!=="boolean")throw Error("Invalid agent");
  return {name:row.name,effective:row.effective,implemented:row.implemented};
 })),row=>row.name);
 if(a.length!==agents.length)throw Error("Incomplete agents");
 const catalog=object(models);
 if(!isProvider(provider)||catalog.provider!==provider)throw Error("Unexpected model provider");
 const profiles=unique(rows(catalog.profiles,100).map(value=>{
  const row=object(value),profile=object(row.profile);
  const id=modelId(profile.name,profile.digest);
  if(row.identity!==id||typeof row.revision!=="number"||!Number.isSafeInteger(row.revision)||row.revision<1)throw Error("Invalid reviewed profile");
  return id;
 }),value=>value);
 const installed=unique(rows(catalog.installed,100).map(value=>{
  const row=object(value),id=modelId(row.name,row.digest);
  return {name:row.name as string,digest:row.digest as string,id,reviewed:profiles.includes(id)};
 }),row=>row.name);
 const availableSkills=unique(rows(skills,100).map(value=>{
  const row=object(value),id=skillId(row.slug,row.version);
  if(typeof row.active!=="boolean"||typeof row.dependencies_ready!=="boolean"||typeof row.state!=="string")throw Error("Invalid skill");
  return {slug:row.slug as string,version:row.version as number,id,ready:row.state==="approved"&&row.active&&row.dependencies_ready};
 }),row=>row.id);
 return {provider,agents:a,models:installed,skills:availableSkills};
}
export function parseDot(value:unknown):Dot{
 const row=object(value);
 if(Object.keys(row).length!==6||typeof row.id!=="string"||!uuid.test(row.id)||typeof row.label!=="string"||
    !row.label.trim()||row.label.length>80||!agentName(row.agent)||!isProvider(row.provider)||!validModelId(row.model)||
    !(row.skill===null||validSkillId(row.skill)))throw Error("Invalid Dot");
 return {id:row.id,label:row.label,agent:row.agent,provider:row.provider,model:row.model,skill:row.skill as string|null};
}
export function parseDots(value:unknown):Dot[]{return unique(rows(value,DOT_LIMIT).map(parseDot),row=>row.id);}
export function dotStatus(dot:Dot,catalog:CapabilityCatalog):string[]{
 const reasons:string[]=[];
 const agent=catalog.agents.find(row=>row.name===dot.agent);
 if(!agent?.effective)reasons.push("Especialista indisponível");
 if(agent&&!agent.implemented)reasons.push("Fila do especialista não integrada");
 if(dot.provider!==catalog.provider)reasons.push("Consulte o provedor do Dot");
 else {
  const model=catalog.models.find(row=>row.id===dot.model);
  if(!model)reasons.push("Identidade do modelo ausente ou alterada");
  else if(!model.reviewed)reasons.push("Modelo sem perfil revisado");
 }
 if(dot.skill&&!catalog.skills.some(row=>row.id===dot.skill&&row.ready))reasons.push("Habilidade inativa, indisponível ou alterada");
 return reasons;
}
