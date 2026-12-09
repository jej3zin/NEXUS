"""Explicit public discovery, separate from learning and the chat context."""
from datetime import datetime, timezone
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


async def discover(engine, guardian, language, query, *, confirmed):
    if confirmed is not True:
        raise PermissionError("Explicit confirmation required")
    transport = ExternalTransport.wikipedia_search(language, query)
    if engine.busy.locked():
        raise ValueError("Research already running")
    async with engine.busy:
        with guardian.lock:
            guardian.require("research.capture")
            epoch = guardian.epoch
            approval = guardian.approve("network.external", transport.endpoint, consumer="research.discovery")
        response = await transport.request(guardian, approval, consumer="research.discovery")
        results = candidates(response, language)
        with guardian.authorized_publication(epoch, ("research.capture",)):
            return {"language": language, "results": results,
                    "searched_at": datetime.now(timezone.utc).isoformat(),
                    "provider": "Wikipedia", "requires_verification": True,
                    "persisted": False}
