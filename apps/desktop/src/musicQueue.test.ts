import {describe,it,expect} from "vitest";
import {nextMusicIndex,shuffleMusicRemaining} from "./musicQueue";
describe("bounded music queue",()=>{
 it("handles end, repeat, manual selection and shuffles only future tracks",()=>{
  expect(nextMusicIndex(0,-1,1,"all")).toBeNull();
  expect(nextMusicIndex(3,0,1,"off")).toBe(1);
  expect(nextMusicIndex(3,2,1,"off",true)).toBeNull();
  expect(nextMusicIndex(3,2,1,"all",true)).toBe(0);
  expect(nextMusicIndex(3,0,-1,"all")).toBe(2);
  expect(nextMusicIndex(3,1,1,"one",true)).toBe(1);
  expect(nextMusicIndex(3,1,1,"one")).toBe(2);
  expect(nextMusicIndex(3,-1,1,"all")).toBeNull();
  const tracks=["a","b","c","d","e"];
  const shuffled=shuffleMusicRemaining(tracks,1,()=>0);
  expect(shuffled).toEqual(["a","b","d","e","c"]);
  expect(tracks).toEqual(["a","b","c","d","e"]);
 });
});
