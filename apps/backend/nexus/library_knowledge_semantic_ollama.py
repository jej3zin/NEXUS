"""Dormant local Ollama embedding wire contract; no HTTP or native activation."""
from dataclasses import dataclass, field
from hashlib import sha256
import json

from . import library_knowledge_semantic_plan as semantic
from . import library_knowledge_semantic_rank as ranker
from . import library_knowledge_semantic_worker as worker
from .library_media_translation import _unique

# Observed Launcher inventory prefixes only; a full digest is mandatory and
# the complete artifact bundle must be verified before any native attempt.
CANDIDATES = {"nomic-embed-text:latest": "0a109f422b47",
              "qwen3-embedding:0.6b": "ac6da0dfba84"}
MAX_CONTEXT = 4096
MAX_WIRE_BYTES = 32768
MAX_ENVELOPE = 128*1024
MAX_BUNDLE_BYTES = 1024**3
ENDPOINT = "/api/embed"


@dataclass(frozen=True)
class Request:
    embedding: ranker.EmbeddingRequest
    wire_sha256: str
    body: bytes = field(repr=False)


@dataclass(frozen=True)
class Candidate:
    wire_sha256: str
    envelope_sha256: str
    prompt_tokens_claim: int
    evidence: ranker.VectorEvidence = field(repr=False)
    production_qualified: bool = field(default=False, init=False)
    inference_verified: bool = field(default=False, init=False)


def profile_check(profile):
    if type(profile) is not semantic.EmbeddingProfile:
        raise ValueError("Expected explicit embedding profile")
    profile.__post_init__()
    if (profile.provider != "ollama" or profile.model not in CANDIDATES
            or not profile.digest.startswith(CANDIDATES[profile.model])
            or not 256 <= profile.context_tokens <= MAX_CONTEXT):
        raise ValueError("Unexpected experimental Ollama profile")


def prepare(item):
    """Serialize one exact canonical input; no implicit prefixes or truncation."""
    if type(item) is not worker.Input or type(item.request) is not ranker.EmbeddingRequest:
        raise ValueError("Expected guarded embedding input")
    e = item.request
    profile_check(e.profile)
    if e != ranker._request(e.plan_sha256,e.profile,e.input_sha256,e.occurrence):
        raise ValueError("Embedding request identity changed")
    worker._input(e,item.content)
    # Explicit CPU-only intent and no truncation. Do not send a dimensions
    # override: validate the model's actual response dimensionality instead.
    doc = {"model": e.profile.model, "input": item.content, "truncate": False,
           "keep_alive": "0s", "options": {"num_ctx": e.profile.context_tokens,
                                           "num_gpu": 0, "num_thread": 2}}
    body = json.dumps(doc,ensure_ascii=True,separators=(",",":"),sort_keys=True,
                      allow_nan=False).encode("ascii")
    if not 1 <= len(body) <= MAX_WIRE_BYTES:
        raise ValueError("Embedding wire byte budget exceeded")
    return Request(e,sha256(body).hexdigest(),body)


def _reject_nonfinite(value):
    raise ValueError("Nonfinite embedding JSON")


def accept(item, raw, *, expected_wire_sha256, status):
    """Validate one response for the exact request; no transport/authentication."""
    request = prepare(item)
    if (type(status) is not int or status != 200 or request.wire_sha256 != expected_wire_sha256
            or type(raw) is not bytes or not 1 <= len(raw) <= MAX_ENVELOPE):
        raise ValueError("Invalid embedding response or wire identity")
    try:
        doc = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique,
                         parse_constant=_reject_nonfinite)
    except (ValueError,RecursionError) as exc:
        raise ValueError("Malformed embedding envelope") from exc
    required = {"model","embeddings","prompt_eval_count"}
    optional = {"total_duration","load_duration"}
    if (type(doc) is not dict or not required <= doc.keys() or doc.keys()-required-optional
            or doc["model"] != item.request.profile.model or type(doc["embeddings"]) is not list
            or len(doc["embeddings"]) != 1 or type(doc["embeddings"][0]) is not list
            or type(doc["prompt_eval_count"]) is not int
            or not 1 <= doc["prompt_eval_count"] <= item.request.profile.context_tokens):
        raise ValueError("Unexpected embedding envelope or token count claim")
    for key in optional & doc.keys():
        if type(doc[key]) is not int or not 0 <= doc[key] <= 2**63-1:
            raise ValueError("Invalid embedding duration claim")
    evidence = ranker.capture(request.embedding,tuple(doc["embeddings"][0]))
    return Candidate(request.wire_sha256,sha256(raw).hexdigest(),doc["prompt_eval_count"],evidence)
