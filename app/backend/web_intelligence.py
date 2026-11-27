"""Explicitly authorized, bounded web research with source provenance."""
from html.parser import HTMLParser
from urllib.parse import urlsplit, urlencode, urljoin, parse_qs
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import URLError, HTTPError
import ipaddress
import json
import socket
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "database" / "nexus.db"
MAX_BYTES = 1_000_000
TIMEOUT = 12


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = 0
        self.title = []
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript", "svg"}:
            self.skip += 1
        if tag == "title":
            self.in_title = True

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript", "svg"} and self.skip:
            self.skip -= 1
        if tag == "title":
            self.in_title = False
        if tag in {"p", "div", "article", "section", "h1", "h2", "li", "br"}:
            self.parts.append("\n")

    def handle_data(self, data):
        if self.in_title:
            self.title.append(data)
        if not self.skip:
            value = " ".join(data.split())
            if value:
                self.parts.append(value)


def _connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=10)
    db.row_factory = sqlite3.Row
    return db


def init_web_intelligence():
    with _connect() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS web_settings(
            id INTEGER PRIMARY KEY CHECK(id=1),
            enabled INTEGER NOT NULL DEFAULT 0,
            allowed_domains TEXT NOT NULL DEFAULT '[]',
            updated_at TEXT NOT NULL
        )""")
        db.execute("INSERT OR IGNORE INTO web_settings(id,enabled,allowed_domains,updated_at) VALUES(1,0,'[]',?)",
                   (datetime.now(timezone.utc).isoformat(),))
        db.execute("""CREATE TABLE IF NOT EXISTS web_sources(
            id TEXT PRIMARY KEY, url TEXT NOT NULL, domain TEXT NOT NULL,
            title TEXT NOT NULL, excerpt TEXT NOT NULL, content TEXT NOT NULL,
            content_type TEXT NOT NULL, fetched_at TEXT NOT NULL, memory_id TEXT
        )""")
        db.execute("CREATE INDEX IF NOT EXISTS idx_web_sources_fetched ON web_sources(fetched_at DESC)")


def get_settings():
    init_web_intelligence()
    with _connect() as db:
        row = db.execute("SELECT * FROM web_settings WHERE id=1").fetchone()
    return {"enabled": bool(row["enabled"]), "allowed_domains": json.loads(row["allowed_domains"]),
            "updated_at": row["updated_at"]}


def set_settings(enabled, allowed_domains):
    normalized = []
    for domain in allowed_domains:
        domain = str(domain).strip().lower().rstrip(".")
        if not domain or "/" in domain or ":" in domain or len(domain) > 253:
            raise ValueError("Domínio inválido")
        normalized.append(domain)
    with _connect() as db:
        db.execute("UPDATE web_settings SET enabled=?,allowed_domains=?,updated_at=? WHERE id=1",
                   (int(bool(enabled)), json.dumps(sorted(set(normalized))), datetime.now(timezone.utc).isoformat()))
    return get_settings()


def _validate_public_url(url, allowed_domains):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("A pesquisa aceita somente URLs HTTPS públicas")
    host = parsed.hostname.lower().rstrip(".")
    if not allowed_domains or not any(host == d or host.endswith("." + d) for d in allowed_domains):
        raise PermissionError("Domínio não está na lista explicitamente autorizada")
    try:
        addresses = {item[4][0] for item in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
    except OSError as error:
        raise ValueError("Não foi possível resolver o domínio") from error
    if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
        raise PermissionError("Endereço local, privado ou reservado bloqueado")
    return host


def fetch_page(url):
    settings = get_settings()
    if not settings["enabled"]:
        raise PermissionError("A conexão externa está desativada. Ative-a explicitamente nas configurações.")
    host = _validate_public_url(url, settings["allowed_domains"])
    request = Request(url, headers={"User-Agent": "NEXUS-WebIntelligence/1.0", "Accept": "text/html,text/plain"})
    opener = build_opener(_NoRedirect())
    try:
        with opener.open(request, timeout=TIMEOUT) as response:
            content_type = response.headers.get_content_type()
            if content_type not in {"text/html", "text/plain"}:
                raise ValueError("Tipo de conteúdo não suportado")
            payload = response.read(MAX_BYTES + 1)
            if len(payload) > MAX_BYTES:
                raise ValueError("Página excede o limite de 1 MB")
            charset = response.headers.get_content_charset() or "utf-8"
    except HTTPError as error:
        if 300 <= error.code < 400:
            raise ValueError("Redirecionamentos são bloqueados; confira o destino e autorize-o separadamente")
        raise ValueError(f"Servidor remoto retornou HTTP {error.code}") from error
    except (URLError, TimeoutError) as error:
        raise ValueError("Falha ao consultar a fonte externa") from error
    raw = payload.decode(charset, errors="replace")
    if content_type == "text/html":
        parser = _TextExtractor()
        parser.feed(raw)
        title = " ".join(" ".join(parser.title).split())[:300] or host
        text = " ".join(" ".join(parser.parts).split())
    else:
        title, text = host, " ".join(raw.split())
    text = text[:20000]
    if not text:
        raise ValueError("A página não forneceu texto legível")
    source_id = str(uuid.uuid4())
    fetched_at = datetime.now(timezone.utc).isoformat()
    with _connect() as db:
        db.execute("""INSERT INTO web_sources(id,url,domain,title,excerpt,content,content_type,fetched_at)
                      VALUES(?,?,?,?,?,?,?,?)""",
                   (source_id,url,host,title,text[:1200],text,content_type,fetched_at))
    return {"id":source_id,"url":url,"domain":host,"title":title,"excerpt":text[:1200],
            "content":text,"content_type":content_type,"fetched_at":fetched_at}


def list_sources(limit=50):
    with _connect() as db:
        return [dict(row) for row in db.execute(
            "SELECT id,url,domain,title,excerpt,content_type,fetched_at,memory_id FROM web_sources ORDER BY fetched_at DESC LIMIT ?",
            (max(1,min(int(limit),200)),)).fetchall()]


def get_source(source_id):
    with _connect() as db:
        row = db.execute("SELECT * FROM web_sources WHERE id=?", (source_id,)).fetchone()
    return dict(row) if row else None


def link_memory(source_id, memory_id):
    with _connect() as db:
        cursor = db.execute("UPDATE web_sources SET memory_id=? WHERE id=?", (memory_id,source_id))
    return cursor.rowcount > 0


class _SearchResultsParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.results = []
        self.current = None
        self.capture_snippet = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = attrs.get("class", "").split()
        if tag == "a" and "result__a" in classes:
            self.current = {"title": "", "url": attrs.get("href", ""), "snippet": ""}
        if "result__snippet" in classes and self.results:
            self.capture_snippet = True

    def handle_endtag(self, tag):
        if tag == "a" and self.current:
            if self.current["title"] and self.current["url"]:
                self.results.append(self.current)
            self.current = None
        if tag in {"a", "div"}:
            self.capture_snippet = False

    def handle_data(self, data):
        if self.current:
            self.current["title"] += data
        elif self.capture_snippet and self.results:
            self.results[-1]["snippet"] += data


def search_web(query, limit=10):
    settings = get_settings()
    if not settings["enabled"]:
        raise PermissionError("A conexão externa está desativada")
    host = "html.duckduckgo.com"
    _validate_public_url("https://" + host + "/", settings["allowed_domains"])
    url = "https://" + host + "/html/?" + urlencode({"q": query[:300]})
    request = Request(url, headers={"User-Agent": "NEXUS-WebIntelligence/1.0", "Accept": "text/html"})
    try:
        with build_opener(_NoRedirect()).open(request, timeout=TIMEOUT) as response:
            if response.getcode() != 200 or response.headers.get_content_type() != "text/html":
                raise ValueError("O mecanismo de pesquisa retornou uma resposta inválida")
            payload = response.read(MAX_BYTES + 1)
            if len(payload) > MAX_BYTES:
                raise ValueError("Resultados excederam o limite de 1 MB")
            charset = response.headers.get_content_charset() or "utf-8"
    except HTTPError as error:
        if 300 <= error.code < 400:
            raise ValueError("Redirecionamento bloqueado durante a pesquisa")
        raise ValueError("Falha HTTP no mecanismo de pesquisa") from error
    except (URLError, TimeoutError) as error:
        raise ValueError("Não foi possível consultar o mecanismo de pesquisa") from error
    parser = _SearchResultsParser()
    parser.feed(payload.decode(charset, errors="replace"))
    results = []
    for item in parser.results:
        target = urljoin(url, item["url"])
        parsed = urlsplit(target)
        if parsed.hostname and parsed.hostname.endswith("duckduckgo.com"):
            destination = parse_qs(parsed.query).get("uddg", [])
            if destination:
                target = destination[0]
                parsed = urlsplit(target)
        if parsed.scheme != "https" or not parsed.hostname:
            continue
        results.append({"title":" ".join(item["title"].split())[:300],
                        "url":target,"snippet":" ".join(item["snippet"].split())[:1000]})
        if len(results) >= max(1, min(int(limit), 20)):
            break
    return {"query":query[:300],"provider":"DuckDuckGo HTML","results":results,
            "searched_at":datetime.now(timezone.utc).isoformat()}
