"""Explicit public discovery, separate from learning and the chat context."""
from datetime import datetime, timezone
import os
import re
from urllib.parse import quote

from nexus.integration_transport import ExternalTransport
from nexus.research_analysis import VisibleText


def plain_excerpt(value):
    if not isinstance(value, str):
        return ""
    parser = VisibleText()
    parser.feed(value[:4000])
    parser.close()
    return " ".join("".join(parser.parts).split())[:500]


def candidates(value, language):
    if not isinstance(value, dict) or not isinstance(value.get("pages"), list):
        raise ValueError("Invalid search response")
    if len(value["pages"]) > 5:
        raise ValueError("Search response exceeds requested limit")
    results = []
    for page in value["pages"]:
        if not isinstance(page, dict):
            raise ValueError("Invalid search result")
        key, title = page.get("key"), page.get("title")
        if (not isinstance(key, str) or not 1 <= len(key) <= 255 or
                not isinstance(title, str) or not title.strip() or len(title) > 255 or
                any(ord(c) < 32 or ord(c) == 127 for c in key+title)):
            raise ValueError("Invalid article identifier")
        results.append({"title": title,
                        "source": f"https://{language}.wikipedia.org/wiki/" + quote(key, safe=""),
                        "excerpt": plain_excerpt(page.get("excerpt")),
                        "description": plain_excerpt(page.get("description")),
                        "unverified": True})
    return results


PROVIDERS = {
    "wikipedia": ("Wikipédia", "enciclopédia", None),
    "github": ("GitHub", "repositórios públicos", None),
    "x": ("X (Twitter)", "publicações recentes", "NEXUS_X_BEARER_TOKEN"),
    "youtube": ("YouTube", "metadados de vídeos", "NEXUS_YOUTUBE_API_KEY"),
}


def provider_catalog():
    return [{"key": key, "label": label, "kind": kind,
             "credential_required": env is not None,
             "configured": env is None or bool(os.environ.get(env))}
            for key, (label, kind, env) in PROVIDERS.items()]


def other_candidates(value, provider):
    if not isinstance(value, dict):
        raise ValueError("Invalid search response")
    meta = value.get("meta")
    if provider == "x" and "data" not in value and isinstance(meta, dict) and meta.get("result_count") == 0 and not value.get("errors"):
        return []
    if value.get("errors") or value.get("error"):
        raise ValueError("Provider reported errors")
    rows = value.get("data" if provider == "x" else "items")
    if not isinstance(rows, list) or len(rows) > (10 if provider == "x" else 5):
        raise ValueError("Invalid search result count")
    results = []
    for item in rows[:5]:
        if not isinstance(item, dict):
            raise ValueError("Invalid search result")
        if provider == "github":
            name = item.get("full_name")
            if item.get("private") is not False or not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}", name):
                raise ValueError("Expected public repository")
            if any(part in {".", ".."} for part in name.split("/")):
                raise ValueError("Invalid repository")
            title, source = name, "https://github.com/" + name
            excerpt = plain_excerpt(item.get("description"))
            description = "Repositório público; confira código, revisão e licença."
            date = item.get("updated_at")
        elif provider == "x":
            identifier = item.get("id")
            if not isinstance(identifier, str) or not re.fullmatch(r"[0-9]{1,25}", identifier):
                raise ValueError("Invalid post identifier")
            title, source = "Publicação no X", "https://x.com/i/web/status/" + identifier
            excerpt = plain_excerpt(item.get("text"))
            description = "Publicação social; requer confirmação independente."
            date = item.get("created_at")
        elif provider == "youtube":
            identity, snippet = item.get("id"), item.get("snippet")
            if not isinstance(identity, dict) or not isinstance(snippet, dict):
                raise ValueError("Invalid video")
            identifier = identity.get("videoId")
            if not isinstance(identifier, str) or not re.fullmatch(r"[A-Za-z0-9_-]{11}", identifier):
                raise ValueError("Invalid video identifier")
            title = plain_excerpt(snippet.get("title"))
            source = "https://www.youtube.com/watch?v=" + identifier
            excerpt = plain_excerpt(snippet.get("description"))
            description = "Canal: " + plain_excerpt(snippet.get("channelTitle"))
            date = snippet.get("publishedAt")
        else:
            raise ValueError("Unknown provider")
        results.append({"title": title, "source": source, "excerpt": excerpt,
                        "description": description, "unverified": True,
                        "reported_at": date[:40] if isinstance(date, str) else None,
                        "date_kind": "updated" if provider == "github" else "published"})
    return results


async def discover(engine, guardian, language, query, *, confirmed, provider="wikipedia"):
    if confirmed is not True:
        raise PermissionError("Explicit confirmation required")
    if provider not in PROVIDERS:
        raise ValueError("Unknown research provider")
    transport = ExternalTransport.source_search(provider, language, query)
    if engine.busy.locked():
        raise ValueError("Research already running")
    async with engine.busy:
        with guardian.lock:
            guardian.require("research.capture")
            epoch = guardian.epoch
            approval = guardian.approve("network.external", transport.endpoint, consumer="research.discovery")
        response = await transport.request(guardian, approval, consumer="research.discovery")
        results = candidates(response, language) if provider == "wikipedia" else other_candidates(response, provider)
        with guardian.authorized_publication(epoch, ("research.capture",)):
            return {"language": language, "results": results,
                    "searched_at": datetime.now(timezone.utc).isoformat(),
                    "provider": PROVIDERS[provider][0], "requires_verification": True,
                    "persisted": False}
