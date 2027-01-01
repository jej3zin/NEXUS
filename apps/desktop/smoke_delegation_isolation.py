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
