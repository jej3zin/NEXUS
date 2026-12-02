"""Local deterministic static analysis: no model prompts, execution, imports or network."""
import ast
from html.parser import HTMLParser
import re
from nexus.research import evidence_source

LICENSE_NAMES = ("LICENSE", "COPYING", "NOTICE")


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden = []
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "template", "noscript"}:
            self.hidden.append(tag)
        elif not self.hidden and tag in {"p", "div", "h1", "h2", "h3", "li", "br", "pre"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if self.hidden and self.hidden[-1] == tag:
            self.hidden.pop()
        elif not self.hidden and tag in {"p", "div", "h1", "h2", "h3", "li", "pre"}:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def analyze(evidence, store):
    text = evidence["content"]
    filename = evidence["filename"]
    if filename.endswith(".html"):
        parser = VisibleText()
        parser.feed(text)
        parser.close()
        text = "".join(parser.parts)
    symbols, imports, headings = [], [], []
    parse_status = "text-only"
    if filename.endswith(".py"):
        try:
            tree = ast.parse(text)
            for node in ast.walk(tree):
                if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and len(symbols) < 40:
                    symbols.append({"kind": type(node).__name__, "name": node.name[:120], "line": node.lineno})
                elif isinstance(node, ast.Import):
                    imports.extend(alias.name[:120] for alias in node.names[:40])
                elif isinstance(node, ast.ImportFrom):
                    imports.append(("." * node.level + (node.module or ""))[:120])
            parse_status = "python-ast"
        except (SyntaxError, ValueError, RecursionError):
            parse_status = "python-parse-failed"
    else:
        for number, line in enumerate(text.splitlines(), 1):
            match = re.match(r"^#{1,6}\s+(.{1,160})", line)
            if match and len(headings) < 40:
                headings.append({"text": match.group(1), "line": number})
            if filename.endswith((".rs", ".go", ".ts", ".tsx", ".js", ".c", ".cpp", ".h")):
                match = re.match(r"^\s*(?:export\s+|pub\s+|async\s+)*(class|interface|struct|enum|fn|func|function)\s+([A-Za-z_]\w{0,119})", line)
                if match and len(symbols) < 40:
                    symbols.append({"kind": match.group(1), "name": match.group(2), "line": number})
        if symbols:
            parse_status = "lexical-heuristic"
    license_files = [
        {"id": row["id"], "filename": row["filename"], "digest": row["digest"]}
        for row in store.list()
        if row["repository"] == evidence["repository"] and row["revision"] == evidence["revision"]
        and row["filename"].rsplit("/", 1)[-1].upper().split(".", 1)[0] in LICENSE_NAMES
    ]
    return {"source": evidence_source(evidence), "digest": evidence["digest"],
            "parse_status": parse_status, "lines": len(text.splitlines()), "characters": len(text),
            "symbols": symbols, "imports": list(dict.fromkeys(imports))[:40], "headings": headings,
            "license_reported": evidence["license_reported"], "license_evidence": license_files,
            "license_status": "human-review-required", "untrusted": True}


def draft_summary(report):
    return ("Resumo estrutural automatizado, não verificado semanticamente.\n"
            f"Método: {report['parse_status']}; linhas: {report['lines']}; caracteres: {report['characters']}.\n"
            f"Símbolos identificados: {len(report['symbols'])}; referências de importação: {len(report['imports'])}; "
            f"títulos identificados: {len(report['headings'])}.\n"
            f"Evidências de licença na mesma revisão: {len(report['license_evidence'])}. "
            "A revisão humana da fonte, da interpretação e da licença é obrigatória.")
