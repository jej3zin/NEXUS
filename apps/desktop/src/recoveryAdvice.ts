import type {Report} from "./delegations";

type Task = {key:string; state:string; attempts:number; definition:{kind:string; depends_on:string[]}};
type Decision = {key:string; decision:string; missing_dependencies:string[]; handoff_integrity?:string};
export type Snapshot = {
  state:string;
  tasks:Task[];
  recovery?:{state_sha256:string; attempts_remaining:number; retry:Record<string,string>; resume:string|null};
  coordination?:{state_sha256:string; authorization_to_execute:boolean; executor_busy:boolean; tasks:Decision[]};
};

type Category = "intervention" | "review" | "retry" | "resume";
export type Advice = {category:Category; task?:string; message:string};
const hash = (v:unknown) => typeof v==="string" && /^[0-9a-f]{64}$/.test(v);
const refresh:Advice = {category:"intervention",message:"Dados de recuperação divergentes ou ausentes. Atualize o projeto antes de decidir."};

// The output contains no commands, receipts, goals or execution payloads.
export function recoveryAdvice(project:Snapshot):Advice[] {
  const {coordination:c,recovery:r,state,tasks}=project;
  if (state==="cancelled" || state==="superseded" || state==="draft") return [];
  if (!c || !r || c.authorization_to_execute!==false || !hash(c.state_sha256)
      || c.state_sha256!==r.state_sha256 || !Array.isArray(c.tasks)
      || c.tasks.length!==tasks.length || !Number.isSafeInteger(r.attempts_remaining)
      || r.attempts_remaining<0) return [refresh];
  const decisions=new Map(c.tasks.map(d=>[d.key,d]));
  const completed=new Set(tasks.filter(t=>t.state==="completed").map(t=>t.key));
  if (decisions.size!==tasks.length || tasks.some(t=>!decisions.has(t.key))) return [refresh];
  const items:Advice[]=[];
  const paused=state==="paused";
  for (const t of tasks) {
    const d=decisions.get(t.key)!;
    const add=(category:Category,message:string)=>items.push({category,task:t.key,message});
    if (d.handoff_integrity==="invalid" || d.decision==="invalid_handoff") {
      add("intervention","Repasse inválido. Confira os resultados de origem e as notas de aceite antes de prosseguir.");
      continue;
    }
    if (state!=="active" && !paused) continue;
    if (["completed","cancelled","running"].includes(t.state)) continue;
    if (d.decision==="budget" || (["failed","interrupted"].includes(t.state)
        && (r.attempts_remaining===0 || t.attempts>=2))) {
      add("intervention",r.attempts_remaining===0
        ? "Tentativas do projeto esgotadas. Revise o plano e o orçamento."
        : "Limite da tarefa atingido. Examine o histórico e revise o plano.");
      continue;
    }
    if (paused) continue;
    if (t.state==="awaiting_review" && d.decision==="review_result") {
      add("review","Compare o resultado com o critério de aceite e registre sua avaliação antes de aceitar.");
    } else if (t.state==="pending" && t.definition.kind==="manual" && d.decision==="manual_review") {
      add("review","Confira a entrega manual e o critério de aceite antes de registrar a conclusão.");
    } else if (t.state==="failed" || t.state==="interrupted") {
      const reason=t.state==="failed"?"Falha registrada.":"Execução interrompida.";
      if (!Array.isArray(d.missing_dependencies) || d.missing_dependencies.length
          || !t.definition.depends_on.every(key=>completed.has(key))) {
        add("intervention",reason+" Verifique o aceite das dependências.");
      } else if (d.decision!=="review_retry" || !hash(r.retry?.[t.key])
          || !["agent","skill"].includes(t.definition.kind) || t.attempts!==1) {
        add("intervention",reason+" Atualize o projeto e confira as condições de recuperação.");
      } else if (c.executor_busy!==false) {
        add("review",reason+" Aguarde o executor ficar livre e atualize o projeto.");
      } else {
        add("retry",reason+" Confira o histórico e possíveis efeitos da tentativa anterior. Após a autorização, a tarefa volta ao estado pendente e aguarda execução.");
      }
    }
  }
  if (paused && !items.length) {
    items.push(hash(r.resume)
      ? {category:"resume",message:"Projeto pausado. Confira as tarefas concluídas e as interrupções antes de decidir pela retomada."}
      : refresh);
  }
  const priority={intervention:0,resume:1,review:2,retry:3};
  return items.sort((a,b)=>priority[a.category]-priority[b.category]);
}

export function dotAdvice(dot:Report["advisory"][number]):string|null {
  if (!["failed","interrupted"].includes(dot.state)) return null;
  if (!dot.trace_complete) return "Histórico parcial. Confira os eventos disponíveis antes de decidir.";
  if (!dot.checkpoint_matches) return "O projeto mudou. Consulte a tarefa atual antes de preparar outra proposta.";
  return "Confira o especialista e o modelo local. Uma nova proposta exige revisão e consentimento próprios.";
}
