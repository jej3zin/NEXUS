"""Run a bounded, explicitly requested benchmark against the local Foundation API.

Usage: python -m nexus.model_router_benchmark cases.json --provider ollama
The dataset is local, never downloaded, and the API token is not printed.
"""
import argparse
import json
from pathlib import Path
from statistics import median
from time import monotonic

import httpx
from nexus.model_router import identity, integer
from nexus.local_credentials import data_root, token_directory, read_token
from nexus.model_router_runtime import unique_object, RESPONSE_CODES


def load_cases(path):
    with Path(path).open("rb") as handle:
        raw = handle.read(262145)
    if len(raw) > 262144:
        raise ValueError("Dataset too large")
    cases = json.loads(raw, object_pairs_hook=unique_object)
    if not isinstance(cases, list) or not 1 <= len(cases) <= 20:
        raise ValueError("Dataset must contain 1–20 cases")
    for item in cases:
        if not isinstance(item, dict) or set(item) != {"prompt", "expected"}:
            raise ValueError("Each case requires prompt and expected")
        if not isinstance(item["prompt"], str) or not 1 <= len(item["prompt"]) <= 16000:
            raise ValueError("Invalid prompt")
        if not isinstance(item["expected"], str) or not 1 <= len(item["expected"]) <= 4000:
            raise ValueError("Invalid expected answer")
    return cases


def token():
    with token_directory(data_root()) as directory:
        return read_token(directory)


def benchmark(c, provider, cases, model, digest, context, output):
    ident = identity(model, digest)
    if provider not in ("ollama","llamacpp","localai"):
        raise ValueError("Invalid provider")
    integer(context,256,1048576)
    integer(output,1,min(1024,context-1))
    if not isinstance(cases,list) or not 1 <= len(cases) <= 20:
        raise ValueError("Invalid benchmark cases")
    rows = []
    for index, case in enumerate(cases, 1):
        started = monotonic()
        with c.stream("POST","/api/v1/model-router/generate", params={"provider": provider}, json={
            "prompt": case["prompt"], "name": model, "digest": digest, "task": "chat",
            "context_tokens": context, "output_tokens": output, "max_attempts": 1,
            "confirmed": True,
        }) as response:
            raw=bytearray()
            for chunk in response.iter_bytes(chunk_size=4096):
                raw.extend(chunk)
                if len(raw)>1048576:
                    raise ValueError("Benchmark response too large")
        if not response.is_success:
            code="unspecified"
            if response.status_code==422:
                try:
                    detail=json.loads(raw,object_pairs_hook=unique_object).get("detail")
                    if isinstance(detail,dict) and isinstance(detail.get("code"),str) and detail["code"] in RESPONSE_CODES:
                        code=detail["code"]
                except (ValueError,AttributeError):
                    pass
            raise RuntimeError(f"Benchmark case {index}: HTTP {response.status_code}, reason={code}")
        result = json.loads(raw,object_pairs_hook=unique_object)
        if result["identity"] != ident or result["provider"] != provider:
            raise ValueError("Unexpected benchmark identity")
        if not isinstance(result.get("text"),str) or type(result.get("elapsed_ms")) not in (int,float) or not 0<=result["elapsed_ms"]<1e9:
            raise ValueError("Invalid benchmark metrics")
        rows.append({"case": index, "exact_match": result["text"].strip() == case["expected"].strip(),
                     "inference_ms": result["elapsed_ms"],
                     "end_to_end_ms": round((monotonic() - started) * 1000, 2),
                     "system_resources": result["system_resources"]})
    return {"provider": provider, "identity": model + "@" + digest.removeprefix("sha256:"),
            "cases": rows, "median_inference_ms": median(row["inference_ms"] for row in rows),
            "exact_match_rate": sum(row["exact_match"] for row in rows) / len(rows),
            "quality_metric": "dataset exact match only", "peak_measured": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset")
    parser.add_argument("--provider", choices=("ollama", "llamacpp", "localai"), default="ollama")
    parser.add_argument("--model", required=True)
    parser.add_argument("--digest", required=True)
    parser.add_argument("--context", type=int, default=2048)
    parser.add_argument("--output", type=int, default=128)
    parser.add_argument("--confirm", action="store_true", required=True)
    args = parser.parse_args()
    if not 256 <= args.context <= 1048576 or not 1 <= args.output <= 1024 or args.output >= args.context:
        parser.error("Invalid token budget")
    cases = load_cases(args.dataset)
    with httpx.Client(base_url="http://127.0.0.1:8765", trust_env=False,
                      follow_redirects=False, timeout=190,
                      headers={"Authorization": "Bearer " + token()}) as client:
        report = benchmark(client, args.provider, cases, args.model, args.digest, args.context, args.output)
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
