"""Explicit real-model acceptance check for a clean, pinned NEXUS worktree.

Uses the real Foundation ASGI app, Guardian, SQLite and configured loopback
providers. The database and API token are temporary. No model installation,
network discovery, project execution, or permission changes are performed.
"""
import argparse
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import tempfile
from time import monotonic
import traceback
from unittest.mock import patch


def checked_head(root, expected):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()
    head = git("rev-parse", "HEAD")
    if head != expected or git("status", "--porcelain", "--untracked-files=no"):
        raise RuntimeError("Expected clean pinned commit; found " + head)
    return head


def require_benchmark_quality(report):
    if type(report.get("exact_match_rate")) not in (int,float) or report["exact_match_rate"]!=1:
        raise ValueError("Benchmark transport completed but exact-match quality gate failed")


def run(args):
    from nexus.inference_reservation import host_diagnostic_inference
    with host_diagnostic_inference():
        return _run_admitted(args)


def _run_admitted(args):
    root = Path(__file__).resolve().parents[3]
    head = checked_head(root, args.expected_commit)
    print("COMMIT:", head, flush=True)
    print("PROVIDER:", args.provider, flush=True)
    print("Isolated temporary Foundation profile; actual provider device/context and network isolation not attested.", flush=True)
    results = {}
    with tempfile.TemporaryDirectory(prefix="nexus-router-live-") as directory:
        # Restore XDG_DATA_HOME even if importing or starting the app fails.
        with patch.dict(os.environ, {"XDG_DATA_HOME": directory}):
            from fastapi.testclient import TestClient
            from nexus.main import app
            from nexus import agent_planning, agents_api, projects_api
            from nexus.model_router_benchmark import benchmark
            from nexus.model_router import identity

            if args.provider != "ollama":
                from nexus.model_compatible import read_manifest
                port, models = read_manifest(args.manifest_dir, args.provider)
                target = Path(directory) / "nexus/foundation"
                target.mkdir(parents=True, mode=0o700)
                path = target / ("model-" + args.provider + "-identities.json")
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "w") as stream:
                    json.dump({"port": port, "models": models}, stream)

            def debug(fn):
                async def wrapped(*a, **kw):
                    try:
                        return await fn(*a, **kw)
                    except Exception:
                        traceback.print_exc()
                        raise
                return wrapped

            calls = []
            original_dispatch = agent_planning.dispatch

            def observed_dispatch(name, *a, **kw):
                result = original_dispatch(name, *a, **kw)
                calls.append(name)
                return result

            with patch.object(agents_api, "execute", debug(agents_api.execute)), \
                 patch.object(projects_api, "preview", debug(projects_api.preview)), \
                 patch.object(agent_planning, "dispatch", observed_dispatch), \
                 TestClient(app, base_url="http://127.0.0.1") as c:
                c.headers["Authorization"] = "Bearer " + app.state.token

                def post(path, body, *, routed=False):
                    response = c.post(path, json=body, params={"provider": args.provider} if routed else None)
                    response.raise_for_status()
                    return response.json()

                def check(label, fn):
                    print("\n===", label, "===", flush=True)
                    started = monotonic()
                    try:
                        value = fn()
                        print(json.dumps(value, ensure_ascii=False, indent=2),flush=True)
                        if label=="benchmark":
                            require_benchmark_quality(value)
                        results[label] = "PASS"
                    except Exception:
                        traceback.print_exc()
                        results[label] = "FAIL"
                    print("ELAPSED_SECONDS:", round(monotonic() - started, 3), flush=True)

                def save(name, digest, tasks, context, ram, quant):
                    return post("/api/v1/model-router/profiles", {
                        "profile": {"name": name, "digest": digest, "tasks": tasks,
                            "context_tokens": context, "quantization": quant, "device": "cpu",
                            "ram_mib": ram, "vram_mib": 0, "quality": 3, "latency": 3},
                        "expected_revision": 0, "confirmed": True}, routed=True)

                expected = identity(args.model, args.digest)
                def setup():
                    catalog = c.get("/api/v1/model-router/catalog", params={"provider": args.provider})
                    catalog.raise_for_status()
                    installed = {identity(x["name"], x["digest"]) for x in catalog.json()["installed"]}
                    required = {expected}
                    if not args.planning_only:
                        required.add(identity(args.embed_model, args.embed_digest))
                    if not required <= installed:
                        raise ValueError("Reviewed model identity absent from provider catalog")
                    profiles = [save(args.model, args.digest, ["chat", "planning"], 4096,
                                     args.ram_mib, args.quantization)]
                    if not args.planning_only:
                        profiles.append(save(args.embed_model, args.embed_digest, ["embedding"],
                                             args.embed_context, args.embed_ram_mib, args.embed_quantization))
                    return profiles

                check("profiles", setup)
                if results["profiles"] != "PASS":
                    checked_head(root, head)
                    return results

                content = "NEXUS funciona offline por padrão."
                memory = post("/api/v1/memories", {"content": content})
                def selection():
                    result = post("/api/v1/model-router/preview", {
                        "task": "planning", "context_tokens": 4096,
                        "preference": "balanced"}, routed=True)
                    if not result.get("selected") or result["selected"]["identity"] != expected:
                        raise ValueError("Expected reviewed planning identity not admitted")
                    return result

                check("selection", selection)

                def agent():
                    task = post("/api/v1/agents/tasks", {"agent": "planner",
                        "goal": "Use memory_search para consultar NEXUS. Depois proponha um plano curto de testes locais."})
                    result = post("/api/v1/agents/tasks/" + task["id"] + "/plan",
                                  {"model": None, "provider": args.provider, "confirmed": True})
                    if result.get("state") != "completed" or not str(result.get("result") or "").strip():
                        raise ValueError("Agent did not complete")
                    if "memory_search" not in calls or len(calls) > 3:
                        raise ValueError("Expected real memory_search within tool budget; observed " + repr(calls))
                    return {"task": result, "dispatched_tools": calls}

                def planner():
                    before = c.get("/api/v1/projects")
                    before.raise_for_status()
                    result = post("/api/v1/projects/preview", {"objective":
                        "Criar um plano simples para revisar a documentação local.",
                        "model": None, "provider": args.provider, "confirmed": True})
                    after = c.get("/api/v1/projects")
                    after.raise_for_status()
                    if not result.get("tasks") or not isinstance(result.get("plan"), dict) or before.json() != after.json():
                        raise ValueError("Invalid preview or unexpected project persistence")
                    return result

                check("agent", agent)
                check("planner", planner)

                if not args.planning_only:
                    def chat():
                        response = c.post("/api/v1/chat", json={
                            "model": args.model, "message": "Quanto é 2 + 2?",
                            "routing": {"provider": args.provider, "digest": args.digest,
                                "task": "chat", "context_tokens": 4096, "preference": "balanced"}})
                        response.raise_for_status()
                        chunks = [json.loads(line) for line in response.text.splitlines() if line]
                        answer = "".join(x.get("content", "") for x in chunks)
                        if not chunks or chunks[-1].get("done") is not True or any(x.get("error") for x in chunks) or not answer.strip():
                            raise ValueError("Incomplete chat response")
                        return {"answer": answer}

                    def embeddings():
                        result = post("/api/v1/model-router/embed", {"name": args.embed_model,
                            "digest": args.embed_digest, "text": content,
                            "context_tokens": args.embed_context, "expected_dimensions": args.dimensions,
                            "confirmed": True}, routed=True)
                        if len(result.get("embedding", [])) != args.dimensions:
                            raise ValueError("Unexpected embedding dimension")
                        return {k: v for k, v in result.items() if k != "embedding"}

                    def memory_index():
                        opts = {"model": args.embed_model, "digest": args.embed_digest,
                            "provider": args.provider, "context_tokens": args.embed_context, "confirmed": True}
                        index = post("/api/v1/advanced-memory/index/rebuild", opts)
                        search = post("/api/v1/advanced-memory/hybrid", {**opts, "query": content, "limit": 10})
                        if index.get("indexed") != 1 or index.get("space") != search.get("space") or not any(
                            x["id"] == memory["id"] and x.get("semantic_similarity") is not None for x in search["items"]):
                            raise ValueError("Memory retrieval or identity mismatch")
                        return {"index": index, "search": search}

                    def measure():
                        cases = [{"prompt": "Responda somente com o número: 2+2.", "expected": "4"},
                                 {"prompt": "Responda somente com o número: 10*5.", "expected": "50"},
                                 {"prompt": "Responda somente com a palavra NEXUS.", "expected": "NEXUS"}]
                        print("BENCHMARK_OUTPUT_BUDGET:",args.benchmark_output,flush=True)
                        report=benchmark(c, args.provider, cases, args.model, args.digest, 4096, args.benchmark_output)
                        # Report transport metrics even when exact-match quality fails the gate.
                        return report

                    def security():
                        body = {"name": args.model, "digest": args.digest, "prompt": "Teste de segurança",
                                "context_tokens": 4096, "output_tokens": 32, "confirmed": False}
                        endpoint = "/api/v1/model-router/generate"
                        params = {"provider": args.provider}
                        first = c.post(endpoint, json=body, params=params)
                        wrong = "0"*64 if args.digest.removeprefix("sha256:") != "0"*64 else "1"*64
                        second = c.post(endpoint, json={**body, "confirmed": True, "digest": wrong}, params=params)
                        if first.status_code != 403 or second.status_code != 503:
                            raise ValueError("Confirmation or identity rejection failed")
                        return {"confirmation_required": first.status_code, "invalid_digest_rejected": second.status_code}

                    for label, fn in (("chat", chat), ("embedding", embeddings), ("memory", memory_index),
                                      ("benchmark", measure), ("security", security)):
                        check(label, fn)
    checked_head(root, head)
    return results


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--expected-commit", required=True)
    p.add_argument("--provider", choices=("ollama", "llamacpp", "localai"), default="ollama")
    p.add_argument("--manifest-dir", type=Path)
    p.add_argument("--model", required=True)
    p.add_argument("--digest", required=True)
    p.add_argument("--ram-mib", type=int, required=True, help="Reviewed RAM admission estimate; does not force CPU execution")
    p.add_argument("--quantization", required=True)
    p.add_argument("--embed-model")
    p.add_argument("--embed-digest")
    p.add_argument("--embed-ram-mib", type=int, default=1024)
    p.add_argument("--embed-context", type=int, default=2048)
    p.add_argument("--embed-quantization", default="F16")
    p.add_argument("--dimensions", type=int, default=768)
    p.add_argument("--planning-only", action="store_true")
    p.add_argument("--benchmark-output",type=int,default=128,help="Explicit per-case output budget; default preserves baseline")
    p.add_argument("--confirm", action="store_true", required=True)
    args = p.parse_args()
    if not re.fullmatch(r"[0-9a-f]{40}", args.expected_commit):
        p.error("Full expected commit SHA required")
    if args.provider != "ollama" and args.manifest_dir is None:
        p.error("Alternate provider requires reviewed private manifest directory")
    from nexus.model_router import identity, integer
    try:
        identity(args.model,args.digest)
        integer(args.ram_mib,128,1048576)
        integer(args.benchmark_output,1,1024)
        if not args.planning_only:
            identity(args.embed_model,args.embed_digest)
            integer(args.embed_context,256,1048576)
            integer(args.embed_ram_mib,128,1048576)
            integer(args.dimensions,1,2048)
    except ValueError as error:
        p.error(str(error))
    if not args.planning_only and (not args.embed_model or not args.embed_digest or args.embed_model == args.model):
        p.error("Full validation requires a distinct reviewed embedding model and digest")
    logger=logging.getLogger("nexus.ollama_metrics")
    previous_level=logger.level
    handler=logging.StreamHandler()
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    try:
        results = run(args)
    finally:
        logger.removeHandler(handler)
        logger.setLevel(previous_level)
    print("\n=== FINAL ===")
    print(json.dumps(results, indent=2))
    required = {"profiles", "selection", "agent", "planner"}
    if not args.planning_only:
        required |= {"chat", "embedding", "memory", "benchmark", "security"}
    raise SystemExit(0 if set(results) == required and all(v == "PASS" for v in results.values()) else 1)


if __name__ == "__main__":
    main()
