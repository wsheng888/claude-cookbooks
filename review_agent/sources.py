"""Read drafts (Overleaf zip, LaTeX, Word, PDF) and requirements (web pages, PDF, text)."""

import ipaddress
import re
import socket
import zipfile
from dataclasses import dataclass, field
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path, PurePosixPath
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree

import requests
from pypdf import PdfReader

MAX_FILE = 100_000_000
MAX_TEXT = 1_500_000  # characters in one request, well inside a 1M token context window
MAX_PDF_PAGES = 150  # longer PDFs are sent as text, because every page image costs tokens
MAX_PDF_BYTES = 30_000_000
MAX_BIB = 300_000
MAX_TEX = 10_000_000


class Problem(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


@dataclass
class Draft:
    text: str = ""  # what Claude reads
    raw: str = ""  # everything, to check that a quoted passage is really there
    pdfs: list[bytes] = field(default_factory=list)
    facts: list[str] = field(default_factory=list)
    used: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


def pdf_text(data: bytes, name: str) -> tuple[str, list[str], int]:
    """Return the text with page marks, facts that need no model, and the page count."""
    try:
        reader = PdfReader(BytesIO(data))
        pages = [page.extract_text() or "" for page in reader.pages]
        sizes = {
            tuple(round(float(x) / 72, 2) for x in (p.mediabox.width, p.mediabox.height))
            for p in reader.pages
        }
        author = str((reader.metadata or {}).get("/Author") or "").strip()
    except Exception as error:
        raise Problem(f"{name} could not be read as a PDF: {error}") from None
    words = sum(len(p.split()) for p in pages)
    facts = [
        f"{name}: {len(pages)} pages, about {words} words, "
        f"page size {', '.join(f'{w} x {h} inches' for w, h in sorted(sizes))}."
    ]
    if author:
        facts.append(f"{name}: the PDF properties name the author: {author}")
    text = "\n".join(f"[page {n}]\n{p}" for n, p in enumerate(pages, 1))
    return text, facts, len(pages)


def word_text(data: bytes, name: str) -> str:
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    try:
        with zipfile.ZipFile(BytesIO(data)) as z:
            if z.getinfo("word/document.xml").file_size > 50_000_000:
                raise Problem(f"{name} is too large.")
            xml = z.read("word/document.xml")
            if b"<!DOCTYPE" in xml:  # Word never writes this, and it can hide XML attacks
                raise Problem(f"{name} could not be read as a Word file.")
            root = ElementTree.fromstring(xml)  # noqa: S314
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError):
        raise Problem(f"{name} could not be read as a Word file.") from None
    lines = ["".join(t.text or "" for t in p.iter(f"{w}t")) for p in root.iter(f"{w}p")]
    return "\n".join(lines)


def drop_comments(tex: str) -> str:
    """Remove LaTeX comments, so that old text in them is not reviewed."""
    lines = []
    for line in tex.splitlines():
        kept = re.sub(r"(?<!\\)((?:\\\\)*)%.*", r"\1", line)
        if kept.strip() or not line.strip():
            lines.append(kept)
    return "\n".join(lines)


def latex_project(files: dict[str, str], every_root: bool) -> tuple[list[str], list[str]]:
    """Follow the input commands from the main file. Return the files used and not used."""

    def reach(root: str) -> list[str]:
        base, seen, queue = PurePosixPath(root).parent, [], [root]
        while queue:
            name = queue.pop(0)
            if name in seen:
                continue
            seen.append(name)
            tex = drop_comments(files[name])
            found = re.findall(r"\\(?:input|include|subfile)\s*\{([^}]+)\}", tex)
            found += [
                a + "/" + b
                for a, b in re.findall(r"\\(?:sub)?import\*?\{([^}]*)\}\{([^}]+)\}", tex)
            ]
            bibs = re.findall(r"\\(?:bibliography|addbibresource)(?:\[[^]]*\])?\{([^}]+)\}", tex)
            found += [b.strip() for group in bibs for b in group.split(",")]
            for item in found:
                item = item.strip().replace("//", "/").removeprefix("./")
                options = [
                    str(folder / (item + end))
                    for folder in (base, PurePosixPath(name).parent)
                    for end in ("", ".tex", ".bib")
                ]
                queue += [o for o in options if o in files][:1]
        return seen

    roots = [n for n, t in files.items() if r"\documentclass" in drop_comments(t)]
    if not roots:
        return list(files), []
    projects = {r: reach(r) for r in roots}
    if not every_root:

        def order(root: str):
            is_main = PurePosixPath(root).name.lower() == "main.tex"
            return (is_main, sum(len(files[f]) for f in projects[root]))

        best = max(roots, key=order)
        projects = {best: projects[best]}
    used = list(dict.fromkeys(f for group in projects.values() for f in group))
    return used, [f for f in files if f not in used]


def read_zip(data: bytes, name: str, every_root: bool, draft: Draft) -> None:
    files, size = {}, 0
    try:
        with zipfile.ZipFile(BytesIO(data)) as z:
            for info in z.infolist():
                path = PurePosixPath(info.filename)
                if path.parts[:1] == ("__MACOSX",) or path.name.startswith("."):
                    continue
                if path.suffix.lower() in (".tex", ".bib"):
                    size += info.file_size
                    if size > MAX_TEX:
                        raise Problem(f"{name} has too much LaTeX text.")
                    files[str(path)] = z.read(info).decode("utf-8", errors="replace")
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError):
        raise Problem(f"{name} could not be opened as a zip file.") from None
    if not any(f.endswith(".tex") for f in files):
        raise Problem(
            f"{name} has no LaTeX files. Download the source from Overleaf, or use a PDF."
        )
    used, skipped = latex_project(files, every_root)
    add_latex(draft, {f: files[f] for f in used})
    draft.skipped += skipped


def add_latex(draft: Draft, files: dict[str, str]) -> None:
    for name, text in files.items():
        shown = drop_comments(text)
        if name.lower().endswith(".bib") and len(shown) > MAX_BIB:
            shown = shown[:MAX_BIB]
            draft.facts.append(f"{name} is long. Only its first part is included.")
        draft.text += f"\n[file {name}]\n{shown}\n"
        draft.raw += "\n" + text
        draft.used.append(name)


def read_draft(paths: list[Path], every_root: bool) -> Draft:
    draft, pdfs = Draft(), []
    for path in paths:
        data, kind = path.read_bytes(), path.suffix.lower()
        if kind == ".zip":
            read_zip(data, path.name, every_root, draft)
        elif kind == ".tex":
            add_latex(draft, {path.name: data.decode("utf-8", errors="replace")})
        elif kind == ".docx":
            text = word_text(data, path.name)
            draft.text += f"\n[file {path.name}]\n{text}\n"
            draft.raw += "\n" + text
            draft.used.append(path.name)
        else:
            pdfs.append((path.name, data))
    has_source = bool(draft.text)
    for name, data in pdfs:
        text, facts, pages = pdf_text(data, name)
        draft.facts += facts
        draft.raw += "\n" + text
        draft.used.append(name)
        if pages <= MAX_PDF_PAGES and len(data) <= MAX_PDF_BYTES:
            draft.pdfs.append(data)
        elif has_source:
            draft.facts.append(f"{name} is long, so its pages were not looked at.")
        elif len(text.split()) < 20 * pages:
            raise Problem(f"{name} is long and has almost no text. Is it a scan?")
        else:
            draft.text += f"\n[file {name}]\n{text}\n"
    if not pdfs:
        draft.facts.append("There is no PDF, so page count and layout are unknown.")
    if len(draft.text) > MAX_TEXT:
        raise Problem("The draft is too long to review in one go. Upload it in parts.")
    return draft


def squeeze(text: str) -> str:
    """Ignore spaces, line breaks and hyphens, which differ between a PDF and its source."""
    return re.sub(r"[\s\-\u00ad]+", "", text)


class PageText(HTMLParser):
    HIDDEN = {"script", "style", "noscript", "svg", "template", "head"}
    BLOCKS = {"p", "div", "li", "br", "tr", "section", "article", "table", "h1", "h2", "h3", "h4"}

    def __init__(self):
        super().__init__()
        self.parts, self.hidden = [], 0

    def handle_starttag(self, tag, attrs):
        self.hidden += tag in self.HIDDEN
        if tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.HIDDEN and self.hidden:
            self.hidden -= 1

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def check_public(url: str) -> None:
    """The page may only fetch public web addresses, never something on your own network."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise Problem("Use a full web address that starts with https://")
    try:
        found = socket.getaddrinfo(parts.hostname, parts.port or 443, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError, ValueError):
        raise Problem(f"{parts.hostname} was not found. Check the address.") from None
    if not all(ipaddress.ip_address(a[4][0].split("%")[0]).is_global for a in found):
        raise Problem("This address is not on the public web.")


def fetch(url: str) -> tuple[str, bytes]:
    """Return ("pdf", bytes) or ("txt", text bytes) for a public web address."""
    advice = "Save the page as a PDF and upload it instead."
    session = requests.Session()
    session.headers["User-Agent"] = "Mozilla/5.0 (compatible; review-agent)"
    try:
        for _ in range(6):
            check_public(url)
            with session.get(url, timeout=30, stream=True, allow_redirects=False) as reply:
                if reply.is_redirect:
                    url = urljoin(url, reply.headers["Location"])
                    continue
                if reply.status_code != 200:
                    raise Problem(f"The website answered with error {reply.status_code}. {advice}")
                data = b""
                for chunk in reply.iter_content(65536):
                    data += chunk
                    if len(data) > MAX_PDF_BYTES:
                        raise Problem(f"This file is too large. {advice}")
                kind = reply.headers.get("Content-Type", "").lower()
                encoding = reply.encoding if "charset" in kind else "utf-8"
                break
        else:
            raise Problem(f"This address redirects too many times. {advice}")
    except requests.RequestException as error:
        raise Problem(f"The page could not be opened ({type(error).__name__}). {advice}") from None
    if data[:5] == b"%PDF-":
        return "pdf", data
    if "html" not in kind and "text/" not in kind:
        raise Problem(f"This is not a web page or a PDF. {advice}")
    text = data.decode(encoding or "utf-8", errors="replace")
    if "html" in kind:
        parser = PageText()
        parser.feed(text)
        text = "".join(parser.parts)
    text = re.sub(r"[ \t\xa0]+", " ", text)
    text = re.sub(r"\s*\n\s*", "\n", text).strip()
    if len(text) < 500:
        raise Problem(f"This page has almost no text, or needs a login. {advice}")
    return "txt", f"Web page: {url}\n{text}\n".encode()
