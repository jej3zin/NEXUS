"""Individual audit views in the disposable --project-recovery desktop."""
from contextlib import closing
from hashlib import sha256
from uuid import uuid4


def seed(db):
    """Two identical graphs. Real fixed advisories and synthetic Dot results, no provider."""
    from nexus.agents import AgentTasks
    from nexus.dot_dispatch import binding_for
    from nexus.guardian import Policy, RuntimeGuardian
    from nexus.projects import ProjectStore
    from nexus.resources import admit
    from nexus.schema import initialize_schema

    if db.exists() or db.is_symlink():
        raise ValueError("Isolation fixture requires a fresh database")
    initialize_schema(db)
    guardian = RuntimeGuardian(db, Policy(frozenset({
        "projects.read", "projects.propose", "projects.review", "projects.control",
        "projects.run", "agents.read", "agents.run",
    })))
    projects = ProjectStore(db)
    ids = []
    tasks = [dict(key=key, title=key, acceptance="Checked", kind="agent", depends_on=deps,
                  arguments=dict(role=role, goal="Synthetic " + key))
             for key, role, deps in (("plan", "planner", []), ("review", "reviewer", ["plan"]))]
    with closing(AgentTasks(db)) as agents:
        for name in ("Alpha", "Beta"):
            project = projects.create(guardian, "Audit " + name, tasks, {"max_attempts": 4})["id"]
            projects.transition(guardian, project, "approve", True)
            projects.run(guardian, None, project, "plan", True, admit, agents)
            projects.finish(guardian, project, "plan", "Synthetic acceptance", True)
            proposal = projects.get(guardian, project)["coordination"]["tasks"][1]["dot_handoff"]
            goal = proposal["goal"]
            review = uuid4().hex
            binding = binding_for(guardian, dict(agent="reviewer", provider="ollama", skill=None,
                model="local:test@" + "a" * 64, goal_sha256=sha256(goal.encode()).hexdigest(),
                agent_revision=0, model_revision=1, guardian_epoch=guardian.epoch),
                review, project_ref=proposal["project_ref"])
            execution = agents.submit_dot("reviewer", goal, binding)["id"]
            started = agents.transition(execution, "queued", "running", dot_review=review)
            finished = agents.transition(execution, "running", "completed",
                                         "Synthetic review " + name, dot_review=review)
            assert started and finished
            projects.run(guardian, None, project, "review", True, admit, agents)
            projects.finish(guardian, project, "review", "Synthetic acceptance", True)
            ids.append(project)
    return ids


def verify(browser, wait, click, navigate, select_by_keyboard, ids, request):
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support import expected_conditions as conditions

    def snapshots():
        return [request("/" + project + "/delegations") for project in ids]

    reports = snapshots()
    formal = [next(t for t in r["formal"] if t["task_key"] == "review") for r in reports]
    dots = [r["advisory"][0] for r in reports]
    receipts = {t["receipt_sha256"] for r in reports for t in r["formal"] + r["advisory"]}
    assert len(receipts) == 6 and None not in receipts
    navigate("Órbita Operacional")
    synergy = "//section[@class='agent-synergy']"
    tasks = "//section[h2='Tarefas do especialista']"
    audit = "//section[@aria-label='Auditoria de delegações']"

    def check(panel, index, row):
        root = panel + audit
        consult = (By.XPATH, root + "//button[.='Consultar delegações']")
        wait.until(conditions.element_to_be_clickable(consult))
        assert not browser.find_elements(By.XPATH, root + "//code")
        click(consult)
        # Include collapsed details. A foreign receipt must not survive in the DOM.
        wait.until(conditions.presence_of_element_located((
            By.XPATH, root + "//code[.='" + row["receipt_sha256"] + "']")))
        codes = {item.get_property("textContent") for item in browser.find_elements(By.XPATH, root + "//code")}
        assert codes & receipts == {row["receipt_sha256"]}
        assert codes & set(ids) == {ids[index]}
        executions = {d["execution_id"] for d in dots}
        assert codes & executions == ({row["execution_id"]} if "execution_id" in row else set())
        assert not browser.find_elements(By.XPATH, root + "//section[@aria-label='Saldo das consultas de Dots']")

    for i in (0, 1, 0):
        name = ("Alpha", "Beta")[i]
        click((By.XPATH, synergy + "//button[.='Audit " + name + " · review']"))
        check(synergy, i, formal[i])
    click((By.XPATH, synergy + "//button[.='Audit Alpha · review']"))
    wait.until(conditions.invisibility_of_element_located((By.XPATH, synergy + audit)))
    print("NATIVE INDIVIDUAL HANDOFF ISOLATION: PASS", flush=True)

    selector = (By.XPATH, tasks + "//label[starts-with(normalize-space(.),'Agente')]/select")
    select_by_keyboard(selector, "reviewer")
    for i in (1, 0, 1):
        click((By.XPATH, tasks + "//ol[@class='task-list']//button[contains(.,'" + ids[i] + "')]"))
        check(tasks, i, dots[i])
    select_by_keyboard(selector, "planner")
    wait.until(conditions.invisibility_of_element_located((By.XPATH, tasks + audit)))
    select_by_keyboard(selector, "reviewer")
    wait.until(conditions.presence_of_element_located((By.XPATH, tasks + "//ol[@class='task-list']//button")))
    assert not browser.find_elements(By.XPATH, tasks + audit)
    assert snapshots() == reports
    print("NATIVE INDIVIDUAL DOT ISOLATION: PASS", flush=True)


def expire_first_event(db, dot):
    """Advance the real 2,000-event trigger only in the disposable smoke profile."""
    import sqlite3

    with closing(sqlite3.connect(db.as_uri() + "?mode=rw", uri=True)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT result FROM agent_tasks WHERE id=?", (dot["execution_id"],)).fetchone()
        if row != ("Synthetic review Alpha",):
            raise ValueError("Expected the synthetic Alpha execution")
        first = dot["events"][0]["id"]
        latest = conn.execute("SELECT max(id) FROM agent_execution_events").fetchone()[0]
        count = 2000 - (latest - first)
        if not 1 <= count <= 2000:
            raise ValueError("Unexpected retention boundary")
        # Inert terminal tasks of a different specialist leave the reviewer's
        # history and both project ledgers intact. No execution or provider.
        conn.executemany("""INSERT INTO agent_tasks(id,agent,goal,state,result,created_at)
                            VALUES (?,'archivist','Synthetic retention','cancelled',NULL,
                                    strftime('%Y-%m-%dT%H:%M:%f+00:00','now'))""",
                         ((str(uuid4()),) for _ in range(count)))
        assert conn.execute("SELECT min(id),count(*) FROM agent_execution_events").fetchone() == (first+1, 2000)


def verify_retention(browser, wait, click, db, ids, request):
    import sqlite3

    from selenium.webdriver.common.by import By
    from selenium.webdriver.support import expected_conditions as conditions

    def reports():
        return [request("/" + project + "/delegations") for project in ids]

    before, other = reports()
    # Open the same project's formal handoff alongside its Dot. Evicting the
    # first Dot event must not clear the unrelated valid receipt in Sinergia.
    synergy = "//section[@class='agent-synergy']"
    panel = synergy + "//section[@aria-label='Auditoria de delegações']"
    transfer = next(t for t in before["formal"] if t["task_key"] == "review")
    formal_code = (By.XPATH, panel + "//code[.='" + transfer["receipt_sha256"] + "']")
    click((By.XPATH, synergy + "//button[.='Audit Alpha · review']"))
    click((By.XPATH, panel + "//button[.='Consultar delegações']"))
    wait.until(conditions.presence_of_element_located(formal_code))
    label = (By.XPATH, panel + "//p[@aria-live='polite']")
    dot, = before["advisory"]
    root = "//section[h2='Tarefas do especialista']"
    audit = root + "//section[@aria-label='Auditoria de delegações']"
    consult = (By.XPATH, audit + "//button[.='Consultar delegações']")
    click((By.XPATH, root + "//ol[@class='task-list']//button[contains(.,'" + ids[0] + "')]"))
    click(consult)
    receipt = (By.XPATH, audit + "//code[.='" + dot["receipt_sha256"] + "']")
    wait.until(conditions.presence_of_element_located(receipt))

    # A manual failure in the Dot must also clear the project's formal view.
    with closing(sqlite3.connect(db.as_uri() + "?mode=rw", uri=True)) as conn:
        conn.execute("BEGIN EXCLUSIVE")
        try:
            click((By.XPATH, audit + "//button[.='Atualizar auditoria']"))
            for view in (audit, panel):
                wait.until(conditions.text_to_be_present_in_element(
                    (By.XPATH, view), "Auditoria temporariamente indisponível"))
                assert not browser.find_elements(By.XPATH, view + "//code | " + view + "//summary")
                assert "Consulta local" not in browser.find_element(By.XPATH, view).text
        finally:
            conn.rollback()
    click((By.XPATH, panel + "//button[.='Tentar novamente']"))
    wait.until(conditions.presence_of_element_located(formal_code))
    assert not browser.find_elements(*receipt)
    click((By.XPATH, audit + "//button[.='Tentar novamente']"))
    wait.until(conditions.presence_of_element_located(receipt))
    observed = browser.find_element(*label).text
    assert "Consulta local" in observed
    print("NATIVE PROJECT AUDIT RETRY: PASS", flush=True)

    expire_first_event(db, dot)
    # No manual refresh. The previous digest must disappear even from closed details.
    wait.until(conditions.text_to_be_present_in_element((By.XPATH, audit), "As evidências mudaram"))
    assert not browser.find_elements(By.XPATH, audit + "//code")
    after, still_valid = reports()
    assert still_valid == other
    assert after["checkpoint"] == before["checkpoint"]
    assert after["advisory_budget"] == before["advisory_budget"]
    assert after["formal"] == before["formal"]
    remaining, = after["advisory"]
    assert remaining == dict(dot, events=dot["events"][1:], trace_complete=False, receipt_sha256=None)
    click(consult)
    wait.until(conditions.text_to_be_present_in_element((By.XPATH, audit), "Histórico incompleto"))
    assert not browser.find_elements(*receipt)
    print("NATIVE OPEN DOT RECEIPT RETENTION: PASS", flush=True)
    wait.until(lambda driver: driver.find_element(*label).text != observed)
    assert "Consulta local" in browser.find_element(*label).text
    assert browser.find_elements(*formal_code)
    assert not browser.find_elements(By.XPATH, panel + "//code[.='" + dot["receipt_sha256"] + "']")
    print("NATIVE CONCURRENT AUDIT ISOLATION: PASS", flush=True)
