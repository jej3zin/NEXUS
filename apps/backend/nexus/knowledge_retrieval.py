"""Bounded lexical matching of reviewed knowledge, independent of model providers."""
import re
import unicodedata

IGNORED = frozenset({
    "about", "what", "when", "where", "which", "with", "this", "that",
    "como", "qual", "quais", "quando", "onde", "sobre", "para", "isso",
    "essa", "esse", "estamos", "hoje", "atual", "atualmente", "ultima",
    "ultimo", "versao", "revisao", "conhecimento", "fonte", "informacao",
})
RESEARCH_PREFIX = "Proposta de conhecimento (revisão obrigatória)\nFonte: "
SUMMARY_MARKER = "\nResumo fornecido pelo usuário:\n"


def normalize(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold())
                   if not unicodedata.combining(c))


def terms_for(query):
    words = re.findall(r"[^\W_]+", normalize(query[:500]))
    return list(dict.fromkeys(w for w in words if len(w) >= 4 and w not in IGNORED))[:8]


def reviewed_text(content, source):
    # Research wrappers carry provenance before the human summary. Do not
    # let generic header terms displace that summary in the retrieved excerpt.
    if content.startswith(RESEARCH_PREFIX + source + "\n") and SUMMARY_MARKER in content:
        header, _, summary = content.partition(SUMMARY_MARKER)
        if len(header) <= 2000 and summary.strip():
            return summary
    return content


def match_score(content, source, terms):
    text = normalize(reviewed_text(content, source))
    origin = normalize(source)
    # Prefer actual reviewed text to matches only in the source identifier.
    return sum(2 if term in text else 1 if term in origin else 0 for term in terms)


def excerpt(content, source, terms):
    text = reviewed_text(content, source)
    # Use token offsets from the original text: casefold/NFKD can change length.
    positions = [match.start() for match in re.finditer(r"[^\W_]+", text)
                 if any(term in normalize(match.group()) for term in terms)]
    start = max(0, min(positions, default=0) - 80)
    end = start + 318
    return ("…" if start else "") + text[start:end] + ("…" if end < len(text) else "")
