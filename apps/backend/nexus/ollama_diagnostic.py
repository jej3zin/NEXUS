"""Opt-in, synthetic-only loopback diagnosis. Never dispatch tools or use user memory."""
import argparse
import asyncio
import json
import re
from pathlib import Path
from time import monotonic

import httpx

from nexus.intelligence import client, local_model_info
from nexus.model_providers import OllamaCatalog
from nexus.model_router import identity
from nexus.model_router_runtime import unique_object
from nexus.model_router_live_check import checked_head
from nexus.resources import admit, gpu_snapshot

LIMIT=1_048_576
TOOL={"type":"function","function":{"name":"memory_search",
      "description":"Synthetic diagnostic; request a search of local test memory",
      "parameters":{"type":"object","properties":{"query":{"type":"string"}},
                    "required":["query"],"additionalProperties":False}}}
COUNTERS=("total_duration","load_duration","prompt_eval_count","prompt_eval_duration",
          "eval_count","eval_duration","prompt_eval_cached_count")


async def bounded(c, method, endpoint, **kwargs):
    if (method,endpoint) not in {("GET","/api/ps"),("GET","/api/version"),("POST","/api/chat")}:
        raise ValueError("Diagnostic endpoint denied")
    async with c.stream(method,endpoint,**kwargs) as response:
        response.raise_for_status()
        raw=bytearray()
        async for chunk in response.aiter_bytes(chunk_size=4096):
            raw.extend(chunk)
            if len(raw)>LIMIT:
                raise ValueError("Diagnostic response too large")
    result=json.loads(raw,object_pairs_hook=unique_object)
    if not isinstance(result,dict) or result.get("error"):
        raise ValueError("Invalid diagnostic envelope")
    return result


def active_sample(value,name,digest):
    rows=value.get("models")
    if not isinstance(rows,list) or len(rows)>100:
        raise ValueError("Invalid running model catalog")
    matches=[]
    foreign=0
    for row in rows:
        if not isinstance(row,dict):
            raise ValueError("Invalid running model")
        if row.get("name")!=name or row.get("digest") not in (digest,"sha256:"+digest):
            foreign+=1
            continue
        sample={}
        for key in ("size","size_vram","context_length"):
            v=row.get(key)
            if type(v) is int and 0<=v<=2**50:
                sample[key]=v
        matches.append(sample)
    return {"target":matches,"other_models":foreign}


def outcome(label,value,name):
    if value.get("done") is not True or value.get("model") not in (name,None):
        raise ValueError("Incomplete or mismatched response")
    message=value.get("message")
    if not isinstance(message,dict):
        raise ValueError("Invalid message")
    content=message.get("content","")
    thinking=message.get("thinking","")
    calls=message.get("tool_calls",[])
    if not isinstance(content,str) or not isinstance(thinking,str) or not isinstance(calls,list):
        raise ValueError("Invalid response fields")
    reason=value.get("done_reason")
    valid_tool=False
    if len(calls)==1 and isinstance(calls[0],dict):
        fn=calls[0].get("function")
        valid_tool=(isinstance(fn,dict) and fn.get("name")=="memory_search"
                    and fn.get("arguments")=={"query":"NEXUS"})
    complete=reason=="stop"
    if label=="direct":
        passed=complete and not calls and content.strip()=="4"
    elif label=="tool_request":
        passed=complete and valid_tool
    else:
        passed=complete and not calls and content.strip().casefold()=="offline"
    report={"pass":passed,"done_reason":reason if reason in ("stop","length") else "unknown",
            "content_chars":len(content),"thinking_chars":len(thinking),
            "tool_count":len(calls),"expected_tool":valid_tool}
    for key in COUNTERS:
        n=value.get(key)
        if type(n) is int and 0<=n<=10**15:
            report[key]=n
    return report


def payload(label,name):
    if label=="direct":
        messages=[{"role":"user","content":"Responda somente com o número: 2+2."}]
        tools=[]
    elif label=="tool_request":
        messages=[{"role":"system","content":"Use the supplied memory_search tool once with query NEXUS. Do not answer before the tool result."},
                  {"role":"user","content":"Consulte NEXUS com memory_search."}]
        tools=[TOOL]
    elif label=="synthesis":
        messages=[{"role":"system","content":"Use synthetic data only. No tools. Return only the requested word."},
                  {"role":"user","content":"Dado sintético: NEXUS funciona offline. Responda somente: offline."}]
        tools=[]
    else:
        raise ValueError("Unknown diagnostic probe")
    return {"model":name,"stream":False,"keep_alive":0,"think":False,
            "options":{"num_ctx":4096,"num_predict":512,"num_thread":2,"temperature":0},
            "messages":messages,"tools":tools}


async def sample(c,name,digest,started):
    item={"elapsed_ms":round((monotonic()-started)*1000,2)}
    try:
        async with asyncio.timeout(3):
            item.update(active_sample(await bounded(c,"GET","/api/ps"),name,digest))
    except (httpx.HTTPError,ValueError,TimeoutError):
        item["ps_unavailable"]=True
    item["gpu"]=await asyncio.to_thread(gpu_snapshot)
    return item


async def probe(c,name,digest,label):
    started=monotonic()
    samples=[]
    async def monitor():
        while len(samples)<64:
            samples.append(await sample(c,name,digest,started))
            await asyncio.sleep(2)
    monitoring=asyncio.create_task(monitor())
    try:
        async with asyncio.timeout(120):
            value=await bounded(c,"POST","/api/chat",json=payload(label,name))
        result=outcome(label,value,name)
    except (httpx.HTTPError,ValueError,TimeoutError) as exc:
        result={"pass":False,"error":type(exc).__name__}
    finally:
        monitoring.cancel()
        await asyncio.gather(monitoring,return_exceptions=True)
    return {"probe":label,"wall_ms":round((monotonic()-started)*1000,2),
            **result,"samples":samples,"peak_attested":False}


async def run(name,digest,root):
    from nexus.inference_reservation import host_diagnostic_inference
    with host_diagnostic_inference():
        return await _run_admitted(name,digest,root)


async def _run_admitted(name,digest,root):
    expected=identity(name,digest)
    digest=digest.removeprefix("sha256:")
    async def check_model(c):
        admit(root)
        installed=await OllamaCatalog().installed()
        if expected not in {identity(row["name"],row["digest"]) for row in installed}:
            raise ValueError("Pinned model missing")
        metadata=await local_model_info(c,name)
        if metadata is None:
            raise PermissionError("Remote model denied")
        async with asyncio.timeout(5):
            active=active_sample(await bounded(c,"GET","/api/ps"),name,digest)
        if active["other_models"]:
            raise RuntimeError("Other running models detected; diagnostic refused")
    async with client() as c:
        c.timeout=httpx.Timeout(120,connect=3)
        async with asyncio.timeout(5):
            version=(await bounded(c,"GET","/api/version")).get("version")
        if not isinstance(version,str) or not re.fullmatch(r"[0-9A-Za-z.+-]{1,40}",version):
            version="unknown"
        print(json.dumps({"identity":expected,"server_version":version,
                         "synthetic_only":True,"thread_limit_requested":2,
                         "context_requested":4096,"output_budget":512,
                         "device_and_network_attestation":False}),flush=True)
        reports=[]
        for label in ("direct","tool_request","synthesis"):
            await check_model(c)
            report=await probe(c,name,digest,label)
            await check_model(c)
            reports.append(report)
            print(json.dumps(report,ensure_ascii=False),flush=True)
        return all(item["pass"] for item in reports)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--expected-commit",required=True)
    p.add_argument("--model",required=True)
    p.add_argument("--digest",required=True)
    p.add_argument("--confirm",action="store_true",required=True)
    args=p.parse_args()
    root=Path(__file__).resolve().parents[3]
    if not re.fullmatch(r"[0-9a-f]{40}",args.expected_commit):
        p.error("Full commit required")
    checked_head(root,args.expected_commit)
    try:
        ok=asyncio.run(run(args.model,args.digest,root))
    except (httpx.HTTPError,ValueError,PermissionError,RuntimeError,OSError,TimeoutError) as exc:
        print(json.dumps({"aborted":type(exc).__name__}),flush=True)
        ok=False
    checked_head(root,args.expected_commit)
    raise SystemExit(0 if ok else 1)


if __name__=="__main__":
    main()
