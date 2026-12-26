"""Make a Word file of an exam or of its solution."""

import re
from io import BytesIO

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt
from writer import TYPES, points

SPACE = {"short_answer": 5, "calculation": 11, "design": 16, "code": 9, "figure": 8}


def clean(text: str) -> str:
    """Word files cannot hold control characters."""
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "", text)


def add_text(doc, text: str, first: str = "", indent: float = 0) -> None:
    """Paragraphs, with code between lines of three backticks. first is a bold start."""
    for n, part in enumerate(re.split(r"^```.*$\n?", clean(text), flags=re.M)):
        if n % 2:
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.3 + indent)
            run = p.add_run(part.rstrip("\n"))
            run.font.name, run.font.size = "Courier New", Pt(10)
            continue
        for line in part.strip("\n").split("\n") if part.strip() else []:
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(indent)
            p.paragraph_format.space_after = Pt(4)
            if first:
                p.add_run(first).bold = True
                first = ""
            p.add_run(line)
    if first:
        doc.add_paragraph().add_run(first).bold = True


def make_word(exam: dict, figures: dict[str, bytes], solution: bool) -> bytes:
    doc = Document()
    for section in doc.sections:
        section.left_margin = section.right_margin = Inches(1)
        section.top_margin = section.bottom_margin = Inches(0.9)
    doc.styles["Normal"].font.name = "Times New Roman"
    doc.styles["Normal"].font.size = Pt(11)
    questions = exam["questions"]
    total = sum(points(q) for q in questions)

    title = f"{exam['course']} {exam['title']}" + (" Solution" if solution else "")
    for text, size in ((title, 16), (exam["semester"], 12)):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(clean(text))
        run.bold, run.font.size = True, Pt(size)
    if not solution:
        doc.add_paragraph(
            "Name: ______________________________        Student ID: ________________"
        )
    line = f"Total: {total:g} points"
    if exam["minutes"]:
        line += f"        Time: {exam['minutes']:g} minutes"
    doc.add_paragraph(line)

    last = ""
    for n, q in enumerate(questions, 1):
        if q["type"] != last:
            last = q["type"]
            group = [points(x) for x in questions if x["type"] == last]
            p = doc.add_paragraph()
            p.paragraph_format.space_before, p.paragraph_format.keep_with_next = Pt(12), True
            run = p.add_run(f"{TYPES[last]} ({sum(group):g} point{'' if sum(group) == 1 else 's'})")
            run.bold, run.font.size = True, Pt(13)
        worth = points(q)
        add_text(doc, q["question"], f"{n}. ({worth:g} point{'' if worth == 1 else 's'}) ")
        if figures.get(q["uid"]):
            doc.add_picture(BytesIO(figures[q["uid"]]), width=Inches(5))
            doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif q["figure_description"]:
            add_text(doc, f"[Add the figure here: {q['figure_description']}]")
        for letter, option in zip("ABCDEFGH", q["options"], strict=False):
            add_text(doc, option, f"{letter}. ", 0.3)
        if solution:
            add_text(doc, q["answer"], "Answer: ")
            for r in q["rubric"]:
                p = doc.add_paragraph(style="List Bullet")
                p.add_run(clean(f"{r['points']:g}: {r['criterion']}"))
        elif q["type"] == "true_false":
            add_text(doc, "True          False", indent=0.3)
        elif exam["kind"] != "Homework" and q["type"] in SPACE:
            for _ in range(SPACE[q["type"]]):
                doc.add_paragraph()
    out = BytesIO()
    doc.save(out)
    return out.getvalue()
