"""Human-only native review dialog; no client-supplied approval boolean."""
import hashlib
import os
import re
import subprocess
import tempfile
import time

from nexus.developer_sandbox import GIT_PREFIX, operation_scope, require_ticket, run_isolated, workspace_lock
from nexus.developer_git_security import REVIEW_DIFF

SHA = re.compile(r"[0-9a-f]{40}")
NAME = re.compile(r"[A-Za-z0-9_-]{1,64}")
MAX_DIFF = 128 * 1024
DIALOG = "/usr/bin/zenity"


def review_text(workspace, base, head, diff):
    if not NAME.fullmatch(workspace) or not all(SHA.fullmatch(v) for v in (base, head)) or base == head:
        raise ValueError("Invalid review identity")
    if not isinstance(diff, str) or not diff.strip() or len(diff.encode("utf-8")) > MAX_DIFF:
        raise ValueError("Empty or oversized review diff")
    if "\ufffd" in diff or "GIT binary patch" in diff or "\nBinary files " in diff:
        raise ValueError("Unsupported binary or undecodable review")
    digest = hashlib.sha256(diff.encode("utf-8")).hexdigest()
    # Render every untrusted line as escaped text, not markup or terminal controls.
    escaped = "\n".join(ascii(line)[1:-1] for line in diff.split("\n"))
    return ("NEXUS — revisão local de código\n"
            "A aprovação registra uma revisão; não executa merge nem código.\n\n"
            f"Workspace: {workspace}\nBase: {base}\nCandidato: {head}\n"
            f"SHA-256 do diff: {digest}\n\n"
            "Diferenças (caracteres especiais escapados):\n" + escaped), digest


def native_confirm(data_root, text, check, *, purpose="review"):
    """Run only the fixed system dialog. Fail closed without a graphical session."""
    if not (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
        raise PermissionError("Graphical approval unavailable")
    env = {k: os.environ[k] for k in ("HOME", "LANG", "DISPLAY", "WAYLAND_DISPLAY",
           "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS", "XAUTHORITY") if k in os.environ}
    env["PATH"] = "/usr/bin"
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=data_root) as review:
        review.write(text)
        review.flush()
        check()
        labels = {
            "review": ("revisão humana", "Li as diferenças e aprovo esta revisão exata", "Aprovar revisão"),
            "execution": ("execução humana", "Li os detalhes e autorizo executar estes testes", "Autorizar testes"),
        }
        if purpose not in labels:
            raise ValueError("Unsupported confirmation purpose")
        title, checkbox, ok = labels[purpose]
        argv = [DIALOG, "--text-info", "--title=NEXUS: " + title,
                "--filename=" + review.name, "--checkbox=" + checkbox,
                "--ok-label=" + ok, "--cancel-label=Cancelar",
                "--width=900", "--height=650", "--timeout=60"]
        with subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, env=env, cwd=data_root,
                              start_new_session=True) as process:
            deadline = time.monotonic() + 60
            try:
                while process.poll() is None:
                    check()
                    if time.monotonic() >= deadline:
                        raise PermissionError("Review confirmation expired")
                    time.sleep(0.25)
                check()
                if time.monotonic() >= deadline or process.returncode != 0:
                    raise PermissionError("Review not approved")
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()


def request_native_review(root, workspace_name, base, head, guardian, store):
    if not NAME.fullmatch(workspace_name) or not all(SHA.fullmatch(v) for v in (base, head)) or base == head:
        raise ValueError("Invalid review identity")
    workspace = root / workspace_name
    if (workspace.is_symlink() or not workspace.is_dir() or
            (workspace / ".git").is_symlink() or not (workspace / ".git").is_dir()):
        raise ValueError("Managed Git workspace required")
    with workspace_lock(root), operation_scope(guardian) as ticket:
        def check():
            require_ticket(guardian, ticket)
        def git(*args):
            check()
            result = run_isolated(workspace, root, [*GIT_PREFIX, *args],
                                  guardian, True, operation_ticket=ticket)
            check()
            if result["exit_code"]:
                raise ValueError("Cannot verify review commits")
            return result["log"]
        if git("rev-parse", base + "^{commit}", head + "^{commit}").split() != [base, head]:
            raise ValueError("Review commit mismatch")
        diff = git(*REVIEW_DIFF, base, head, "--")
        text, digest = review_text(workspace_name, base, head, diff)
        native_confirm(root.parent, text, check)
        check()
        scope = f"native-review:{workspace_name}:{base}:{head}:{digest}"
        approval = guardian.approve("developer.review.approve", scope)
        guardian.require("developer.review.approve", scope=scope, approval=approval)
        check()
        return store.create_native_review(workspace_name, base, head, digest)
