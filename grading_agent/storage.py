"""Where the data is, and how slow steps run in the background."""

import json
import os
import threading
from pathlib import Path

from anthropic import Anthropic
from dotenv import load_dotenv

HERE = Path(__file__).parent
JOBS = Path.home() / "grading-data"


class Problem(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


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


def busy(job: str) -> bool:
    return bool(running.get(job, {}).get("task"))


def start(job: str, task: str, work) -> None:
    """Run a slow task in the background. The page asks for the state every two seconds."""
    with lock:
        if busy(job):
            raise Problem("This assignment is still being worked on.", 409)
        state = running[job] = {"task": task}

    def run():
        try:
            work(state)
        except (Exception, SystemExit) as error:
            print(f"{job}: {type(error).__name__}: {error}")
            state["error"] = str(error) or type(error).__name__
        finally:
            state["task"] = None

    threading.Thread(target=run, daemon=True).start()
