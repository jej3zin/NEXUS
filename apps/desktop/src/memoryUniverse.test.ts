import {describe,it,expect} from "vitest";
import {buildLayout,provenance,type GraphNode} from "./memoryUniverse";
const nodes:GraphNode[]=Array.from({length:30},(_,i)=>({id:String(i),excerpt:"memory "+i}));
describe("memory universe",()=>{
 it("returns one bounded deterministic position per actual memory",()=>{
  const first=buildLayout(nodes,[]),second=buildLayout(nodes,[]);
  expect(first.points.size).toBe(nodes.length);expect(first).toEqual(second);
  for(const point of first.points.values()){expect(point.x).toBeGreaterThanOrEqual(30);expect(point.x).toBeLessThanOrEqual(first.width-30);expect(point.y).toBeGreaterThanOrEqual(30);expect(point.y).toBeLessThanOrEqual(first.height-30);}
 });
 it("handles missing edges and represents relevance without inferring confidence",()=>{
  const result=buildLayout([{...nodes[0],uses:20,pinned:true},nodes[1]],[{left:"0",right:"missing",kind:"topic",reason:"test"}]);
  expect(result.points.get("0")!.radius).toBeGreaterThan(result.points.get("1")!.radius);
  expect(result.points.size).toBe(2);
 });
 it("does not infer NEXUS authorship from arbitrary provenance",()=>{
  expect(provenance("user")).toBe("Usuário");
  expect(provenance("learning:abc")).toBe("Origem de aprendizado declarada");
  expect(provenance("learning:abc",true)).toBe("Aprendizado aprovado");
  expect(provenance("external")).toBe("Origem não classificada");
 });
});