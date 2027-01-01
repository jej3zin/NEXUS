import {renderToStaticMarkup} from "react-dom/server";
import {test,expect} from "vitest";
import {DelegationSummary} from "./DelegationSummary";
import {ProjectAudit,SpecialistAdvice} from "./SpecialistAudit";
import {readDelegations,type Report} from "./delegations";

const project="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa";
const checkpoint="a".repeat(64);
const scope={kind:"project",project,checkpoint} as const;
function sample():Report {
  return {project_id:project,checkpoint,authorization_to_execute:false,invalid_bindings:0,window_limited:true,
    formal:[{task_key:"plan",agent:"planner",state:"pending",attempts:0,claims_match_attempts:true,events:[],receipt_sha256:null}],
    advisory:[],advisory_budget:{limit:60,used:60,remaining:0},
    dot_budget:{released:56,held:2,partial:1,required_tokens:{planner:4608},
      wall_us:{limit:300000000,used:242000000,remaining:58000000,warning:true},
      tokens:{limit:20000,used:13824,remaining:6176,warning:false}},
    specialist_audit:{issue:null,groups:[{agent:"planner",admitted:60,active:1,completed:1,failed:1,interrupted:1,
      cancelled:56,trace_gaps:60,measured:1,partial:1,unmeasured:0,held:2,retained:1,released:56,
      wall_us:2000000,tokens:0,reserved_us:240000000,reserved_tokens:13824}]}};
}

test("reports a measured zero separately from held tokens and explains intervention",()=>{
  const html=renderToStaticMarkup(<ProjectAudit report={readDelegations(sample(),scope)}/>);
  for(const text of ["Planejador · 60","0 (1/60","2 s","240 s","13.824 tokens","Históricos incompletos",
    "Reservas mantidas","Liberações antes do envio","possíveis efeitos","Contagem parcial"])
    expect(html).toContain(text);
  expect(html).not.toMatch(/<button|<form|<input/);
});
test("rejects unverified totals and attribution across specialists",()=>{
  for(const change of [{admitted:61},{held:0},{active:-1},{retained:3},{agent:"reviewer"},{reserved_us:1},
    {tokens:42},{partial:null},{measured:1.5},{trace_gaps:61},{wall_us:Number.MAX_SAFE_INTEGER}]){
    const r=sample();
    Object.assign(r.specialist_audit!.groups[0],change);
    expect(()=>readDelegations(r,scope)).toThrow();
  }
  const r=sample();
  r.window_limited=false;
  expect(()=>readDelegations(r,scope)).toThrow();
});
test("suppresses inconsistent aggregates and never accepts free text as an issue",()=>{
  const r=sample();
  r.specialist_audit={issue:"usage",groups:[]};
  const html=renderToStaticMarkup(<ProjectAudit report={readDelegations(r,scope)}/>);
  expect(html).toContain("medições divergem");
  expect(html).not.toContain("Tempo medido");
  expect(renderToStaticMarkup(<DelegationSummary report={r} observed={1}/>)).not.toContain("Chamadas medidas");
  for(const bad of [{issue:"usage",groups:sample().specialist_audit!.groups},{issue:"toString",groups:[]},null])
    expect(()=>readDelegations({...r,specialist_audit:bad},scope)).toThrow();
  delete r.specialist_audit;
  expect(renderToStaticMarkup(<ProjectAudit report={readDelegations(r,scope)}/>)).toBe("");
});
test("a task selection does not inherit the project rollup",()=>{
  const report=readDelegations(sample(),{kind:"formal",project,task:"plan",agent:"planner",state:"pending"});
  expect(report.specialist_audit).toBeUndefined();
});
test("standalone advice distinguishes incomplete counters and invalid data",()=>{
  const usage={calls:1,wall_us:20,input_samples:0,input_tokens:null,output_samples:1,output_tokens:0,output_us:20};
  const html=renderToStaticMarkup(<SpecialistAdvice states={{interrupted:1,stopping:1}} usage={usage}/>);
  expect(html).toContain("possíveis efeitos");
  expect(html).toContain("Aguarde");
  expect(html).toContain("contadores ausentes");
  expect(renderToStaticMarkup(<SpecialistAdvice states={{}} usage={false}/>)).toContain("inconsistentes");
  expect(renderToStaticMarkup(<SpecialistAdvice states={{completed:1}} usage={null}/>)).toBe("");
});
