import {expect,test} from "vitest";
import {renderToStaticMarkup} from "react-dom/server";
import {InferenceUsage,sumUsage} from "./InferenceUsage";

const first={calls:1,wall_us:1000000,input_samples:1,input_tokens:20,
  output_samples:1,output_tokens:10,output_us:1000000};
const missing={calls:1,wall_us:8000000,input_samples:0,input_tokens:null,
  output_samples:0,output_tokens:null,output_us:null};

test("weights output by the time of calls with known tokens only",()=>{
  const next={...first,wall_us:3000000,output_us:3000000,output_tokens:18};
  const result=sumUsage([first,missing,next]);
  expect(result).toMatchObject({calls:3,wall:12000000,input:40,output:28,outputSamples:2,rate:7});
  const html=renderToStaticMarkup(<InferenceUsage values={[first,missing,next]}/>);
  expect(html).toContain("28 (2/3 chamadas)");
  expect(html).toContain("7 tokens/s");
});
test("unknown counters, a measured zero and historical records are distinct",()=>{
  expect(sumUsage([undefined,null])).toBeNull();
  expect(sumUsage([missing])).toMatchObject({input:null,output:null,rate:null});
  expect(sumUsage([{...first,output_tokens:0}])?.rate).toBe(0);
  const html=renderToStaticMarkup(<InferenceUsage values={[missing]}/>);
  expect(html).toContain("indisponível");
  expect(html).not.toContain("tokens/s");
});
test("rejects incoherent or malformed telemetry",()=>{
  for (const patch of [{output_tokens:513},{output_tokens:-1},{input_samples:0},{wall_us:NaN},
    {calls:1.5},{output_samples:2},{output_us:0},{output_us:2},{input_tokens:true},{calls:2001}]) {
    expect(sumUsage([{...first,...patch}])).toBeNull();
  }
});
