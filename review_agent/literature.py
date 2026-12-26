"""Check a draft against published work: look up its references, search the web and read papers."""

import re
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from urllib.parse import quote
from xml.etree import ElementTree

import requests
from pydantic import BaseModel
from sources import Problem, fetch, pdf_text

MAX_REFERENCES = 300
MAX_PAPER = 45_000  # characters of one paper, about 11,000 tokens
OPEN_PAPER = {
    "name": "open_paper",
    "description": (
        "Read the text of a paper or web page. Only addresses from your search results or from "
        "<reference_lookup> work. It returns the first part of the text, without figures. Pages "
        "of some publishers cannot be opened: then look for a version on arXiv or a home page."
    ),
    "input_schema": {
        "type": "object",
        "properties": {"url": {"type": "string"}},
        "required": ["url"],
    },
}


class Reference(BaseModel):
    label: str
    title: str
    first_author: str
    year: str
    venue: str
    doi: str
    arxiv: str


class References(BaseModel):
    references: list[Reference]


def same_address(url: str) -> str:
    """The same arXiv paper has several addresses, so compare only its number."""
    paper = re.search(r"arxiv\.org/(?:abs|pdf|html)/(\d{4}\.\d{4,5})", url)
    if paper:
        return f"arxiv {paper[1]}"
    return re.sub(r"^https?://(www\.)?", "", url.strip()).split("#")[0].rstrip("/").lower()


def alike(one: str, two: str) -> float:
    a, b = (re.sub(r"\W+", " ", re.sub(r"<[^>]+>", "", t)).lower().strip() for t in (one, two))
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def crossref(ref: dict) -> dict | None:
    """The best match in Crossref, a free register of published papers and books."""
    base = "https://api.crossref.org/works"
    if ref["doi"]:
        reply = requests.get(f"{base}/{quote(ref['doi'], safe='')}", timeout=30)
        items = [reply.json()["message"]] if reply.status_code == 200 else []
    else:
        words = f"{ref['title']} {ref['first_author']}"
        reply = requests.get(base, params={"query.bibliographic": words, "rows": 5}, timeout=30)
        reply.raise_for_status()
        items = reply.json()["message"]["items"]
    found = []
    for item in items:
        people = item.get("author") or [{}]
        found.append(
            {
                "title": " ".join(item.get("title") or [""]),
                "first_author": people[0].get("family") or people[0].get("name") or "",
                "year": str((item.get("issued", {}).get("date-parts") or [[""]])[0][0] or ""),
                "venue": " ".join((item.get("container-title") or [""])[:1]),
                "url": item.get("URL", ""),
            }
        )
    return max(found, key=lambda f: alike(f["title"], ref["title"]), default=None)


def arxiv(numbers: list[str]) -> dict[str, dict]:
    """Look up arXiv numbers, all in one request, because arXiv asks for few requests."""
    reply = requests.get(
        "https://export.arxiv.org/api/query",
        params={"id_list": ",".join(numbers), "max_results": len(numbers)},
        timeout=60,
    )
    reply.raise_for_status()
    if b"<!DOCTYPE" in reply.content:
        return {}
    atom, found = "{http://www.w3.org/2005/Atom}", {}
    for entry in ElementTree.fromstring(reply.content).iter(f"{atom}entry"):  # noqa: S314
        address = entry.findtext(f"{atom}id") or ""
        number = re.search(r"abs/(\d{4}\.\d{4,5})", address)
        if number:
            found[number[1]] = {
                "title": " ".join((entry.findtext(f"{atom}title") or "").split()),
                "first_author": entry.findtext(f"{atom}author/{atom}name") or "",
                "year": (entry.findtext(f"{atom}published") or "")[:4],
                "venue": "arXiv",
                "url": address.replace("http://", "https://"),
            }
    return found


def look_up(references: list[Reference]) -> list[dict]:
    """Compare every reference with Crossref or arXiv. No model is used here."""
    refs = [r.model_dump() for r in references[:MAX_REFERENCES]]
    for ref in refs:
        number = re.search(r"\d{4}\.\d{4,5}", ref["arxiv"])
        ref["arxiv"] = number[0] if number else ""
    numbers = sorted({r["arxiv"] for r in refs if r["arxiv"]})
    try:
        preprints = arxiv(numbers) if numbers else {}
        reached = True
    except (requests.RequestException, ElementTree.ParseError):
        preprints, reached = {}, False

    def one(ref: dict) -> dict:
        cited = {k: v for k, v in ref.items() if v}
        if ref["arxiv"]:
            match = preprints.get(ref["arxiv"])
            if not reached:
                return {**cited, "status": "not looked up"}
        else:
            try:
                match = crossref(ref)
            except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
                return {**cited, "status": "not looked up"}
        if not match:
            return {**cited, "status": "not found"}
        if alike(match["title"], ref["title"]) >= 0.85:
            return {**cited, "status": "found", "register": match}
        # A number or DOI that leads to another paper is a mistake. A poor title match is not.
        wrong = ref["arxiv"] or ref["doi"]
        status = "the number leads to another title" if wrong else "not found"
        return {**cited, "status": status, **({"register": match} if wrong else {})}

    with ThreadPoolExecutor(max_workers=3) as pool:
        return list(pool.map(one, refs))


def open_paper(url: str, known: set[str]) -> str:
    """The text of a paper. Only known addresses, so a page cannot send Claude somewhere else."""
    place = same_address(url)
    if place not in known:
        raise Problem("This address is not in your search results. Search for the title first.")
    if place.startswith("arxiv "):
        url = f"https://arxiv.org/pdf/{place.split()[1]}"
    kind, data = fetch(url)
    text = pdf_text(data, "The paper")[0] if kind == "pdf" else data.decode("utf-8", "replace")
    if len(text) > MAX_PAPER:
        text = text[:MAX_PAPER] + "\n[The rest was left out.]"
    return text
