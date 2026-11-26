import uuid
import json
from pathlib import Path
from urllib.request import Request, urlopen

import lancedb

ROOT = Path(__file__).resolve().parents[2]
VECTOR_PATH = ROOT / "data" / "vectors"
VECTOR_PATH.mkdir(parents=True, exist_ok=True)

MODEL = "nomic-embed-text"
TABLE_NAME = "memory_vectors"


def generate_embedding(text: str, purpose: str = "document") -> list[float]:
    prefix = "search_query: " if purpose == "query" else "search_document: "

    payload = json.dumps({
        "model": MODEL,
        "input": prefix + text
    }).encode("utf-8")

    request = Request(
        "http://127.0.0.1:11434/api/embed",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    with urlopen(request, timeout=60) as response:
        result = json.loads(response.read().decode("utf-8"))

    return result["embeddings"][0]


def index_memory(memory: dict):
    db = lancedb.connect(str(VECTOR_PATH))
    vector = generate_embedding(memory["content"])

    record = {
        "id": memory["id"],
        "content": memory["content"],
        "type": memory["type"],
        "project": memory.get("project") or "",
        "vector": vector
    }

    if TABLE_NAME in db.table_names():
        table = db.open_table(TABLE_NAME)

        # Evita duplicar uma memória ao reindexá-la
        table.delete(f"id = '{memory['id']}'")
        table.add([record])
    else:
        db.create_table(TABLE_NAME, data=[record])

    return True


def semantic_search(query: str, limit: int = 10):
    db = lancedb.connect(str(VECTOR_PATH))

    if TABLE_NAME not in db.table_names():
        return []

    vector = generate_embedding(query, purpose="query")

    results = (
        db.open_table(TABLE_NAME)
        .search(vector)
        .limit(limit)
        .to_list()
    )

    return [
        {
            "id": item["id"],
            "content": item["content"],
            "type": item["type"],
            "project": item["project"],
            "distance": float(item["_distance"])
        }
        for item in results
    ]

def remove_memory_vector(memory_id: str):
    memory_id = str(uuid.UUID(memory_id))

    db = lancedb.connect(str(VECTOR_PATH))

    if TABLE_NAME not in db.table_names():
        return False

    table = db.open_table(TABLE_NAME)
    table.delete(f"id = '{memory_id}'")

    return True

