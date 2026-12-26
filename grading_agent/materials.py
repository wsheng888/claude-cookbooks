"""Read lectures, labs and old exams as text, and draw the pages of a PDF as pictures."""

import re
import threading
import zipfile
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree

import pypdfium2
from pypdf import PdfReader
from storage import Problem

CODE = {".txt", ".md", ".c", ".h", ".cpp", ".hpp", ".ino", ".py", ".s", ".asm", ".launch", ".yaml"}
OFFICE = {".pdf", ".pptx", ".docx"}
IMAGES = {".png", ".jpg", ".jpeg", ".webp"}
PICTURE_EDGE = 1200  # pixels on the long side, enough to read the labels of a circuit
drawing = threading.Lock()  # pdfium can only do one thing at a time


def natural(name: str) -> list:
    """Sort Lecture 2 before Lecture 10."""
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", name)]


def xml_text(data: bytes, paragraph: str, run: str) -> str:
    if b"<!DOCTYPE" in data:  # Office never writes this, and it can hide XML attacks
        raise ValueError("unexpected DOCTYPE")
    root = ElementTree.fromstring(data)  # noqa: S314
    return "\n".join("".join(t.text or "" for t in p.iter(run)) for p in root.iter(paragraph))


def pages_of(path: Path) -> list[str]:
    """The text of every page or slide. Word and code files count as one page."""
    kind = path.suffix.lower()
    try:
        if kind == ".pdf":
            return [p.extract_text() or "" for p in PdfReader(path).pages]
        if kind in CODE:
            return [path.read_text(encoding="utf-8", errors="replace")]
        with zipfile.ZipFile(BytesIO(path.read_bytes())) as z:
            if sum(i.file_size for i in z.infolist() if i.filename.endswith(".xml")) > 200_000_000:
                raise Problem(f"{path.name} is too large.")
            if kind == ".docx":
                w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
                return [xml_text(z.read("word/document.xml"), f"{w}p", f"{w}t")]
            a = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
            slides = [n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]
            return [xml_text(z.read(n), f"{a}p", f"{a}t") for n in sorted(slides, key=natural)]
    except Problem:
        raise
    except Exception as error:
        raise Problem(f"{path.name} could not be read: {error}") from None


def page_pictures(path: Path) -> list[tuple[bytes, int, int]]:
    """Every page of a PDF as (JPEG, width, height). Other files have none."""
    if path.suffix.lower() != ".pdf":
        return []
    pictures = []
    try:
        with drawing:
            pdf = pypdfium2.PdfDocument(path)
            try:
                for page in pdf:
                    bitmap = page.render(scale=PICTURE_EDGE / max(page.get_size()))
                    image = bitmap.to_pil().convert("RGB")
                    out = BytesIO()
                    image.save(out, "JPEG", quality=80)
                    pictures.append((out.getvalue(), *image.size))
            finally:
                pdf.close()
    except Exception as error:
        raise Problem(f"The pages of {path.name} could not be drawn: {error}") from None
    return pictures


def as_text(path: Path, with_pictures: bool = False) -> str:
    """with_pictures: the pages are sent as pictures too, so a scanned PDF is fine."""
    pages = pages_of(path)
    seen = with_pictures and path.suffix.lower() == ".pdf"
    if (
        not seen
        and path.suffix.lower() in OFFICE
        and sum(len(p.split()) for p in pages) < 5 * len(pages)
    ):
        raise Problem(f"{path.name} has almost no text. It may be a scan or only pictures.")
    unit = {".pdf": "page", ".pptx": "slide"}.get(path.suffix.lower())
    if not unit:
        return "\n".join(pages)
    return "\n".join(f"[{unit} {n}]\n{p}" for n, p in enumerate(pages, 1))
