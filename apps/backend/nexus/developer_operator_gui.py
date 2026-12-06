"""Independent operator GUI for local conflicts and exact Git review.

The app WebView and HTTP API never launch or authorize this controller.
Tk is optional; absence of a display or Tk fails closed.
"""
import argparse
import json
import os
import sys

from nexus.developer_access import managed_operation
from nexus import developer_conflicts as conflicts
from nexus import developer_human_review as human
from nexus.developer_patch import NAME, SHA
from nexus.developer_workspace import OID
from nexus.developer_source_controller import PREVIEW_ACTION, conflict_preview, draft_result
from nexus.developer_task_controller import open_managed_controller

PURPLE = "#9333ea"
BACKGROUND = "#17131e"
PANEL = "#241b30"
TEXT = "#f5efff"


def display_text(value):
    # Keep untrusted invisible/bidi/control characters visible; no interpretation.
    if value is None:
        return "[Arquivo ausente]"
    return "\n".join(json.dumps(line, ensure_ascii=True)[1:-1] for line in value.split("\n"))


def validate_choices(preview, choices):
    paths = {item["path"] for item in preview["conflicts"]}
    if not isinstance(choices, dict) or set(choices) != paths:
        raise ValueError("Resolva todos os conflitos exatamente uma vez.")
    for value in choices.values():
        if value is not None:
            if not isinstance(value, str):
                raise ValueError("Resolução deve ser texto ou exclusão explícita.")
            conflicts.text_value(value.encode("utf-8"))
    return dict(choices)


def review_document(scope, evidence, patch):
    return json.dumps({"scope": scope, "evidence": evidence}, ensure_ascii=True,
                      sort_keys=True, indent=2) + "\n\n" + "\n".join(
        json.dumps(line.decode("latin-1"), ensure_ascii=True)
        for line in patch.splitlines(keepends=True))


class OperatorWindow:
    def __init__(self):
        import tkinter as tk
        self.tk = tk

    def window(self, title):
        root = self.tk.Tk(className="NEXUSOperator")
        root.title(title)
        root.configure(bg=BACKGROUND)
        root.geometry("1000x680")
        root.minsize(680, 460)
        return root

    def label(self, parent, text):
        return self.tk.Label(parent, text=text, bg=BACKGROUND, fg=TEXT,
                             justify="left", anchor="w", wraplength=900)

    def button(self, parent, title, command):
        return self.tk.Button(parent, text=title, command=command, bg=PURPLE, fg="white",
                              activebackground=PANEL, activeforeground=TEXT)

    def text(self, parent, value, *, editable=False, height=10):
        frame = self.tk.Frame(parent, bg=BACKGROUND)
        frame.pack(fill="both", expand=True, padx=8, pady=4)
        widget = self.tk.Text(frame, bg=PANEL, fg=TEXT, insertbackground=TEXT,
                              wrap="none", width=20, height=height, undo=editable)
        y = self.tk.Scrollbar(frame, command=widget.yview)
        x = self.tk.Scrollbar(frame, orient="horizontal", command=widget.xview)
        widget.configure(yscrollcommand=y.set, xscrollcommand=x.set)
        y.pack(side="right", fill="y")
        x.pack(side="bottom", fill="x")
        widget.pack(fill="both", expand=True)
        widget.insert("1.0", value)
        if not editable:
            widget.configure(state="disabled")
        return widget

    def confirm(self, title, description, document):
        root = self.window(title)
        result = False
        self.label(root, description).pack(fill="x", padx=8, pady=6)
        self.text(root, document)
        self.label(root, "Digite YES para confirmar exatamente o conteúdo acima.").pack(fill="x", padx=8)
        entry = self.tk.Entry(root, bg=PANEL, fg=TEXT, insertbackground=TEXT)
        entry.pack(fill="x", padx=8, pady=4)
        buttons = self.tk.Frame(root, bg=BACKGROUND)
        buttons.pack(fill="x", padx=8, pady=8)
        def accept():
            nonlocal result
            if entry.get() == "YES":
                result = True
                root.destroy()
        self.button(buttons, "Confirmar", accept).pack(side="right")
        self.button(buttons, "Cancelar", root.destroy).pack(side="right", padx=8)
        root.protocol("WM_DELETE_WINDOW", root.destroy)
        root.mainloop()
        return result

    def edit(self, preview):
        root = self.window("NEXUS — Editor de conflitos local")
        self.label(root, "Selecione uma resolução para cada conflito. Nada é publicado nesta janela.").pack(fill="x", padx=8)
        self.label(root, "Prévia SHA-256: " + preview["identity"]).pack(fill="x", padx=8)
        items = preview["conflicts"]
        choices = {}
        result = None
        index = 0
        body = self.tk.Frame(root, bg=BACKGROUND)
        body.pack(fill="both", expand=True)
        buttons = self.tk.Frame(root, bg=BACKGROUND)
        buttons.pack(fill="x", padx=8, pady=8)

        def finish():
            nonlocal result
            try:
                result = validate_choices(preview, choices)
            except ValueError as error:
                message.configure(text=str(error))
                return
            root.destroy()

        message = self.label(root, "")
        message.pack(fill="x", padx=8)
        self.button(buttons, "Revisar escolhas", finish).pack(side="right")
        self.button(buttons, "Cancelar", root.destroy).pack(side="right", padx=8)

        def render():
            for widget in body.winfo_children():
                widget.destroy()
            if not items:
                self.label(body, "Nenhum conflito textual. Revise antes de criar o rascunho.").pack(fill="x")
                return
            item = items[index]
            path = item["path"]
            self.label(body, f"{index+1}/{len(items)} — {path} | Resolvidos: {len(choices)}").pack(fill="x", padx=8)
            columns = self.tk.Frame(body, bg=BACKGROUND)
            columns.pack(fill="both", expand=True)
            for key, title in (("base","Base"),("ours","Nossa versão"),("theirs","Outra versão")):
                column = self.tk.Frame(columns, bg=BACKGROUND)
                column.pack(side="left", fill="both", expand=True)
                self.label(column, title).pack(fill="x", padx=8)
                self.text(column, display_text(item[key]), height=8)
            self.label(body, "Texto personalizado (UTF-8, termine com nova linha). Clique em Salvar texto antes de navegar.").pack(fill="x", padx=8)
            custom = self.text(body, choices.get(path) or "", editable=True, height=6)
            bar = self.tk.Frame(body, bg=BACKGROUND)
            bar.pack(fill="x", padx=8)

            def choose(value):
                try:
                    if value is not None:
                        conflicts.text_value(value.encode("utf-8"))
                except (ValueError, UnicodeError) as error:
                    message.configure(text=str(error))
                    return
                choices[path] = value
                message.configure(text="Escolha registrada nesta sessão.")
                render()

            for key, label in (("base","Base"),("ours","Nossa"),("theirs","Outra")):
                self.button(bar, label, lambda key=key: choose(item[key])).pack(side="left", padx=2)
            self.button(bar, "Excluir", lambda: choose(None)).pack(side="left", padx=2)
            self.button(bar, "Salvar texto", lambda: choose(custom.get("1.0","end-1c"))).pack(side="left", padx=2)
            nav = self.tk.Frame(body, bg=BACKGROUND)
            nav.pack(fill="x", padx=8)
            def move(delta):
                nonlocal index
                index += delta
                render()
            if index > 0:
                self.button(nav, "Anterior", lambda: move(-1)).pack(side="left")
            if index+1 < len(items):
                self.button(nav, "Próximo", lambda: move(1)).pack(side="right")
            self.label(nav, "Escolha atual: " + ("exclusão" if path in choices and choices[path] is None
                       else "texto" if path in choices else "pendente")).pack(side="left", padx=8)

        render()
        root.protocol("WM_DELETE_WINDOW", root.destroy)
        root.mainloop()
        return result


def resolve_graphically(root, guardian, names, receipts, target, ui):
    if not NAME.fullmatch(target) or target in names:
        raise ValueError("Invalid target")
    with managed_operation(root, guardian) as check:
        return _resolve_graphically(root, guardian, names, receipts, target, ui, check)


def _resolve_graphically(root, guardian, names, receipts, target, ui, check):
    preview = conflict_preview(root, guardian, names, receipts, confirm=lambda scope:
        ui.confirm("NEXUS — Ler conflitos", "Somente leitura de fontes locais revisadas.",
                   json.dumps({"scope":scope,"drafts":names,"receipts":receipts}, indent=2)))
    check()
    selected = ui.edit(preview)
    check()
    if selected is None:
        raise PermissionError("Conflict editor cancelled")
    choices = validate_choices(preview, selected)
    def approve(scope):
        check()
        return ui.confirm("NEXUS — Confirmar resolução",
                          "Cria somente um novo rascunho não executável; não faz merge.",
                          json.dumps({"scope":scope,"preview":preview,"target":target,"choices":choices},
                                     ensure_ascii=True, sort_keys=True, indent=2))
    return draft_result(conflicts.resolve_conflicts(root, guardian, names, receipts, target,
                        preview["identity"], choices, confirm=approve))


def review_graphically(root, guardian, key, workspace, branch, base, head, source, receipt, ui):
    return human.review_record(root, guardian, key, workspace, branch, base, head, source, receipt,
        confirm=lambda scope,evidence,patch: ui.confirm(
            "NEXUS — Revisão humana Git", "Aprovação histórica apenas. Não autoriza merge ou execução.",
            review_document(scope,evidence,patch)), channel="interactive-native-gui")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="operation", required=True)
    resolve = commands.add_parser("resolve", allow_abbrev=False)
    resolve.add_argument("--sources", nargs=3, required=True)
    resolve.add_argument("--receipts", nargs=3, required=True)
    resolve.add_argument("target")
    review = commands.add_parser("review", allow_abbrev=False)
    for name in ("record","workspace","branch","base","head","source","receipt"):
        review.add_argument(name)
    args = parser.parse_args(argv)
    try:
        if args.operation == "resolve":
            if (len(set(args.sources)) != 3 or not all(NAME.fullmatch(n) for n in (*args.sources,args.target))
                    or args.target in args.sources or not all(SHA.fullmatch(s) for s in args.receipts)):
                raise ValueError("Invalid resolution identity")
            root,guardian = open_managed_controller({PREVIEW_ACTION,conflicts.ACTION})
            result = resolve_graphically(root,guardian,args.sources,args.receipts,args.target,OperatorWindow())
        else:
            human.identity(args.record)
            if (not all(NAME.fullmatch(n) for n in (args.workspace,args.branch,args.source))
                    or not args.branch.startswith("review-") or args.base == args.head
                    or not all(OID.fullmatch(n) for n in (args.base,args.head)) or not SHA.fullmatch(args.receipt)):
                raise ValueError("Invalid review identity")
            root,guardian = open_managed_controller({human.ACTION})
            result = review_graphically(root,guardian,args.record,args.workspace,args.branch,args.base,args.head,
                                        args.source,args.receipt,OperatorWindow())
        print(json.dumps(result,ensure_ascii=True,sort_keys=True))
        return 0
    except Exception as error:
        # Optional GUI dependency/display errors are never successful operations.
        print(json.dumps({"state":"operation-unconfirmed","error":str(error)[:1024],
                          "authorization_to_execute":False},ensure_ascii=True),file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
