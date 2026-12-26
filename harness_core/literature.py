"""Reproducible catalogue search, venue classification and bibliography provenance."""
import csv
from datetime import datetime, timezone
import io
import os
import re
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

from . import GateFailure, canonical, closed, digest, file, load, parse_json, read, require, save_state, load_state, write, writer
from .schemas import VENUES, citation, fields, names, norm, number, text

SOURCES = ("semantic_scholar", "openalex", "crossref", "arxiv")
RECORDS = "literature/records.json"
CSV = "literature/verification_table.csv"
BIB = "paper/refs.bib"
ALIASES = {
    "ICML": "international conference on machine learning",
    "NEURIPS": "neural information processing systems",
    "ICLR": "international conference on learning representations",
    "EMNLP": "empirical methods in natural language processing",
    "NAACL": "north american chapter of the association for computational linguistics",
    "ACL": "annual meeting of the association for computational linguistics",
    "CVPR": "computer vision and pattern recognition",
    "ICCV": "international conference on computer vision",
    "ECCV": "european conference on computer vision",
    "ACM MM": "acm international conference on multimedia",
    "AAAI": "aaai conference on artificial intelligence",
    "IJCAI": "international joint conference on artificial intelligence",
    "KDD": "knowledge discovery and data mining",
    "SIGIR": "research and development in information retrieval",
    "COLT": "conference on learning theory",
    "ALT": "algorithmic learning theory",
    "AISTATS": "artificial intelligence and statistics",
    "JMLR": "journal of machine learning research",
    "TACL": "transactions of the association for computational linguistics",
    "TMLR": "transactions on machine learning research",
}


def identify_venue(label):
    if not label:
        return ""
    s = norm(label)
    if re.search(r"arxiv|preprint|workshop|findings|tutorial|demo track|companion|symposium", s):
        return ""
    if s.upper() in VENUES:
        return s.upper()
    if re.fullmatch(r"nips(?: 20\d\d)?", s):
        return "NEURIPS"
    for venue, phrase in ALIASES.items():
        if phrase in s or re.fullmatch(r"(?:proceedings of (?:the )?)?(?:20\d\d )?"+re.escape(venue.casefold())
                                       +r"(?: ?20\d\d)?", s):
            return venue
    return ""


def _get(url, headers):
    for attempt in range(4):
        try:
            with urlopen(Request(url, headers=headers), timeout=25) as resp:
                raw = resp.read(12_000_001)
                require(len(raw) <= 12_000_000, "catalogue response too large")
                return raw
        except HTTPError as exc:
            if exc.code not in (429, 502, 503, 504) or attempt == 3:
                raise GateFailure(f"catalogue HTTP {exc.code}") from None
            delay = exc.headers.get("Retry-After", "")
            time.sleep(min(60, int(delay)) if delay.isdigit() else 2**attempt)


def _clean(s):
    return " ".join(str(s or "").split())


def _candidate(title, year, venue, authors, doi="", arxiv=""):
    return dict(title=_clean(title), year=year, venue=_clean(venue),
                authors=[_clean(a) for a in authors if _clean(a)], doi=_clean(doi), arxiv=_clean(arxiv))


def _extract(source, raw):
    if source == "arxiv":
        require(b"<!DOCTYPE" not in raw and b"<!ENTITY" not in raw, "unsafe Atom feed")
        for x in ET.fromstring(raw).findall("{*}entry"):
            yield _candidate(x.findtext("{*}title"), (x.findtext("{*}published") or "")[:4], "arXiv",
                             [a.findtext("{*}name") for a in x.findall("{*}author")],
                             x.findtext("{*}doi"), (x.findtext("{*}id") or "").split("/abs/")[-1])
        return
    obj = parse_json(raw)
    if source == "semantic_scholar":
        for x in obj["data"]:
            ids = x.get("externalIds") or {}
            yield _candidate(x.get("title"), x.get("year"), x.get("venue"),
                             [a.get("name") for a in x.get("authors") or []], ids.get("DOI"), ids.get("ArXiv"))
    elif source == "openalex":
        for x in obj["results"]:
            v = (x.get("primary_location") or {}).get("source") or {}
            if not x.get("is_retracted"):
                yield _candidate(x.get("title"), x.get("publication_year"), v.get("display_name"),
                                 [(a.get("author") or {}).get("display_name") for a in x.get("authorships") or []],
                                 x.get("doi"))
    elif source == "crossref":
        for x in obj["message"]["items"]:
            date = x.get("published") or x.get("issued") or {}
            venue = (x.get("container-title") or [""])[0]
            if x.get("type") in ("posted-content", "peer-review"):
                venue = ""
            yield _candidate((x.get("title") or [""])[0], date.get("date-parts", [[None]])[0][0], venue,
                             [a.get("name") or (a.get("given","")+" "+a.get("family",""))
                              for a in x.get("author") or []], x.get("DOI"))


@closed
def search(source, query, limit):
    require(source in SOURCES, "unknown index")
    headers = {"User-Agent": "TryceResearch/1.0 (bibliographic research)"}
    if source == "semantic_scholar":
        base = "https://api.semanticscholar.org/graph/v1/paper/search?"
        params = dict(query=query, limit=limit, fields="title,authors,year,venue,externalIds")
        if os.getenv("SEMANTIC_SCHOLAR_API_KEY"):
            headers["x-api-key"] = os.environ["SEMANTIC_SCHOLAR_API_KEY"]
    elif source == "openalex":
        base = "https://api.openalex.org/works?"
        params = {"search":query, "per-page":limit}
        if os.getenv("OPENALEX_API_KEY"):
            params["api_key"] = os.environ["OPENALEX_API_KEY"]
    elif source == "crossref":
        base = "https://api.crossref.org/works?"
        params = {"query.bibliographic":query, "rows":limit}
    else:
        base = "https://export.arxiv.org/api/query?"
        params = dict(search_query="all:"+query, max_results=limit, sortBy="relevance")
    return list(_extract(source, _get(base+urlencode(params), headers)))


def _key(title):
    return re.sub(r"[\W_]+", "", norm(title))


def _validate(raw, source, year):
    fields(raw, "title year authors venue doi arxiv", "paper", "")
    title = text(raw["title"], "title")
    require(_key(title) and re.fullmatch(r"\d{4}",str(raw["year"])), "invalid publication")
    y = number(int(raw["year"]), "publication year", integer=True, lo=1800, hi=year)
    authors = raw["authors"]
    require(type(authors) is list and authors and all(text(a, "author") for a in authors), "missing authors")
    venue = raw["venue"]
    if venue:
        text(venue, "venue")
    doi = citation(raw["doi"]) if raw["doi"] else ""
    aid = citation(raw["arxiv"]) if raw["arxiv"] else ""
    require((doi or aid) and (not doi or doi.startswith("10.")) and (not aid or not aid.startswith("10.")),
            "invalid source identifier")
    require(source in SOURCES and (source != "arxiv" or aid) and
            (source not in ("openalex","crossref") or doi), "source provenance mismatch")
    accepted = identify_venue(venue) if source != "arxiv" else ""
    if doi.startswith("10.48550/arxiv."):
        accepted = ""
        aid = citation(doi.split("arxiv.")[1])
    return dict(title=title, year=y, venue=venue, authors=authors, doi=doi, arxiv=aid, source=source,
                top_venue=accepted, key="tr"+digest(_key(title).encode())[:14])


def _rank(records, year):
    return sorted(records, key=lambda r: (not (r["top_venue"] and r["year"] >= year-2),
                                         not r["top_venue"], -r["year"], r["key"]))


def _unique(records):
    seen = set()
    for row in records:
        ids = {"title:"+_key(row["title"])} | {row[k] for k in ("doi","arxiv") if row[k]}
        if not seen.intersection(ids):
            yield row
        seen.update(ids)


def tex_escape(s):
    symbols = {"\\":r"\textbackslash{}", "~":r"\textasciitilde{}", "^":r"\textasciicircum{}"}
    return "".join(symbols.get(c, "\\"+c if c in "&%$#_{}" else c) for c in s)


def _exports(rows):
    out = io.StringIO(newline="")
    writer_csv = csv.writer(out, lineterminator="\n")
    writer_csv.writerow(["key","source","doi","arxiv","year","venue","top_venue","doi_status","arxiv_status","verification","title"])
    bib = []
    for r in rows:
        key = r["key"]
        values = [r[k] for k in ("key","source","doi","arxiv","year","venue","top_venue")]
        values.extend(["reported" if r[k] else "absent" for k in ("doi","arxiv")])
        values.extend(["catalogue_match",r["title"]])
        writer_csv.writerow(["'"+v if isinstance(v,str) and v.startswith(("=","+","-","@")) else v for v in values])
        fields = {"author":" and ".join(r["authors"]), "title":r["title"], "year":str(r["year"]),
                  "howpublished":r["venue"] or "Online", "doi":r["doi"], "eprint":r["arxiv"],
                  "note":("doi: "+r["doi"]) if r["doi"] else "arXiv: "+r["arxiv"]}
        bib.append("@misc{"+key+",\n"+",\n".join("  "+k+" = {"+tex_escape(v)+"}" for k,v in fields.items() if v)+"\n}\n")
    return "\n".join(bib).encode(), out.getvalue().encode()


@closed
def collect(root, query, limit=50, sources=SOURCES, append=False):
    """Search independent catalogues. Only commit a complete, deduplicated bibliography."""
    from .state_machine import _active
    from .schemas import STAGES
    require(_active(root)["current_stage"] in STAGES[:5], "references frozen for review")
    queries = query if isinstance(query, list) else [query]
    require(queries and type(append) is bool, "invalid literature request")
    for q in queries:
        text(q,"query",high=500)
    number(limit, "literature limit", integer=True, lo=35, hi=80)
    names(list(sources),"catalogues")
    require(set(sources) <= set(SOURCES), "unknown catalogue")
    year = datetime.now(timezone.utc).year
    valid, rejected, warnings = [], 0, []
    for index, q in enumerate(queries,1):
        for source in sources:
            try:
                batch = list(search(source, q, limit))
            except Exception as exc:
                # Provider exceptions may contain credentials or signed URLs.
                warnings.append({"source":source, "query_index":index, "error":type(exc).__name__})
                continue
            for raw in batch:
                try:
                    valid.append(_validate(raw, source, year))
                except (GateFailure, ValueError, TypeError, KeyError):
                    rejected += 1
    with writer(root):
        state = _active(root)
        require(state["current_stage"] in STAGES[:5], "references frozen for review")
        if read(root, BIB).strip() and not file(root, RECORDS).exists():
            raise GateFailure("preserve existing unverified refs.bib before importing")
        old = []
        if append and (state["bibliography_sha256"] or file(root, RECORDS).exists()):
            old = _verified_rows(root,year)
        # Preserve keys already used in the manuscript. Limit applies to the new batch.
        merged = list(_unique(old + _rank(valid,year)))
        rows = _rank(merged[:min(80,len(old)+limit)],year)
        require(valid and len(rows) >= 35, f"no valid results or less than 35 distinct catalogue matches; warnings={warnings}")
        bib, csv_bytes = _exports(rows)
        write(root, RECORDS, rows)
        write(root, BIB, bib)
        write(root, CSV, csv_bytes)
        state["bibliography_sha256"] = digest(read(root,RECORDS))
        save_state(root,state)
    return {"matched":len(rows), "warnings":warnings, "rejected":rejected, "recent_top":sum(bool(r["top_venue"]) and
            r["year"] >= year-2 for r in rows)}


def _verified_rows(root, year):
    require(load_state(root)["bibliography_sha256"] == digest(read(root,RECORDS)),
            "literature provenance changed since retrieval")
    rows = load(root, RECORDS)
    require(type(rows) is list and 35 <= len(rows) <= 80, "G4 requires 35–80 verified references")
    for r in rows:
        raw = {k:r[k] for k in ("title","year","authors","venue","doi","arxiv")}
        require(canonical(_validate(raw,r["source"],year)) == canonical(r), "bibliographic record drift")
    require(len(list(_unique(rows))) == len(rows), "duplicate citation")
    bib, csv_bytes = _exports(rows)
    require(read(root,BIB) == bib and read(root,CSV) == csv_bytes, "BibTeX or verification table drift")
    return rows


@closed
def verify_bibliography(root, cited=None):
    year = datetime.now(timezone.utc).year
    rows = _verified_rows(root,year)
    keys = {r["key"] for r in rows}
    if cited is not None:
        require(set(cited) <= keys, "undefined citation")
        rows = [r for r in rows if r["key"] in cited]
    recent = sum(bool(r["top_venue"]) and r["year"] >= year-2 for r in rows)
    require(len(rows) >= 35 and recent*5 >= len(rows)*2, "G4: need 35 citations and 40% recent top venues")
    return {"cited":len(rows), "recent_top":recent}
