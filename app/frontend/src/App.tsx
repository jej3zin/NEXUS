import { useEffect, useState, type FormEvent } from "react";
import { Activity, ArrowUp, Brain, BookOpen, Check, Code2, Database, House, ListTodo, CalendarDays, FolderKanban, Globe2, Monitor, Wrench, LoaderCircle, Plus, Search, Shield, Sparkles, Wifi, WifiOff, Settings2, Workflow, RefreshCw, Terminal, Trash2, X, Pause, Clock3, GitBranch, Package, Maximize2 } from "lucide-react";
import { nexusApi, type ChatMessage, type ExecutionAction, type Memory, type MemoryRelation, type Plan, type PlanTask, type RuntimeStatus, type Suggestion, type PlanDetail, type PlannerLearning, type SystemInventory, type DeveloperProposal, type ScheduledJob, type NotificationItem, type MonitorOverview, type MaintenanceReport, type WebSettings, type WebSource, type WorkspaceProject, type WorkspacePage, type WebSearchResult } from "./api";

type Section = "home" | "tasks" | "knowledge" | "timeline" | "developer" | "agenda" | "workspace" | "web" | "monitor" | "maintenance" | "settings";
const agents = [
  { name:"Core", role:"Orquestração", className:"agent-core", icon:Brain },
  { name:"Archivist", role:"Memória", className:"agent-archivist", icon:Database },
  { name:"Planner", role:"Planejamento", className:"agent-planner", icon:Workflow },
  { name:"Researcher", role:"Pesquisa", className:"agent-researcher", icon:Search },
  { name:"Developer", role:"Desenvolvimento", className:"agent-developer", icon:Code2 },
  { name:"Guardian", role:"Segurança", className:"agent-guardian", icon:Shield },
];
const defaultArgs = (tool?:string|null) => tool==="create_file" ? '{"area":"vault","path":"nexus-note.md","content":"Escreva o conteúdo aqui"}' : tool==="read_file" ? '{"area":"vault","path":"caminho/do-arquivo.md"}' : '{"area":"vault","path":"."}';
const labels: Record<string,string> = {draft:"Rascunho",active:"Ativo",completed:"Concluído",paused:"Pausado",cancelled:"Cancelado",pending:"Pendente",in_progress:"Em andamento",blocked:"Bloqueado",rejected:"Rejeitado",pending_approval:"Aguardando aprovação",executed:"Executada",failed:"Falhou"};
function ErrorBox({text}:{text:string}) { return <p className="api-error" role="alert">{text}</p>; }
function Loading() { return <p className="api-message"><LoaderCircle size={14} className="spin-icon"/> Carregando...</p>; }

function Home({api,ollama}:{api:boolean|null;ollama:boolean|null}) {
  return <section className="home-view">
    <div className="core-stage" aria-label="Núcleo NEXUS e agentes">
      <div className="ambient ambient-one"/><div className="ambient ambient-two"/><div className="core-orbit orbit-one"/><div className="core-orbit orbit-two"/>
      <svg className="agent-connections" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
        <g className="connection-lines"><line x1="50" y1="50" x2="50" y2="16"/><line x1="50" y1="50" x2="15" y2="33"/><line x1="50" y1="50" x2="85" y2="33"/><line x1="50" y1="50" x2="15" y2="74"/><line x1="50" y1="50" x2="85" y2="78"/><line x1="50" y1="50" x2="50" y2="93"/></g>
        <ellipse className="orbit-track" cx="50" cy="50" rx="31" ry="27"/><g className="orbiting-particle"><circle cx="81" cy="50" r="1.15"/></g>
      </svg>
      <div className="core-halo"/><div className="core-sphere"><span>NEXUS</span></div>
      {agents.map(({name,role,className,icon:Icon})=><div className={"agent-node "+className} key={name} title={role}><Icon size={16}/><span>{name}</span></div>)}
    </div>
    <div className="home-status"><span><span className={"status-dot "+(api===true?"online":api===false?"offline":"checking")}/> API {api===true?"ONLINE":api===false?"OFFLINE":"..."}</span><span className="status-divider"/><span><span className={"status-dot "+(ollama===true?"online":ollama===false?"offline":"checking")}/> OLLAMA {ollama===true?"ONLINE":ollama===false?"OFFLINE":"..."}</span><span className="status-divider"/>06 AGENTES</div>
  </section>;
}

function Tasks() {
  const [plans,setPlans]=useState<Plan[]>([]);
  const [tasks,setTasks]=useState<PlanTask[]>([]);
  const [actions,setActions]=useState<ExecutionAction[]>([]);
  const [objective,setObjective]=useState("");
  const [loading,setLoading]=useState(true);
  const [busy,setBusy]=useState("");
  const [error,setError]=useState("");
  const [drafts,setDrafts]=useState<Record<string,{tool:string;args:string}>>({});
  const [planDetail,setPlanDetail]=useState<PlanDetail|null>(null);
  const [learning,setLearning]=useState<PlannerLearning|null>(null);
  const refresh=async()=>{const [p,t,a]=await Promise.all([nexusApi.plans(),nexusApi.executableTasks(),nexusApi.actions()]);setPlans(p);setTasks(t);setActions(a);};
  useEffect(()=>{let alive=true;Promise.all([nexusApi.plans(),nexusApi.executableTasks(),nexusApi.actions()]).then(([p,t,a])=>{if(alive){setPlans(p);setTasks(t);setActions(a);}}).catch((e:Error)=>{if(alive)setError(e.message);}).finally(()=>{if(alive)setLoading(false);});return()=>{alive=false;};},[]);
  const run=async(key:string,fn:()=>Promise<unknown>)=>{setBusy(key);setError("");try{await fn();await refresh();}catch(e){setError((e as Error).message);}finally{setBusy("");}};
  const create=async(e:FormEvent)=>{e.preventDefault();if(objective.trim().length<3)return;await run("create",async()=>{await nexusApi.createPlan(objective.trim());setObjective("");});};
  const proposal=async(e:FormEvent,task:PlanTask)=>{e.preventDefault();const d=drafts[task.id]??{tool:task.recommended_tool??"",args:defaultArgs(task.recommended_tool)};try{await run("proposal",()=>nexusApi.proposeAction(task.id,d.tool||undefined,JSON.parse(d.args)));}catch(err){setError(err instanceof SyntaxError?"Argumentos JSON inválidos.":(err as Error).message);}};
  return <section className="workspace-view">
    <div className="page-topline"><span className="eyebrow">WORKSPACE / EXECUÇÃO</span><span className="subtle-count">{plans.length} PLANOS</span></div>
    <div className="page-title-row"><div><h1>Tarefas</h1><p>Planejamento e execução supervisionada.</p></div><button className="quiet-button" onClick={()=>run("refresh",refresh)}><RefreshCw size={14}/> Atualizar</button></div>
    <div className="task-summary"><div><span className="summary-number">{plans.filter(p=>p.status==="completed").length}</span><span>Concluídos</span></div><div><span className="summary-number">{plans.filter(p=>p.status==="active").length}</span><span>Ativos</span></div><div><span className="summary-number">{actions.filter(a=>a.status==="pending_approval").length}</span><span>Aguardando aprovação</span></div></div>
    {error&&<ErrorBox text={error}/>}
    <div className="section-label">CRIAR PLANO <span className="line"/></div>
    <form className="inline-create" onSubmit={create}><input value={objective} onChange={e=>setObjective(e.target.value)} minLength={3} maxLength={1000} placeholder="Descreva um objetivo para o Planner..."/><button className="primary-button" disabled={busy==="create"||objective.trim().length<3}><Plus size={14}/> Gerar plano</button></form>
    <p className="muted-note">Planos novos começam como rascunho e exigem aprovação.</p>
    <div className="section-label">PLANOS <span className="line"/></div>
    {loading?<Loading/>:plans.length===0?<p className="api-message">Nenhum plano criado ainda.</p>:<div className="plan-list">{plans.map(plan=><article className="plan-card" key={plan.id}>
      <div className="task-title-line"><h3>{plan.objective}</h3><span className="task-status">{labels[plan.status]??plan.status}</span></div><p>{plan.summary}</p>
      <div className="plan-progress"><span style={{width:(plan.progress?.progress_percent??0)+"%"}}/></div><small className="plan-progress-label">{plan.progress?.completed??0}/{plan.progress?.total??0} tarefas · {plan.progress?.progress_percent??0}%</small>
      {plan.status==="draft"&&<button className="primary-button compact" disabled={busy===plan.id} onClick={()=>run(plan.id,()=>nexusApi.approvePlan(plan.id))}><Check size={14}/> Aprovar plano</button>}
      <button className="quiet-button compact" onClick={()=>{setBusy("detail");nexusApi.planDetail(plan.id).then(setPlanDetail).catch((e:Error)=>setError(e.message)).finally(()=>setBusy(""));}}>Ver etapas</button>
    </article>)}</div>}
    {planDetail&&<article className="plan-card plan-detail"><div className="task-title-line"><strong>Etapas: {planDetail.plan.objective}</strong><button className="icon-danger" onClick={()=>setPlanDetail(null)}><X size={14}/></button></div>{planDetail.tasks.map(t=><div className="nested-task" key={t.id}><strong>{t.title}</strong><p>{t.description}</p><small>{labels[t.status]??t.status} · ferramenta: {t.recommended_tool??"não definida"}</small></div>)}</article>}
    <div className="section-label">TAREFAS EXECUTÁVEIS <span className="line"/></div>
    {tasks.length===0?<p className="api-message">Não há tarefas pendentes em planos ativos.</p>:<div className="task-list">{tasks.map(task=><article className="task-card task-card-column" key={task.id}>
      <div className="task-content"><div className="task-title-line"><h3>{task.title}</h3><span className="task-status">{labels[task.status]??task.status}</span></div><p>{task.description}</p>
        {task.recommended_tool&&<div className="recommendation"><code>{task.recommended_tool}</code><span>{task.tool_recommendation_reason}</span><small>Confiança: {task.tool_recommendation_score??"—"} · amostras: {task.tool_recommendation_samples??0}</small></div>}
        <select className="task-status-select" value={task.status} disabled={busy===task.id} onChange={e=>run(task.id,()=>nexusApi.updateTask(task.id,e.target.value))}><option value="pending">Pendente</option><option value="in_progress">Em andamento</option><option value="completed">Concluída</option><option value="blocked">Bloqueada</option><option value="cancelled">Cancelada</option></select>
        {task.status==="in_progress"&&<details className="proposal-details"><summary>Propor ação ao Executor</summary><form className="proposal-form" onSubmit={e=>proposal(e,task)}>
          <select value={drafts[task.id]?.tool??task.recommended_tool??""} onChange={e=>setDrafts(old=>({...old,[task.id]:{tool:e.target.value,args:old[task.id]?.args??defaultArgs(e.target.value)}}))}><option value="">Ferramenta recomendada</option><option value="list_directory">list_directory</option><option value="read_file">read_file</option><option value="create_file">create_file</option></select>
          <textarea rows={3} aria-label="Argumentos JSON" value={drafts[task.id]?.args??defaultArgs(task.recommended_tool)} onChange={e=>setDrafts(old=>({...old,[task.id]:{tool:old[task.id]?.tool??task.recommended_tool??"",args:e.target.value}}))}/>
          <button className="quiet-button" disabled={busy==="proposal"}><Shield size={14}/> Enviar para aprovação</button>
        </form></details>}
      </div></article>)}</div>}
    <div className="section-label">AÇÕES DO EXECUTOR <span className="line"/></div>
    {actions.length===0?<p className="api-message">Nenhuma ação registrada.</p>:<div className="action-list">{actions.map(action=><article className="action-card" key={action.id}>
      <div className="task-title-line"><strong>{action.tool}</strong><span className="task-status">{labels[action.status]??action.status}</span></div><pre>{action.arguments}</pre>{action.error&&<ErrorBox text={action.error}/>} {action.result&&<pre>{action.result}</pre>}
      {action.status==="pending_approval"&&<div className="action-buttons"><button className="primary-button compact" disabled={busy===action.id} onClick={()=>run(action.id,()=>nexusApi.approveAction(action.id))}><Check size={14}/> Aprovar e executar</button><button className="quiet-button" disabled={busy===action.id} onClick={()=>run(action.id,()=>nexusApi.rejectAction(action.id))}><X size={14}/> Rejeitar</button></div>}
    </article>)}</div>}
    <div className="section-label">APRENDIZADO DO PLANNER <span className="line"/></div><button className="quiet-button" onClick={()=>nexusApi.plannerLearning().then(setLearning).catch((e:Error)=>setError(e.message))}>Consultar estatísticas de execução</button>{learning&&<pre className="data-preview">{JSON.stringify(learning,null,2)}</pre>}
    <div className="approval-note"><Shield size={17}/><div><strong>Guardian / aprovação humana</strong><p>Sem shell arbitrário. O Executor só aceita ferramentas restritas e não sobrescreve arquivos.</p></div></div>
  </section>;
}

function Knowledge() {
  const [memories,setMemories]=useState<Memory[]>([]);
  const [suggestions,setSuggestions]=useState<Suggestion[]>([]);
  const [query,setQuery]=useState("");
  const [content,setContent]=useState("");
  const [type,setType]=useState("fact");
  const [project,setProject]=useState("");
  const [loading,setLoading]=useState(true);
  const [busy,setBusy]=useState("");
  const [error,setError]=useState("");
  const [searchOutput,setSearchOutput]=useState("");
  const [relations,setRelations]=useState<Record<string,MemoryRelation[]>>({});
  const [editingId,setEditingId]=useState("");
  const [editContent,setEditContent]=useState("");
  const [editType,setEditType]=useState("fact");
  const [editProject,setEditProject]=useState("");
  const [relationSource,setRelationSource]=useState("");
  const [relationTarget,setRelationTarget]=useState("");
  const [relationType,setRelationType]=useState("related_to");
  const [relationDescription,setRelationDescription]=useState("");
  const refresh=async()=>{const [m,s]=await Promise.all([nexusApi.memories(query.trim()),nexusApi.suggestions()]);setMemories(m);setSuggestions(s);};
  useEffect(()=>{let alive=true;const timer=window.setTimeout(()=>{Promise.all([nexusApi.memories(query.trim()),nexusApi.suggestions()]).then(([m,s])=>{if(alive){setMemories(m);setSuggestions(s);}}).catch((e:Error)=>{if(alive)setError(e.message);}).finally(()=>{if(alive)setLoading(false);});},query?250:0);return()=>{alive=false;window.clearTimeout(timer);};},[query]);
  const run=async(key:string,fn:()=>Promise<unknown>)=>{setBusy(key);setError("");try{await fn();await refresh();}catch(e){setError((e as Error).message);}finally{setBusy("");}};
  const create=async(e:FormEvent)=>{e.preventDefault();if(!content.trim())return;await run("create",async()=>{await nexusApi.createMemory({type:type as Memory["type"],content:content.trim(),source:"user",project:project.trim()||null});setContent("");setProject("");});};
  return <section className="workspace-view knowledge-view">
    <div className="page-topline"><span className="eyebrow">KNOWLEDGE / MEMÓRIA</span><span className="subtle-count">SQLITE + ÍNDICE LOCAL</span></div>
    <div className="page-title-row"><div><h1>Conhecimento</h1><p>Memórias persistidas, busca e revisão de relações.</p></div><button className="quiet-button" disabled={busy==="archivist"} onClick={()=>run("archivist",()=>nexusApi.runArchivist())}><Sparkles size={14}/> Executar Archivist</button></div>
    {error&&<ErrorBox text={error}/>}
    <div className="section-label">REGISTRAR MEMÓRIA <span className="line"/></div>
    <form className="memory-create" onSubmit={create}>
      <div className="form-row"><select value={type} onChange={e=>setType(e.target.value)}><option value="fact">Fato</option><option value="concept">Conceito</option><option value="decision">Decisão</option><option value="preference">Preferência</option><option value="task">Tarefa</option><option value="event">Evento</option><option value="experience">Experiência</option><option value="hypothesis">Hipótese</option><option value="source">Fonte</option></select><input value={project} onChange={e=>setProject(e.target.value)} placeholder="Projeto (opcional)"/></div>
      <textarea rows={3} maxLength={12000} value={content} onChange={e=>setContent(e.target.value)} placeholder="Escreva uma informação para guardar..." required/><button className="primary-button" disabled={busy==="create"||!content.trim()}><Plus size={14}/> Salvar memória</button>
    </form>
    <div className="section-label">MEMÓRIAS REGISTRADAS <span className="line"/></div>
    <div className="memory-search"><Search size={15}/><input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Buscar nas memórias..." aria-label="Buscar memórias"/></div>
    <div className="search-mode-actions"><button className="quiet-button" disabled={!query.trim()} onClick={()=>nexusApi.semanticSearch(query).then(v=>setSearchOutput(JSON.stringify(v,null,2))).catch((e:Error)=>setError(e.message))}>Busca semântica</button><button className="quiet-button" disabled={!query.trim()} onClick={()=>nexusApi.hybridSearch(query).then(v=>setSearchOutput(JSON.stringify(v,null,2))).catch((e:Error)=>setError(e.message))}>Busca híbrida</button><button className="quiet-button" onClick={()=>run("index",()=>nexusApi.indexAllMemories())}>Reindexar memórias</button><button className="quiet-button" onClick={()=>run("analyze",()=>nexusApi.analyzeLatest())}>Analisar memória recente</button></div>
    {searchOutput&&<pre className="data-preview">{searchOutput}</pre>}
    {loading?<Loading/>:memories.length===0?<p className="api-message">Nenhuma memória encontrada.</p>:<div className="memory-list">{memories.map(memory=><article className="memory-card" key={memory.id}>
      <div className="memory-meta"><span>{memory.type.toUpperCase()}</span><span>{new Date(memory.created_at).toLocaleString("pt-BR")}</span></div><p>{memory.content}</p>
      <div className="memory-card-footer"><small>{memory.project?"Projeto: "+memory.project:"Sem projeto"} · origem: {memory.source}</small><button className="quiet-button compact" onClick={()=>{setEditingId(memory.id);setEditContent(memory.content);setEditType(memory.type);setEditProject(memory.project??"");}}>Editar</button><button className="quiet-button compact" onClick={()=>nexusApi.memoryRelations(memory.id).then(v=>setRelations(old=>({...old,[memory.id]:v}))).catch((e:Error)=>setError(e.message))}>Relações</button><button className="icon-danger" title="Desativar memória" onClick={()=>{if(window.confirm("Desativar esta memória?"))void run(memory.id,()=>nexusApi.deleteMemory(memory.id));}}><Trash2 size={14}/></button></div>{editingId===memory.id&&<div className="memory-edit"><select value={editType} onChange={e=>setEditType(e.target.value)}><option value="fact">Fato</option><option value="concept">Conceito</option><option value="decision">Decisão</option><option value="preference">Preferência</option><option value="task">Tarefa</option><option value="event">Evento</option><option value="experience">Experiência</option><option value="hypothesis">Hipótese</option><option value="source">Fonte</option></select><textarea rows={3} value={editContent} onChange={e=>setEditContent(e.target.value)}/><input value={editProject} onChange={e=>setEditProject(e.target.value)} placeholder="Projeto (opcional)"/><div className="action-buttons"><button className="primary-button compact" onClick={()=>run("edit-"+memory.id,async()=>{await nexusApi.updateMemory(memory.id,{type:editType,content:editContent,source:memory.source,project:editProject.trim()||null});setEditingId("");})}>Salvar edição</button><button type="button" className="quiet-button" onClick={()=>setEditingId("")}>Cancelar</button></div></div>}
      {relations[memory.id]&&<div className="relation-list">{relations[memory.id].length===0?"Sem relações registradas.":relations[memory.id].map(rel=><div key={rel.id}><strong>{rel.relation_type}</strong><span>{rel.direction==="outgoing"?"→":"←"} {rel.related_memory_content}</span><small>{rel.description}</small></div>)}</div> }
    </article>)}</div>}
    <div className="section-label">CRIAR RELAÇÃO MANUAL <span className="line"/></div>
    {memories.length>1&&<form className="relation-create" onSubmit={e=>{e.preventDefault();if(!relationSource||!relationTarget||relationSource===relationTarget)return;void run("relation",async()=>{await nexusApi.createRelation(relationSource,relationTarget,relationType,relationDescription.trim());setRelationDescription("");});}}>
      <div className="form-row"><select required value={relationSource} onChange={e=>setRelationSource(e.target.value)}><option value="">Memória de origem</option>{memories.map(m=><option key={m.id} value={m.id}>{m.content.slice(0,70)}</option>)}</select><select required value={relationTarget} onChange={e=>setRelationTarget(e.target.value)}><option value="">Memória de destino</option>{memories.map(m=><option key={m.id} value={m.id} disabled={m.id===relationSource}>{m.content.slice(0,70)}</option>)}</select></div>
      <div className="form-row"><select value={relationType} onChange={e=>setRelationType(e.target.value)}><option value="related_to">Relacionada a</option><option value="supports">Sustenta</option><option value="contradicts">Contradiz</option><option value="derived_from">Derivada de</option><option value="supersedes">Substitui</option><option value="part_of">Parte de</option></select><input value={relationDescription} onChange={e=>setRelationDescription(e.target.value)} placeholder="Descrição (opcional)"/></div>
      <button className="quiet-button" disabled={!relationSource||!relationTarget||relationSource===relationTarget}><Plus size={14}/> Criar relação</button>
    </form>}
    <div className="section-label">SUGESTÕES DE RELAÇÃO <span className="line"/></div>
    {suggestions.length===0?<p className="api-message">Nenhuma sugestão pendente. Execute o Archivist para procurar relações candidatas.</p>:<div className="action-list">{suggestions.map(s=><article className="action-card" key={s.id}>
      <div className="task-title-line"><strong>{s.kind}</strong><span className="task-status">Confiança {Math.round(s.confidence*100)}%</span></div><p>{s.reason}</p><small className="muted-note">{s.memory_a_id} ↔ {s.memory_b_id}</small>
      <div className="action-buttons"><button className="primary-button compact" onClick={()=>run(s.id,()=>nexusApi.reviewSuggestion(s.id,"approve"))}><Check size={14}/> Aprovar</button><button className="quiet-button" onClick={()=>run(s.id,()=>nexusApi.reviewSuggestion(s.id,"reject"))}><X size={14}/> Rejeitar</button><button className="quiet-button" onClick={()=>run(s.id,()=>nexusApi.reviewSuggestion(s.id,"defer"))}><Pause size={14}/> Adiar</button></div>
    </article>)}</div>}
    <div className="approval-note"><Shield size={17}/><div><strong>Memória sob controle</strong><p>Desativar não apaga fisicamente o registro. Sugestões só viram relações após aprovação.</p></div></div>
  </section>;
}


type TimelineEvent = { id:string; date:string; title:string; description:string; category:string; source:string };
function Timeline() {
  const [events,setEvents]=useState<TimelineEvent[]>([]);
  const [loading,setLoading]=useState(true);
  const [error,setError]=useState("");
  const [filter,setFilter]=useState("all");
  const refresh=async()=>{
    setLoading(true);setError("");
    try {
      const [memories,actions,plans]=await Promise.all([nexusApi.memories(),nexusApi.actions(),nexusApi.plans()]);
      const history:TimelineEvent[]=[
        {id:"birth",date:"2026-11-26T09:33:07-03:00",title:"Nascimento do repositório NEXUS",description:"O repositório principal foi criado. Começa a consolidação do projeto em uma base versionada.",category:"milestone",source:"GitHub"},
        {id:"foundation",date:"2026-11-26T09:44:09-03:00",title:"Primeira versão registrada",description:"Commit inicial (init) na branch master.",category:"development",source:"Git"},
        {id:"architecture",date:"Data não registrada",title:"Arquitetura modular definida",description:"Desktop com Tauri, React e TypeScript; backend Python/FastAPI; Ollama local; SQLite, Obsidian e índice vetorial.",category:"architecture",source:"Histórico do projeto"},
        {id:"agents",date:"Data não registrada",title:"Sistema multiagente estruturado",description:"Core, Archivist, Researcher, Planner, Developer, Analyst, Executor e Guardian com responsabilidades separadas.",category:"agents",source:"Histórico do projeto"},
        {id:"planner",date:"Data não registrada",title:"Planner implementado e validado",description:"Geração de planos, etapas, aprovação humana e recomendações adaptativas de ferramentas. Testes do Planner aprovados.",category:"agents",source:"Testes registrados"},
        {id:"executor",date:"Data não registrada",title:"Planner integrado ao Executor",description:"Recomendações de ferramentas chegam às tarefas; propostas continuam sujeitas à aprovação humana. Testes de integração aprovados.",category:"security",source:"Git + testes registrados"},
        {id:"knowledge",date:"Data não registrada",title:"Knowledge Engine integrado",description:"Memórias persistentes, busca textual/semântica/híbrida, indexação e relações revisáveis pelo usuário.",category:"feature",source:"Histórico do projeto"},
        {id:"interface",date:"Data não registrada",title:"Interface desktop conectada ao backend",description:"Painéis Início, Tarefas, Conhecimento e Configurações; chat local e diagnóstico dos serviços.",category:"feature",source:"Histórico do projeto"},
        {id:"ci",date:"Data não registrada",title:"Validação automatizada no GitHub Actions",description:"Build do frontend, compilação/importação do backend e 10 testes automatizados aprovados.",category:"quality",source:"GitHub Actions"}
      ];
      const dynamic:TimelineEvent[]=[
        ...memories.map(m=>({id:"memory-"+m.id,date:m.created_at,title:"Conhecimento registrado",description:m.content,category:"memory",source:m.project||"Knowledge"})),
        ...actions.map(a=>({id:"action-"+a.id,date:a.created_at,title:"Ação do Executor: "+a.tool,description:"Status: "+a.status+(a.error?" · "+a.error:""),category:"execution",source:"Executor"})),
        ...plans.flatMap(p=>p.created_at?[{id:"plan-"+p.id,date:p.created_at,title:"Plano criado: "+p.objective,description:p.summary,category:"planning",source:"Planner"}]:[])
      ];
      const unique=new Map<string,TimelineEvent>();
      [...history,...dynamic].forEach(item=>unique.set(item.id,item));
      setEvents([...unique.values()].sort((a,b)=>{const da=Date.parse(a.date),db=Date.parse(b.date);if(Number.isNaN(da))return Number.isNaN(db)?0:1;if(Number.isNaN(db))return -1;return db-da;}));
    } catch(e) {setError((e as Error).message);}
    finally {setLoading(false);}
  };
  useEffect(()=>{void refresh();},[]);
  const visible=events.filter(e=>filter==="all"||e.category===filter);
  const categories=[["all","Tudo"],["milestone","Marcos"],["architecture","Arquitetura"],["agents","Agentes"],["feature","Funcionalidades"],["memory","Memórias"],["execution","Execução"],["security","Segurança"],["quality","Qualidade"]];
  return <section className="workspace-view timeline-view">
    <div className="page-topline"><span className="eyebrow">NEXUS / HISTÓRICO</span><span className="subtle-count">{events.length} REGISTROS</span></div>
    <div className="page-title-row"><div><h1>Timeline</h1><p>A evolução do NEXUS, do nascimento às próximas descobertas.</p></div><button className="quiet-button" onClick={()=>void refresh()}><RefreshCw size={14}/> Atualizar</button></div>
    <div className="timeline-intro"><Clock3 size={18}/><div><strong>Uma história em construção</strong><p>Marcos conhecidos já estão registrados. Novas memórias, planos datados e ações do Executor aparecem aqui automaticamente quando são salvos no sistema.</p></div></div>
    <div className="timeline-filters">{categories.map(([value,label])=><button key={value} className={filter===value?"active":""} onClick={()=>setFilter(value)}>{label}</button>)}</div>
    {error&&<ErrorBox text={error}/>}
    {loading?<Loading/>:visible.length===0?<p className="api-message">Nenhum registro nesta categoria.</p>:<div className="timeline-list">{visible.map(event=><article className="timeline-event" key={event.id}><span className="timeline-node"><GitBranch size={13}/></span><div className="timeline-event-content"><div className="timeline-meta"><span>{event.category.toUpperCase()}</span><time>{Number.isNaN(new Date(event.date).getTime())?event.date:new Date(event.date).toLocaleString("pt-BR",{dateStyle:"medium",timeStyle:event.date.length>10?"short":undefined})}</time></div><h3>{event.title}</h3><p>{event.description}</p><small>Origem: {event.source}</small></div></article>)}</div>}
    <p className="timeline-footnote">A timeline não inventa datas para dados sem timestamp. Eventos futuros serão incluídos conforme os módulos registrarem novas atividades.</p>
  </section>;
}


function Agenda() {
  const [jobs,setJobs]=useState<ScheduledJob[]>([]);
  const [notifications,setNotifications]=useState<NotificationItem[]>([]);
  const [projects,setProjects]=useState<WorkspaceProject[]>([]);
  const [projectId,setProjectId]=useState("");
  const [manualOrder,setManualOrder]=useState(0);
  const [title,setTitle]=useState("");
  const [description,setDescription]=useState("");
  const [scheduledAt,setScheduledAt]=useState("");
  const [desktopNotification, setDesktopNotification] = useState(false);
  const [recurrence,setRecurrence]=useState<"once"|"daily"|"weekly">("once");
  const [jobType,setJobType]=useState<"reminder"|"maintenance_check">("reminder");
  const [priority,setPriority]=useState(3);
  const [sortBy,setSortBy]=useState<"date"|"priority"|"manual">("date");
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const timezone=Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  const refresh=async()=>{const [nextJobs,nextNotifications,nextProjects]=await Promise.all([nexusApi.scheduledJobs(sortBy),nexusApi.notifications(),nexusApi.workspaceProjects()]);setJobs(nextJobs);setNotifications(nextNotifications);setProjects(nextProjects);};
  useEffect(()=>{let alive=true;Promise.all([nexusApi.scheduledJobs(sortBy),nexusApi.notifications(),nexusApi.workspaceProjects()]).then(([j,n,p])=>{if(alive){setJobs(j);setNotifications(n);setProjects(p);}}).catch((e:Error)=>{if(alive)setError(e.message);});return()=>{alive=false;};},[sortBy]);
  const submit=async(e:FormEvent)=>{e.preventDefault();if(!title.trim()||!scheduledAt)return;setBusy(true);setError("");setNotice("");try{await nexusApi.createScheduledJob({title,description,scheduled_at:new Date(scheduledAt).toISOString(),recurrence,job_type:jobType,timezone_name:timezone,priority,manual_order:manualOrder,project_id:projectId||null,desktop_notification:desktopNotification});setTitle("");setDescription("");setScheduledAt("");setNotice("Agendamento salvo. O serviço local cuidará do disparo.");await refresh();}catch(err){setError((err as Error).message);}finally{setBusy(false);}};
  const togglePause = async (job: ScheduledJob) => {
    setBusy(true);
    setError("");
    try {
      await nexusApi.setScheduledJobPaused(job.id, !job.paused);
      await refresh();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const cancel=async(id:string)=>{try{await nexusApi.cancelScheduledJob(id);await refresh();}catch(err){setError((err as Error).message);}};
  const read=async(id:string)=>{try{await nexusApi.markNotificationRead(id);await refresh();}catch(err){setError((err as Error).message);}};
  return <section className="panel-view">
    <div className="section-heading"><div><span className="eyebrow">ORGANIZAÇÃO PESSOAL</span><h1>Agenda & Planner</h1><p>Lembretes e rotinas persistentes, mesmo com a interface fechada.</p></div><button className="secondary-button" onClick={()=>void refresh()}><RefreshCw size={15}/> Atualizar</button></div>
    {error&&<ErrorBox text={error}/>}{notice&&<p className="api-message">{notice}</p>}
    <form className="developer-form" onSubmit={submit}>
      <h2>Novo agendamento</h2>
      <label>Título<input value={title} onChange={e=>setTitle(e.target.value)} maxLength={160} required placeholder="Ex.: Entregar projeto"/></label>
      <label>Descrição<textarea value={description} onChange={e=>setDescription(e.target.value)} maxLength={2000} placeholder="Detalhes ou instruções para lembrar"/></label>
      <div className="form-grid">
        <label>Data e horário<input type="datetime-local" value={scheduledAt} onChange={e=>setScheduledAt(e.target.value)} required/></label>
        <label>Recorrência<select value={recurrence} onChange={e=>setRecurrence(e.target.value as "once"|"daily"|"weekly")}><option value="once">Uma vez</option><option value="daily">Diariamente</option><option value="weekly">Toda semana</option></select></label>
      </div>
      <label>Prioridade<select value={priority} onChange={e=>setPriority(Number(e.target.value))}><option value={1}>1 — Crítica</option><option value={2}>2 — Alta</option><option value={3}>3 — Normal</option><option value={4}>4 — Baixa</option><option value={5}>5 — Mínima</option></select></label>
      <label>Projeto relacionado<select value={projectId} onChange={e=>setProjectId(e.target.value)}><option value="">Sem projeto</option>{projects.map(p=><option key={p.id} value={p.id}>{p.title}</option>)}</select></label>
      <label>Ordem manual<input type="number" min={0} max={1000000} value={manualOrder} onChange={e=>setManualOrder(Number(e.target.value))}/></label>\n      <label>Categoria<select value={jobType} onChange={e=>setJobType(e.target.value as "reminder"|"maintenance_check")}><option value="reminder">Lembrete</option><option value="maintenance_check">Verificação de manutenção (aviso)</option></select></label>
      <p className="settings-footnote">Fuso horário detectado: {timezone}. Rotinas de manutenção apenas geram avisos nesta etapa; não executam comandos nem atualizam o sistema.</p>
      <label><input type="checkbox" checked={desktopNotification} onChange={event=>setDesktopNotification(event.target.checked)}/> Mostrar aviso no desktop</label>
      <button className="primary-button" disabled={busy||!title.trim()||!scheduledAt}>{busy?<LoaderCircle size={15} className="spin-icon"/>:<Plus size={15}/>} Salvar agendamento</button>
    </form>
    <div className="panel-list"><div className="proposal-heading"><h2>Próximos agendamentos</h2><select value={sortBy} onChange={e=>{setSortBy(e.target.value as "date"|"priority"|"manual");}}><option value="date">Ordenar por data</option><option value="priority">Ordenar por prioridade</option><option value="manual">Ordem manual</option></select></div>{jobs.length===0?<p className="api-message">Nenhum agendamento ativo.</p>:jobs.map(job=><article className="developer-proposal" key={job.id}><div className="proposal-heading"><div><strong>{job.title}</strong><small>Prioridade {job.priority} · {new Date(job.next_run_at).toLocaleString()} · {job.recurrence==="once"?"Uma vez":job.recurrence==="daily"?"Diário":"Semanal"}</small></div><div><button className="secondary-button" disabled={busy} onClick={()=>void togglePause(job)}>{job.paused?"Retomar":"Pausar"}</button><button className="icon-button" disabled={busy} onClick={()=>void cancel(job.id)} aria-label="Cancelar agendamento"><X size={16}/></button></div></div>{job.description&&<p>{job.description}</p>}</article>)}</div>
    <div className="panel-list"><h2>Notificações</h2>{notifications.length===0?<p className="api-message">Nenhuma notificação registrada.</p>:notifications.map(item=><article className="developer-proposal" key={item.id}><div className="proposal-heading"><div><strong>{item.title}</strong><small>{new Date(item.created_at).toLocaleString()} · {item.read_at?"Lida":"Não lida"}</small></div>{!item.read_at&&<button className="secondary-button" onClick={()=>void read(item.id)}>Marcar como lida</button>}</div>{item.message&&<p>{item.message}</p>}</article>)}</div>
  </section>;
}

function Developer() {
  const [proposals,setProposals]=useState<DeveloperProposal[]>([]);
  const [paths,setPaths]=useState("app/backend/main.py");
  const [focus,setFocus]=useState("Identificar bugs, riscos e otimizações seguras.");
  const [loading,setLoading]=useState(true);
  const [busy,setBusy]=useState("");
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const refresh=async()=>{setProposals(await nexusApi.developerProposals());};
  useEffect(()=>{let alive=true;nexusApi.developerProposals().then(items=>{if(alive)setProposals(items);}).catch((e:Error)=>{if(alive)setError(e.message);}).finally(()=>{if(alive)setLoading(false);});return()=>{alive=false;};},[]);
  const analyze=async(e:FormEvent)=>{e.preventDefault();const selected=paths.split(",").map(x=>x.trim()).filter(Boolean);if(!selected.length)return;setBusy("analyze");setError("");setNotice("");try{const result=await nexusApi.analyzeCode(selected,focus);if("id" in result){setNotice("Proposta criada. Nenhum arquivo foi alterado.");await refresh();}else setNotice(result.summary);}catch(err){setError((err as Error).message);}finally{setBusy("");}};
  const review=async(proposal:DeveloperProposal,changeId:string,decision:"approve"|"reject")=>{setBusy(changeId);setError("");setNotice("");try{await nexusApi.reviewDeveloperChange(proposal.id,changeId,decision);await refresh();setNotice(decision==="approve"?"Alteração aprovada e aplicada no repositório local.":"Alteração rejeitada; arquivo preservado.");}catch(err){setError((err as Error).message);}finally{setBusy("");}};
  return <section className="workspace-view">
    <div className="page-topline"><span className="eyebrow">NEXUS / ENGENHARIA</span><span className="subtle-count">{proposals.length} PROPOSTAS</span></div>
    <div className="page-title-row"><div><h1>Developer</h1><p>Revisão de código e melhorias sob aprovação humana.</p></div><button className="quiet-button" onClick={()=>void refresh()}><RefreshCw size={14}/> Atualizar</button></div>
    <div className="approval-note"><Shield size={17}/><div><strong>Controle por alteração</strong><p>O Developer só analisa os arquivos indicados. Cada arquivo precisa de aprovação individual antes de ser alterado. A aplicação ocorre no repositório local, sem commit ou push automático.</p></div></div>
    <div className="section-label">NOVA ANÁLISE <span className="line"/></div>
    <form className="inline-create developer-form" onSubmit={analyze}>
      <input value={paths} onChange={e=>setPaths(e.target.value)} placeholder="app/backend/main.py, app/backend/..." aria-label="Caminhos dos arquivos separados por vírgula"/>
      <input value={focus} onChange={e=>setFocus(e.target.value)} maxLength={1000} aria-label="Objetivo da análise"/>
      <button className="primary-button" disabled={busy==="analyze"||!paths.trim()}><Code2 size={14}/>{busy==="analyze"?" Analisando...":" Analisar código"}</button>
    </form>
    <p className="muted-note">Até 3 arquivos por análise. Permitidos: app/backend e app/frontend/src. A análise usa o Ollama local e não altera arquivos.</p>
    {error&&<ErrorBox text={error}/>}
    {notice&&<p className="api-message">{notice}</p>}
    <div className="section-label">PROPOSTAS <span className="line"/></div>
    {loading?<Loading/>:proposals.length===0?<p className="api-message">Nenhuma proposta. Inicie uma análise acima.</p>:<div className="task-list">{proposals.map(proposal=><article className="task-card" key={proposal.id}>
      <div className="task-title-line"><h3>{proposal.summary}</h3><span className="task-status">{labels[proposal.status]??proposal.status}</span></div>
      <p>{proposal.rationale}</p><p><strong>Benefício:</strong> {proposal.benefit}</p><p><strong>Impacto:</strong> {proposal.impact}</p><p><strong>Risco:</strong> {proposal.risk}</p>
      {proposal.tests.length>0&&<p><strong>Validação sugerida:</strong> {proposal.tests.join(" · ")}</p>}
      {proposal.changes.map(change=><div className="nested-task" key={change.id}>
        <div className="task-title-line"><strong>{change.file_path}</strong><span className="task-status">{labels[change.status]??change.status}</span></div>
        <p>{change.explanation}</p>
        {change.diff&&<pre className="code-diff">{change.diff}</pre>}
        {change.error&&<p className="api-error">{change.error}</p>}
        {change.status==="pending"&&<div className="action-buttons"><button className="primary-button compact" disabled={!!busy} onClick={()=>void review(proposal,change.id,"approve")}><Check size={14}/> Aprovar esta alteração</button><button className="quiet-button compact" disabled={!!busy} onClick={()=>void review(proposal,change.id,"reject")}><X size={14}/> Rejeitar</button></div>}
      </div>)}
      <small className="muted-note">Criada em {new Date(proposal.created_at).toLocaleString("pt-BR")}</small>
    </article>)}</div>}
  </section>;
}

function Settings() {
  const [runtime,setRuntime]=useState<RuntimeStatus|null>(null);
  const [tools,setTools]=useState<{name:string;description:string}[]>([]);
  const [error,setError]=useState("");
  const [loading,setLoading]=useState(true);
  const [inventory,setInventory]=useState<SystemInventory|null>(null);
  const [inventoryLoading,setInventoryLoading]=useState(false);
  const [inventoryError,setInventoryError]=useState("");
  const [scale,setScale]=useState(()=>Number(localStorage.getItem("nexus-ui-scale")||"100"));
  useEffect(()=>{document.documentElement.style.zoom=String(scale/100);localStorage.setItem("nexus-ui-scale",String(scale));},[scale]);
  const refresh=()=>Promise.all([nexusApi.runtimeStatus(),nexusApi.tools()]).then(([r,t])=>{setRuntime(r);setTools(t.tools);setError("");}).catch((e:Error)=>setError(e.message)).finally(()=>setLoading(false));
  useEffect(()=>{void refresh();},[]);
  const analyzeComputer=async()=>{setInventoryLoading(true);setInventoryError("");try{setInventory(await nexusApi.systemInventory());}catch(e){setInventoryError((e as Error).message);}finally{setInventoryLoading(false);}};
  const bytes=(value:number)=>value>=1024**3?(value/1024**3).toFixed(1)+" GB":value>=1024**2?(value/1024**2).toFixed(0)+" MB":value+" B";
  return <section className="workspace-view">
    <div className="page-topline"><span className="eyebrow">NEXUS / SISTEMA</span><span className="subtle-count">DIAGNÓSTICO LOCAL</span></div>
    <div className="page-title-row"><div><h1>Configurações</h1><p>Estado dos serviços, hardware e software local.</p></div><button className="quiet-button" onClick={()=>{setLoading(true);void refresh();}}><RefreshCw size={14}/> Atualizar</button></div>
    <div className="section-label">APARÊNCIA <span className="line"/></div>
    <article className="settings-card scale-setting"><span className="settings-icon"><Maximize2 size={18}/></span><span className="settings-copy"><strong>Escala da interface</strong><small>Ajusta o tamanho global dos elementos. Atual: {scale}%</small><input aria-label="Escala da interface" type="range" min="80" max="130" step="5" value={scale} onChange={e=>setScale(Number(e.target.value))}/></span><button className="quiet-button" onClick={()=>setScale(100)}>Padrão</button></article>
    {error&&<ErrorBox text={error}/>}
    {loading?<Loading/>:runtime&&<><div className="settings-list">
      <article className="settings-card"><span className="settings-icon"><Activity size={18}/></span><span className="settings-copy"><strong>API FastAPI</strong><small>Servidor local: {runtime.api}</small></span><span className="settings-status">ONLINE</span></article>
      <article className="settings-card"><span className="settings-icon"><Brain size={18}/></span><span className="settings-copy"><strong>Ollama</strong><small>{runtime.ollama.online?"Modelos: "+(runtime.ollama.models.join(", ")||"nenhum detectado"):"Serviço local indisponível"}</small></span><span className="settings-status">{runtime.ollama.online?"ONLINE":"OFFLINE"}</span></article>
      <article className="settings-card"><span className="settings-icon"><Database size={18}/></span><span className="settings-copy"><strong>Modelo configurado</strong><small>{runtime.configured_model}</small></span><span className="settings-status">{runtime.ollama.models.includes(runtime.configured_model)?"INSTALADO":"VERIFICAR"}</span></article>
      <article className="settings-card"><span className="settings-icon"><WifiOff size={18}/></span><span className="settings-copy"><strong>Privacidade</strong><small>Chat e inferência usam serviços em localhost.</small></span><span className="settings-status">OFFLINE FIRST</span></article>
      <article className="settings-card"><span className="settings-icon"><Shield size={18}/></span><span className="settings-copy"><strong>Executor</strong><small>Áreas: {runtime.executor.allowed_areas.join(", ")} · shell: {runtime.executor.shell_access?"habilitado":"bloqueado"}</small></span><span className="settings-status">RESTRITO</span></article>
    </div><div className="section-label">ANÁLISE DO COMPUTADOR <span className="line"/></div>
    <p className="muted-note">Inventário somente leitura de hardware, sistema operacional, pacotes instalados e processos. Não abre documentos pessoais nem coleta argumentos de processos.</p>
    <button className="primary-button" disabled={inventoryLoading} onClick={()=>void analyzeComputer()}><Activity size={14}/>{inventoryLoading?" Analisando...":" Analisar hardware e software"}</button>
    {inventoryError&&<ErrorBox text={inventoryError}/>}
    {inventory&&<div className="inventory-panel">
      <p className="muted-note">Coletado em {new Date(inventory.collected_at).toLocaleString("pt-BR")} · {inventory.scope}</p>
      <div className="task-summary"><div><span className="summary-number">{inventory.cpu.logical_cores}</span><span>Núcleos lógicos</span></div><div><span className="summary-number">{bytes(inventory.memory.total_bytes)}</span><span>Memória RAM</span></div><div><span className="summary-number">{inventory.software.installed_count}</span><span>Pacotes instalados</span></div><div><span className="summary-number">{inventory.processes.running_count}</span><span>Processos ativos</span></div></div>
      <div className="settings-list">
        <article className="settings-card"><span className="settings-copy"><strong>Sistema operacional</strong><small>{inventory.operating_system.name} · kernel {inventory.operating_system.kernel} · {inventory.cpu.architecture}</small></span></article>
        <article className="settings-card"><span className="settings-copy"><strong>Processador</strong><small>{inventory.cpu.model}</small></span></article>
        <article className="settings-card"><span className="settings-copy"><strong>GPU</strong><small>{inventory.gpus.length?inventory.gpus.map(g=>g.name+" ("+g.vendor_id+":"+g.device_id+")").join(", "):"Nenhuma GPU identificada"}</small></span></article>
        <article className="settings-card"><span className="settings-copy"><strong>Armazenamento físico</strong><small>{inventory.storage_devices.length?inventory.storage_devices.map(d=>d.model+" · "+d.name+" · "+bytes(d.size_bytes)).join(" | "):"Nenhum dispositivo identificado"}</small></span></article>
        <article className="settings-card"><span className="settings-copy"><strong>Gerenciadores de software</strong><small>{inventory.software.managers_detected.join(", ")||"Nenhum gerenciador conhecido detectado"} · lista limitada a 500 nomes</small></span></article>
        <article className="settings-card"><span className="settings-copy"><strong>Uso dos sistemas de arquivos</strong><small>{Object.values(inventory.filesystem_usage).map(d=>d.path+": "+bytes(d.used_bytes)+" usados de "+bytes(d.total_bytes)).join(" | ")||"Indisponível"}</small></span></article>
      </div>
      <details className="proposal-details"><summary>Ver pacotes instalados e processos (resumo)</summary><div className="source-list">{inventory.software.packages.map(name=><div key={name}><Package size={14}/><span><strong>{name}</strong></span></div>)}</div><div className="source-list">{inventory.processes.top_processes.map(p=><div key={p.name}><Activity size={14}/><span><strong>{p.name}</strong><small>{p.instances} instância(s)</small></span></div>)}</div></details>
    </div>}
    <div className="section-label">FERRAMENTAS DISPONÍVEIS <span className="line"/></div><div className="source-list">{tools.map(tool=><div key={tool.name}><Terminal size={16}/><span><strong>{tool.name}</strong><small>{tool.description}</small></span><span className="source-state">RESTRITA</span></div>)}</div>
    <p className="settings-footnote">Esta tela consulta o estado real. Alterações de modelo e permissões ainda não são editáveis pela interface.</p></>}
  </section>;
}

function Workspace() {
  const [projects,setProjects]=useState<WorkspaceProject[]>([]);
  const [pages,setPages]=useState<WorkspacePage[]>([]);
  const [title,setTitle]=useState(""); const [description,setDescription]=useState("");
  const [pageTitle,setPageTitle]=useState(""); const [content,setContent]=useState(""); const [editingPageId,setEditingPageId]=useState<string|null>(null);
  const [projectId,setProjectId]=useState(""); const [error,setError]=useState("");
  const refresh=async()=>{const [p,g]=await Promise.all([nexusApi.workspaceProjects(),nexusApi.workspacePages()]);setProjects(p);setPages(g);};
  useEffect(()=>{void refresh().catch(e=>setError((e as Error).message));},[]);
  const addProject=async(e:FormEvent)=>{e.preventDefault();try{await nexusApi.createWorkspaceProject({title,description,priority:3,due_at:null});setTitle("");setDescription("");await refresh();}catch(e){setError((e as Error).message);}};
  const addPage=async(e:FormEvent)=>{e.preventDefault();try{const payload={title:pageTitle,content,project_id:projectId||null,tags:[]};if(editingPageId)await nexusApi.updateWorkspacePage(editingPageId,payload);else await nexusApi.createWorkspacePage(payload);setPageTitle("");setContent("");setEditingPageId(null);await refresh();}catch(e){setError((e as Error).message);}};
  return <section className="panel-view"><div className="section-heading"><div><span className="eyebrow">CONHECIMENTO E PROJETOS</span><h1>NEXUS Workspace</h1><p>Projetos e páginas locais, conectados à base do NEXUS.</p></div><button className="secondary-button" onClick={()=>void refresh()}><RefreshCw size={15}/> Atualizar</button></div>
    {error&&<ErrorBox text={error}/>}
    <form className="developer-form" onSubmit={addProject}><h2>Novo projeto</h2><label>Nome<input value={title} onChange={e=>setTitle(e.target.value)} required maxLength={160}/></label><label>Descrição<textarea value={description} onChange={e=>setDescription(e.target.value)} maxLength={4000}/></label><button className="primary-button" disabled={!title.trim()}><Plus size={15}/> Criar projeto</button></form>
    <div className="panel-list"><h2>Projetos</h2>{projects.length===0?<p className="api-message">Nenhum projeto cadastrado.</p>:projects.map(p=><article className="developer-proposal" key={p.id}><strong>{p.title}</strong><p>{p.description}</p><small>Prioridade {p.priority} · {p.due_at?new Date(p.due_at).toLocaleDateString():"Sem prazo"}</small></article>)}</div>
    <form className="developer-form" onSubmit={addPage}><h2>{editingPageId?"Editar página":"Nova página"}</h2><label>Título<input value={pageTitle} onChange={e=>setPageTitle(e.target.value)} required maxLength={200}/></label><label>Projeto<select value={projectId} onChange={e=>setProjectId(e.target.value)}><option value="">Sem projeto</option>{projects.map(p=><option key={p.id} value={p.id}>{p.title}</option>)}</select></label><label>Conteúdo<textarea value={content} onChange={e=>setContent(e.target.value)} maxLength={100000} rows={7}/></label><div className="form-actions"><button className="primary-button" disabled={!pageTitle.trim()}><Plus size={15}/> {editingPageId?"Atualizar página":"Salvar página"}</button>{editingPageId&&<button type="button" className="secondary-button" onClick={()=>{setEditingPageId(null);setPageTitle("");setContent("");}}>Cancelar edição</button>}</div></form>
    <div className="panel-list"><h2>Páginas</h2>{pages.map(p=><article className="developer-proposal" key={p.id}><div className="proposal-heading"><strong>{p.title}</strong><button className="secondary-button" onClick={()=>{setEditingPageId(p.id);setPageTitle(p.title);setContent(p.content);setProjectId(p.project_id||"");}}>Editar</button></div><p>{p.content.slice(0,500)}</p><small>Atualizada em {new Date(p.updated_at).toLocaleString()}</small></article>)}</div>
  </section>;
}

function WebIntelligence() {
  const [settings,setSettings]=useState<WebSettings|null>(null); const [domains,setDomains]=useState("");
  const [url,setUrl]=useState(""); const [query,setQuery]=useState(""); const [results,setResults]=useState<WebSearchResult["results"]>([]); const [sources,setSources]=useState<WebSource[]>([]);
  const [save,setSave]=useState(true); const [busy,setBusy]=useState(false); const [error,setError]=useState(""); const [notice,setNotice]=useState("");
  const refresh=async()=>{const [cfg,list]=await Promise.all([nexusApi.webSettings(),nexusApi.webSources()]);setSettings(cfg);setDomains(cfg.allowed_domains.join(", "));setSources(list);};
  useEffect(()=>{void refresh().catch(e=>setError((e as Error).message));},[]);
  const saveSettings=async(e:FormEvent)=>{e.preventDefault();try{const cfg=await nexusApi.updateWebSettings({enabled:!!settings?.enabled,allowed_domains:domains.split(",").map(v=>v.trim()).filter(Boolean)});setSettings(cfg);setNotice("Permissões de internet atualizadas.");}catch(e){setError((e as Error).message);}};
  const research=async(e:FormEvent)=>{e.preventDefault();setBusy(true);setError("");setNotice("");try{const result=await nexusApi.researchWeb(url,save);setNotice("Fonte consultada e armazenada"+(result.memory_id?" na memória compartilhada.":"."));setUrl("");await refresh();}catch(e){setError((e as Error).message);}finally{setBusy(false);}};
  const search=async(e:FormEvent)=>{e.preventDefault();setBusy(true);setError("");try{const result=await nexusApi.searchWeb(query);setResults(result.results);}catch(e){setError((e as Error).message);}finally{setBusy(false);}};
  return <section className="panel-view"><div className="section-heading"><div><span className="eyebrow">PESQUISA EXTERNA</span><h1>Web Intelligence</h1><p>Internet desativada por padrão; fontes autorizadas e rastreáveis.</p></div></div>{error&&<ErrorBox text={error}/>}{notice&&<p className="api-message">{notice}</p>}
    {settings&&<form className="developer-form" onSubmit={saveSettings}><h2>Permissão de conexão</h2><label className="checkbox-row"><input type="checkbox" checked={settings.enabled} onChange={e=>setSettings({...settings,enabled:e.target.checked})}/> Permitir pesquisas externas</label><label>Domínios autorizados (separados por vírgula)<input value={domains} onChange={e=>setDomains(e.target.value)} placeholder="docs.python.org, developer.mozilla.org"/></label><p className="settings-footnote">Somente HTTPS, domínios listados, conteúdo até 1 MB. Para buscar, autorize também html.duckduckgo.com. Endereços locais e redirecionamentos são bloqueados.</p><button className="primary-button">Salvar permissões</button></form>}
    <form className="developer-form" onSubmit={search}><h2>Pesquisar na internet</h2><label>Termos de pesquisa<input value={query} onChange={e=>setQuery(e.target.value)} required minLength={2} maxLength={300} placeholder="Documentação Python, React..." /></label><button className="primary-button" disabled={busy||!settings?.enabled||query.trim().length<2}><Search size={15}/> Buscar na web</button></form><div className="panel-list">{results.map((item,i)=><article className="developer-proposal" key={item.url+i}><strong>{item.title}</strong><p>{item.snippet}</p><a href={item.url} target="_blank" rel="noreferrer">Abrir resultado</a></article>)}</div>
    <form className="developer-form" onSubmit={research}><h2>Pesquisar fonte</h2><label>URL HTTPS<input value={url} onChange={e=>setUrl(e.target.value)} required type="url" placeholder="https://..."/></label><label className="checkbox-row"><input type="checkbox" checked={save} onChange={e=>setSave(e.target.checked)}/> Salvar conteúdo na memória compartilhada</label><button className="primary-button" disabled={busy||!settings?.enabled||!url.trim()}>{busy?<LoaderCircle size={15} className="spin-icon"/>:<Search size={15}/>} Consultar fonte</button></form>
    <div className="panel-list"><h2>Fontes armazenadas</h2>{sources.map(item=><article className="developer-proposal" key={item.id}><strong>{item.title}</strong><p>{item.excerpt}</p><small>{item.domain} · {new Date(item.fetched_at).toLocaleString()}</small><a href={item.url} target="_blank" rel="noreferrer">Abrir fonte</a></article>)}</div>
  </section>;
}

function NexusMonitor() {
  const [data,setData]=useState<MonitorOverview|null>(null); const [error,setError]=useState("");
  const refresh=async()=>{setData(await nexusApi.monitorOverview());};
  useEffect(()=>{void refresh().catch(e=>setError((e as Error).message));const timer=window.setInterval(()=>void refresh().catch(e=>setError((e as Error).message)),10000);return()=>window.clearInterval(timer);},[]);
  return <section className="panel-view"><div className="section-heading"><div><span className="eyebrow">OBSERVABILIDADE</span><h1>NEXUS Monitor</h1><p>Estado operacional dos agentes, tarefas, agendamentos e computador.</p></div><button className="secondary-button" onClick={()=>void refresh()}><RefreshCw size={15}/> Atualizar</button></div>{error&&<ErrorBox text={error}/>}{data&&<><div className="stats-grid"><article><small>Agentes</small><strong>{data.agents.length}</strong></article><article><small>Tarefas</small><strong>{data.tasks.length}</strong></article><article><small>Agendamentos</small><strong>{data.scheduled_jobs.length}</strong></article><article><small>Notificações não lidas</small><strong>{data.unread_notifications.length}</strong></article></div><div className="panel-list"><h2>Agentes</h2>{data.agents.map((a:any)=><article className="developer-proposal" key={a.id||a.agent_id}><strong>{a.name||a.agent_id}</strong><small>{a.status||"Estado não informado"}</small></article>)}</div><div className="panel-list"><h2>Agendamentos e tarefas</h2><p>{data.tasks.length} tarefas persistentes · {data.scheduled_jobs.length} rotinas ativas</p></div><div className="panel-list"><h2>Recursos do sistema</h2><pre className="code-diff">{JSON.stringify(data.system,null,2).slice(0,12000)}</pre></div></>}</section>;
}

function Maintenance() {
  const [report,setReport]=useState<MaintenanceReport|null>(null); const [error,setError]=useState(""); const [notice,setNotice]=useState("");
  const refresh=async()=>{setReport(await nexusApi.maintenanceReport());};
  const scheduleWeekly=async()=>{const date=new Date();const days=(6-date.getDay()+7)%7||7;date.setDate(date.getDate()+days);date.setHours(9,0,0,0);try{await nexusApi.createScheduledJob({title:"Verificação semanal de manutenção",description:"Verificar atualizações do EndeavourOS/Arch, integridade e estado dos serviços. Nenhuma atualização será aplicada automaticamente.",scheduled_at:date.toISOString(),recurrence:"weekly",job_type:"maintenance_check",timezone_name:Intl.DateTimeFormat().resolvedOptions().timeZone||"UTC",priority:1,manual_order:0,project_id:null});setNotice("Verificação semanal agendada para sábado às 09:00.");}catch(e){setError((e as Error).message);}};
  useEffect(()=>{void refresh().catch(e=>setError((e as Error).message));},[]);
  return <section className="panel-view"><div className="section-heading"><div><span className="eyebrow">SAÚDE DO AMBIENTE</span><h1>NEXUS Maintenance</h1><p>Diagnóstico somente leitura do EndeavourOS/Arch Linux.</p></div><button className="secondary-button" onClick={()=>void refresh()}><RefreshCw size={15}/> Verificar</button></div>{error&&<ErrorBox text={error}/>}{notice&&<p className="api-message">{notice}</p>}<button className="primary-button" onClick={()=>void scheduleWeekly()}>Agendar verificação todo sábado às 09:00</button>{report&&<><div className="stats-grid"><article><small>Distribuição</small><strong>{report.distribution.name}</strong></article><article><small>Atualizações</small><strong>{report.updates.count}</strong></article><article><small>NEXUS service</small><strong>{report.nexus_service.state}</strong></article><article><small>Notificações desktop</small><strong>{report.desktop_notifications.available?"Disponível":"Instalar libnotify"}</strong></article><article><small>Versão NEXUS</small><strong>{report.nexus_version}</strong></article></div><div className="panel-list"><h2>Pacotes disponíveis</h2>{report.updates.packages.length?report.updates.packages.map((p,i)=><p key={i}>{p}</p>):<p>{report.updates.error||"Nenhuma atualização listada."}</p>}</div><p className="settings-footnote">{report.policy} Atualizações com pacman -Syu ainda exigirão um fluxo administrativo aprovado, com recuperação testada.</p></>}</section>;
}

function App() {
  const [section,setSection]=useState<Section>("home");
  const [serverOnline,setServerOnline]=useState<boolean|null>(null);
  const [networkOnline,setNetworkOnline]=useState(()=>navigator.onLine);
  const [ollamaOnline,setOllamaOnline]=useState<boolean|null>(null);
  const [message,setMessage]=useState("");
  const [messages,setMessages]=useState<ChatMessage[]>([]);
  const [sending,setSending]=useState(false);
  const [chatError,setChatError]=useState("");
  useEffect(()=>{let alive=true;const check=async()=>{try{await nexusApi.health();if(alive)setServerOnline(true);const s=await nexusApi.runtimeStatus();if(alive)setOllamaOnline(s.ollama.online);}catch{if(alive){setServerOnline(false);setOllamaOnline(false);}}};const online=()=>setNetworkOnline(navigator.onLine);window.addEventListener("online",online);window.addEventListener("offline",online);void check();const timer=window.setInterval(check,15000);return()=>{alive=false;window.clearInterval(timer);window.removeEventListener("online",online);window.removeEventListener("offline",online);};},[]);
  const send=async(e:FormEvent)=>{e.preventDefault();const text=message.trim();if(!text||sending)return;const next=[...messages,{role:"user" as const,content:text}].slice(-20);setMessages(next);setMessage("");setSending(true);setChatError("");try{const answer=await nexusApi.chat(next);setMessages([...next,answer]);}catch(err){setChatError((err as Error).message);}finally{setSending(false);}};
  return <main className="app-shell"><div className="main-column">
    <header className="topbar">
      <button type="button" className={"settings-trigger "+(section==="settings"?"selected":"")} onClick={()=>setSection("settings")} aria-label="Configurações" data-tooltip="Configurações"><Settings2 size={19}/></button>
      <nav className="main-nav" aria-label="Navegação principal">
        <button type="button" className={section==="agenda"?"selected":""} onClick={()=>setSection("agenda")} aria-label="Agenda" data-tooltip="Agenda"><CalendarDays size={19}/></button>
        <button type="button" className={section==="tasks"?"selected":""} onClick={()=>setSection("tasks")} aria-label="Tarefas" data-tooltip="Tarefas"><ListTodo size={19}/></button>
        <button type="button" className={section==="home"?"selected":""} onClick={()=>setSection("home")} aria-label="Início" data-tooltip="Início"><House size={19}/></button>
        <button type="button" className={section==="developer"?"selected":""} onClick={()=>setSection("developer")} aria-label="Developer" data-tooltip="Developer"><Code2 size={19}/></button>
        <button type="button" className={section==="workspace"?"selected":""} onClick={()=>setSection("workspace")} aria-label="Workspace" data-tooltip="Workspace"><FolderKanban size={19}/></button>
        <button type="button" className={section==="web"?"selected":""} onClick={()=>setSection("web")} aria-label="Web Intelligence" data-tooltip="Web Intelligence"><Globe2 size={19}/></button>
        <button type="button" className={section==="monitor"?"selected":""} onClick={()=>setSection("monitor")} aria-label="Monitor" data-tooltip="Monitor"><Monitor size={19}/></button>
        <button type="button" className={section==="maintenance"?"selected":""} onClick={()=>setSection("maintenance")} aria-label="Maintenance" data-tooltip="Maintenance"><Wrench size={19}/></button>
        <button type="button" className={section==="knowledge"?"selected":""} onClick={()=>setSection("knowledge")} aria-label="Conhecimento" data-tooltip="Conhecimento"><BookOpen size={19}/></button>
        <button type="button" className={section==="timeline"?"selected":""} onClick={()=>setSection("timeline")} aria-label="Timeline" data-tooltip="Timeline"><Clock3 size={19}/></button>
      </nav>
      <div className="topbar-right"><button type="button" className="fullscreen-trigger" title="Alternar tela cheia" aria-label="Alternar tela cheia" onClick={()=>void nexusApi.toggleFullscreen()}><Maximize2 size={16}/></button><span className="connection"><span className={"status-dot "+(serverOnline===true?"online":serverOnline===false?"offline":"checking")}/>API {serverOnline===true?"ONLINE":serverOnline===false?"OFFLINE":"..."}</span><span className="connection"><span className={"status-dot "+(ollamaOnline===true?"online":ollamaOnline===false?"offline":"checking")}/>IA {ollamaOnline===true?"ONLINE":ollamaOnline===false?"OFFLINE":"..."}</span><span className="network-status" title={networkOnline?"Rede disponível":"Sem rede"}>{networkOnline?<Wifi size={16}/>:<WifiOff size={16}/>}</span></div>
    </header>
    <div className="content-area">{section==="home"?<Home api={serverOnline} ollama={ollamaOnline}/>:section==="tasks"?<Tasks/>:section==="knowledge"?<Knowledge/>:section==="timeline"?<Timeline/>:section==="developer"?<Developer/>:section==="agenda"?<Agenda/>:section==="workspace"?<Workspace/>:section==="web"?<WebIntelligence/>:section==="monitor"?<NexusMonitor/>:section==="maintenance"?<Maintenance/>:<Settings/>}</div>
    <div className="chat-dock">
      {messages.length>0&&<div className="chat-transcript" aria-live="polite">{messages.slice(-8).map((item,i)=><div className={"chat-message "+item.role} key={i}><span>{item.role==="user"?"VOCÊ":"NEXUS"}</span><p>{item.content}</p></div>)}{sending&&<div className="chat-message assistant"><span>NEXUS</span><p><LoaderCircle size={14} className="spin-icon"/> Pensando...</p></div>}</div>}
      {chatError&&<p className="chat-error">{chatError}</p>}
      <div className="chat-context"><Sparkles size={14}/><span>CONVERSAR COM O NEXUS</span><span className="context-hint">OLLAMA LOCAL · SEM FERRAMENTAS</span></div>
      <form className="chat-input-wrap" onSubmit={send}><input value={message} onChange={e=>setMessage(e.target.value)} placeholder="Escreva uma mensagem..." aria-label="Mensagem para o NEXUS" maxLength={8000} disabled={sending}/><button type="submit" className="send-button" aria-label="Enviar mensagem" disabled={!message.trim()||sending}>{sending?<LoaderCircle size={16} className="spin-icon"/>:<ArrowUp size={17}/>}</button></form>
      <p className="chat-footnote">O chat usa o modelo local e não executa ferramentas nem altera arquivos.</p>
    </div>
  </div></main>;
}
export default App;
