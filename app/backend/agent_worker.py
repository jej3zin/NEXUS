"""Background worker for explicitly allowlisted agent task handlers."""
import json
import logging
import threading

from agent_lifecycle import claim_next_task, heartbeat, update_task_status
from shared_intelligence import record_event

logger = logging.getLogger("nexus.worker")
POLL_SECONDS = 3
_stop = threading.Event()
_thread = None


def _connect_db():
    import main
    return main.connect_db()


def _run_archivist_analysis(task):
    from agents.archivist import run_archivist
    from intelligence_engine import analyze_memories
    from retrieval_engine import hybrid_search

    return run_archivist(
        connect_db=_connect_db,
        hybrid_search=hybrid_search,
        analyze_memories=analyze_memories,
        limit=5,
    )


HANDLERS = {
    ("archivist", "archivist_analysis"): _run_archivist_analysis,
}


def run_once():
    """Claim and execute at most one task; useful for deterministic tests."""
    for (agent_id, task_type), handler in HANDLERS.items():
        task = claim_next_task(agent_id, task_type)
        if task is None:
            continue
        task_id = task["id"]
        record_event(agent_id, "started", f"Executando: {task['title']}", task_id)
        try:
            result = handler(task)
            heartbeat(task_id)
            serialized = json.dumps(result, ensure_ascii=False, default=str)[:8000]
            update_task_status(task_id, "completed", result=serialized)
            record_event(agent_id, "completed", f"Tarefa concluída: {task['title']}", task_id)
        except Exception as error:
            update_task_status(task_id, "failed", error=str(error)[:2000])
            record_event(agent_id, "failed", f"Falha na tarefa: {task['title']}", task_id,
                         {"error": str(error)[:500]})
            logger.exception("Agent task failed: %s", task_id)
        return task_id
    return None


def _loop():
    while not _stop.is_set():
        try:
            run_once()
        except Exception:
            logger.exception("Worker loop error")
        _stop.wait(POLL_SECONDS)


def start_worker():
    global _thread
    if _thread and _thread.is_alive():
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="nexus-agent-worker", daemon=True)
    _thread.start()


def stop_worker():
    _stop.set()
