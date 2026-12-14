import {describe,it,expect} from "vitest";
import {parseMeasurements} from "./BenchmarkMeasurements";

const sample={
 median_wall_ms:200,
 min_wall_ms:100,
 max_wall_ms:300,
 reported_tokens_per_second:12
};

describe("benchmark measurements",()=>{
 it("accepts versioned measurements",()=>{
  expect(parseMeasurements({
   version:1,baseline:sample,candidate:sample
  })).not.toBeNull();
 });

 it("preserves unavailable throughput",()=>{
  const result=parseMeasurements({
   version:1,baseline:sample,
   candidate:{...sample,reported_tokens_per_second:null}
  });
  expect(result?.candidate.reported_tokens_per_second).toBeNull();
 });

 it("supports historical reports without measurements",()=>{
  expect(parseMeasurements(undefined)).toBeNull();
 });

 it("rejects invalid or inconsistent measurements",()=>{
  for(const invalid of [
   {...sample,median_wall_ms:NaN},
   {...sample,min_wall_ms:-1},
   {...sample,max_wall_ms:50},
   {...sample,reported_tokens_per_second:Infinity}
  ]){
   expect(parseMeasurements({
    version:1,baseline:invalid,candidate:sample
   })).toBeNull();
  }
 });
});
