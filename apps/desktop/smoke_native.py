"""Exercise the packaged Foundation desktop through its native WebDriver."""

import argparse
import json
import os
from contextlib import ExitStack, contextmanager
from pathlib import Path
import socket
from smoke_catalog import synthetic_catalog
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener
from uuid import uuid4

from selenium import webdriver
from selenium.common.exceptions import (
    ElementClickInterceptedException, ElementNotInteractableException, StaleElementReferenceException,
)
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.options import ArgOptions
from selenium.webdriver.support import expected_conditions as conditions
from selenium.webdriver.support.ui import Select, WebDriverWait


@contextmanager
def service(command, cwd, environment):
    with subprocess.Popen(command, cwd=cwd, env=environment) as process:
        try:
            yield process
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def wait_for_service(url, process, *, headers=None):
    opener = build_opener(ProxyHandler({}))
    deadline = time.monotonic() + 20
    last_error = None
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(
                f"Service exited with status {process.returncode} before responding at {url}"
            ) from last_error
        try:
            with opener.open(Request(url, headers=headers or {}), timeout=1) as response:
                if response.status == 200:
                    return
        except OSError as error:
            # The proxy can accept connections before WebKitWebDriver is ready.
            last_error = error
        time.sleep(0.1)
    raise RuntimeError(f"Service did not become ready at {url} within 20 seconds") from last_error


def developer_profile(data, backend, sha, application):
    """Disposable managed identity; never selects the installed release."""
    import re
    import sqlite3
    from contextlib import closing
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("Expected exact candidate SHA")
    sys.path.insert(0, str(backend))
    from nexus.schema import initialize_schema
    from nexus.guardian import Policy
    from nexus.guardian_storage import enable_wal_quiesced, provision_guardian
    from nexus.developer import DeveloperStore
    from nexus.startup_integrity import tree_digest
    import shutil

    base = Path(data) / "nexus"
    managed = base / "managed"
    state = managed / "state" / sha
    root = state / "nexus/foundation"
    release = managed / "releases" / sha
    security = base / "security"
    root.mkdir(parents=True, mode=0o700)
    release.mkdir(parents=True, mode=0o700)
    security.mkdir(mode=0o700)
    for path in (base, managed, managed / "state", state, root.parent, root,
                 managed / "releases", release, security):
        path.chmod(0o700)
    marker = release / "approved-release"
    marker.write_text(sha + "\n")
    marker.chmod(0o600)
    (managed / "current").symlink_to("releases/" + sha)
    # A disposable digest fixture, not a complete packaged release.
    for source, relative, mode in ((backend/"nexus/main.py","apps/backend/nexus/main.py",0o600),
                                   (application,"apps/desktop/src-tauri/target/release/nexus-desktop",0o700)):
        target=release/relative
        target.parent.mkdir(parents=True,mode=0o700,exist_ok=True)
        shutil.copyfile(source,target)
        target.chmod(mode)
    approvals=managed/"approvals"
    approvals.mkdir(mode=0o700)
    receipt=approvals/(sha+".sha256")
    receipt.write_text(tree_digest(release)+"\n")
    receipt.chmod(0o600)
    db = root / "nexus.db"
    initialize_schema(db)
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("UPDATE guardian_state SET stopped=1")
    owner = provision_guardian(security, db, Policy(
        allowed=frozenset({"guardian.stop", "guardian.resume"})), confirmed_quiesced=True)
    owner.set_stopped(False)
    # Only this fresh, disposable profile is quiescent. No backend or WebView
    # has started. Use the existing durability and identity checks unchanged.
    del owner
    journal = enable_wal_quiesced(security, confirmed_quiesced=True)
    assert journal["journal_mode"] == "wal" and journal["integration_allowed"] is False
    # Missing evidence storage is an error. Provision an empty private ledger
    # without manufacturing a pilot or claiming a successful endurance run.
    (managed / "endurance").mkdir(mode=0o700)
    (managed / "endurance" / "ledger").mkdir(mode=0o700)
    store = DeveloperStore(db)
    # This evidence is synthetic, not an actual successful test execution.
    run = store.begin_test_run("smoke-fixture", sha)
    store.finish_test_run(run, "passed", 12, 0, "synthetic Developer smoke evidence\n")
    for i in range(21):
        store.create("issue", f"Smoke pagination {i:02}", "Disposable fixture")
    return state, security, db


def developer_smoke(browser, wait, click, navigate, authorization, db):
    """Real native clicks -> Tauri IPC -> HTTP -> independent Guardian/SQLite."""
    import sqlite3
    from contextlib import closing
    from selenium.common.exceptions import TimeoutException
    from nexus.agent_controls import AgentControls
    local = build_opener(ProxyHandler({}))

    def api(path, payload=None):
        req = Request("http://127.0.0.1:8765/api/v1/" + path,
                      headers={**authorization, "Content-Type": "application/json"},
                      data=None if payload is None else json.dumps(payload).encode())
        with local.open(req, timeout=5) as response:
            return json.load(response)

    panel = "//section[@aria-label='Developer']"
    run_article = "/article[h3[normalize-space()='smoke-fixture']]"
    startup_article = "//article[@aria-label='Autovalidação na inicialização']"
    def button(label):
        return By.XPATH, panel + f"//button[normalize-space()='{label}']"
    def visible(path):
        return wait.until(conditions.visibility_of_element_located((By.XPATH, panel + path)))
    def text_in(path, text):
        wait.until(conditions.text_to_be_present_in_element((By.XPATH, panel + path), text))
    def denied(path, code):
        try:
            api(path)
        except HTTPError as error:
            with error:
                assert error.code == code, error.code
        else:
            raise AssertionError("Expected Developer denial")

    navigate("Órbita Operacional")
    draft_form = "//form[h3[normalize-space()='Criar rascunho']]"
    visible(draft_form)
    text_in(startup_article, "Integridade verificada")
    status=api("developer/startup")
    assert status["state"]=="passed" and status["authorization_to_execute"] is False
    assert all(value=="passed" for value in status["result"]["checks"].values())
    assert any(row["id"]=="developer-startup:"+status["session"] for row in api("home/timeline")["events"])
    print("NATIVE DEVELOPER STARTUP IPC AND TIMELINE: PASS (disposable digest fixture)",flush=True)
    assert api("developer/endurance/runs") == {
        "items": [], "has_more": False, "live_status_verified": False,
        "authorization_to_execute": False, "integration_allowed": False,
    }
    visible("/article[@aria-label='Resistência G6']/p[.='Nenhum ensaio registrado.']")
    print("NATIVE EMPTY G6 LEDGER AND DISPOSABLE GUARDIAN WAL: PASS", flush=True)
    text_in("", "Smoke pagination")
    pager = "/div[@role='group' and @aria-label='Páginas de registros']"

    def turn_page(source, target, label):
        expected = api(f"developer/records?limit=20&offset={(target-1)*20}")["items"][0]["title"]
        assert expected.startswith("Smoke pagination ")
        origin = pager + f"[span[normalize-space()='Página {source}']]"
        destination = pager + f"[span[normalize-space()='Página {target}']]"
        control = (By.XPATH, panel + origin + f"/button[normalize-space()='{label}']")
        click(control)
        # WebKit can lose the first click during layout. Retry navigation once
        # only while the original page is still rendered, never a write.
        try:
            WebDriverWait(browser, 3).until(conditions.invisibility_of_element_located(
                (By.XPATH, panel + origin)))
        except TimeoutException:
            if browser.find_elements(By.XPATH, panel + origin):
                click(control)
        visible(destination)
        text_in("/ul[@class='task-list']", expected)

    turn_page(1, 2, "Próxima")
    turn_page(2, 1, "Anterior")
    title = "Native Developer review " + uuid4().hex[:8]
    kind = visible(draft_form + "//select")
    kind.send_keys(Keys.HOME, Keys.ARROW_DOWN)
    wait.until(lambda _: visible(draft_form + "//select").get_attribute("value") == "review")
    visible(draft_form + "//input").send_keys(title)
    visible(draft_form + "//textarea").send_keys("Isolated native metadata")
    click((By.XPATH, panel + draft_form + "//button[@type='submit' and normalize-space()='Criar rascunho']"))

    def record():
        return next((r for r in api("developer/records?limit=30")["items"] if r["title"] == title), None)
    wait.until(lambda _: record() is not None)
    key = record()["id"]
    assert record()["state"] == "draft"
    click((By.XPATH, panel + f"//button[contains(., '{title}')]"))
    # Endurance also renders an article before the selected record.
    record_article = f"/article[h3[normalize-space()='{title}'] and p[.='ID: {key}']]"
    visible(record_article)
    for action, state in (("Abrir registro", "open"),
                          ("Solicitar alterações", "changes_requested"),
                          ("Reabrir revisão", "open")):
        click(button(action))
        wait.until(lambda _: record()["state"] == state)
    note = "Native smoke comment"
    field = record_article + "//textarea"
    visible(field).send_keys(note)
    wait.until(lambda driver: driver.find_element(By.XPATH, panel + field).get_property("value") == note)
    click((By.XPATH, panel + record_article + "/button[normalize-space()='Comentar']"))
    history = record_article + "/h4[.='Histórico']/following-sibling::*[1][self::ul]"
    visible(history + f"/li/pre[contains(., '{note}')]")
    # Read once after the UI has rendered the persisted event. A 403 is fatal.
    events = api(f"developer/records/{key}/history")["items"]
    assert len(events) == 5
    assert sum(note in row["event"] for row in events) == 1
    print("NATIVE DEVELOPER RECORDS AND HISTORY: PASS", flush=True)

    navigate("Início")
    composer = (By.CSS_SELECTOR, "textarea[aria-label='Mensagem para o NEXUS']")
    task = "Synthetic Chat task " + uuid4().hex[:8]
    wait.until(conditions.element_to_be_clickable(composer)).send_keys("/developer " + task)
    click((By.CSS_SELECTOR, "button[aria-label='Revisar tarefa Developer']"))
    handoff = "//section[@aria-label='Rascunho para Developer']"
    click((By.XPATH, handoff+"//button[normalize-space()='Confirmar criação de rascunho']"))
    wait.until(conditions.text_to_be_present_in_element((By.XPATH,handoff),"Rascunho criado."))
    match = next(r for r in api("developer/records?limit=30")["items"] if r["title"] == task)
    assert match["state"] == "draft"
    click((By.XPATH, handoff+"//button[normalize-space()='Fechar revisão']"))
    tracker = "//section[@aria-label='Tarefas Developer desta conversa']"
    click((By.XPATH, tracker+f"//button[contains(., '{match['id']}')]"))
    wait.until(conditions.text_to_be_present_in_element((By.XPATH,tracker),"Estado do registro: Rascunho"))
    assert api("guardian/stop", {}) == {"stopped": True}
    try:
        wait.until(conditions.text_to_be_present_in_element((By.XPATH,tracker+"//*[@role='alert']"),"acesso revogado"))
        assert task not in browser.find_element(By.XPATH,tracker).text
    finally:
        assert api("guardian/resume", {}) == {"stopped": False}
    wait.until(conditions.text_to_be_present_in_element((By.XPATH,tracker),"Estado do registro: Rascunho"))
    click((By.XPATH, tracker+f"//button[contains(., '{match['id']}')]"))
    print("NATIVE CHAT DEVELOPER RECEIPT TRACKING AND REVOCATION: PASS",flush=True)

    navigate("Início")
    wait.until(conditions.invisibility_of_element_located((By.XPATH, panel)))
    navigate("Órbita Operacional")
    text_in("", title)
    click(button("Execuções registradas"))
    click((By.XPATH, panel + "//button[contains(., 'smoke-fixture')]"))
    text_in(run_article, "synthetic Developer smoke evidence")
    text_in(run_article, "Integridade do log verificada pelo backend")
    detail = api("developer/runs")["items"][0]
    evidence = api("developer/runs/" + detail["id"])
    assert evidence["authorization_to_execute"] is False and evidence["log_integrity_verified"] is True
    print("NATIVE DEVELOPER EVIDENCE AND NAVIGATION: PASS", flush=True)

    # Revoke while the panel is visible and confirm that cached data disappear.
    assert api("guardian/stop", {}) == {"stopped": True}
    try:
        denied("developer/records", 403)
        text_in("/p[@role='alert']", "acesso revogado")
        wait.until(conditions.invisibility_of_element_located((By.XPATH, panel + run_article)))
        assert not browser.find_elements(By.XPATH, panel + "//button[contains(., 'smoke-fixture')]")
    finally:
        assert api("guardian/resume", {}) == {"stopped": False}
    click(button("Registros"))
    text_in("", title)
    controls = AgentControls(db)
    controls.set("agent", "developer", False)
    try:
        denied("developer/records", 403)
        text_in("/p[@role='alert']", "acesso revogado")
        assert not browser.find_elements(By.XPATH, panel + "//form")
    finally:
        controls.set("agent", "developer", True)
    click(button("Atualizar"))
    text_in("", title)
    with closing(sqlite3.connect(db)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM developer_review_refs").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM developer_records WHERE state='approved'").fetchone()[0] == 0
        assert conn.execute("SELECT stopped FROM guardian_state").fetchone() == (1,)
    print("NATIVE DEVELOPER GUARDIAN AND AGENT REVOCATION: PASS", flush=True)
    print("NATIVE DEVELOPER E2E: PASS (disposable managed profile; synthetic run evidence)", flush=True)
    navigate("Início")
    # Exercise the real Tauri bridge on the disposable Developer profile.
    model_box = (By.CSS_SELECTOR, "select[aria-label='Modelo do chat']")
    model = wait.until(conditions.element_to_be_clickable(model_box))
    model.send_keys(Keys.HOME)
    wait.until(lambda driver: driver.find_element(*model_box).get_attribute("value") == "")
    # The previous /developer handoff intentionally preserves the synthetic draft.
    click(composer)
    browser.find_element(*composer).send_keys(Keys.CONTROL, "a", Keys.NULL, Keys.BACKSPACE)
    wait.until(lambda driver: driver.find_element(*composer).get_attribute("value") == "")
    browser.find_element(*composer).send_keys("Voce tem voz?")
    wait.until(lambda driver: driver.find_element(*composer).get_attribute("value") == "Voce tem voz?")
    click((By.CSS_SELECTOR, "button[aria-label='Enviar mensagem']"))
    wait.until(conditions.visibility_of_element_located((
        By.XPATH, "//p[@role='status' and contains(.,'Consulta operacional local')]")))
    wait.until(lambda driver: driver.find_element(*composer).get_attribute("value") == "")
    wait.until(lambda driver: any("síntese de voz local" in el.get_attribute("textContent")
                                  for el in driver.find_elements(By.CSS_SELECTOR, ".chat-message.assistant")))
    print("NATIVE MODEL-FREE OPERATIONAL QUESTION: PASS", flush=True)


def project_recovery_smoke(browser, wait, click, navigate, authorization, db, select_by_keyboard, fixture_ids):
    """Exercise real UI/IPC resume, including stale receipt rejection."""
    import sqlite3
    from contextlib import closing

    opener = build_opener(ProxyHandler({}))
    base = "http://127.0.0.1:8765/api/v1/projects"

    def request(path="", payload=None, *, endpoint=base):
        headers = dict(authorization)
        body = None
        if payload is not None:
            body = json.dumps(payload).encode()
            headers["Content-Type"] = "application/json"
        with opener.open(Request(endpoint + path, data=body, headers=headers), timeout=5) as response:
            return json.load(response)

    objective = "V101 Native Recovery " + uuid4().hex[:8]
    tasks = [
        {"key":"prepare","title":"Prepare","acceptance":"Reviewed","depends_on":[],
         "kind":"manual","arguments":{}},
        {"key":"review","title":"Review","acceptance":"Reviewed","depends_on":["prepare"],
         "kind":"manual","arguments":{}},
    ]
    ident = "/" + request(payload={"objective":objective,"tasks":tasks})["id"]
    request(ident + "/control/approve", {"confirmed":True})
    request(ident + "/tasks/prepare/accept", {"confirmed":True,"note":"Verified"})
    request(ident + "/control/pause", {"confirmed":True})
    paused = request(ident)
    navigate("Workspace")
    section = "//section[h2='Projetos e planejamento estratégico']"
    click((By.XPATH, section + "//button[.='" + objective + " — paused']"))
    checkpoint = (By.XPATH, section + "//details//code")
    wait.until(conditions.text_to_be_present_in_element(checkpoint, paused["recovery"]["state_sha256"]))
    wait.until(conditions.visibility_of_element_located((
        By.XPATH, section + "//p[.='Tarefas já concluídas · prepare']")))
    advice = section + "//section[@aria-label='Recuperação operacional']"
    wait.until(conditions.text_to_be_present_in_element((By.XPATH, advice), "Avaliar retomada"))
    assert paused["recovery"]["resume"] not in browser.find_element(By.XPATH, advice).text
    click((By.XPATH, advice + "//button[.='Atualizar recomendações']"))
    wait.until(conditions.text_to_be_present_in_element((By.XPATH, advice), "Avaliar retomada"))
    assert request(ident)["recovery"] == paused["recovery"]
    resume = (By.XPATH, section + "//button[.='Retomar projeto']")
    status = (By.XPATH, section + "//*[@role='status']")

    # Change the state behind the visible panel; old receipt must be denied.
    request(ident + "/control/resume", {"confirmed":True,"expected_checkpoint":paused["recovery"]["resume"]})
    request(ident + "/control/pause", {"confirmed":True})
    current = request(ident)
    assert current["recovery"]["resume"] != paused["recovery"]["resume"]
    click(resume)
    wait.until(conditions.alert_is_present()).accept()
    wait.until(conditions.text_to_be_present_in_element(status, "Operação indisponível ou negada"))
    wait.until(conditions.text_to_be_present_in_element(checkpoint, current["recovery"]["state_sha256"]))
    assert request(ident)["state"] == "paused"
    print("V101 NATIVE STALE CHECKPOINT DENIED", flush=True)

    click(resume)
    wait.until(conditions.alert_is_present()).accept()
    wait.until(conditions.text_to_be_present_in_element(status, "Operação concluída."))
    observed = request(ident)
    assert observed["state"] == "active"
    assert observed["completed"] == 1 and observed["attempts_used"] == 0
    assert {t["key"]:t["state"] for t in observed["tasks"]} == {"prepare":"completed","review":"pending"}
    wait.until(conditions.visibility_of_element_located((
        By.XPATH, section + "//p[contains(., 'active · 1/2 tarefas aceitas')]")))
    wait.until(conditions.text_to_be_present_in_element((By.XPATH, advice), "Confira a entrega manual"))
    assert "Avaliar retomada" not in browser.find_element(By.XPATH, advice).text
    print("NATIVE RECOVERY ADVICE READ ONLY: PASS", flush=True)
    print("V101 NATIVE PROJECT RECOVERY PASS", flush=True)

    # A01/A02: prepare a bounded batch via native UI without authorizing it.
    title = "Native coordination " + uuid4().hex[:8]
    candidate = [
        {"key":"prepare","title":"Prepare","acceptance":"Reviewed","depends_on":[],
         "kind":"manual","arguments":{}},
        {"key":"review","title":"Review","acceptance":"Reviewed","depends_on":[],
         "kind":"agent","arguments":{"role":"reviewer","goal":"Synthetic review"}},
    ]
    project = "/" + request(payload={"objective":title,"tasks":candidate})["id"]
    request(project + "/control/approve", {"confirmed":True})
    click((By.XPATH, section + "//button[.='Atualizar projetos']"))
    click((By.XPATH, section + "//button[.='" + title + " — active']"))
    coordination = section + "//section[@aria-label='Próximas decisões do projeto']"
    wait.until(conditions.text_to_be_present_in_element((By.XPATH, coordination), "review · Candidata à revisão de execução"))
    audit = section + "//section[@aria-label='Auditoria de delegações']"
    click((By.XPATH, audit + "//button[.='Consultar delegações']"))
    wait.until(conditions.text_to_be_present_in_element((By.XPATH, audit), "Tarefa formal · review · Revisor · Pendente"))
    assert request(project)["attempts_used"] == 0
    metrics = audit + "//section[@aria-label='Desempenho por especialista']"
    wait.until(conditions.text_to_be_present_in_element((By.XPATH, metrics), "Revisor · 0/1 tarefas aceitas"))
    click((By.XPATH, metrics + "//summary[contains(.,'Tempos e diagnóstico')]"))
    wait.until(conditions.text_to_be_present_in_element((By.XPATH, metrics), "Execução formal · sem amostras"))
    click((By.XPATH, coordination + "//button[.='Preparar lote sugerido (1/3)']"))
    execute = (By.XPATH, section + "//button[.='Executar lote selecionado (1/3)']")
    wait.until(conditions.element_to_be_clickable(execute))
    assert request(project)["attempts_used"] == 0
    # The manual acceptance changes the checkpoint but leaves the suggested
    # specialist independently ready. Clicking the stale batch must fail
    # before resource admission, and the UI must reload the current snapshot.
    request(project + "/tasks/prepare/accept", {"confirmed":True,"note":"Verified"})
    # Keep the audit open. A new checkpoint must invalidate it without a click.
    wait.until(conditions.text_to_be_present_in_element((By.XPATH, audit), "Registro alterado"))
    assert not browser.find_elements(By.XPATH, audit + "//summary")
    assert not browser.find_elements(By.XPATH, metrics)
    wait.until(conditions.text_to_be_present_in_element((By.XPATH, advice), "Consulta desatualizada"))
    assert "Confira a entrega manual" not in browser.find_element(By.XPATH, advice).text
    print("NATIVE DELEGATION AUDIT AND STALE SNAPSHOT REMOVAL: PASS", flush=True)
    print("NATIVE OPEN PROJECT CHECKPOINT CHANGE: PASS", flush=True)
    click(execute)
    wait.until(conditions.alert_is_present()).accept()
    wait.until(conditions.text_to_be_present_in_element(status, "Operação indisponível ou negada"))
    wait.until(conditions.text_to_be_present_in_element((By.XPATH, coordination), "prepare · Aceita"))
    observed = request(project)
    assert observed["completed"] == 1 and observed["attempts_used"] == 0
    assert observed["coordination"]["authorization_to_execute"] is False
    print("NATIVE COORDINATION SUGGESTION AND STALE BATCH DENIAL: PASS", flush=True)

    # Fixture only: a local reference, not an installed model or permission.
    dot = {"id":str(uuid4()),"label":"Coordination smoke Dot","agent":"reviewer",
           "provider":"ollama","model":"local:test@"+"a"*64,"skill":None}
    browser.execute_script("localStorage.setItem('nexus.dots.references.v1', arguments[0])", json.dumps([dot]))
    def agent_tasks():
        with opener.open(Request("http://127.0.0.1:8765/api/v1/agents/tasks", headers=authorization), timeout=5) as reply:
            return json.load(reply)
    initial = agent_tasks()
    click((By.XPATH, coordination + "//button[.='Preparar encaminhamento Dot · review']"))
    picker = section + "//section[@aria-label='Selecionar Dot para tarefa']"
    click((By.XPATH, picker + "//button[contains(., 'Coordination smoke Dot')]"))
    review = section + "//section[@aria-label='Revisão de encaminhamento do Dot']"
    goal_field = wait.until(conditions.visibility_of_element_located((By.XPATH, review+"//textarea")))
    proposal = request(project)["coordination"]["tasks"][1]["dot_handoff"]
    assert goal_field.get_property("readOnly")
    assert goal_field.get_property("value") == proposal["goal"]
    assert not browser.find_elements(By.XPATH, review+"//button[.='Permitir só nesta tarefa']")
    assert agent_tasks() == initial
    assert request(project)["attempts_used"] == 0
    click((By.XPATH, review+"//button[.='Fechar revisão']"))
    wait.until(conditions.invisibility_of_element_located((By.XPATH, review)))
    print("NATIVE PROJECT DOT PROPOSAL WITHOUT IMPLICIT DISPATCH: PASS", flush=True)

    # Disposable profile only. Run the fixed formal specialist after closing
    # the consultative review. No model, no Dot dispatch, no implicit acceptance.
    click((By.XPATH, coordination + "//button[.='Preparar lote sugerido (1/3)']"))
    click(execute)
    wait.until(conditions.alert_is_present()).accept()
    wait.until(conditions.text_to_be_present_in_element((By.XPATH, advice), "Compare o resultado"))
    pending = request(project)
    assert pending["attempts_used"] == 1 and pending["completed"] == 1
    assert pending["tasks"][1]["state"] == "awaiting_review"
    assert agent_tasks() == initial
    click((By.XPATH, audit + "//button[.='Consultar delegações']"))
    wait.until(conditions.text_to_be_present_in_element((By.XPATH, metrics), "Em revisão 1"))
    summary = audit + "//summary[contains(.,'Tarefa formal · review')]"
    click((By.XPATH, summary))
    receipt = request(project + "/delegations")["formal"][0]["receipt_sha256"]
    assert receipt and len(receipt) == 64
    wait.until(conditions.text_to_be_present_in_element((By.XPATH, audit), receipt))
    note = wait.until(conditions.element_to_be_clickable((
        By.XPATH, section + "//label[contains(.,'Nota de aceitação')]//textarea")))
    note.send_keys("Synthetic acceptance")
    click((By.XPATH, section + "//article[h4='Review']//button[.='Aceitar resultado']"))
    wait.until(conditions.alert_is_present()).accept()
    wait.until(conditions.text_to_be_present_in_element((By.XPATH, section), "completed · 2/2 tarefas aceitas"))
    click((By.XPATH, audit + "//button[.='Consultar delegações']"))
    wait.until(conditions.text_to_be_present_in_element((By.XPATH, metrics), "Revisor · 1/1 tarefas aceitas"))
    final = request(project + "/delegations")
    assert final["formal"][0]["receipt_sha256"] == receipt
    assert final["advisory"] == [] and agent_tasks() == initial
    print("NATIVE FORMAL BATCH, REVIEW AND STABLE RECEIPT: PASS", flush=True)

    # Only the isolated --project-recovery profile has this disposable database.
    # Prove a completed receipt is visible before each failure and only returns
    # through a new, explicitly requested read.
    refresh = (By.XPATH, audit + "//button[.='Atualizar auditoria']")
    consult = (By.XPATH, audit + "//button[.='Consultar delegações']")

    def show_receipt():
        wait.until(conditions.text_to_be_present_in_element((By.XPATH, metrics), "Revisor · 1/1 tarefas aceitas"))
        click((By.XPATH, summary))
        wait.until(conditions.text_to_be_present_in_element((By.XPATH, audit), receipt))

    def cleared(message):
        wait.until(conditions.text_to_be_present_in_element((By.XPATH, audit), message))
        assert not browser.find_elements(By.XPATH, audit + "//code | " + audit + "//summary | " + audit + "//section")
        assert "Consulta local" not in browser.find_element(By.XPATH, audit).text

    show_receipt()
    with closing(sqlite3.connect(db.as_uri() + "?mode=rw", uri=True)) as conn:
        assert conn.execute("PRAGMA journal_mode").fetchone() == ("delete",)
        assert conn.execute("SELECT 1 FROM strategic_projects WHERE id=?", (project[1:],)).fetchone()
        conn.execute("BEGIN EXCLUSIVE")
        try:
            click(refresh)
            cleared("Consultando…")
            cleared("Auditoria temporariamente indisponível")
        finally:
            conn.rollback()
    click((By.XPATH, audit + "//button[.='Tentar novamente']"))
    show_receipt()
    print("NATIVE DELEGATION LOCK AND RECOVERY: PASS", flush=True)

    guardian = "http://127.0.0.1:8765/api/v1/guardian"
    if request("/status", endpoint=guardian)["stopped"] is not False:
        raise RuntimeError("Unexpected initial state of the disposable Guardian")
    try:
        stopped = request("/stop", {}, endpoint=guardian)
        assert stopped == {"stopped": True}
        # An open receipt must also disappear when the next access is denied.
        cleared("Acesso à auditoria negado")
        print("NATIVE OPEN AUDIT ACCESS REVOCATION: PASS", flush=True)
        click(consult)
        cleared("Acesso à auditoria negado")
    finally:
        resumed = request("/resume", {}, endpoint=guardian)
        assert resumed == {"stopped": False}
    cleared("Acesso à auditoria negado")
    click(consult)
    show_receipt()
    print("NATIVE DELEGATION ACCESS DENIAL AND RECOVERY: PASS", flush=True)

    # Close while the reader is blocked, then let the pending read succeed.
    with closing(sqlite3.connect(db.as_uri() + "?mode=rw", uri=True)) as conn:
        conn.execute("BEGIN EXCLUSIVE")
        try:
            click(refresh)
            cleared("Consultando…")
            click((By.XPATH, audit + "//button[.='Fechar auditoria']"))
            cleared("Consultar delegações")
        finally:
            conn.rollback()
    assert request(project + "/delegations") == final
    assert request(project)["attempts_used"] == 1 and agent_tasks() == initial
    cleared("Consultar delegações")
    print("NATIVE DELEGATION CLOSE DURING READ: PASS", flush=True)

    from smoke_delegation_isolation import verify, verify_retention
    verify(browser, wait, click, navigate, select_by_keyboard, fixture_ids, request)
    assert agent_tasks() == initial
    verify_retention(browser, wait, click, db, fixture_ids, request)


def main():
    desktop = Path(__file__).resolve().parent
    backend = desktop.parent / "backend"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("application", type=Path)
    parser.add_argument("--expect-resource-denial", action="store_true",
                        help="Verify fail-closed admission in the isolated CI sandbox")
    parser.add_argument("--developer-sha", help="Run focused native Developer E2E in a disposable managed profile")
    parser.add_argument("--dot-sha", help="Run focused native Dot consent UI in a disposable managed profile")
    parser.add_argument("--project-recovery", action="store_true", help="Run focused native project recovery E2E")
    parser.add_argument("--local-ci-status", action="store_true")
    args = parser.parse_args()
    if sum(map(bool, (args.project_recovery, args.developer_sha, args.dot_sha,
                      args.local_ci_status))) > 1:
        parser.error("Choose one focused mode")
    application = args.application.resolve(strict=True)
    with socket.socket() as proxy_socket, socket.socket() as native_socket:
        proxy_socket.bind(("127.0.0.1", 0))
        native_socket.bind(("127.0.0.1", 0))
        driver_port = proxy_socket.getsockname()[1]
        native_port = native_socket.getsockname()[1]
    driver_url = f"http://127.0.0.1:{driver_port}"

    with TemporaryDirectory() as data, ExitStack() as stack:
        environment = dict(os.environ, XDG_DATA_HOME=data, GDK_BACKEND="x11")
        if args.local_ci_status:
            from datetime import datetime, timedelta, timezone

            with socket.socket() as probe:
                # Match the backend socket reuse policy; an active listener still blocks bind.
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                probe.bind(("127.0.0.1", 8765))

            state_home = Path(data) / "state"
            state_home.mkdir(mode=0o700)

            monitor = state_home / "nexus-local-ci"
            monitor.mkdir(mode=0o700)

            environment.update(
                XDG_STATE_HOME=str(state_home),
                NEXUS_SESSION_MODE="offline"
            )

            for remote in (False, True):
                row = {
                    "state": "review_required",
                    "checked_at": (
                        datetime.now(timezone.utc) -
                        timedelta(hours=2 if remote else 0)
                    ).isoformat(),
                    "base_sha": "a" * 40,
                    "head_sha": "b" * 40,
                    "dirty": False,
                    "network_requested": remote,
                    "update_available": True,
                }

                target = monitor / (
                    "remote-status.json" if remote else "status.json"
                )

                target.write_text(json.dumps(row))
                target.chmod(0o600)

        if args.developer_sha or args.dot_sha:
            # Fail rather than use an existing backend on the fixed IPC port.
            with socket.socket() as probe:
                # Match the backend socket reuse policy; an active listener still blocks bind.
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                probe.bind(("127.0.0.1", 8765))
            release_sha = args.developer_sha or args.dot_sha
            state, security, db = developer_profile(data, backend, release_sha, application)
            environment.update(XDG_DATA_HOME=str(state), NEXUS_MANAGED_RELEASE=release_sha,
                               NEXUS_GUARDIAN_ROOT=str(security), NEXUS_SESSION_MODE="offline",
                               XDG_CONFIG_HOME=str(Path(data)/"config"), XDG_CACHE_HOME=str(Path(data)/"cache"))
            if args.dot_sha:
                from smoke_dot_permissions import dot_catalog, seed_consent
                posts = stack.enter_context(dot_catalog())
                key = seed_consent(db, security)
                environment.update(HOME=data, XDG_STATE_HOME=str(Path(data)/"state"))
        else:
            if args.project_recovery:
                with socket.socket() as probe:
                    # Match the backend socket reuse policy; an active listener still blocks bind.
                    probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                    probe.bind(("127.0.0.1", 8765))
                environment.update(XDG_CONFIG_HOME=str(Path(data)/"config"),
                                   XDG_CACHE_HOME=str(Path(data)/"cache"), NEXUS_SESSION_MODE="offline")
            stack.enter_context(synthetic_catalog(data))
            if args.project_recovery:
                sys.path.insert(0, str(backend))
                from smoke_delegation_isolation import seed
                fixture_db = Path(data).resolve() / "nexus/foundation/nexus.db"
                fixture_ids = seed(fixture_db)
        api = stack.enter_context(service(
            [sys.executable, "-m", "uvicorn", "nexus.main:app", "--host", "127.0.0.1", "--port", "8765"],
            backend,
            environment,
        ))
        token_file = Path(environment["XDG_DATA_HOME"]) / "nexus/foundation/api-token"
        deadline = time.monotonic() + 20
        while not token_file.exists():
            if api.poll() is not None or time.monotonic() >= deadline:
                raise RuntimeError("Foundation backend failed to initialize")
            time.sleep(0.1)

        authorization = {"Authorization": "Bearer " + token_file.read_text().strip()}
        wait_for_service("http://127.0.0.1:8765/health", api, headers=authorization)

        driver = stack.enter_context(service(
            ["tauri-driver", "--port", str(driver_port), "--native-port", str(native_port)],
            desktop,
            environment,
        ))
        # Wait on the underlying WebDriver first: probing the proxy early can
        # generate a connection-refused error while its child is still starting.
        wait_for_service(f"http://127.0.0.1:{native_port}/status", driver)
        wait_for_service(driver_url + "/status", driver)
        options = ArgOptions()
        options.set_capability("browserName", "wry")
        options.set_capability("tauri:options", {"application": str(application)})
        browser = webdriver.Remote(command_executor=driver_url, options=options)
        stack.callback(browser.quit)
        wait = WebDriverWait(browser, 20)

        def click(locator):
            # WebKit may consider an off-screen element displayed and enabled.
            # Center it away from the sticky header and wait for a real hit
            # before using the native WebDriver click (never a JS click).
            def interact(driver):
                try:
                    element = driver.find_element(*locator)
                    if not element.is_displayed() or not element.is_enabled():
                        return False
                    ready = driver.execute_script("""
                        const el = arguments[0];
                        el.scrollIntoView({block: "center", inline: "nearest", behavior: "auto"});
                        const rect = el.getBoundingClientRect();
                        const x = rect.left + rect.width / 2;
                        const y = rect.top + rect.height / 2;
                        if (rect.width <= 0 || rect.height <= 0 ||
                            x < 0 || y < 0 || x >= innerWidth || y >= innerHeight) return false;
                        const hit = document.elementFromPoint(x, y);
                        return hit === el || el.contains(hit);
                    """, element)
                    if not ready:
                        return False
                    element.click()
                    return True
                except (ElementClickInterceptedException, ElementNotInteractableException, StaleElementReferenceException):
                    return False

            wait.until(interact, message=f"Native click unavailable: {locator!r}")

        def select_by_keyboard(locator, value):
            # Native WebKit can reject clicks on options in a closed select.
            element = wait.until(conditions.element_to_be_clickable(locator))
            browser.execute_script("arguments[0].scrollIntoView({block: 'center'})", element)
            values = [option.get_attribute("value") for option in Select(element).options]
            index = values.index(value)
            element.send_keys(Keys.HOME, *([Keys.ARROW_DOWN] * index))
            wait.until(lambda driver: driver.find_element(*locator).get_attribute("value") == value,
                       message=f"Native select did not change to {value!r}")

        def navigate(label):
            click((
                By.CSS_SELECTOR, f".topbar button[aria-label='{label}']",
            ))

        if args.project_recovery:
            try:
                wait.until(conditions.visibility_of_element_located((By.CSS_SELECTOR, ".spectral-orb")))
                print("V101 NATIVE HOME READY", flush=True)
                project_recovery_smoke(browser, wait, click, navigate, authorization,
                                       fixture_db, select_by_keyboard, fixture_ids)
            except Exception:
                # Preserve the original failure; diagnostics are best effort
                # and contain only the disposable smoke profile's UI.
                print("V101 NATIVE DIAGNOSTICS", flush=True)
                try:
                    print(json.dumps(browser.execute_script("""
                        const root = document.getElementById('root');
                        const orb = document.querySelector('.spectral-orb');
                        const bounds = orb && orb.getBoundingClientRect();
                        return {ready:document.readyState, title:document.title,
                            root:!!root, rootChildren:root?.children.length ?? 0,
                            orb:!!orb, orbBounds:bounds ? {width:bounds.width,height:bounds.height} : null,
                            body:(document.body?.innerText ?? '').slice(0,2000),
                            scripts:Array.from(document.scripts).map(x=>x.getAttribute('src'))};
                    """), ensure_ascii=False), flush=True)
                except Exception as error:
                    print("DOM diagnostic unavailable:", type(error).__name__, flush=True)
                destination = os.environ.get("NEXUS_SMOKE_DIAGNOSTICS")
                if destination:
                    try:
                        folder = Path(destination)
                        folder.mkdir(parents=True, exist_ok=True)
                        image_path = folder / "v101-native-failure.png"
                        if browser.save_screenshot(str(image_path)):
                            print("Screenshot:", image_path, flush=True)
                    except Exception as error:
                        print("Screenshot unavailable:", type(error).__name__, flush=True)
                raise
            return
        wait.until(conditions.visibility_of_element_located((By.CSS_SELECTOR, ".spectral-orb")))
        if args.dot_sha:
            from smoke_dot_permissions import smoke
            opener = build_opener(ProxyHandler({}))
            with opener.open(Request("http://127.0.0.1:8765/health", headers=authorization), timeout=5) as response:
                assert json.load(response)["release_sha"] == args.dot_sha
            smoke(browser, wait, click, navigate, select_by_keyboard, authorization, posts, key, db)
            return
        if args.developer_sha:
            opener = build_opener(ProxyHandler({}))
            with opener.open(Request("http://127.0.0.1:8765/health", headers=authorization), timeout=5) as response:
                assert json.load(response)["release_sha"] == args.developer_sha
            developer_smoke(browser, wait, click, navigate, authorization, db)
            return
        if args.local_ci_status:
            panel = "//section[@aria-label='Descoberta Local CI']"
            locator = (By.XPATH, panel)

            navigate("Forja Evolutiva")

            wait.until(conditions.text_to_be_present_in_element(
                locator, "Candidata identificada"))

            wait.until(conditions.text_to_be_present_in_element(
                locator, "Relatório vencido"))

            text = browser.find_element(*locator).text

            assert "a" * 40 in text and "b" * 40 in text
            assert "Somente leitura" in text

            url = "http://127.0.0.1:8765/api/v1/local-update/status"
            opener = build_opener(ProxyHandler({}))

            with opener.open(
                Request(url, headers=authorization), timeout=5
            ) as response:
                result = json.load(response)

            assert result["automatic_installation_enabled"] is False
            assert result["local"]["stale"] is False
            assert result["remote"]["stale"] is True

            try:
                with opener.open(Request(url), timeout=5):
                    raise AssertionError("Unauthenticated status accepted")
            except HTTPError as error:
                with error:
                    assert error.code == 401

            print("NATIVE LOCAL CI IPC: PASS", flush=True)
            print("STALE OBSERVATION: PASS", flush=True)
            print("AUTHENTICATION: PASS", flush=True)

            navigate("Início")

            wait.until(conditions.invisibility_of_element_located(locator))

            (monitor / "status.json").write_text("invalid JSON")

            navigate("Forja Evolutiva")

            WebDriverWait(browser, 45).until(
                conditions.text_to_be_present_in_element(
                    locator, "Estado indisponível ou inválido"))

            assert "b" * 40 not in browser.find_element(*locator).text

            print("INVALID OBSERVATION: PASS", flush=True)
            print("NATIVE LOCAL CI READ-ONLY: PASS", flush=True)

            return

        composer = (By.CSS_SELECTOR, "textarea[aria-label='Mensagem para o NEXUS']")
        wait.until(conditions.element_to_be_clickable(composer)).send_keys("Rascunho do smoke")
        navigate("Configurações")
        wait.until(conditions.visibility_of_element_located((By.XPATH, "//h1[.='Atlas de Controle']")))
        wait.until(conditions.invisibility_of_element_located(composer))
        assert browser.find_element(*composer).get_attribute("value") == "Rascunho do smoke"
        navigate("Início")
        wait.until(conditions.visibility_of_element_located((By.CSS_SELECTOR, ".spectral-orb")))
        draft = browser.find_element(*composer)
        assert draft.get_attribute("value") == "Rascunho do smoke"
        # The permanent shortcuts were removed from the chat at the owner's request.
        assert not browser.find_elements(By.XPATH, "//button[normalize-space()='Preparar rascunho Developer' or normalize-space()='Usar embeddings salvos na próxima resposta']")
        navigate("Configurações")
        click((By.XPATH, "//button[.='Chat e histórico']"))
        click((By.XPATH, "//button[normalize-space()='Revisar rascunho com Developer']"))
        wait.until(conditions.visibility_of_element_located(composer))
        handoff = (By.CSS_SELECTOR, "section[aria-label='Rascunho para Developer']")
        wait.until(conditions.visibility_of_element_located(handoff))
        assert browser.find_element(By.CSS_SELECTOR, "textarea[aria-label='Descrição do rascunho Developer']").get_attribute("value") == "Rascunho do smoke"
        click((By.XPATH, "//section[@aria-label='Rascunho para Developer']//button[normalize-space()='Cancelar rascunho']"))
        wait.until(conditions.invisibility_of_element_located(handoff))
        assert browser.find_element(*composer).get_attribute("value") == "Rascunho do smoke"
        print("Native Chat Developer draft preview and cancel passed (no write)", flush=True)

        # The new route returns directly to the expanded conversation. Inspect real
        # controls, not a simulated prototype, and preserve the existing draft.
        sessions = (By.CSS_SELECTOR, ".chat-sessions")
        presence = (By.CSS_SELECTOR, ".chat-presence")
        wait.until(conditions.visibility_of_element_located(sessions))
        wait.until(conditions.visibility_of_element_located(presence))
        wait.until(conditions.visibility_of_element_located((By.CSS_SELECTOR, ".chat-transcript")))
        wait.until(conditions.invisibility_of_element_located((By.CSS_SELECTOR, ".spectral-orb")))
        assert browser.execute_script("""
            const root=document.querySelector('.chat-dock[data-expanded="true"]');
            const input=root?.querySelector('.chat-input-wrap');
            const mic=input?.querySelector('.chat-microphone');
            const send=input?.querySelector('.send-button');
            if(!root||!mic||!send)return false;
            const m=mic.getBoundingClientRect(),s=send.getBoundingClientRect();
            const a=root.querySelector('.chat-sessions').getBoundingClientRect();
            const b=root.querySelector('.chat-center').getBoundingClientRect();
            const c=root.querySelector('.chat-presence').getBoundingClientRect();
            const h=document.querySelector('.topbar').getBoundingClientRect();
            return m.width>0&&s.width>0&&m.right<=s.left+2&&Math.abs(m.top-s.top)<4&&
                (innerWidth<=700||(a.right<=b.left+2&&b.right<=c.left+2&&Math.abs(a.top-h.bottom)<4));
        """), "Chat panels or microphone/send alignment invalid"
        current = browser.find_element(By.CSS_SELECTOR, ".chat-session-list button[aria-current='true']").get_attribute("data-session-id")
        assert current
        click((By.CSS_SELECTOR, ".chat-sessions .chat-new-session"))
        wait.until(lambda driver: driver.find_element(*composer).get_attribute("value") == "")
        assert browser.find_element(By.CSS_SELECTOR, ".chat-session-list button[aria-current='true']").get_attribute("data-session-id") != current
        click((By.CSS_SELECTOR, f".chat-session-list button[data-session-id='{current}']"))
        wait.until(lambda driver: driver.find_element(*composer).get_attribute("value") == "Rascunho do smoke")
        print("NATIVE V1.4 CHAT LAYOUT AND DRAFT ISOLATION: PASS", flush=True)
        click(composer)
        browser.find_element(*composer).send_keys(Keys.CONTROL, "a", Keys.NULL, Keys.BACKSPACE)
        wait.until(lambda driver: driver.find_element(*composer).get_attribute("value") == "")
        browser.find_element(*composer).send_keys("/developer Validar tarefa sintetica")
        click((By.CSS_SELECTOR, "button[aria-label='Revisar tarefa Developer']"))
        wait.until(conditions.visibility_of_element_located(handoff))
        assert browser.find_element(By.CSS_SELECTOR, "textarea[aria-label='Descrição do rascunho Developer']").get_attribute("value") == "Validar tarefa sintetica"
        click((By.XPATH, "//section[@aria-label='Rascunho para Developer']//button[normalize-space()='Cancelar rascunho']"))
        wait.until(conditions.invisibility_of_element_located(handoff))
        assert browser.find_element(*composer).get_attribute("value") == "/developer Validar tarefa sintetica"
        print("NATIVE CHAT EXPLICIT DEVELOPER ROUTING: PASS (no write)", flush=True)
        # WebKit clear() can fail after navigation even when the draft is visible.
        # Focus through the native click helper, then use actual keyboard input.
        click(composer)
        browser.find_element(*composer).send_keys(Keys.CONTROL, "a", Keys.NULL, Keys.BACKSPACE)
        wait.until(lambda driver: driver.find_element(*composer).get_attribute("value") == "")
        navigate("Configurações")
        click((By.XPATH, "//button[.='Chat e histórico']"))
        click((By.XPATH, "//label[contains(., 'Buscar memória local para a próxima resposta')]/input"))
        navigate("Início")
        wait.until(conditions.visibility_of_element_located(composer)).send_keys("tocar música")
        send = (By.CSS_SELECTOR, "button[aria-label='Enviar mensagem']")
        wait.until(conditions.visibility_of_element_located((
            By.CSS_SELECTOR, "input[aria-label='Consulta de memória da mensagem']"
        )))
        assert not browser.find_element(*send).is_enabled(), "Missing memory query must block send"
        wait.until(conditions.text_to_be_present_in_element((
            By.CSS_SELECTOR, ".chat-send-block"
        ), "Informe o que buscar na memória"))
        click((By.XPATH, "//button[.='Desativar busca']"))
        wait.until(conditions.element_to_be_clickable(send))
        click(send)
        wait.until(conditions.visibility_of_element_located((
            By.CSS_SELECTOR, "section[aria-label='Música local']"
        )))
        wait.until(lambda driver: driver.find_element(*composer).get_attribute("value") == "")
        native_music = wait.until(conditions.element_to_be_clickable((
            By.XPATH, "//label[contains(., 'Motor nativo GStreamer')]/input",
        )))
        assert not native_music.is_selected()
        native_music.click()
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, "//label[contains(., 'Volume da próxima reprodução')]/input",
        )))
        # WebKitWebDriver's enabled-state query can precede the committed
        # React control state. Require the actual DOM properties together,
        # rather than relaxing the disabled-control assertion.
        def native_music_state(driver, selected):
            return driver.execute_script("""
                const native = [...document.querySelectorAll('.music-queue label')]
                    .find(label => label.textContent.includes('Motor nativo GStreamer'))
                    ?.querySelector('input[type=checkbox]');
                const spectrum = [...document.querySelectorAll('.music-queue label')]
                    .find(label => label.textContent.includes('Visualizador musical'))
                    ?.querySelector('input[type=checkbox]');
                return !!native && !!spectrum && native.checked === arguments[0]
                    && spectrum.disabled === arguments[0] && !spectrum.checked;
            """, selected)

        wait.until(lambda driver: native_music_state(driver, True),
                   "Native mode must disable and clear the visualizer")
        native_music.click()
        wait.until(lambda driver: native_music_state(driver, False),
                   "Leaving native mode must re-enable the visualizer on an empty queue")
        click((By.CSS_SELECTOR, "button[aria-label='Fechar música local']"))
        print("Native Tauri composer memory blocker, recovery and local command submit passed; optional native music controls verified without playing audio")
        navigate("Configurações")

        health = (By.XPATH, "//section[h2='Backend local']//*[@role='status']")
        health_button = (By.XPATH, "//button[normalize-space()='Verificar conexão']")
        click(health_button)
        wait.until(conditions.text_to_be_present_in_element(health, "Operacional"))

        navigate("Portal Espectral")
        plugins_button = (By.XPATH, "//button[normalize-space()='Atualizar plugins']")
        click(plugins_button)
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, "//section[h2='Integrações']//p[contains(., 'memory-search') and contains(., 'Desativado')]",
        )))
        navigate("Pulso Vital")
        for metric in ("Swap livre", "Temporário configurado livre", "/tmp do sistema livre"):
            wait.until(conditions.visibility_of_element_located((
                By.XPATH, f"//section[h2='Telemetria local']//dt[.='{metric}']/following-sibling::dd[1]",
            )))
        print("Native Tauri resource telemetry labels passed")
        diagnostics_button = (By.XPATH, "//button[normalize-space()='Consultar diagnóstico Linux']")
        click(diagnostics_button)
        wait.until(conditions.text_to_be_present_in_element((
            By.XPATH, "//section[h2='Diagnóstico Linux']//dt[.='Banco SQLite']/following-sibling::dd[1]",
        ), "Presente"))
        print("Native Tauri health, plugin listing and Linux diagnostics passed")

        navigate("Núcleo Evolutivo")
        model_router="//section[h2='Roteador de modelos locais']"
        provider_select=(By.XPATH,model_router+"//label[starts-with(normalize-space(.),'Provedor local')]/select")
        profile_select=(By.XPATH,model_router+"//label[starts-with(normalize-space(.),'Modelo instalado')]/select")
        refresh_catalog=(By.XPATH,model_router+"//button[.='Atualizar catálogo']")
        select_by_keyboard(provider_select,"llamacpp")
        click(refresh_catalog)
        llama_identity="smoke-llama@"+"a"*64
        ai_identity="smoke-localai@"+"b"*64
        def options_for_catalog(driver):
            return [option.get_attribute("value") for option in Select(driver.find_element(*profile_select)).options]
        wait.until(lambda driver: llama_identity in options_for_catalog(driver))
        assert ai_identity not in options_for_catalog(browser)
        select_by_keyboard(profile_select,llama_identity)
        wait.until(conditions.visibility_of_element_located((By.CSS_SELECTOR,"textarea[aria-label='Perfil JSON']")))
        select_by_keyboard(provider_select,"localai")
        wait.until(lambda driver: options_for_catalog(driver)==[""])
        click(refresh_catalog)
        wait.until(lambda driver: ai_identity in options_for_catalog(driver))
        assert llama_identity not in options_for_catalog(browser)
        select_by_keyboard(provider_select,"ollama")
        print("Native Tauri Model Router provider selection and isolated synthetic catalogs passed")
        backtest_button = (By.XPATH, "//button[normalize-space()='Avaliar previsões anteriores']")
        click(backtest_button)
        backtest_output = (By.XPATH, "//section[h2='Cognição e evidências']/pre")
        wait.until(conditions.text_to_be_present_in_element(backtest_output, "abstain"))
        print("Native Tauri predictive backtest passed")

        ideation_goal = (By.XPATH, "//section[h2='Roteiro de ideias']//input")
        wait.until(conditions.element_to_be_clickable(ideation_goal)).send_keys("Organizar notas")
        ideation_button = (By.XPATH, "//button[normalize-space()='Preparar roteiro']")
        click(ideation_button)
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, "//section[h2='Roteiro de ideias']//h4[.='Recombinar']",
        )))
        print("Native Tauri ideation worksheet passed")
        wait.until(conditions.invisibility_of_element_located(composer))
        navigate("Início")

        chat_category = (By.XPATH, "//button[.='Chat e histórico']")
        style_input = (By.CSS_SELECTOR, "select[aria-label='Estilo de resposta']")
        navigate("Configurações")
        click(chat_category)
        wait.until(conditions.invisibility_of_element_located(composer))
        select_by_keyboard(style_input, "concise")
        browser.refresh()
        navigate("Configurações")
        click(chat_category)
        wait.until(lambda driver: driver.find_element(*style_input).get_attribute("value") == "concise")
        select_by_keyboard(style_input, "standard")
        browser.refresh()
        navigate("Configurações")
        click(chat_category)
        wait.until(lambda driver: driver.find_element(*style_input).get_attribute("value") == "standard")
        print("Native Tauri chat style persistence and reset passed")

        navigate("Órbita Operacional")
        proposal = "//section[h2='Revisão de proposta']"
        wait.until(conditions.element_to_be_clickable((
            By.XPATH, proposal + "//label[starts-with(., 'Objetivo da proposta')]/input",
        ))).send_keys("Revisar manual")
        wait.until(conditions.element_to_be_clickable((
            By.XPATH, proposal + "//label[starts-with(., 'Revisão (minutos')]/input",
        ))).send_keys("10")
        click((
            By.XPATH, proposal + "//button[.='Revisar proposta']",
        ))
        wait.until(conditions.text_to_be_present_in_element((
            By.XPATH, proposal + "//*[@role='status']",
        ), "10 de 30 min"))
        print("Native Tauri autonomy proposal review passed")

        navigate("Estúdio de Identidade")
        avatar = "//section[.//h2='Avatar do NEXUS']"
        avatar_select = (By.XPATH, avatar + "//label[starts-with(normalize-space(.), 'Forma')]/select")
        select_by_keyboard(avatar_select, "ana")
        click((By.XPATH, avatar + "//button[.='Aplicar aparência']"))
        browser.refresh()
        navigate("Estúdio de Identidade")
        wait.until(lambda driver: driver.find_element(*avatar_select).get_attribute("value") == "ana")
        click((
            By.XPATH, avatar + "//button[.='Restaurar avatar padrão']",
        ))
        wait.until(lambda driver: driver.find_element(*avatar_select).get_attribute("value") == "spectral")
        name = wait.until(conditions.element_to_be_clickable((By.XPATH, avatar + "//label[starts-with(., 'Novo perfil')]/input")))
        name.send_keys("Teste local")
        click((By.XPATH, avatar + "//button[.='Criar perfil']"))
        selector = (By.XPATH, avatar + "//label[starts-with(., 'Perfil do Armário')]/select")
        wait.until(lambda driver: driver.find_element(*selector).get_attribute("value") != "default")
        select_by_keyboard(avatar_select, "arthur")
        click((By.XPATH, avatar + "//button[.='Aplicar aparência']"))
        select_by_keyboard(selector, "default")
        wait.until(lambda driver: driver.find_element(*avatar_select).get_attribute("value") == "spectral")
        print("Native Tauri avatar persistence, reset and wardrobe profile isolation passed")

        navigate("Órbita Operacional")
        agent_settings = "//section[header/h2='Constelação de Inteligências']"
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, agent_settings + "//article[h3='Planejamento']//input[@type='checkbox']",
        )))
        print("Native Tauri agent availability loaded")
        unified="//section[@aria-label='Catálogo cognitivo unificado']"
        wait.until(conditions.visibility_of_element_located((By.XPATH,unified)))
        unified_provider=(By.CSS_SELECTOR,"select[aria-label='Provedor do catálogo unificado']")
        select_by_keyboard(unified_provider,"llamacpp")
        click((By.XPATH,unified+"//button[.='Consultar catálogos']"))
        dot_model=(By.XPATH,unified+"//label[starts-with(normalize-space(.),'Modelo exato')]/select")
        wait.until(lambda driver: llama_identity in [o.get_attribute("value") for o in Select(driver.find_element(*dot_model)).options])
        select_by_keyboard(dot_model,llama_identity)
        wait.until(conditions.element_to_be_clickable((By.XPATH,unified+"//label[starts-with(normalize-space(.),'Nome')]/input"))).send_keys("Dot sintético")
        click((By.XPATH,unified+"//button[.='Salvar Dot']"))
        wait.until(conditions.text_to_be_present_in_element((By.XPATH,unified),"Dot sintético"))
        assert "Modelo sem perfil revisado" in browser.find_element(By.XPATH,unified).text
        select_by_keyboard(unified_provider,"localai")
        click((By.XPATH,unified+"//button[.='Consultar catálogos']"))
        wait.until(conditions.text_to_be_present_in_element((By.XPATH,unified),"Consulte o provedor do Dot"))
        print("NATIVE UNIFIED CATALOG AND DOT REFERENCE: PASS (synthetic identities, no inference)",flush=True)

        local = build_opener(ProxyHandler({}))
        headers = {**authorization, "Content-Type": "application/json"}

        def seed(path, payload):
            request = Request("http://127.0.0.1:8765/api/v1/" + path,
                              data=json.dumps(payload).encode(), headers=headers, method="POST")
            with local.open(request, timeout=5) as response:
                return json.load(response)

        for note in ("Nota de teste A", "Nota de teste B"):
            memory_id = seed("memories", {"content": note})["id"]
            seed(f"advanced-memory/records/{memory_id}/entity",
                 {"name": "teste", "provenance": "smoke", "confirmed": True})
        seed("memories", {"content": "Nota isolada"})

        navigate("Conhecimento")
        click((By.XPATH, "//button[.='Buscar memórias']"))
        click((
            By.CSS_SELECTOR, ".memory-node[aria-label^='Nota de teste A · ']",
        ))
        memory_detail = (By.CSS_SELECTOR, ".memory-graph-content")
        wait.until(conditions.text_to_be_present_in_element(memory_detail, "Nota de teste A"))
        wait.until(conditions.text_to_be_present_in_element((
            By.CSS_SELECTOR, ".memory-graph-detail",
        ), "Tema compartilhado: teste"))
        click((
            By.XPATH, "//aside[@aria-label='Detalhes da memória']//button[.='Nota de teste B']",
        ))
        wait.until(conditions.text_to_be_present_in_element(memory_detail, "Nota de teste B"))
        print("Native Tauri memory graph navigation passed")
        wait.until(conditions.invisibility_of_element_located(composer))
        navigate("Início")

        navigate("Configurações")
        click((By.XPATH, "//button[.='Voz e ditado']"))
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, "//h2[.='Prévia de voz local']",
        )))
        wait.until(conditions.invisibility_of_element_located(composer))
        speak = browser.find_element(By.XPATH, "//button[.='Ouvir prévia']")
        assert not speak.is_enabled(), "Voice playback should require a voice and text"
        navigate("Início")
        click((
            By.CSS_SELECTOR, ".chat-input-wrap button[aria-label='Microfone']",
        ))
        # The centralized settings also contains a hidden dictation status.
        # Require the actual open composer fieldset, never that hidden match.
        panel = (By.CSS_SELECTOR, ".chat-input-wrap .chat-dictation")
        wait.until(conditions.visibility_of_element_located(panel))
        wait.until(lambda driver: any(
            element.is_displayed() for element in driver.find_elements(
                By.XPATH, "//fieldset[contains(@class,'chat-dictation')]//button[.='Ativar microfone'] | //fieldset[contains(@class,'chat-dictation')]//p[contains(., 'Ditado local indisponível')]"
            )), message="Visible dictation panel did not report native availability or a missing dependency")
        print("Native Tauri microphone button and local dictation panel available")

        navigate("Câmera e arquivos")
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, "//h2[.='Anexar arquivo']",
        )))
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, "//p[.='Câmera desligada' or contains(., 'Captura de câmera indisponível')]",
        )))
        native_camera = wait.until(conditions.element_to_be_clickable((
            By.XPATH, "//button[.='Prévia nativa GStreamer']",
        )))
        assert native_camera.is_enabled()
        assert not browser.find_element(By.XPATH, "//button[.='Encerrar prévia nativa']").is_enabled()
        assert not browser.find_element(By.CSS_SELECTOR, "canvas[aria-label='Prévia nativa local da câmera']").is_displayed()
        print("Native Tauri camera page and explicit GStreamer fallback loaded without starting capture")
        wait.until(conditions.invisibility_of_element_located(composer))
        # WebKitWebDriver does not implement Selenium's remote /se/file upload.
        # Inject a synthetic local FileList into the actual media file input;
        # exercise inspection, React change handling, attach and navigation.
        # The native OS file chooser itself is not covered by this smoke.
        media_input = browser.find_element(By.XPATH, "//section[h2='Anexar arquivo']//input[@type='file']")
        browser.execute_script("""
            const contents = new DataTransfer();
            contents.items.add(new File(["sample"], "media-smoke.txt", {type: "text/plain"}));
            arguments[0].files = contents.files;
            arguments[0].dispatchEvent(new Event("change", {bubbles: true}));
        """, media_input)
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, "//section[h2='Anexar arquivo']//p[@role='status'][contains(., 'media-smoke.txt')]"
        )))
        click((By.XPATH, "//button[.='Anexar ao chat']"))
        wait.until(conditions.visibility_of_element_located(composer))
        media_row = "//div[@aria-label='Anexos selecionados']/p[contains(., 'media-smoke.txt')]"
        wait.until(conditions.visibility_of_element_located((By.XPATH, media_row)))
        click((By.XPATH, media_row + "/button[normalize-space()='Remover']"))
        wait.until(conditions.invisibility_of_element_located((By.XPATH, media_row)))
        print("Native Tauri chat hidden outside Home; simulated media file selection returns to chat")

        browser.execute_script("""
            const contents = new DataTransfer();
            contents.items.add(new File(["sample"], "smoke.txt", {type: "text/plain"}));
            document.querySelector(".chat-input-wrap").dispatchEvent(
                new DragEvent("drop", {bubbles: true, cancelable: true, dataTransfer: contents})
            );
        """)
        attachment_row = "//div[@aria-label='Anexos selecionados']/p[contains(., 'smoke.txt')]"
        wait.until(conditions.visibility_of_element_located((By.XPATH, attachment_row)))
        click((By.XPATH, attachment_row + "/button[normalize-space()='Remover']"))
        wait.until(conditions.invisibility_of_element_located((By.XPATH, attachment_row)))
        print("Native Tauri chat accepted and removed a simulated file drop")


        legacy = {
            "notes": [{"id": "4e3a0f30-c25d-4b8a-8d47-123456789abc",
                       "title": "Nota antiga", "markdown": "Preservar original",
                       "revisions": [{"title": "Revisão antiga", "markdown": "Anterior",
                                      "savedAt": "2026-11-30T10:00:00.000Z"}]}],
            "decisions": [{"id": "legacy-decision", "title": "Decisão antiga", "rationale": "Motivo"}],
            "tables": [{"id": "legacy-table", "name": "Tabela antiga",
                        "columns": [{"name": "Quantidade", "type": "number"}],
                        "rows": [{"id": "legacy-row", "cells": [3]}]}],
        }
        for name, items in legacy.items():
            browser.execute_script("localStorage.setItem(arguments[0], arguments[1])",
                                   f"nexus.workspace.{name}.v1", json.dumps(items))

        def workspace_snapshot(name):
            opener = build_opener(ProxyHandler({}))
            with opener.open(Request(
                f"http://127.0.0.1:8765/api/v1/workspace/collections/{name}",
                headers=authorization,
            ), timeout=5) as response:
                return json.load(response)

        navigate("Workspace")
        notes = "//section[h2='Notas do workspace']"
        click((By.XPATH, "//button[.='Importar notas antigas para SQLite']"))
        wait.until(lambda _: workspace_snapshot("notes")["items"] == legacy["notes"])
        click((By.XPATH, "//summary[.='Decisões do workspace']"))
        click((By.XPATH, "//button[.='Importar decisões antigas para SQLite']"))
        wait.until(lambda _: workspace_snapshot("decisions")["items"] == legacy["decisions"])
        click((By.XPATH, "//button[.='Importar tabelas antigas para SQLite']"))
        wait.until(lambda _: workspace_snapshot("tables")["items"] == legacy["tables"])
        for name, items in legacy.items():
            assert workspace_snapshot(name)["revision"] == 1
            raw = browser.execute_script("return localStorage.getItem(arguments[0])",
                                         f"nexus.workspace.{name}.v1")
            assert json.loads(raw) == items
        print("Native Tauri Workspace imported legacy collections into SQLite without deleting originals")
        title = wait.until(conditions.element_to_be_clickable((
            By.XPATH, notes + "//label[starts-with(., 'Título')]/input",
        )))
        browser.execute_script("arguments[0].scrollIntoView({block: 'center'});", title)
        title.send_keys("Verificação do workspace")
        markdown = browser.find_element(By.XPATH, notes + "//textarea")
        markdown.send_keys("Nota exportada pelo smoke")
        click((By.XPATH, notes + "//button[.='Salvar nota']"))
        click((By.XPATH, notes + "//button[normalize-space()='Exportar nota salva para o vault']"))
        wait.until(conditions.text_to_be_present_in_element((
            By.XPATH, notes + "//p[@role='status']",
        ), "Nota exportada em"))
        exports = list((Path(data) / "nexus/foundation/Vault/NEXUS-managed").glob("workspace-*.md"))
        assert len(exports) == 1
        assert exports[0].read_text() == "# Verificação do workspace\n\nNota exportada pelo smoke"
        print("Native Tauri Workspace note saved and exported to the isolated vault")

        exports[0].write_text("# Verificação do workspace\n\nEditada no vault", encoding="utf-8")
        click((By.XPATH, notes + "//button[.='Revisar alterações do vault']"))
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, notes + "//pre[.='Editada no vault']",
        )))
        assert markdown.get_property("value") == "Nota exportada pelo smoke"
        click((By.XPATH, notes + "//button[.='Carregar versão do vault no editor']"))
        wait.until(lambda _: markdown.get_property("value") == "Editada no vault")
        click((By.XPATH, notes + "//button[.='Salvar nota']"))
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, notes + "//summary[.='Versões anteriores']",
        )))
        stored = workspace_snapshot("notes")
        assert stored["revision"] == 3
        assert len(stored["items"]) == 2
        saved = next(note for note in stored["items"] if note["title"] == "Verificação do workspace")
        assert saved["markdown"] == "Editada no vault"
        assert saved["revisions"][0]["markdown"] == "Nota exportada pelo smoke"
        assert legacy["notes"][0] in stored["items"]
        assert json.loads(browser.execute_script(
            "return localStorage.getItem('nexus.workspace.notes.v1')"
        )) == legacy["notes"]
        print("Native Tauri Workspace vault edit and revisions persisted in SQLite")

        history = "//details[summary='Histórico e recuperação do vault']"
        click((By.XPATH, history + "/summary"))
        click((By.XPATH, history + "//button[.='Consultar histórico do vault']"))
        entry = history + "//details[starts-with(summary, 'Sincronizado')]"
        click((By.XPATH, entry + "/summary"))
        click((By.XPATH, entry + "//button[.='Criar cópia de segurança externa']"))
        wait.until(conditions.text_to_be_present_in_element(
            (By.XPATH, history + "//p[@role='status']"), "Cópia de segurança"))
        expected_external = exports[0].read_bytes()
        exports[0].unlink()
        click((By.XPATH, history + "//button[.='Consultar histórico do vault']"))
        missing = history + "//details[starts-with(summary, 'Arquivo ausente')]"
        wait.until(conditions.presence_of_element_located((By.XPATH, missing)))
        missing_summary = browser.find_element(By.XPATH, missing + "/summary")
        if not missing_summary.find_element(By.XPATH, "..").get_property("open"):
            click((By.XPATH, missing + "/summary"))
        click((By.XPATH, missing + "//button[.='Preparar restauração da cópia']"))
        assert not exports[0].exists()
        click((By.XPATH, missing + "//button[.='Confirmar restauração']"))
        wait.until(conditions.text_to_be_present_in_element(
            (By.XPATH, history + "//p[@role='status']"), "Arquivo restaurado"))
        assert exports[0].read_bytes() == expected_external
        assert workspace_snapshot("notes") == stored
        print("Native Tauri Workspace checkpoint and non-overwriting recovery passed")

        monitor = "//section[h2='Sincronização supervisionada do vault']"
        manual = (By.XPATH, monitor + "//button[.='Verificar alterações do vault']")
        activate = (By.XPATH, monitor + "//button[.='Ativar monitoramento automático']")
        deactivate = (By.XPATH, monitor + "//button[.='Desativar monitoramento automático']")
        click(manual)
        wait.until(conditions.text_to_be_present_in_element(
            (By.XPATH, monitor), "1 exportações verificadas · 0 divergências"))
        exports[0].write_text("# Verificação do workspace\n\nNova alteração externa", encoding="utf-8")
        external = exports[0].read_bytes()
        click(activate)
        wait.until(conditions.text_to_be_present_in_element(
            (By.XPATH, monitor), "1 exportações verificadas · 1 divergências"))
        click((By.XPATH, monitor + "//summary[.='Divergências encontradas (1)']"))
        wait.until(conditions.text_to_be_present_in_element((By.XPATH, monitor), "Conflito de edição"))
        assert exports[0].read_bytes() == external
        assert workspace_snapshot("notes") == stored
        click(deactivate)
        wait.until(conditions.element_to_be_clickable(activate))
        click(activate)
        navigate("Início")
        navigate("Workspace")
        wait.until(conditions.element_to_be_clickable(activate))
        assert exports[0].read_bytes() == external
        assert workspace_snapshot("notes") == stored
        print("Native Tauri Workspace supervised monitor detected conflicts and stopped on navigation")

        # A fresh content-addressed export is a new shared synchronization base.
        click((By.XPATH, notes + "//button[normalize-space()='Exportar nota salva para o vault']"))
        folder = exports[0].parent
        wait.until(lambda _: len(list(folder.glob("workspace-*.md"))) == 2)
        fresh = next(path for path in folder.glob("workspace-*.md") if path != exports[0])
        fresh.write_bytes("# Verificação do workspace\r\n\r\nSincronização confirmada".encode("utf-8"))
        raw_external = fresh.read_bytes()
        if not browser.find_element(By.XPATH, history).get_property("open"):
            click((By.XPATH, history + "/summary"))
        click((By.XPATH, history + "//button[.='Consultar histórico do vault']"))
        available = history + "//details[starts-with(summary, 'Alteração externa')]"
        wait.until(conditions.presence_of_element_located((By.XPATH, available)))
        if not browser.find_element(By.XPATH, available).get_property("open"):
            click((By.XPATH, available + "/summary"))
        click((By.XPATH, available + "//button[.='Preparar sincronização da alteração externa']"))
        assert workspace_snapshot("notes") == stored
        click((By.XPATH, available + "//button[.='Confirmar sincronização externa']"))
        wait.until(lambda _: workspace_snapshot("notes")["revision"] == stored["revision"] + 1)
        wait.until(lambda _: browser.find_element(By.XPATH, notes + "//textarea").get_property("value") == "Sincronização confirmada")
        synced = workspace_snapshot("notes")
        note = next(item for item in synced["items"] if item["id"] == saved["id"])
        assert note["markdown"] == "Sincronização confirmada"
        assert note["revisions"][0]["markdown"] == "Editada no vault"
        assert fresh.read_bytes() == raw_external and exports[0].read_bytes() == external
        print("Native Tauri Workspace transactional external synchronization passed")

        navigate("Órbita Operacional")
        agenda = "//section[h2='Agenda local']"
        title = (By.XPATH, agenda + "//form[not(@inert)]//label[starts-with(., 'Evento')]/input")
        wait.until(conditions.element_to_be_clickable(title)).send_keys("Revisão da Agenda")
        event_date_locator = (
            By.XPATH,
            agenda + "//form[not(@inert)]//input[@type='date']",
        )
        date_field = wait.until(
            conditions.element_to_be_clickable(event_date_locator)
        )
        assert len(browser.find_elements(*event_date_locator)) == 1
        browser.execute_script("""
            const field = arguments[0];
            Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(field, "2030-05-20");
            field.dispatchEvent(new Event("input", {bubbles: true}));
            field.dispatchEvent(new Event("change", {bubbles: true}));
        """, date_field)
        wait.until(lambda _: browser.find_element(
            *event_date_locator
        ).get_property("value") == "2030-05-20")
        click((By.XPATH, agenda + "//button[.='Adicionar evento']"))
        wait.until(lambda _: any(item["title"] == "Revisão da Agenda" for item in workspace_snapshot("agenda")["items"]))
        browser.refresh()
        navigate("Órbita Operacional")
        wait.until(conditions.visibility_of_element_located((By.XPATH, agenda + "//button[@aria-label='Editar Revisão da Agenda']")))
        click((By.XPATH, agenda + "//button[.='Iniciar avisos desta sessão']"))
        click((By.XPATH, agenda + "//button[.='Pausar avisos desta sessão']"))
        click((By.XPATH, agenda + "//button[.='Consultar histórico de disparos']"))
        wait.until(conditions.visibility_of_element_located((By.XPATH, agenda + "//p[.='Nenhum disparo registrado.']")))
        print("Native Tauri Agenda persistence, reminder controls and history passed")

        # Seed only the disposable database with inert, synthetic archive rows.
        archive = agenda + "//section[@aria-label='Agenda importada']"
        load_archive = (By.XPATH, archive + "//button[.='Carregar agenda importada']")
        click(load_archive)
        wait.until(conditions.visibility_of_element_located((By.XPATH, archive+"//p[.='Nenhum registro importado.']")))
        before_agenda = workspace_snapshot("agenda")
        subprocess.run([sys.executable, "-c", """
import json, sqlite3, sys
from nexus.agenda_import import ARCHIVE_SQL
with sqlite3.connect(sys.argv[1]) as db:
    db.execute(ARCHIVE_SQL)
    db.executemany("INSERT INTO agenda_legacy_import VALUES (?,?,?)",
        [("scheduled_jobs", f"legacy-{i:02}", json.dumps({"id":f"legacy-{i:02}","title":f"Arquivo legado {i:02}","paused":1,"enabled":1,"priority":3})) for i in range(51)])
    db.execute("INSERT INTO agenda_legacy_import VALUES (?,?,?)",
        ("notifications","notice-1",json.dumps({"id":"notice-1","title":"Aviso histórico","message":"Somente arquivo"})))
""", str(Path(environment["XDG_DATA_HOME"])/"nexus/foundation/nexus.db")], cwd=backend, env=environment, check=True, timeout=10)
        click(load_archive)
        wait.until(conditions.text_to_be_present_in_element((By.XPATH, archive), "Arquivo legado 00"))
        click((By.XPATH, archive+"//button[.='Próxima página']"))
        wait.until(conditions.text_to_be_present_in_element((By.XPATH, archive), "Arquivo legado 50"))
        assert "Arquivo legado 00" not in browser.find_element(By.XPATH, archive).text
        select_by_keyboard((By.XPATH, archive+"//select"), "notifications")
        click(load_archive)
        wait.until(conditions.text_to_be_present_in_element((By.XPATH, archive), "Aviso histórico"))
        assert workspace_snapshot("agenda") == before_agenda
        click((By.XPATH, archive+"//button[.='Limpar consulta']"))
        assert "Aviso histórico" not in browser.find_element(By.XPATH, archive).text
        print("V104 NATIVE LEGACY AGENDA ARCHIVE PASS (synthetic inert records, pagination, isolation)")

        navigate("Pulso Vital")
        report = "//section[@aria-label='Relatório de manutenção']"
        click((By.XPATH, report + "//button[.='Gerar relatório']"))
        wait.until(conditions.visibility_of_element_located((By.XPATH, report + "//h4[starts-with(., 'Revisão de ')]")))
        click((By.XPATH, report + "//button[.='Monitorar enquanto este painel estiver visível']"))
        click((By.XPATH, report + "//button[.='Pausar monitoramento']"))
        print("Native Tauri maintenance report and monitoring controls passed")
        benchmark = "//section[h2='Benchmark de computação']"
        status_locator = (By.XPATH, benchmark + "//*[@role='status']")
        if args.expect_resource_denial:
            # The isolated CI intentionally hides host cgroups. Never synthesize
            # a successful benchmark or disable admission for a real worker.
            with local.open(Request("http://127.0.0.1:8765/api/v1/resources/status",
                                    headers=authorization), timeout=5) as response:
                telemetry = json.load(response)
            assert telemetry["cgroup_memory"]["status"] == "unavailable", telemetry["cgroup_memory"]
            assert telemetry["effective_ram"] is None
            try:
                seed("compute/jobs", {"id": str(uuid4()), "peer": "local", "confirmed": True})
            except HTTPError as error:
                with error:
                    assert error.code == 503, error.code
                    assert json.load(error) == {"detail": "Insufficient or unknown local resources"}
            else:
                raise AssertionError("Compute admitted without effective memory telemetry")
            click((By.XPATH, benchmark + "//button[.='Executar benchmark']"))
            wait.until(conditions.text_to_be_present_in_element(
                status_locator, "Benchmark sem conclusão confirmada. Compute request failed (HTTP 503)"))
            wait.until(conditions.element_to_be_clickable(
                (By.XPATH, benchmark + "//button[.='Tentar novamente com o mesmo identificador']")))
            assert not (Path(data) / "nexus/foundation/compute-receipts.sqlite3").exists()
            print("Native Tauri isolated compute admission denial passed; real benchmark not run")
        else:
            click((By.XPATH, benchmark + "//button[.='Executar benchmark']"))
            wait.until(conditions.text_to_be_present_in_element(
                status_locator, "Concluído em local: 16 MiB"))
            print("Native Tauri local compute benchmark passed")

        navigate("Guardian")
        security = "//section[h3='Auditoria recente']"
        wait.until(conditions.element_to_be_clickable((
            By.XPATH, security + "//label[starts-with(., 'Ação exata')]/input",
        ))).send_keys("guardian.read")
        wait.until(conditions.element_to_be_clickable((
            By.XPATH, security + "//button[.='Aplicar filtros']",
        ))).click()
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, security + "//p[contains(., 'guardian.read: allow')]",
        )))
        print("Native Tauri Guardian audit passed")

        # The visuals use the real packaged desktop; seed only this disposable
        # browser profile, with inert chat text and no model inference.
        sample_id = str(uuid4())
        browser.execute_script("""
            localStorage.setItem('nexus.chat.conversations.v1', JSON.stringify({
                active: arguments[0], sessions: [{id: arguments[0], title: 'Reações sintéticas',
                    turns: [{id: 1, user: 'Pergunta de teste', assistant: 'Resposta de teste'}],
                    draft: '', scroll: 0, pinned: false, archived: false, updated: Date.now()}]
            }));
        """, sample_id)
        browser.refresh()
        navigate("Retomar conversa")
        user_reaction = (By.CSS_SELECTOR, ".chat-message.user .chat-reaction-select")
        assistant_reaction = (By.CSS_SELECTOR, ".chat-message.assistant .chat-reaction-select")
        wait.until(conditions.visibility_of_element_located(user_reaction))
        wait.until(conditions.visibility_of_element_located(assistant_reaction))
        assert browser.execute_script("""
            const root = document.querySelector('.chat-dock[data-expanded="true"]');
            const selectors = root.querySelectorAll('.chat-message-controls .chat-reaction-select');
            const model = root.querySelector('.chat-model');
            const button = root.querySelector('.conversation-tools button');
            const probe = document.createElement('span');
            probe.style.backgroundColor = 'var(--nx-raised)';
            root.append(probe);
            const expected = getComputedStyle(probe).backgroundColor;
            probe.remove();
            return selectors.length === 2 &&
                [...selectors].every(el => {
                    const h = el.getBoundingClientRect().height;
                    return h >= 24 && h <= 36 && getComputedStyle(el).backgroundColor === expected &&
                        el.parentElement.querySelector('.message-actions') !== null;
                }) && getComputedStyle(model).backgroundColor === expected &&
                getComputedStyle(button).backgroundColor === expected;
        """), "Reaction sizing or purple chat material invalid"
        select_by_keyboard(user_reaction, "👍")
        assert browser.find_element(*assistant_reaction).get_attribute("value") == ""
        wait.until(lambda _: browser.execute_script("""
            const s = JSON.parse(localStorage.getItem('nexus.chat.conversations.v1'));
            return s.sessions.find(x => x.id === arguments[0])?.turns[0]?.reactions?.user === '👍';
        """, sample_id))
        select_by_keyboard(user_reaction, "")
        wait.until(lambda _: browser.execute_script("""
            const s = JSON.parse(localStorage.getItem('nexus.chat.conversations.v1'));
            return !s.sessions.find(x => x.id === arguments[0])?.turns[0]?.reactions?.user;
        """, sample_id))
        print("NATIVE V1.4 COMPACT REACTIONS AND PURPLE CONTROLS: PASS", flush=True)




if __name__ == "__main__":
    main()
