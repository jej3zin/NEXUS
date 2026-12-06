"""Native operator editor: real managed operations, simulated human decisions."""
import json
import os

import pytest

from nexus import developer_operator_gui as gui
from nexus import developer_conflicts as conflicts
from nexus import developer_human_review as human
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile
from test_developer_conflicts import drafts, NAMES
from test_developer_human_review import candidate
from test_developer_workspace import draft, review, approved_candidate


class UI:
    def __init__(self, choices=None, decisions=(True, True)):
        self.choices = choices
        self.decisions = iter(decisions)
        self.documents = []
        self.preview = None

    def confirm(self, title, description, document):
        self.documents.append((title, description, document))
        return next(self.decisions)

    def edit(self, preview):
        self.preview = preview
        return self.choices


@pytest.fixture
def editor(drafts):
    root, owner, _, receipts = drafts
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({gui.PREVIEW_ACTION, conflicts.ACTION})))
    return root, owner, guardian, receipts


def resolve(editor, ui):
    root, _, guardian, receipts = editor
    return gui.resolve_graphically(root, guardian, NAMES, receipts, "resolved", ui)


def test_exact_graphical_resolution(editor):
    ui = UI({"main.py": "combined\n"})
    result = resolve(editor, ui)
    root, _, guardian, _ = editor
    assert result["executable"] is False
    assert result["preview_sha256"] == ui.preview["identity"]
    assert result["resolution_sha256"] == conflicts.canonical_digest(ui.choices)
    assert len(ui.documents) == 2
    document = json.loads(ui.documents[-1][2])
    assert document["choices"] == ui.choices and document["target"] == "resolved"
    assert (root/"source-imports/resolved/source/main.py").read_bytes() == b"combined\n"
    assert (root/"source-imports/ours/source/main.py").read_bytes() == b"ours\n"
    assert not guardian.approvals


@pytest.mark.parametrize("choices,decisions", [
    ({"main.py":"combined\n"}, (False,)),
    (None, (True,)),
    ({"main.py":"combined\n"}, (True,False)),
])
def test_cancel_never_publishes(editor, choices, decisions):
    with pytest.raises(PermissionError):
        resolve(editor, UI(choices, decisions))
    assert not (editor[0]/"source-imports/resolved").exists()
    assert not editor[2].approvals


@pytest.mark.parametrize("choices", [{}, {"main.py":"no newline"}, {"main.py":1},
                                    {"main.py":"ok\n","extra":None}])
def test_invalid_editor_choices_never_publish(editor, choices):
    with pytest.raises(ValueError):
        resolve(editor, UI(choices))
    assert not (editor[0]/"source-imports/resolved").exists()


def test_revocation_between_preview_and_resolution(editor):
    class Revoked(UI):
        def edit(self, preview):
            editor[1].set_stopped(True)
            editor[1].set_stopped(False)
            return {"main.py":"ok\n"}
    with pytest.raises(PermissionError):
        resolve(editor, Revoked())
    assert not (editor[0]/"source-imports/resolved").exists()


def test_graphical_review_binds_exact_diff(candidate):
    root, _, guardian, store, key, base, receipt, head = candidate
    ui = UI(decisions=(True,))
    result = gui.review_graphically(root,guardian,key,"candidate","review-code",
                                    base,head,"edited",receipt,ui)
    assert result["channel"] == "interactive-native-gui"
    assert result["authorization_to_execute"] is False
    assert result["head_sha"] == head
    assert "-print('fixture')" in ui.documents[0][2]
    assert "+print('reviewed')" in ui.documents[0][2]
    assert store.approved_review(key)["head_sha"] == head
    assert not guardian.approvals


def test_graphical_review_cancelled(candidate):
    root, _, guardian, store, key, base, receipt, head = candidate
    with pytest.raises(PermissionError):
        gui.review_graphically(root,guardian,key,"candidate","review-code",
                               base,head,"edited",receipt,UI(decisions=(False,)))
    with pytest.raises(PermissionError):
        store.approved_review(key)


def test_escaped_controls_and_exact_text():
    assert gui.display_text(None) == "[Arquivo ausente]"
    assert gui.display_text("a\nb\x1b\u202e") == "a\nb\\u001b\\u202e"
    doc = gui.review_document("scope",{},b"diff\x1b[2J\n")
    assert "\x1b" not in doc and "\\u001b" in doc
    assert gui.validate_choices({"conflicts":[{"path":"main.py"}]}, {"main.py":None}) == {"main.py":None}


def test_invalid_cli_does_not_open_state(monkeypatch):
    monkeypatch.setattr(gui,"open_managed_controller",lambda *a:pytest.fail("opened profile"))
    assert gui.main(["review","bad","candidate","review-code","a"*40,"b"*40,"edited","c"*64]) == 1
    assert gui.main(["resolve","--sources","base","base","theirs","--receipts",
                     "a"*64,"b"*64,"c"*64,"resolved"]) == 1


@pytest.mark.skipif(os.environ.get("NEXUS_TEST_NATIVE_GUI") != "1",
                    reason="Explicit Tk display gate required")
def test_native_window_exact_confirmation_and_cancel():
    # Real Tk widgets under Xvfb; scripted interaction is not human approval.
    import tkinter as tk
    class Native(gui.OperatorWindow):
        def __init__(self, value, cancel=False):
            super().__init__()
            self.value, self.cancel = value, cancel
        def window(self, title):
            root = super().window(title)
            def act():
                entries = [w for w in root.winfo_children() if isinstance(w, tk.Entry)]
                entries[0].insert(0,self.value)
                buttons = [b for w in root.winfo_children() for b in w.winfo_children()
                           if isinstance(b,tk.Button)]
                next(b for b in buttons if b.cget("text")=="Confirmar").invoke()
                if self.cancel:
                    next(b for b in buttons if b.cget("text")=="Cancelar").invoke()
            root.after(100,act)
            root.after(3000,root.destroy)
            return root
    assert Native("YES").confirm("Test","Review","Exact diff") is True
    assert Native("yes",True).confirm("Test","Review","Exact diff") is False
    print("NATIVE DEVELOPER OPERATOR GUI: PASS",flush=True)


@pytest.mark.skipif(os.environ.get("NEXUS_TEST_NATIVE_GUI") != "1",
                    reason="Explicit Tk display gate required")
def test_native_conflict_editor_selects_versions_and_custom_text():
    import tkinter as tk
    preview={"identity":"a"*64,"conflicts":[
        {"path":"one.py","base":"base\n","ours":"ours\n","theirs":"theirs\n"},
        {"path":"two.py","base":None,"ours":"first\n","theirs":"second\n"}]}
    class Native(gui.OperatorWindow):
        def window(self,title):
            root=super().window(title)
            def descendants(widget):
                for child in widget.winfo_children():
                    yield child
                    yield from descendants(child)
            def button(label):
                next(w for w in descendants(root) if isinstance(w,tk.Button)
                     and w.cget("text")==label).invoke()
            def act():
                button("Nossa")
                button("Próximo")
                edit=next(w for w in descendants(root) if isinstance(w,tk.Text)
                          and w.cget("state")=="normal")
                edit.insert("1.0","combined\n")
                button("Salvar texto")
                button("Revisar escolhas")
            root.after(100,act)
            root.after(3000,root.destroy)
            return root
    assert Native().edit(preview)=={"one.py":"ours\n","two.py":"combined\n"}
    print("NATIVE DEVELOPER CONFLICT EDITOR: PASS",flush=True)
