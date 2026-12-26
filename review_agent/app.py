"""A web page that reviews papers, theses and proposals. Open http://127.0.0.1:8002

Add the requirements as web addresses or PDFs, upload a draft, and get a requirement check, a
revision checklist and three simulated reviews. The program never changes the draft. Everything is
saved in the folder review-data in your home folder, outside this public repository.
"""

import json
import os
import re
import secrets
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

from anthropic import Anthropic
from dotenv import load_dotenv
from pydantic import ValidationError
from review import PANELS, STEPS, Checklist, make_checklist, open_points, run_step, to_markdown
from sources import MAX_FILE, Problem, fetch, read_draft

HERE = Path(__file__).parent
JOBS = Path.home() / "review-data"
PORT = 8002
ALLOWED = {
    "requirements": {".pdf", ".txt", ".md"},
    "examples": {".pdf"},
    "draft": {".zip", ".tex", ".docx", ".pdf"},
}

running: dict[str, dict] = {}  # job id -> what it is doing now, or the last error
lock = threading.Lock()


def get_client() -> Anthropic:
    load_dotenv(HERE / ".env")
    if not os.getenv("ANTHROPIC_API_KEY"):
        raise Problem("Add your ANTHROPIC_API_KEY to the .env file first. See README.md.")
    return Anthropic()


def read_json(path: Path, default=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def write_json(path: Path, data) -> None:
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temp.replace(path)


def job_folder(job: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{12}", job) or not (JOBS / job).is_dir():
        raise Problem("This document was not found.", 404)
    return JOBS / job


def busy(job: str) -> bool:
    return bool(running.get(job, {}).get("task"))


def clean_name(kind: str, name: str) -> str:
    name = re.sub(r"[^\w .()-]+", "_", name.split("/")[-1]).strip(" .")
    if Path(name).suffix.lower() not in ALLOWED[kind]:
        kinds = ", ".join(sorted(e[1:].upper() for e in ALLOWED[kind]))
        raise Problem(f"{name or 'This file'} cannot be used here. Use: {kinds}.")
    return name


def files_in(folder: Path) -> list[Path]:
    return sorted(p for p in folder.iterdir() if p.is_file() and p.suffix != ".tmp")


def version_numbers(folder: Path) -> list[int]:
    return sorted(int(p.name) for p in (folder / "versions").iterdir() if p.name.isdigit())


def start(job: str, task: str, work) -> None:
    """Run a slow task in the background. The page asks for the state every two seconds."""
    with lock:
        if busy(job):
            raise Problem("This document is still being worked on.", 409)
        state = running[job] = {"task": task}

    def run():
        try:
            work(state)
        except Exception as error:
            print(f"{job}: {type(error).__name__}: {error}")
            state["error"] = str(error) or type(error).__name__
        finally:
            state["task"] = None

    threading.Thread(target=run, daemon=True).start()


def collect(folder: Path) -> None:
    job = read_json(folder / "job.json")
    spent: list[float] = []
    paths = files_in(folder / "requirements")
    result = make_checklist(get_client(), job["kind"], job["target"], paths, spent)
    write_json(folder / "checklist.json", result.model_dump())
    forget_checks(folder)


def forget_checks(folder: Path) -> None:
    """The newest version has to be checked again after the checklist changed."""
    numbers = version_numbers(folder)
    if numbers:
        path = folder / "versions" / str(numbers[-1]) / "review.json"
        review = read_json(path, {})
        if review.pop("checks", None) is not None:
            write_json(path, review)


def needed_steps(folder: Path, number: int) -> list[str]:
    steps = ["literature", "changes", "reviewer1", "reviewer2", "reviewer3"]
    if (read_json(folder / "checklist.json") or {}).get("requirements"):
        steps.insert(0, "checks")
    if any(n < number for n in version_numbers(folder)):
        steps.append("progress")
    return steps


def missing_steps(folder: Path, number: int) -> list[str]:
    review = read_json(folder / "versions" / str(number) / "review.json", {})
    return [s for s in needed_steps(folder, number) if s not in review]


def review_version(folder: Path, number: int, state: dict) -> None:
    """Run the steps that are not done yet. Each one is saved as soon as it is finished."""
    job = read_json(folder / "job.json")
    place = folder / "versions" / str(number)
    draft = read_draft(files_in(place / "files"), job["kind"] == "Proposal")
    checklist = read_json(folder / "checklist.json")
    examples = files_in(folder / "examples")
    before = [n for n in version_numbers(folder) if n < number]
    earlier = []
    if before:
        earlier = open_points(read_json(folder / "versions" / str(before[-1]) / "review.json", {}))
    client = get_client()
    todo = missing_steps(folder, number)
    state.update(todo=[STEPS[s] for s in todo], done=[])

    def step(name: str) -> None:
        spent: list[float] = []
        try:
            known = read_json(place / "review.json", {}).get("literature")
            result = (
                []
                if name == "progress" and not earlier
                else run_step(name, client, job, draft, checklist, examples, earlier, known, spent)
            )
        finally:
            with lock:
                review = read_json(place / "review.json", {})
                review["cost"] = round(review.get("cost", 0) + sum(spent), 4)
                write_json(place / "review.json", review)
        with lock:
            review = read_json(place / "review.json", {})
            review[name] = result
            write_json(place / "review.json", review)
            state["done"] = [*state["done"], STEPS[name]]

    # The literature search goes first, because the editor and the reviewers use what it finds.
    # Reviewer 1 goes before the other two, so they can use what it put in the cache.
    last = ("reviewer2", "reviewer3")
    search = [s for s in todo if s == "literature"]
    first = [s for s in todo if s not in (*last, "literature")]
    errors = []
    for group in (search, first, [s for s in todo if s in last]):
        if not group:
            continue
        with ThreadPoolExecutor(max_workers=4) as pool:
            jobs = [pool.submit(step, s) for s in group]
        failed = [str(e) for j in jobs if (e := j.exception())]
        errors += failed
        if failed and group != search:  # without a search, the rest is still useful
            raise Problem(f"Part of the review is missing: {failed[0]} Click Finish the review.")
    if errors:
        raise Problem(f"Part of the review is missing: {errors[0]} Click Finish the review.")


def new_version(folder: Path) -> int:
    """Turn the uploaded files into the next version, after checking that they can be read."""
    paths = files_in(folder / "draft")
    if not paths:
        raise Problem("Upload a draft first.")
    draft = read_draft(paths, read_json(folder / "job.json")["kind"] == "Proposal")
    number = max(version_numbers(folder), default=0) + 1
    place = folder / "versions" / str(number)
    place.mkdir()
    (folder / "draft").rename(place / "files")
    (folder / "draft").mkdir()
    info = {
        "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "used": draft.used,
        "skipped": draft.skipped,
        "facts": draft.facts,
    }
    write_json(place / "info.json", info)
    return number


def job_state(job: str, wanted: str) -> dict:
    folder = job_folder(job)
    numbers = version_numbers(folder)
    number = int(wanted) if wanted.isdigit() and int(wanted) in numbers else max(numbers, default=0)
    state = {
        "id": job,
        **read_json(folder / "job.json"),
        "files": {k: [p.name for p in files_in(folder / k)] for k in ALLOWED},
        "checklist": read_json(folder / "checklist.json"),
        "running": running.get(job, {}),
        "versions": [
            {"number": n, "date": read_json(folder / "versions" / str(n) / "info.json")["date"]}
            for n in reversed(numbers)
        ],
        "shown": None,
    }
    if number:
        place = folder / "versions" / str(number)
        state["shown"] = {
            "number": number,
            "info": read_json(place / "info.json"),
            "review": read_json(place / "review.json", {}),
            "done": read_json(place / "done.json", []),
            "missing": missing_steps(folder, number) if number == numbers[-1] else [],
        }
    return state


class Handler(BaseHTTPRequestHandler):
    def send(self, body, kind="application/json", status=200, download=None):
        if kind == "application/json":
            body = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        if download:
            self.send_header(
                "Content-Disposition", f"attachment; filename*=UTF-8''{quote(download)}"
            )
        self.end_headers()
        self.wfile.write(body)

    def body(self, limit: int = 2_000_000) -> bytes:
        size = int(self.headers.get("Content-Length") or 0)
        if size > limit:
            self.close_connection = True
            raise Problem(f"The file is larger than {limit // 1_000_000} MB.", 413)
        return self.rfile.read(size)

    def handle_request(self):
        try:
            # Only this computer or your own Tailscale network, and never another website.
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0].lower()
            if host not in ("127.0.0.1", "localhost") and not host.endswith(".ts.net"):
                raise Problem(f"Open this page at http://127.0.0.1:{PORT}", 403)
            if self.command != "GET" and self.headers.get("X-Review-Page") != "1":
                raise Problem("Use the review page.", 403)
            url = urlsplit(self.path)
            query = {k: v[0] for k, v in parse_qs(url.query).items()}
            self.route([p for p in url.path.split("/") if p], query)
        except Problem as error:
            self.close_connection = True
            self.send({"error": str(error)}, status=error.status)
        except (BrokenPipeError, ConnectionResetError):
            pass

    do_GET = do_POST = do_PUT = do_DELETE = handle_request

    def route(self, path: list[str], query: dict):
        method = self.command
        if method == "GET" and not path:
            return self.send((HERE / "page.html").read_bytes(), "text/html; charset=utf-8")
        if path == ["api", "jobs"]:
            if method == "POST":
                return self.send({"id": self.create(json.loads(self.body()))})
            found = sorted(JOBS.glob("*/job.json"), key=lambda p: p.stat().st_mtime, reverse=True)
            return self.send([{"id": p.parent.name, **read_json(p)} for p in found])
        if path[:2] != ["api", "jobs"] or len(path) not in (3, 4):
            raise Problem("Not found.", 404)
        job = path[2]
        folder = job_folder(job)
        if len(path) == 3:
            return self.send(job_state(job, query.get("version", "")))
        action = path[3]
        if action == "done" and method == "PUT":  # allowed while a review is running
            data = json.loads(self.body())
            if data.get("version") not in version_numbers(folder):
                raise Problem("This version was not found.", 404)
            done = [str(d)[:20] for d in data.get("done", [])]
            write_json(folder / "versions" / str(data["version"]) / "done.json", done)
            return self.send({"ok": True})
        if action == "revisions.md" and method == "GET":
            number = query.get("version", "")
            if not number.isdigit() or int(number) not in version_numbers(folder):
                raise Problem("This version was not found.", 404)
            place, info = folder / "versions" / number, read_json(folder / "job.json")
            text = to_markdown(
                info,
                int(number),
                read_json(place / "review.json", {}),
                read_json(place / "done.json", []),
            )
            name = f"revision checklist v{number}.md"
            return self.send(text.encode(), "text/markdown; charset=utf-8", download=name)
        if busy(job):
            raise Problem("Wait until the current step is finished.", 409)
        self.act(job, folder, action, method, query)
        self.send({"ok": True})

    def create(self, given: dict) -> str:
        info = {
            k: " ".join(str(given.get(k, "")).split())[:150] for k in ("title", "target", "author")
        }
        info["kind"] = given.get("kind")
        if info["kind"] not in PANELS or not info["title"] or not info["target"]:
            raise Problem("Fill in the type, the title and what it is for.")
        job = secrets.token_hex(6)
        for name in (*ALLOWED, "versions"):
            (JOBS / job / name).mkdir(parents=True)
        write_json(JOBS / job / "job.json", info)
        return job

    def act(self, job: str, folder: Path, action: str, method: str, query: dict):
        if action in ALLOWED and method in ("PUT", "DELETE"):
            target = folder / action / clean_name(action, query.get("name", ""))
            if method == "DELETE":
                target.unlink(missing_ok=True)
            else:
                target.write_bytes(self.body(MAX_FILE))
        elif action == "address" and method == "POST":
            url = str(json.loads(self.body()).get("url", "")).strip()
            kind, data = fetch(url)
            parts = urlsplit(url)
            name = re.sub(r"[^\w.-]+", "_", f"{parts.hostname}{parts.path}").strip("._")[:100]
            name = name.removesuffix(".pdf") + (f"_{parts.query[:20]}" if parts.query else "")
            (folder / "requirements" / clean_name("requirements", f"{name}.{kind}")).write_bytes(
                data
            )
        elif action == "collect" and method == "POST":
            if not files_in(folder / "requirements"):
                raise Problem("Add the requirements first.")
            start(job, "collect", lambda state: collect(folder))
        elif action == "checklist" and method == "PUT":
            try:
                new = Checklist.model_validate(json.loads(self.body())).model_dump()
            except ValidationError:
                raise Problem("The checklist has an empty or wrong field.") from None
            ids = [r["id"] for r in new["requirements"]]
            if len(ids) != len(set(ids)) or not all(
                r["requirement"].strip() for r in new["requirements"]
            ):
                raise Problem("Fill in every requirement.")
            if new != read_json(folder / "checklist.json"):
                write_json(folder / "checklist.json", new)
                forget_checks(folder)
        elif action == "review" and method == "POST":
            get_client()  # stop here if there is no key
            number = new_version(folder)
            start(job, "review", lambda state: review_version(folder, number, state))
        elif action == "finish" and method == "POST":
            number = max(version_numbers(folder), default=0)
            if not number:
                raise Problem("Upload a draft first.")
            start(job, "review", lambda state: review_version(folder, number, state))
        elif action == "remove" and method == "POST":
            shutil.rmtree(folder)
        else:
            raise Problem("Not found.", 404)

    def log_message(self, *args):
        pass  # titles and file names stay out of the terminal


def main() -> None:
    JOBS.mkdir(parents=True, exist_ok=True)
    JOBS.chmod(0o700)  # other users of this computer cannot open it
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Open http://127.0.0.1:{PORT}  (press Control + C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")


if __name__ == "__main__":
    main()
