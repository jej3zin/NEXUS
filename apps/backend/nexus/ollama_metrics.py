"""Privacy-preserving diagnostics for bounded local Ollama requests."""
import json
import logging
from time import monotonic

logger=logging.getLogger("nexus.ollama_metrics")
COUNTERS=("total_duration","load_duration","prompt_eval_count","prompt_eval_duration",
          "eval_count","eval_duration","prompt_eval_cached_count")
OPERATIONS=frozenset({"agent","planner","generate"})


def record(operation, phase, started, *, step=0, output_budget=None, envelope=None):
    if operation not in OPERATIONS or phase not in ("start","response","end"):
        raise ValueError("Invalid inference metric category")
    if not logger.isEnabledFor(logging.INFO):
        return
    data={"operation":operation,"phase":phase,"step":step,
          "wall_ms":round((monotonic()-started)*1000,2)}
    if type(output_budget) is int and 1<=output_budget<=1800:
        data["output_budget"]=output_budget
    if isinstance(envelope,dict):
        for key in COUNTERS:
            value=envelope.get(key)
            if type(value) is int and 0<=value<=10**15:
                data[key]=value
        reason=envelope.get("done_reason")
        data["done_reason"]=reason if reason in ("stop","length","load","unload") else "unknown"
        message=envelope.get("message")
        if isinstance(message,dict):
            for key in ("content","thinking"):
                value=message.get(key)
                if isinstance(value,str):
                    data[key+"_chars"]=len(value)
            if isinstance(message.get("tool_calls"),list):
                data["tool_count"]=len(message["tool_calls"])
    logger.info("ollama_inference %s",json.dumps(data,separators=(",",":")))
