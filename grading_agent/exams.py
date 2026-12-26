"""The Write part of the web page: courses, lectures, question banks and exams."""

import base64
import json
import re
import secrets
import shutil
from datetime import datetime
from pathlib import Path

import storage
import writer
from materials import CODE, IMAGES, OFFICE, as_text, natural, page_pictures
from pydantic import BaseModel, Field, ValidationError
from storage import Problem, busy, get_client, lock, read_json, running, start, write_json
from word_export import make_word
from writer import KINDS, TYPES, points

MAX_FILE = 60_000_000
ALLOWED = {
    "lectures": OFFICE,
    "labs": OFFICE | CODE,
    "past": {".pdf", ".docx"} | IMAGES,
}
MEDIA = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}
WORD = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


class Item(BaseModel):
    points: float = Field(gt=0)
    criterion: str = Field(min_length=1)


class ExamQuestion(BaseModel):
    uid: str = Field(pattern=r"^[0-9a-f]{12}$")
    type: writer.TypeName
    topic: str
    source: str
    difficulty: str
    minutes: float
    question: str = Field(min_length=1)
    options: list[str]
    figure_svg: str
    figure_description: str
    answer: str = Field(min_length=1)
    rubric: list[Item] = Field(min_length=1)
    note: str = ""


class Plan(BaseModel):
    kind: str
    title: str = Field(min_length=1, max_length=100)
    semester: str = Field(min_length=1, max_length=50)
    first: int = Field(ge=1)
    last: int = Field(ge=1)
    counts: dict[writer.TypeName, int]
    total: float = Field(gt=0, le=1000)
    minutes: float = Field(ge=0, le=1000)
    difficulty: str = Field(pattern=r"^(easy|medium|hard|mixed)$")
    avoid: bool
    pictures: bool
    wish: str = Field(max_length=2000)


def new_id() -> str:
    return secrets.token_hex(6)


def folder_of(kind: str, name: str) -> Path:
    path = storage.JOBS / kind / name
    if not re.fullmatch(r"[0-9a-f]{12}", name) or not path.is_dir():
        raise Problem("This was not found.", 404)
    return path


def files_in(folder: Path) -> list[Path]:
    return sorted((p for p in folder.iterdir() if p.is_file()), key=lambda p: natural(p.name))


def load_bank(course: Path) -> list[dict]:
    return read_json(course / "bank.json", [])


def all_of(kind: str, file: str) -> list[tuple[str, Path]]:
    found = (storage.JOBS / kind).glob(f"*/{file}")
    ordered = sorted(found, key=lambda p: p.parent.stat().st_ctime, reverse=True)
    return [(p.parent.name, p.parent) for p in ordered]


def add_cost(folder: Path, spent: list[float]) -> None:
    with lock:
        cost = read_json(folder / "cost.json", 0) + sum(spent)
        write_json(folder / "cost.json", round(cost, 4))


def first_error(error: ValidationError) -> str:
    first = error.errors()[0]
    place = " > ".join(str(p + 1) if isinstance(p, int) else str(p) for p in first["loc"])
    return f"Please check {place}: {first['msg']}"


# ----- Courses -----


def import_past(folder: Path, title: str, semester: str) -> None:
    """Split old exams into questions and add them to the bank."""
    files = files_in(folder / "past")
    spent: list[float] = []
    loaded = [writer.load_file(f, MEDIA, as_text) for f in files]
    if sum(len(d) for _, d, _ in loaded) > 60_000_000:
        raise Problem("These files are too large together. Import them one at a time.")
    try:
        questions = writer.read_old_exam(get_client(), loaded, spent)
    finally:
        add_cost(folder, spent)
    used = {"exam": "", "title": title, "semester": semester}
    with lock:
        bank = load_bank(folder)
        known = {re.sub(r"\W+", "", q["question"]).lower(): q for q in bank}
        for q in questions:
            same = known.get(re.sub(r"\W+", "", q["question"]).lower())
            if same:
                if used not in same["used"]:
                    same["used"].append(used)
                continue
            extra = {"uid": new_id(), "source": "", "difficulty": "", "minutes": 0}
            bank.append(q | extra | {"figure_svg": "", "used": [used]})
        write_json(folder / "bank.json", bank)
    for f in files:
        f.unlink()  # the questions are in the bank now


def course_state(course: str) -> dict:
    folder = folder_of("courses", course)
    return {
        "id": course,
        **read_json(folder / "course.json"),
        "files": {k: [p.name for p in files_in(folder / k)] for k in ALLOWED},
        "bank": list(reversed(load_bank(folder))),
        "cost": read_json(folder / "cost.json", 0),
        "running": running.get(course, {}),
    }


def new_course(given: dict) -> str:
    name = " ".join(str(given.get("name", "")).split())[:60]
    if not name:
        raise Problem("Give the course a name, such as ECEN4213.")
    for key, folder in all_of("courses", "course.json"):
        if read_json(folder / "course.json")["name"].lower() == name.lower():
            return key
    key = new_id()
    for kind in ALLOWED:
        (storage.JOBS / "courses" / key / kind).mkdir(parents=True)
    write_json(storage.JOBS / "courses" / key / "course.json", {"name": name})
    return key


def course_action(handler, course: str, action: str, query: dict) -> None:
    folder, method = folder_of("courses", course), handler.command
    if action in ALLOWED and method in ("PUT", "DELETE"):
        name = query.get("name", [""])[0].split("/")[-1]
        name = re.sub(r"[^\w .()+-]+", "_", name).strip(" .")
        if Path(name).suffix.lower() not in ALLOWED[action]:
            kinds = ", ".join(sorted(e[1:].upper() for e in ALLOWED[action]))
            raise Problem(f"{name or 'This file'} cannot be used here. Use: {kinds}.")
        target = folder / action / name
        if method == "DELETE":
            target.unlink(missing_ok=True)
            return
        target.write_bytes(handler.body(MAX_FILE))
        if action == "lectures":
            try:
                as_text(target, with_pictures=True)  # say it now if a lecture cannot be read
                page_pictures(target)
            except Problem:
                target.unlink()
                raise
    elif action == "import" and method == "POST":
        data = json.loads(handler.body(10_000))
        title, semester = (str(data.get(k, "")).strip()[:100] for k in ("title", "semester"))
        if not title or not semester:
            raise Problem("Say which exam this was and in which semester.")
        if not files_in(folder / "past"):
            raise Problem("Upload the old exam first.")
        get_client()  # stop here if there is no key
        start(course, "import", lambda state: import_past(folder, title, semester))
    elif action == "bank" and method == "DELETE":
        with lock:
            bank = [q for q in load_bank(folder) if q["uid"] != query.get("uid", [""])[0]]
            write_json(folder / "bank.json", bank)
    else:
        raise Problem("Not found.", 404)


# ----- Exams -----


def exam_plan(exam: dict) -> dict:
    return {**exam["plan"], "course": exam["course"], "semester": exam["semester"]}


def exam_material(exam: dict) -> tuple[str, writer.Pictures, str, list[dict]]:
    """The text of the lectures, their pages as pictures, the labs and the question bank."""
    course = folder_of("courses", exam["course_id"])
    chosen = [course / "lectures" / n for n in exam["lectures"]]
    lost = [p.name for p in chosen if not p.is_file()]
    if lost:
        raise Problem(f"These lectures are gone: {', '.join(lost)}. Upload them again.")
    look = exam["plan"]["pictures"]
    lectures = "\n\n".join(f"[file {p.name}]\n{as_text(p, look)}" for p in chosen)
    pictures = {}
    for p in chosen if look else []:
        pictures |= {(p.name, n): picture for n, picture in enumerate(page_pictures(p), 1)}
    labs = ""
    if exam["plan"]["counts"].get("code") or exam["plan"]["counts"].get("design"):
        labs = "\n\n".join(f"[file {p.name}]\n{as_text(p)}" for p in files_in(course / "labs"))
    # Questions from this exam itself are not past questions.
    own = {q["uid"] for q in exam["questions"]}
    return lectures, pictures, labs, [q for q in load_bank(course) if q["uid"] not in own]


def new_exam(given: dict) -> str:
    course = folder_of("courses", str(given.get("course", "")))
    try:
        plan = Plan.model_validate(given.get("plan")).model_dump()
    except ValidationError as error:
        raise Problem(first_error(error)) from None
    lectures = [p.name for p in files_in(course / "lectures")]
    if not lectures:
        raise Problem("Upload the lectures of this course first.")
    if plan["kind"] not in KINDS:
        raise Problem("Choose the kind of exam.")
    if not plan["first"] <= plan["last"] <= len(lectures):
        raise Problem("The last lecture must come after the first one.")
    number = sum(plan["counts"].values())
    if min(plan["counts"].values(), default=0) < 0 or not 1 <= number <= 60:
        raise Problem("Ask for 1 to 60 questions.")
    if (plan["total"] * 2) % 1 or plan["total"] < number * 0.5:
        raise Problem(
            "The total points must be in steps of 0.5, and at least 0.5 for each question."
        )
    get_client()
    key = new_id()
    exam = {
        "course_id": course.name,
        "course": read_json(course / "course.json")["name"],
        "semester": plan["semester"],
        "title": plan["title"],
        "kind": plan["kind"],
        "minutes": plan["minutes"],
        "lectures": lectures[plan["first"] - 1 : plan["last"]],
        "plan": plan,
        "date": datetime.now().strftime("%Y-%m-%d"),
        "finished": False,
        "questions": [],
    }
    (storage.JOBS / "exams" / key).mkdir(parents=True)
    write_json(storage.JOBS / "exams" / key / "exam.json", exam)
    return key


def write_all(folder: Path, state: dict) -> None:
    exam = read_json(folder / "exam.json")
    state["now"] = "Reading the lectures"
    lectures, pictures, labs, bank = exam_material({**exam, "questions": []})
    spent: list[float] = []
    try:
        questions = writer.write_exam(
            get_client(), exam_plan(exam), lectures, pictures, labs, bank, state, spent
        )
    finally:
        add_cost(folder, spent)
    exam["questions"] = [q | {"uid": new_id()} for q in questions]
    exam["finished"] = False
    write_json(folder / "exam.json", exam)


def replace_one(folder: Path, uid: str, wish: str, state: dict) -> None:
    exam = read_json(folder / "exam.json")
    old = find(exam["questions"], uid)
    lectures, pictures, labs, bank = exam_material(exam)
    spent: list[float] = []
    try:
        new = writer.replace_question(
            get_client(),
            exam_plan(exam),
            exam["questions"],
            old,
            wish,
            lectures,
            pictures,
            labs,
            bank,
            state,
            spent,
        )
    finally:
        add_cost(folder, spent)
    exam["questions"][exam["questions"].index(old)] = new | {"uid": new_id()}
    exam["finished"] = False
    write_json(folder / "exam.json", exam)


def find(questions: list[dict], uid: str) -> dict:
    found = next((q for q in questions if q["uid"] == uid), None)
    if not found:
        raise Problem("This question was not found.", 404)
    return found


def add_from_bank(folder: Path, uid: str) -> None:
    exam = read_json(folder / "exam.json")
    old = find(load_bank(folder_of("courses", exam["course_id"])), uid)
    if any(q["uid"] == uid for q in exam["questions"]):
        raise Problem("This question is in the exam already.")
    missing = []
    if not old["answer"]:
        missing.append("it has no answer")
    if not old["rubric"]:
        missing.append("its points are a guess")
    if old["figure_description"] and not old["figure_svg"]:
        missing.append("its figure has to be added by hand in Word")
    q = {k: old[k] for k in ExamQuestion.model_fields if k in old}
    q["answer"] = old["answer"] or "[Write the answer]"
    q["rubric"] = old["rubric"] or [
        {"points": old.get("points") or 5, "criterion": "Correct answer"}
    ]
    q["note"] = f"From {writer.where_from(old)}: {', '.join(missing)}." if missing else ""
    order = list(TYPES)
    exam["questions"].append(q)
    exam["questions"].sort(key=lambda x: order.index(x["type"]))
    exam["finished"] = False
    write_json(folder / "exam.json", exam)


def finish(folder: Path, key: str) -> None:
    """Put the questions in the bank and write down when they were used."""
    exam = read_json(folder / "exam.json")
    if not exam["questions"]:
        raise Problem("There are no questions yet.")
    if any("[Write the answer]" in q["answer"] for q in exam["questions"]):
        raise Problem("Write the missing answers first.")
    course = folder_of("courses", exam["course_id"])
    used = {"exam": key, "title": exam["title"], "semester": exam["semester"]}
    with lock:
        bank = load_bank(course)
        # Take back an earlier finish of this exam, so that removed questions are not marked.
        for q in bank:
            q["used"] = [u for u in q["used"] if u["exam"] != key]
        bank = [q for q in bank if q["used"] or q.get("origin") != key]
        by_uid = {q["uid"]: q for q in bank}
        for q in exam["questions"]:
            old = by_uid.get(q["uid"])
            if old and old["question"] != q["question"]:
                q["uid"], old = new_id(), None  # a changed question is a new one
            if old:
                old["used"].append(used)
            else:
                kept = {k: v for k, v in q.items() if k != "note"}
                bank.append(kept | {"points": points(q), "used": [used], "origin": key})
        write_json(course / "bank.json", bank)
    exam["finished"] = True
    write_json(folder / "exam.json", exam)


def save_questions(folder: Path, data) -> None:
    exam = read_json(folder / "exam.json")
    try:
        questions = [ExamQuestion.model_validate(q).model_dump() for q in data]
    except ValidationError as error:
        raise Problem(first_error(error)) from None
    if len({q["uid"] for q in questions}) != len(questions):
        raise Problem("A question is in the exam twice.")
    if any((r["points"] * 2) % 1 for q in questions for r in q["rubric"]):
        raise Problem("Use steps of 0.5 points.")
    for q in questions:
        q["figure_svg"] = writer.clean_svg(q["figure_svg"])
    if questions != exam["questions"]:
        exam |= {"questions": questions, "finished": False}
        write_json(folder / "exam.json", exam)


def for_grading(exam: dict) -> dict:
    """The exam in the form that the grading part uses."""
    questions = []
    for n, q in enumerate(exam["questions"], 1):
        text = q["question"]
        if q["options"]:
            text += "\n" + "\n".join(
                f"{a}. {o}" for a, o in zip("ABCDEFGH", q["options"], strict=False)
            )
        if q["figure_description"]:
            text += f"\n[Figure: {q['figure_description']}]"
        rubric = [{"id": f"r{i}", **r} for i, r in enumerate(q["rubric"], 1)]
        questions.append(
            {"id": f"Q{n}", "question": text, "reference_answer": q["answer"], "rubric": rubric}
        )
    return {"title": exam["title"], "questions": questions, "notes": []}


def start_grading(folder: Path) -> str:
    """Make a grading job that has the questions, answers and rubric already."""
    exam = read_json(folder / "exam.json")
    if not exam["finished"]:
        raise Problem("Finish the exam first.")
    key = new_id()
    for kind in ("assignment", "solution", "work"):
        (storage.JOBS / key / kind).mkdir(parents=True)
    write_json(storage.JOBS / key / "exam.json", for_grading(exam))
    info = {k: exam[k] for k in ("course", "semester", "title")}
    write_json(storage.JOBS / key / "job.json", info | {"exam": folder.name})
    return key


def exam_state(key: str) -> dict:
    folder = folder_of("exams", key)
    exam = read_json(folder / "exam.json")
    course = storage.JOBS / "courses" / exam["course_id"]
    own = {q["uid"] for q in exam["questions"]}
    return {
        "id": key,
        **exam,
        "cost": read_json(folder / "cost.json", 0),
        "bank": [q for q in reversed(load_bank(course)) if q["uid"] not in own],
        "running": running.get(key, {}),
    }


def exam_action(handler, key: str, action: str, query: dict):
    folder, method = folder_of("exams", key), handler.command
    if method == "PUT" and action == "questions":
        save_questions(folder, json.loads(handler.body(20_000_000)))
    elif method != "POST":
        raise Problem("Not found.", 404)
    elif action == "write":
        get_client()
        start(key, "write", lambda state: write_all(folder, state))
    elif action == "replace":
        data = json.loads(handler.body(10_000))
        uid, wish = str(data.get("uid")), str(data.get("wish", ""))[:1000]
        find(read_json(folder / "exam.json")["questions"], uid)
        get_client()
        start(key, "replace", lambda state: replace_one(folder, uid, wish, state))
    elif action == "add":
        add_from_bank(folder, str(json.loads(handler.body(1000)).get("uid")))
    elif action == "finish":
        finish(folder, key)
    elif action == "grade":
        return handler.send({"id": start_grading(folder)})
    elif action == "word":
        # The browser draws the figures, because it can turn SVG into a picture.
        data = json.loads(handler.body(60_000_000))
        figures = {k: base64.b64decode(v) for k, v in data["figures"].items()}
        exam = read_json(folder / "exam.json")
        if not exam["questions"]:
            raise Problem("There are no questions yet.")
        return handler.send(make_word(exam, figures, bool(data["solution"])), WORD)
    elif action == "remove":
        shutil.rmtree(folder)
    else:
        raise Problem("Not found.", 404)
    handler.send({"ok": True})


def route(handler, path: list[str], query: dict):
    """path starts with courses or exams."""
    kind, method = path[0], handler.command
    if len(path) == 1:
        if method == "POST":
            make = new_course if kind == "courses" else new_exam
            key = make(json.loads(handler.body(100_000)))
            if kind == "exams":
                folder = folder_of("exams", key)
                start(key, "write", lambda state: write_all(folder, state))
            return handler.send({"id": key})
        if method != "GET":
            raise Problem("Not found.", 404)
        listed = []
        for key, folder in all_of(kind, "course.json" if kind == "courses" else "exam.json"):
            if kind == "courses":
                names = [p.name for p in files_in(folder / "lectures")]
                info = {"lectures": names, "bank": len(load_bank(folder))}
                listed.append({"id": key, **read_json(folder / "course.json"), **info})
            else:
                exam = read_json(folder / "exam.json")
                shown = ("course", "semester", "title", "kind", "finished")
                listed.append({"id": key, **{k: exam[k] for k in shown}})
        return handler.send(listed)
    if len(path) == 2 and method == "GET":
        return handler.send(course_state(path[1]) if kind == "courses" else exam_state(path[1]))
    if len(path) != 3:
        raise Problem("Not found.", 404)
    if busy(path[1]):
        raise Problem("Wait until the current step is finished.", 409)
    if kind == "courses":
        course_action(handler, path[1], path[2], query)
        return handler.send({"ok": True})
    return exam_action(handler, path[1], path[2], query)
