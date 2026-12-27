"""Managed native Dot consent UI fixture. Fake catalog only; no inference."""
from contextlib import contextmanager
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from threading import Thread
from urllib.request import ProxyHandler, Request, build_opener

MODEL = "smoke-dot:local"
DIGEST = "c" * 64
IDENTITY = MODEL + "@" + DIGEST
GOAL = "Revisar autorização sintética"
NEW_GOAL = "Outro objetivo sintético"


@contextmanager
def dot_catalog():
    """Fixed loopback port, exclusive bind; never use an existing service."""
    posts = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/api/tags":
                self.send_error(404)
                return
            data = json.dumps({"models":[{"name":MODEL, "digest":DIGEST,
                                         "size":128, "details":{}}]}).encode("ascii")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            posts.append(True)
            self.send_error(403)

        def log_message(self, *_):
            pass

    class Catalog(HTTPServer):
        allow_reuse_address = False

        def get_request(self):
            connection, address = super().get_request()
            connection.settimeout(3)
            return connection, address

    with Catalog(("127.0.0.1", 11434), Handler) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        thread.start()
        try:
            yield posts
        finally:
            server.shutdown()
            thread.join(timeout=5)
            if thread.is_alive():
                raise RuntimeError("Dot catalog failed to stop")


def seed_consent(db, security):
    """Only called after creation of the disposable managed profile."""
    from nexus.agents import AgentTasks
    from nexus.dot_dispatch import PERMISSION_ACTIONS, binding_for
    from nexus.dot_permissions_persistent import issue
    from nexus.guardian import Policy
    from nexus.guardian_storage import open_guardian
    from nexus.model_router import ModelCatalog

    policy = Policy(allowed=frozenset(PERMISSION_ACTIONS) | {"guardian.read","models.configure"})
    guardian = open_guardian(security, policy)
    model = {"name":MODEL,"digest":DIGEST,"tasks":["planning"],"context_tokens":4096,
             "quantization":"fixture","device":"cpu","ram_mib":128,"vram_mib":0,"quality":2,"latency":2}
    ModelCatalog(db).save(guardian, model, [{"name":MODEL,"digest":DIGEST}], 0, True)
    store = AgentTasks(db)
    body = {"agent":"reviewer","provider":"ollama","model":IDENTITY,"skill":None,
            "goal_sha256":sha256(GOAL.encode()).hexdigest(),"agent_revision":0,"model_revision":1,
            "guardian_epoch":guardian.epoch,"review_only":True,"authorization_to_execute":False,
            "queued":False,"inference_executed":False}
    with guardian.authorized_publication(guardian.epoch, PERMISSION_ACTIONS):
        return issue(guardian, store, binding_for(guardian, body, "a"*32))


def smoke(browser, wait, click, navigate, select_by_keyboard, authorization, posts, key, db):
    from selenium.webdriver.common.by import By
    from selenium.webdriver.common.keys import Keys
    from selenium.webdriver.support import expected_conditions as conditions
    import sqlite3
    from contextlib import closing
    opener = build_opener(ProxyHandler({}))

    def read(path):
        with opener.open(Request("http://127.0.0.1:8765/api/v1/"+path,
                                 headers=authorization), timeout=5) as response:
            return json.load(response)

    def count():
        with closing(sqlite3.connect(db.as_uri()+"?mode=ro", uri=True)) as conn:
            return tuple(conn.execute("SELECT count(*) FROM "+table).fetchone()[0]
                         for table in ("agent_dot_bindings","agent_tasks"))

    before = count()
    assert before == (0, 0)
    assert read("agents/dots/permission-capabilities") == {"persistent":True}
    assert [p["id"] for p in read("agents/dots/permissions")] == [key]
    panel = "//section[@aria-label='Catálogo cognitivo unificado']"
    catalog_button = (By.XPATH, panel+"//button[.='Consultar catálogos']")
    catalog_status = (By.XPATH, panel+"//p[@role='status' and starts-with(normalize-space(.),'Consulta pontual:')]")
    catalog_blocked = (By.XPATH, panel+"//p[@role='alert' and contains(.,'Encaminhamento bloqueado até nova consulta válida.')]")
    prepare = (By.XPATH, panel+"//button[.='Preparar encaminhamento']")
    review = (By.XPATH, "//section[@aria-label='Revisão de encaminhamento do Dot']")

    def refresh_catalog():
        # The Guardian may deny reads during SQLite contention. The UI must
        # never reuse the previous catalog; only a new explicit, complete read
        # may re-enable a Dot. No retries of consent or dispatch.
        def settled(driver):
            if not driver.find_element(*catalog_button).is_enabled():
                return False
            ready = any(e.is_displayed() for e in driver.find_elements(*catalog_status))
            blocked = any(e.is_displayed() for e in driver.find_elements(*catalog_blocked))
            assert not (ready and blocked), "Catalog reports conflicting states"
            return "ready" if ready else "blocked" if blocked else False

        for attempt in range(1, 4):
            click(catalog_button)
            outcome = wait.until(settled, message="Catalog did not reach a settled state")
            if outcome == "ready":
                return
            assert not browser.find_elements(*prepare), "Blocked catalog exposed forwarding"
            assert not browser.find_elements(*review), "Blocked catalog exposed a stale review"
            assert count() == before and posts == []
            print(f"NATIVE DOT: catalog denied, forwarding blocked (attempt {attempt}/3)", flush=True)
        raise AssertionError("Catalog remained blocked after three explicit UI consultations")

    navigate("Órbita Operacional")
    refresh_catalog()
    model = (By.XPATH, panel+"//label[starts-with(normalize-space(.),'Modelo exato')]/select")
    wait.until(lambda driver: IDENTITY in
               [option.get_attribute("value") for option in driver.find_elements(By.XPATH, model[1]+"/option")])
    select_by_keyboard(model, IDENTITY)
    select_by_keyboard((By.XPATH, panel+"//label[starts-with(normalize-space(.),'Especialista')]/select"),
                       "reviewer")
    wait.until(conditions.element_to_be_clickable((By.XPATH, panel+"//label[starts-with(normalize-space(.),'Nome')]/input"))).send_keys("Dot visual sintético")
    click((By.XPATH, panel+"//button[.='Salvar Dot']"))
    row = panel+"//li[strong='Dot visual sintético']"
    section = "//section[@aria-label='Revisão de encaminhamento do Dot']"

    def button(label):
        return (By.XPATH, section+"//button[normalize-space(.)='"+label+"']")

    def enter(goal):
        click((By.XPATH, row+"//button[.='Preparar encaminhamento']"))
        field = wait.until(conditions.element_to_be_clickable((By.XPATH, section+"//textarea")))
        field.send_keys(Keys.CONTROL, "a")
        field.send_keys(goal)
        click(button("Pré-validar encaminhamento local"))
        wait.until(conditions.visibility_of_element_located(button("Permitir só nesta tarefa")))

    enter(NEW_GOAL)
    for label in ("Permitir só nesta tarefa","Permitir sempre neste escopo (sessão)",
                  "Permitir sempre neste escopo","Não permitir"):
        assert wait.until(conditions.visibility_of_element_located(button(label))).is_enabled()
    click(button("Não permitir"))
    wait.until(conditions.invisibility_of_element_located(button("Permitir só nesta tarefa")))
    assert count() == before and posts == []
    print("NATIVE DOT: four consent choices visible; denial creates no task or inference", flush=True)
    click(button("Fechar revisão"))
    enter(GOAL)
    wait.until(conditions.visibility_of_element_located(button("Encaminhar com autorização persistente")))
    assert not browser.find_elements(*button("Permitir sempre neste escopo"))
    click(button("Fechar revisão"))

    navigate("Guardian")
    permissions = "//details[summary[normalize-space(.)='Autorizações recorrentes de Dots']]"
    click((By.XPATH, permissions+"/summary"))
    click((By.XPATH, permissions+"//button[.='Consultar autorizações']"))
    wait.until(conditions.text_to_be_present_in_element((By.XPATH, permissions), "Persistente"))
    click((By.XPATH, permissions+"//button[.='Revogar autorização']"))
    wait.until(conditions.alert_is_present()).accept()
    wait.until(conditions.text_to_be_present_in_element((By.XPATH, permissions),
                                                        "Nenhuma autorização ativa na consulta."))
    assert read("agents/dots/permissions") == []
    navigate("Órbita Operacional")
    wait.until(conditions.visibility_of_element_located((By.XPATH, row)))
    refresh_catalog()
    enter(GOAL)
    for label in ("Permitir só nesta tarefa","Permitir sempre neste escopo (sessão)",
                  "Permitir sempre neste escopo","Não permitir"):
        assert wait.until(conditions.visibility_of_element_located(button(label))).is_enabled()
    assert not browser.find_elements(*button("Encaminhar com autorização persistente"))
    assert not browser.find_elements(*button("Encaminhar com autorização da sessão"))
    assert read("agents/dots/permissions") == []
    click(button("Não permitir"))
    wait.until(conditions.invisibility_of_element_located(button("Permitir só nesta tarefa")))
    assert count() == before and posts == []
    print("NATIVE DOT: persistent consent shown after backend reopen; UI revocation verified; zero inference", flush=True)
    print("=== V1.3 NATIVE DOT CONSENT UI PASS (DISPOSABLE MANAGED PROFILE) ===", flush=True)
