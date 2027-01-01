import {expect,test} from "vitest";
import {renderToStaticMarkup} from "react-dom/server";
import {DotBalances} from "./DelegationHistory";

test("shows a low balance before exhaustion and distinguishes an insufficient profile",()=>{
  const budget={held:0,partial:1,required_tokens:{reviewer:4608,planner:544},
    tokens:{limit:10000,used:8000,remaining:2000,warning:true}};
  const html=renderToStaticMarkup(<DotBalances budget={budget}/>);
  expect(html).toContain("80%");
  expect(html.match(/Saldo insuficiente/g)).toHaveLength(1);
  expect(html).toContain("contagem incompleta");
  expect(renderToStaticMarkup(<DotBalances budget={undefined}/>)).toBe("");
  expect(renderToStaticMarkup(<DotBalances budget={null}/>)).toContain("bloqueadas");
});

test("a released hold preserves the admission count",()=>{
  const budget={held:0,partial:0,released:1,wall_us:{limit:1000000,used:0,remaining:1000000,warning:false}};
  const html=renderToStaticMarkup(<DotBalances budget={budget}/>);
  expect(html).toContain("liberadas antes do envio");
  expect(html).toContain("continua contando");
  expect(html).not.toContain("integral continua comprometido");
});
