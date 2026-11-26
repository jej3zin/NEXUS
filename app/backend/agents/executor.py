
import json
import sqlite3
import uuid
import time

from pathlib import Path
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field


router = APIRouter(prefix="/agents/executor", tags=["Executor"])

ROOT = Path(__file__).resolve().parents[3]
DB_PATH = ROOT / "data" / "database" / "nexus.db"

ALLOWED_ROOTS = {
    "vault": ROOT / "vault",
    "exports": ROOT / "exports"
}

MAX_READ_SIZE = 1_000_000
MAX_WRITE_SIZE = 100_000


def connect_db():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    return db


def now():
    return datetime.now(timezone.utc).isoformat()


def init_executor_db():
    with connect_db() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS execution_actions 
            (
            
                id TEXT PRIMARY KEY,
                task_id TEXT NOT NULL,
                tool TEXT NOT NULL,
                arguments TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending_approval',
                result TEXT,
                error TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)

        columns = {
            row["name"]
            for row in db.execute(
                "PRAGMA table_info(execution_actions)"
            ).fetchall()
        }

        if "duration_seconds" not in columns:
            db.execute("""
                ALTER TABLE execution_actions
                ADD COLUMN duration_seconds REAL
            """)


init_executor_db()


class ActionCreate(BaseModel):
    task_id: str
    tool: str
    arguments: dict = Field(default_factory=dict)

class TaskActionProposal(BaseModel):
    # Se omitido, usa a ferramenta recomendada pelo Planner.
    tool: str | None = None
    arguments: dict = Field(default_factory=dict)

class ActionDecision(BaseModel):
    decision: str


def resolve_safe_path(area: str, relative_path: str):
    if area not in ALLOWED_ROOTS:
        raise ValueError("Diretório não autorizado.")

    if not isinstance(relative_path, str) or not relative_path.strip():
        raise ValueError("Caminho inválido.")

    base = ALLOWED_ROOTS[area].resolve()
    target = (base / relative_path).resolve()

    if not target.is_relative_to(base):
        raise ValueError("Acesso fora do diretório permitido.")

    return target


def execute_tool(tool: str, arguments: dict):
    area = arguments.get("area")
    relative_path = arguments.get("path")

    if tool == "list_directory":
        target = resolve_safe_path(area, relative_path or ".")

        if not target.is_dir():
            raise ValueError("O caminho não é um diretório.")

        entries = sorted(target.iterdir(), key=lambda item: item.name)

        return {
            "entries": [
                {
                    "name": item.name,
                    "type": "directory" if item.is_dir() else "file"
                }
                for item in entries[:200]
            ],
            "truncated": len(entries) > 200
        }

    if tool == "read_file":
        target = resolve_safe_path(area, relative_path)

        if not target.is_file():
            raise ValueError("Arquivo não encontrado.")

        if target.stat().st_size > MAX_READ_SIZE:
            raise ValueError("Arquivo excede o limite de leitura.")

        return {
            "path": relative_path,
            "content": target.read_text(encoding="utf-8")
        }

    if tool == "create_file":
        target = resolve_safe_path(area, relative_path)
        content = arguments.get("content")

        if not isinstance(content, str):
            raise ValueError("O conteúdo precisa ser texto.")

        if len(content.encode("utf-8")) > MAX_WRITE_SIZE:
            raise ValueError("Conteúdo excede o limite permitido.")

        if target.exists():
            raise ValueError(
                "O arquivo já existe. Sobrescrita não permitida."
            )

        if not target.parent.is_dir():
            raise ValueError("A pasta de destino não existe.")

        # Modo exclusivo: não sobrescreve arquivos existentes.
        with target.open("x", encoding="utf-8") as file:
            file.write(content)

        return {
            "path": relative_path,
            "created": True
        }

    raise ValueError("Ferramenta não autorizada.")

@router.get("/tools")
def list_tools():
    return {
        "tools": [
            {
                "name": "list_directory",
                "description": "Lista arquivos e pastas autorizados."
            },
            {
                "name": "read_file",
                "description": "Lê um arquivo autorizado."
            },
            {
                "name": "create_file",
                "description": "Cria um arquivo novo sem sobrescrever."
            }
        ],
        "allowed_areas": list(ALLOWED_ROOTS.keys()),
        "shell_access": False
    }


@router.post("/actions", status_code=201)
def propose_action(action: ActionCreate):
    if action.tool not in (
        "list_directory",
        "read_file",
        "create_file"
    ):
        raise HTTPException(
            status_code=400,
            detail="Ferramenta não autorizada."
        )

    with connect_db() as db:
        task = db.execute("""
            SELECT tasks.id, plans.status AS plan_status
            FROM tasks
            JOIN plans ON plans.id = tasks.plan_id
            WHERE tasks.id = ?
        """, (action.task_id,)).fetchone()

    if task is None:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada.")

    if task["plan_status"] != "active":
        raise HTTPException(
            status_code=409,
            detail="O plano precisa estar ativo."
        )

    # Validar o caminho antes de guardar a proposta.
    try:
        if action.tool == "list_directory":
            resolve_safe_path(
                action.arguments.get("area"),
                action.arguments.get("path", ".")
            )
        else:
            resolve_safe_path(
                action.arguments.get("area"),
                action.arguments.get("path")
            )

        if action.tool == "create_file":
            content = action.arguments.get("content")
            if not isinstance(content, str):
                raise ValueError("Conteúdo inválido.")
            if len(content.encode("utf-8")) > MAX_WRITE_SIZE:
                raise ValueError("Conteúdo excede o limite.")

    except (ValueError, TypeError) as error:
        raise HTTPException(status_code=400, detail=str(error))

    action_id = str(uuid.uuid4())
    timestamp = now()

    with connect_db() as db:
        db.execute("""
            INSERT INTO execution_actions
            (id, task_id, tool, arguments, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, 'pending_approval', ?, ?)
        """, (
            action_id,
            action.task_id,
            action.tool,
            json.dumps(action.arguments),
            timestamp,
            timestamp
        ))

    return {
        "action_id": action_id,
        "status": "pending_approval",
        "message": "Ação registrada. Aprovação necessária."
    }

@router.post("/tasks/{task_id}/propose", status_code=201)
def propose_task_action(
    task_id: str,
    proposal: TaskActionProposal
):
    with connect_db() as db:
        task = db.execute("""
            SELECT
                tasks.id,
                tasks.status AS task_status,
                tasks.recommended_tool,
                plans.status AS plan_status
            FROM tasks
            JOIN plans ON plans.id = tasks.plan_id
            WHERE tasks.id = ?
        """, (task_id,)).fetchone()

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="Tarefa não encontrada."
        )

    if task["plan_status"] != "active":
        raise HTTPException(
            status_code=409,
            detail="O plano precisa estar ativo."
        )

    if task["task_status"] != "in_progress":
        raise HTTPException(
            status_code=409,
            detail="A tarefa precisa estar em andamento."
        )

    selected_tool = proposal.tool or task["recommended_tool"]

    if not selected_tool:
        raise HTTPException(
            status_code=409,
            detail=(
                "A tarefa não possui ferramenta recomendada. "
                "Informe uma ferramenta manualmente."
            )
        )

    return propose_action(
        ActionCreate(
            task_id=task_id,
            tool=selected_tool,
            arguments=proposal.arguments
        )
    )

@router.get("/actions")
def list_actions():
    with connect_db() as db:
        rows = db.execute("""
            SELECT * FROM execution_actions
            ORDER BY created_at DESC
            LIMIT 100
        """).fetchall()

    return [dict(row) for row in rows]



@router.post("/actions/{action_id}/approve")
def approve_action(action_id: str):
    with connect_db() as db:
        action = db.execute("""
            SELECT * FROM execution_actions WHERE id = ?
        """, (action_id,)).fetchone()

        if action is None:
            raise HTTPException(
                status_code=404,
                detail="Ação não encontrada."
            )

        if action["status"] != "pending_approval":
            raise HTTPException(
                status_code=409,
                detail="Ação já revisada ou executada."
            )

        task = db.execute("""
            SELECT tasks.id, plans.status AS plan_status
            FROM tasks
            JOIN plans ON plans.id = tasks.plan_id
            WHERE tasks.id = ?
        """, (action["task_id"],)).fetchone()

        if task is None or task["plan_status"] != "active":
            raise HTTPException(
                status_code=409,
                detail="A tarefa não pertence a um plano ativo."
            )

        cursor = db.execute("""
            UPDATE execution_actions
            SET status = 'executing', updated_at = ?
            WHERE id = ? AND status = 'pending_approval'
        """, (now(), action_id))

        if cursor.rowcount != 1:
            raise HTTPException(
                status_code=409,
                detail="Esta ação já está sendo processada."
            )

    started_at = time.perf_counter()

    try:
        result = execute_tool(
            action["tool"],
            json.loads(action["arguments"])
        )

        duration = round(
            time.perf_counter() - started_at, 4
        )

        with connect_db() as db:
            db.execute("""
                UPDATE execution_actions
                SET status = 'executed',
                    result = ?,
                    duration_seconds = ?,
                    updated_at = ?
                WHERE id = ?
            """, (
                json.dumps(result, ensure_ascii=False),
                duration,
                now(),
                action_id
            ))

        return {
            "action_id": action_id,
            "status": "executed",
            "duration_seconds": duration,
            "result": result
        }

    except Exception as error:
        duration = round(
            time.perf_counter() - started_at, 4
        )

        with connect_db() as db:
            db.execute("""
                UPDATE execution_actions
                SET status = 'failed',
                    error = ?,
                    duration_seconds = ?,
                    updated_at = ?
                WHERE id = ?
            """, (
                str(error),
                duration,
                now(),
                action_id
            ))

        raise HTTPException(status_code=400, detail=str(error))


@router.post("/actions/{action_id}/reject")
def reject_action(action_id: str):
    with connect_db() as db:
        action = db.execute("""
            SELECT status FROM execution_actions WHERE id = ?
        """, (action_id,)).fetchone()

        if action is None:
            raise HTTPException(status_code=404, detail="Ação não encontrada.")

        if action["status"] != "pending_approval":
            raise HTTPException(
                status_code=409,
                detail="Ação já revisada ou executada."
            )

        db.execute("""
            UPDATE execution_actions
            SET status = 'rejected', updated_at = ?
            WHERE id = ?
        """, (now(), action_id))

    return {
        "action_id": action_id,
        "status": "rejected"
    }


@router.get("/tasks")
def list_executable_tasks():
    with connect_db() as db:
        rows = db.execute("""
            SELECT
                tasks.id,
                tasks.plan_id,
                tasks.title,
                tasks.description,
                tasks.priority,
                tasks.status,
                tasks.recommended_tool,
                tasks.tool_recommendation_reason,
                tasks.tool_recommendation_score,
                tasks.tool_recommendation_samples
            FROM tasks
            JOIN plans ON plans.id = tasks.plan_id
            WHERE plans.status = 'active'
              AND tasks.status IN ('pending', 'in_progress')
            ORDER BY tasks.position
        """).fetchall()

    return [dict(row) for row in rows]