import {describe,it,expect} from "vitest";
import {spokenText} from "./spokenText";

describe("local speech text",()=>{
 it("removes markup without changing the chat and limits spoken output",()=>{
  expect(spokenText("**Olá** (Hamdom)!\n- Tudo bem?\n[Manual](https://example.com) 😊")).toBe("Olá Hamdom! Tudo bem? Manual");
  expect(spokenText("```js\nconsole.log(42)\n```\nPronto.")).toBe("Trecho de código disponível no chat. Pronto.");
  expect(spokenText("x".repeat(600))).toHaveLength(500);
  expect(spokenText("**()**")).toBe("");
 });
});
