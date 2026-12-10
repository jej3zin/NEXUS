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
 it("normalizes only ordinary numeric spaces in prose, preserving exact code",()=>{
  const text=["Olá&#x20;mundo &#32;local","**forte&#X0020;texto** e *voz&#032;local*",
   "| A | B |","| --- | --- |","| um&#x20;dois | três&#32;quatro |",
   "\x60literal&#x20;space\x60","\x60\x60\x60html","&#x20; &#32; &lt;script&gt;","\x60\x60\x60"].join("\n");
  const html=renderToStaticMarkup(<ChatMarkdown text={text}/>);
  expect(html).toContain("Olá mundo  local");
  expect(html).toContain("<strong>forte texto</strong>");
  expect(html).toContain("<em>voz local</em>");
  expect(html).toContain("<td>um dois</td>");
  expect(html).toContain("<td>três quatro</td>");
  expect(html).toContain("<code>literal&amp;#x20;space</code>");
  expect(html).toContain("<pre><code>&amp;#x20; &amp;#32; &amp;lt;script&amp;gt;</code></pre>");
 });
 it("does not recursively decode entities, activate HTML or reinterpret encoded Markdown",()=>{
  const text=["&amp;#x20; &#x3c;script&#x3e; &#10;","&#x20;# Not a heading","<img&#32;src='https://example.com/a' onerror='bad()'>"].join("\n");
  const html=renderToStaticMarkup(<ChatMarkdown text={text}/>);
  expect(html).toContain("&amp;amp;#x20;");
  expect(html).toContain("&amp;#x3c;script&amp;#x3e;");
  expect(html).toContain("&amp;#10;");
  expect(html).toContain(" # Not a heading");
  expect(html).not.toContain("<h1>");
  expect(html).not.toContain("<script");
  expect(html).not.toContain("<img");
 });

});
