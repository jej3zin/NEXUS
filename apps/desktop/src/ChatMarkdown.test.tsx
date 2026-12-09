import {describe,it,expect} from "vitest";
import {renderToStaticMarkup} from "react-dom/server";
import {ChatMarkdown} from "./ChatMarkdown";
describe("safe local chat Markdown",()=>{
 it("renders structured text and streaming code, escaping active HTML without remote loads",()=>{
  const text=["# Título","**forte** e *ênfase*","- um","- dois","3. terceiro","> citação","| A | B |","| --- | --- |","| 1 | 2 |","\x60\x60\x60python","<script>bad()</script>","\x60\x60\x60","<img src='https://example.com/x' onerror='bad()'>","![a](https://example.com/a)","\x60\x60\x60","partial"].join("\n");
  const html=renderToStaticMarkup(<ChatMarkdown text={text}/>);
  for(const tag of ["<h1>Título</h1>","<strong>forte</strong>","<em>ênfase</em>","<ul>","<ol start=\"3\">","<blockquote>","<table>","<pre><code>partial"])expect(html).toContain(tag);
  expect(html).toContain("&lt;script&gt;");expect(html).not.toContain("<script");expect(html).not.toContain("<img");expect(html).not.toContain("<a ");
 });
});
