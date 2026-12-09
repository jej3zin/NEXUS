"""Bounded cross-source discovery hints, not factual verification."""
import asyncio
from collections import defaultdict
from datetime import datetime, timezone
import re

import httpx

from nexus.integration_transport import ExternalTransport
from nexus.knowledge_retrieval import terms_for, normalize
from nexus.research_discovery import PROVIDERS, candidates, other_candidates

SOURCE_ROLES = {
    "wikipedia": "contexto enciclopédico; consultar referências primárias",
    "github": "artefato técnico; verificar autoria, commit e documentação",
    "x": "publicação social; verificar autoria, contexto e fonte primária",
    "youtube": "metadados de vídeo; verificar conteúdo, autoria e referências",
}


def comparison_hints(query, batches):
    terms = terms_for(query)
    shared = defaultdict(set)
    repeated_excerpts = defaultdict(set)
    missing_or_invalid_dates = 0
    candidates_count = 0
    for batch in batches:
        if batch["status"] != "ok":
            continue
        for item in batch["results"]:
            candidates_count += 1
            date = item.get("reported_at")
            try:
                parsed = datetime.fromisoformat(date.replace("Z", "+00:00")) if isinstance(date, str) else None
                if parsed is None or parsed.tzinfo is None or parsed > datetime.now(timezone.utc):
                    raise ValueError("Missing or unreliable date")
            except (ValueError, OverflowError):
                missing_or_invalid_dates += 1
            normalized_excerpt = " ".join(normalize(item["excerpt"]).split())
            if len(normalized_excerpt) >= 60:
                repeated_excerpts[normalized_excerpt].add(batch["provider"])
            # Ignore generic provider descriptions added by the adapter.
            tokens = set(re.findall(r"[^\W_]+", normalize(item["title"]+" "+item["excerpt"])))
            for term in terms:
                if term in tokens:
                    shared[term].add(batch["provider"])
    return {
        "shared_terms": [{"term": term, "providers": sorted(providers)}
                         for term, providers in shared.items() if len(providers) >= 2],
        "successful_sources": sum(batch["status"] == "ok" for batch in batches),
        "sources_with_results": sum(batch["status"] == "ok" and bool(batch["results"]) for batch in batches),
        "evidence_quality": {
            "candidate_count": candidates_count,
            "missing_or_invalid_reported_dates": missing_or_invalid_dates,
            "identical_excerpt_source_groups": sorted(
                sorted(providers) for providers in repeated_excerpts.values() if len(providers) >= 2
            ),
            "interpretation": "Sinais de revisão, não pontuação de confiabilidade."
        },
        "verification_status": "unverified",
        "independence_established": False,
        "contradiction_status": "not_assessed",
    }


async def compare_sources(engine, guardian, language, query, providers, *, confirmed):
    if confirmed is not True:
        raise PermissionError("Explicit confirmation required")
    if (not isinstance(providers, list) or not 2 <= len(providers) <= 4 or
            any(not isinstance(p, str) or p not in PROVIDERS for p in providers) or
            len(set(providers)) != len(providers)):
        raise ValueError("Choose two to four distinct sources")
    # Validate all selected endpoints and credentials before the first request.
    transports = [(p, ExternalTransport.source_search(p, language, query)) for p in providers]
    if engine.busy.locked():
        raise ValueError("Research already running")
    batches = []
    async with engine.busy:
        with guardian.lock:
            guardian.require("research.capture")
            epoch = guardian.epoch
        async with asyncio.timeout(45):
            for provider, transport in transports:
                with guardian.lock:
                    guardian.require("research.capture")
                    if guardian.epoch != epoch:
                        raise PermissionError("Comparison revoked")
                    approval = guardian.approve("network.external", transport.endpoint,
                                                consumer="research.comparison")
                try:
                    response = await transport.request(guardian, approval, consumer="research.comparison")
                    rows = candidates(response, language) if provider == "wikipedia" else other_candidates(response, provider)
                    status = "ok"
                except PermissionError:
                    # PermissionError is an OSError subclass: never treat an
                    # authorization failure as a recoverable provider outage.
                    raise
                except (httpx.HTTPError, OSError, TimeoutError, ValueError):
                    # No exception text, credentials or response payload in reports.
                    rows, status = [], "unavailable"
                with guardian.authorized_publication(epoch, ("research.capture",)):
                    batches.append({"provider": provider, "label": PROVIDERS[provider][0],
                                    "source_role": SOURCE_ROLES[provider],
                                    "status": status, "results": rows})
        report = comparison_hints(query, batches)
        with guardian.authorized_publication(epoch, ("research.capture",)):
            return {"language": language, "batches": batches, "comparison": report,
                    "searched_at": datetime.now(timezone.utc).isoformat(),
                    "requires_verification": True, "persisted": False}
