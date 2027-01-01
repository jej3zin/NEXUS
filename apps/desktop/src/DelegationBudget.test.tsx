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
