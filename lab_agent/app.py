"""A web page that manages the equipment of the lab, and people who join or leave.
Open http://127.0.0.1:8003

Write one sentence, such as "Lent the Pioneer to Alex until Friday", and Claude proposes the change.
Nothing is saved before you click Save. The tables can also be changed by hand, without Claude.
Everything is saved in the folder lab-data in your home folder, outside this public repository.
"""

import csv
import io
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlsplit

import agent
from anthropic import Anthropic, APIConnectionError, APIStatusError
from dotenv import load_dotenv
from lab import Lab, Problem

HERE = Path(__file__).parent
DATA = Path.home() / "lab-data"
PORT = 8003
COLUMNS = ("name", "category", "location", "quantity", "broken", "out", "free", "tag", "notes")

lab: Lab


def get_client() -> Anthropic:
    load_dotenv(HERE / ".env")
    if not os.getenv("ANTHROPIC_API_KEY"):
        raise Problem("Add your ANTHROPIC_API_KEY to the .env file first. See README.md.")
    return Anthropic()


def to_csv(state: dict) -> bytes:
    def safe(value):  # a spreadsheet program would run a text that starts like a formula
        return f"'{value}" if str(value)[:1] in ("=", "+", "-", "@") and value != "" else value

    file = io.StringIO()
    writer = csv.writer(file)
    writer.writerow([*(c.capitalize() for c in COLUMNS), "Borrowed by"])
    for item in state["items"]:
        who = [
            f"{x['person_name']} ({x['quantity']}{', until ' + x['due'] if x['due'] else ''})"
            for x in state["loans"]
            if x["item"] == item["id"]
        ]
        cells = [item[c] if isinstance(item[c], int) else safe(item[c]) for c in COLUMNS]
        writer.writerow([*cells, safe("; ".join(who))])
    return file.getvalue().encode("utf-8-sig")  # so that Excel shows every letter correctly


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

    def json_body(self, limit: int = 8_000_000) -> dict:
        size = int(self.headers.get("Content-Length") or 0)
        if size > limit:
            raise Problem("This is too large. Use a smaller photo or a shorter text.", 413)
        try:
            data = json.loads(self.rfile.read(size))
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise Problem("The page sent something that cannot be read.")
        return data

    def handle_request(self):
        try:
            # Only this computer or your own Tailscale network, and never another website.
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0].lower()
            if host not in ("127.0.0.1", "localhost") and not host.endswith(".ts.net"):
                raise Problem(f"Open this page at http://127.0.0.1:{PORT}", 403)
            if self.command != "GET" and self.headers.get("X-Lab-Page") != "1":
                raise Problem("Use the lab page.", 403)
            self.route(self.command, urlsplit(self.path).path)
        except Problem as error:
            self.close_connection = True
            self.send({"error": str(error)}, status=error.status)
        except APIConnectionError:
            self.send({"error": "Claude cannot be reached. Check the internet."}, status=502)
        except APIStatusError as error:
            self.send({"error": f"Claude could not answer: {error.message}"}, status=502)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as error:
            print(f"{type(error).__name__}: {error}")
            self.send({"error": "Something went wrong. The terminal shows the reason."}, status=500)

    do_GET = do_POST = handle_request

    def route(self, method: str, path: str):
        if method == "GET":
            if path == "/":
                return self.send((HERE / "page.html").read_bytes(), "text/html; charset=utf-8")
            if path == "/api/state":
                return self.send(lab.state())
            if path == "/api/equipment.csv":
                name = "lab equipment.csv"
                return self.send(to_csv(lab.state()), "text/csv; charset=utf-8", download=name)
            if path == "/api/readme-template.md":
                text = agent.template().encode()
                return self.send(text, "text/markdown; charset=utf-8", download="README.md")
        elif path == "/api/apply":
            changes = self.json_body().get("changes")
            plain = (str, int, bool, type(None))
            if not isinstance(changes, list) or not all(
                isinstance(c, dict) and all(isinstance(v, plain) for v in c.values())
                for c in changes
            ):
                raise Problem("The page sent something that cannot be read.")
            return self.send({"done": lab.apply(changes)})
        elif path == "/api/ask":
            data = self.json_body()
            text, photo = str(data.get("text") or "").strip(), str(data.get("photo") or "")
            if not text and not photo:
                raise Problem("Write something first, or add a photo.")
            if len(text) > 60_000:
                raise Problem("This list is too long. Paste it in parts.")
            return self.send(agent.ask(get_client(), lab.state(), text, photo))
        elif path == "/api/readme":
            data = self.json_body()
            text, person = str(data.get("text") or "").strip(), data.get("person")
            if len(text) < 40:
                raise Problem("Paste the whole README first.")
            if len(text) > 200_000 or not isinstance(person, int):
                raise Problem("This README is too long.")
            lab.save_readme_check(person, agent.check_readme(get_client(), text))
            return self.send({"ok": True})
        elif path == "/api/lists":
            lab.save_lists(self.json_body())
            return self.send({"ok": True})
        raise Problem("Not found.", 404)

    def log_message(self, *args):
        pass  # names stay out of the terminal


def main() -> None:
    global lab
    lab = Lab(DATA)
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Open http://127.0.0.1:{PORT}  (press Control + C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")


if __name__ == "__main__":
    main()
