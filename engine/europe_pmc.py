"""Europe PMC peer-reviewed literature search and open-access fullTextXML client.

Uses only the Python 3.12 standard library (urllib, json, html, re, xml.etree).
Keeps literature search behind a small interface, enforces sequential requests with
a polite student-project User-Agent, and accepts an injectable fetch_fn for offline
fixture replay in tests.
Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

import html
import json
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

EUROPE_PMC_REST_BASE = "https://www.ebi.ac.uk/europepmc/webservices/rest"
POLITE_USER_AGENT = "PCT-Value-Estimator/1.0 (student project prototype)"
DEFAULT_SEARCH_TIMEOUT_S = 20.0

FetchFn = Callable[[str, dict[str, str], float], bytes]

_TAG_RE = re.compile(r"<[^>]+>")
_STOPWORDS: frozenset[str] = frozenset(
    {
        "what", "is", "the", "a", "an", "for", "in", "of", "and", "or", "to", "with",
        "per", "from", "by", "on", "at", "peer", "reviewed", "official", "public",
        "hospital", "figure", "parameter", "unit", "value", "find", "give", "me",
        "including", "exact", "primary", "citation", "publication", "year", "sample",
        "size", "where", "applicable", "excluding", "overlap", "matching", "keyword",
        "usd", "eur", "default",
    }
)


@dataclass(frozen=True)
class LiteratureHit:
    """One peer-reviewed article record returned by Europe PMC."""

    paper_id: str
    pmid: str
    pmcid: str
    doi: str
    title: str
    journal: str
    pub_year: str
    abstract_text: str
    url: str
    is_open_access: bool


class LiteratureSearchSource(Protocol):
    """Minimal literature search interface so keyed web sources can plug in later."""

    def search(self, query: str, max_hits: int = 10, timeout: float = 20.0) -> list[LiteratureHit]:
        """Run one search query and return up to max_hits normalized records."""

    def fetch_full_text(
        self, paper_id: str, keywords: list[str], timeout: float = 20.0
    ) -> str:
        """Fetch open-access full text cut to passages matching keywords."""


def default_http_fetch(url: str, headers: dict[str, str], timeout: float) -> bytes:
    """Execute one polite GET request via urllib.request with no retries."""
    merged_headers = {"User-Agent": POLITE_USER_AGENT, **headers}
    req = urllib.request.Request(url, headers=merged_headers, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def strip_markup(raw: str) -> str:
    """Remove HTML/XML tags and normalize unicode whitespace into clean plain text."""
    if not raw:
        return ""
    spaced = re.sub(r"</?(?:h\d|p|sec|br|tr|li)\b[^>]*>", " ", raw, flags=re.IGNORECASE)
    no_tags = _TAG_RE.sub("", spaced)
    unescaped = html.unescape(no_tags)
    cleaned = unescaped.replace("\u2009", " ").replace("\xa0", " ").replace("\u2212", "-")
    return " ".join(cleaned.split())


def build_keyword_query(question: str, max_terms: int = 6) -> str:
    """Turn a natural-language question into a concise Europe PMC keyword query."""
    words = re.findall(r"[A-Za-z0-9][A-Za-z0-9._-]*", question)
    kept: list[str] = []
    seen: set[str] = set()
    has_pct = False
    for w in words:
        low = w.lower().strip("._-")
        if len(low) < 2 or low in _STOPWORDS or low.isdigit():
            continue
        if "_" in low or all(part in _STOPWORDS for part in low.split("-")):
            continue  # internal parameter keys and filler like "peer-reviewed" match no paper
        if low in ("pct", "procalcitonin"):
            if not has_pct:
                kept.append("procalcitonin")
                seen.add("procalcitonin")
                has_pct = True
            continue
        if low not in seen:
            seen.add(low)
            kept.append(w if w.isupper() else low)
        if len(kept) >= max_terms:
            break
    if not kept:
        return "procalcitonin sepsis antibiotic stewardship"
    return " ".join(kept)


def _canonical_paper_url(item: dict[str, object], doi: str, pmid: str, pmcid: str) -> str:
    """Derive a deterministic, app-verified URL from Europe PMC record identifiers."""
    if doi:
        clean_doi = doi.removeprefix("https://doi.org/").removeprefix("http://doi.org/").strip()
        return f"https://doi.org/{clean_doi}"
    if pmid:
        return f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
    if pmcid:
        return f"https://europepmc.org/articles/{pmcid}"
    ft_container = item.get("fullTextUrlList")
    if isinstance(ft_container, dict):
        urls = ft_container.get("fullTextUrl")
        if isinstance(urls, list):
            for entry in urls:
                if isinstance(entry, dict):
                    u = str(entry.get("url") or "").strip()
                    if u.startswith(("https://", "http://")):
                        return u
    return "https://europepmc.org/"


def parse_europe_pmc_json(raw_bytes: bytes, max_hits: int = 10) -> list[LiteratureHit]:
    """Parse Europe PMC search JSON payload into clean LiteratureHit objects."""
    try:
        payload = json.loads(raw_bytes.decode("utf-8", errors="replace"))
    except json.JSONDecodeError:
        return []
    if not isinstance(payload, dict):
        return []
    res_list = payload.get("resultList")
    if not isinstance(res_list, dict):
        return []
    items = res_list.get("result")
    if not isinstance(items, list):
        return []

    hits: list[LiteratureHit] = []
    for item in items[: max(1, min(10, max_hits))]:
        if not isinstance(item, dict):
            continue
        pmid = str(item.get("pmid") or "").strip()
        pmcid = str(item.get("pmcid") or "").strip()
        raw_id = str(item.get("id") or "").strip()
        paper_id = pmcid or pmid or raw_id
        if not paper_id:
            continue
        doi = str(item.get("doi") or "").strip()
        title = strip_markup(str(item.get("title") or "Untitled article"))
        journal = str(item.get("journalTitle") or "").strip()
        if not journal:
            j_info = item.get("journalInfo")
            if isinstance(j_info, dict):
                j_obj = j_info.get("journal")
                if isinstance(j_obj, dict):
                    journal = str(j_obj.get("title") or j_obj.get("medlineAbbreviation") or "").strip()
        pub_year = str(item.get("pubYear") or "").strip()
        if not pub_year:
            j_info = item.get("journalInfo")
            if isinstance(j_info, dict) and j_info.get("yearOfPublication"):
                pub_year = str(j_info["yearOfPublication"]).strip()
        abstract_clean = strip_markup(str(item.get("abstractText") or ""))
        is_oa = str(item.get("isOpenAccess") or "").upper() == "Y" or bool(pmcid)
        url = _canonical_paper_url(item, doi=doi, pmid=pmid, pmcid=pmcid)
        hits.append(
            LiteratureHit(
                paper_id=paper_id,
                pmid=pmid,
                pmcid=pmcid,
                doi=doi,
                title=title,
                journal=journal,
                pub_year=pub_year,
                abstract_text=abstract_clean,
                url=url,
                is_open_access=is_oa,
            )
        )
    return hits


def extract_xml_passages(
    xml_bytes: bytes, keywords: list[str], max_chars: int = 3600
) -> str:
    """Parse Europe PMC JATS fullTextXML safely and keep passages matching keywords."""
    xml_text = xml_bytes.decode("utf-8", errors="replace")
    # Strip DOCTYPE (including internal DTD subsets) and ENTITY declarations before parsing.
    xml_clean = re.sub(
        r"<!DOCTYPE\b[^>\[]*(?:\[[^\]]*\])?\s*>",
        "",
        xml_text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    xml_clean = re.sub(r"<!ENTITY[^>]*>", "", xml_clean, flags=re.IGNORECASE)
    try:
        root = ET.fromstring(xml_clean)
    except ET.ParseError:
        return ""

    blocks: list[str] = []
    for elem in root.iter():
        tag = elem.tag.split("}")[-1].lower()
        if tag in ("p", "td", "th", "title"):
            txt = strip_markup("".join(elem.itertext()))
            if len(txt) >= 25:
                blocks.append(txt)

    if not blocks:
        return ""

    kw_low = [k.lower() for k in keywords if len(k) >= 2]
    scored: list[tuple[int, int, str]] = []
    for idx, blk in enumerate(blocks):
        b_low = blk.lower()
        kw_hits = sum(1 for k in kw_low if k in b_low)
        has_digit = 1 if any(ch.isdigit() for ch in blk) else 0
        if kw_hits > 0 or has_digit > 0:
            scored.append((kw_hits * 3 + has_digit, -idx, blk))

    scored.sort(reverse=True)
    chosen: list[str] = []
    seen_blk: set[str] = set()
    total_len = 0
    for _, _, blk in scored:
        if blk in seen_blk:
            continue
        seen_blk.add(blk)
        if total_len + len(blk) + 1 > max_chars and chosen:
            break
        chosen.append(blk)
        total_len += len(blk) + 1
    return "\n".join(chosen)


class EuropePMCSource:
    """Polite Europe PMC REST client supporting search and open-access fullTextXML."""

    def __init__(self, fetch_fn: FetchFn | None = None, base_url: str = EUROPE_PMC_REST_BASE) -> None:
        self._fetch: FetchFn = fetch_fn if fetch_fn is not None else default_http_fetch
        self._base_url = base_url.rstrip("/")

    def search(
        self, query: str, max_hits: int = 10, timeout: float = DEFAULT_SEARCH_TIMEOUT_S
    ) -> list[LiteratureHit]:
        """Query Europe PMC REST search (format=json, resultType=core, pageSize<=10)."""
        capped = max(1, min(10, int(max_hits)))
        params = urllib.parse.urlencode(
            {
                "query": query.strip() or "procalcitonin sepsis",
                "format": "json",
                "resultType": "core",
                "pageSize": str(capped),
            }
        )
        url = f"{self._base_url}/search?{params}"
        raw = self._fetch(url, {"Accept": "application/json"}, timeout)
        return parse_europe_pmc_json(raw, max_hits=capped)

    def fetch_full_text(
        self, paper_id: str, keywords: list[str], timeout: float = DEFAULT_SEARCH_TIMEOUT_S
    ) -> str:
        """Fetch {PMCID}/fullTextXML for open-access articles and cut to matching passages."""
        clean_id = paper_id.strip()
        if not clean_id.upper().startswith("PMC"):
            return ""
        url = f"{self._base_url}/{urllib.parse.quote(clean_id)}/fullTextXML"
        raw = self._fetch(url, {"Accept": "application/xml"}, timeout)
        return extract_xml_passages(raw, keywords=keywords)


def format_literature_error(exc: BaseException) -> str:
    """Convert network or HTTP exceptions from Europe PMC into plain user messages."""
    if isinstance(exc, TimeoutError):
        return (
            "Literature search timed out after 20 seconds. Check your internet connection, "
            "switch to Paste text mode, or use Step 1 validated sources."
        )
    if isinstance(exc, urllib.error.HTTPError):
        return (
            f"Europe PMC returned HTTP {exc.code}. Try again later, switch to Paste text mode, "
            "or use Step 1 validated offline sources."
        )
    if isinstance(exc, urllib.error.URLError):
        return (
            "Literature search is offline (could not reach Europe PMC). Connect to the internet, "
            "switch to Paste text mode, or use Step 1 validated offline sources."
        )
    return "Literature search failed cleanly. Switch to Paste text mode or use Step 1 validated offline sources."


__all__ = [
    "DEFAULT_SEARCH_TIMEOUT_S",
    "EUROPE_PMC_REST_BASE",
    "EuropePMCSource",
    "FetchFn",
    "LiteratureHit",
    "LiteratureSearchSource",
    "POLITE_USER_AGENT",
    "build_keyword_query",
    "default_http_fetch",
    "extract_xml_passages",
    "format_literature_error",
    "parse_europe_pmc_json",
    "strip_markup",
]
