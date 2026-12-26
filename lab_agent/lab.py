"""The lab records: equipment, loans, people and their joining and leaving lists.

Everything is in one SQLite file. Every change goes through apply(), which checks it first and
either makes all the changes in a list or none of them.
"""

import json
import sqlite3
from contextlib import closing
from datetime import date, datetime
from pathlib import Path

TABLES = """
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL DEFAULT '',
    location TEXT NOT NULL DEFAULT '', quantity INTEGER NOT NULL DEFAULT 1,
    broken INTEGER NOT NULL DEFAULT 0, tag TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '', updated TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS people (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, project TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL, joined TEXT NOT NULL DEFAULT '', left_on TEXT NOT NULL DEFAULT '',
    handoff TEXT NOT NULL DEFAULT '', readme_check TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS loans (
    id INTEGER PRIMARY KEY, item INTEGER NOT NULL REFERENCES items(id),
    person INTEGER NOT NULL REFERENCES people(id), quantity INTEGER NOT NULL,
    since TEXT NOT NULL, due TEXT NOT NULL DEFAULT '', returned TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY, person INTEGER NOT NULL REFERENCES people(id), kind TEXT NOT NULL,
    text TEXT NOT NULL, done TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS log (time TEXT NOT NULL, text TEXT NOT NULL);
"""

LISTS = {
    "joining": [
        "Finish the university lab safety training",
        "Get the key or card for the lab",
        "Get added to Teams, the lab GitHub and the shared drive",
        "Get access to the shared accounts in the lab password manager",
        "Get a desk and a computer, and record the computer as borrowed",
        "Read the lab guide and the briefs of the current projects",
        "Read the README and the handoff notes of the project you take over",
        "Set up the development environment and run one existing robot demo",
        "Meet the senior mentor and agree on a first small task",
    ],
    "leaving": [
        "Push all code to the lab GitHub, with nothing left only on a laptop or a robot",
        "Write a README for every project, and check it on this page",
        "Have another student follow the README from the start, without help",
        "Put data, trained models, videos and figures in the shared drive, and link them",
        "Put papers, slides and their source files in the shared drive",
        "Back up the images of the robot computers you set up",
        "Hand over the shared accounts in the lab password manager, never in GitHub",
        "Change the shared passwords and API keys you knew",
        "Move accounts, subscriptions and orders in your name to someone else",
        "Hold a handoff meeting with the next person",
        "Leave a personal email address for questions",
        "Return the key or card",
        "Get removed from Teams, GitHub and the shared drive (after everything else)",
    ],
}
NUMBERS = ("quantity", "broken")
WORDS = ("name", "category", "location", "tag", "notes")


class Problem(Exception):
    def __init__(self, text: str, status: int = 400):
        super().__init__(text)
        self.status = status


def clean(value, limit: int = 300) -> str:
    return " ".join(str(value or "").split())[:limit]


def whole(value, name: str, least: int = 0) -> int:
    try:
        number = int(str(value).strip())
    except ValueError:
        raise Problem(f"{name} has to be a whole number.") from None
    if not least <= number <= 100_000:
        raise Problem(f"{name} has to be {least} or more.")
    return number


def day(value) -> str:
    value = clean(value, 20)
    if value:
        try:
            value = date.fromisoformat(value).isoformat()
        except ValueError:
            raise Problem(f"{value} is not a date. Use a date like 2027-01-15.") from None
    return value


class Lab:
    def __init__(self, folder: Path):
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        folder.chmod(0o700)  # other users of this computer cannot open it
        with closing(self.open()) as db:
            db.executescript(TABLES)

    def open(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.folder / "lab.db", timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def backup(self) -> None:
        """Keep a copy of the records as they were before the first change of each day."""
        place = self.folder / "backups"
        place.mkdir(exist_ok=True)
        path = place / f"lab-{date.today()}.db"
        if not path.exists():
            with closing(self.open()) as db, closing(sqlite3.connect(path)) as copy:
                db.backup(copy)
            for old in sorted(place.glob("lab-*.db"))[:-60]:
                old.unlink()

    def lists(self) -> dict:
        path = self.folder / "lists.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else LISTS

    def save_lists(self, given: dict) -> None:
        new = {k: [t for line in given.get(k, []) if (t := clean(line))] for k in LISTS}
        if not all(new.values()):
            raise Problem("Each list needs at least one line.")
        temp = self.folder / "lists.tmp"
        temp.write_text(json.dumps(new, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        temp.replace(self.folder / "lists.json")

    def state(self) -> dict:
        with closing(self.open()) as db:

            def rows(sql: str) -> list[dict]:
                return [dict(r) for r in db.execute(sql)]

            loans = rows(
                "SELECT loans.*, items.name AS item_name, people.name AS person_name FROM loans"
                " JOIN items ON items.id = loans.item JOIN people ON people.id = loans.person"
                " WHERE returned = '' ORDER BY due = '', due, loans.id"
            )
            items = rows("SELECT * FROM items ORDER BY name COLLATE NOCASE, id")
            for item in items:
                item["out"] = sum(x["quantity"] for x in loans if x["item"] == item["id"])
                item["free"] = item["quantity"] - item["broken"] - item["out"]
            people = rows("SELECT * FROM people ORDER BY status = 'left', name COLLATE NOCASE")
            for person in people:
                check = person["readme_check"]
                person["readme_check"] = json.loads(check) if check else None
            return {
                "today": date.today().isoformat(),
                "items": items,
                "loans": loans,
                "people": people,
                "tasks": rows("SELECT * FROM tasks ORDER BY id"),
                "log": rows("SELECT * FROM log ORDER BY rowid DESC LIMIT 100"),
                "lists": self.lists(),
            }

    def apply(self, changes: list[dict]) -> list[str]:
        """Make all the changes, or none of them if one is not possible."""
        if not changes:
            raise Problem("There is nothing to change.")
        self.backup()
        with closing(self.open()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            done = []
            for change in changes:
                action = getattr(self, f"do_{clean(change.get('action'), 20)}", None)
                if not action:
                    raise Problem("This change is not known.")
                done.append(action(db, change))
            now = datetime.now().strftime("%Y-%m-%d %H:%M")
            db.executemany("INSERT INTO log VALUES (?, ?)", [(now, text) for text in done])
        return done

    # Looking things up

    def item(self, db, change: dict) -> sqlite3.Row:
        row = db.execute("SELECT * FROM items WHERE id = ?", (change.get("item"),)).fetchone()
        if not row:
            raise Problem("This item is not in the list any more. Reload the page.", 404)
        return row

    def person(self, db, change: dict) -> sqlite3.Row:
        """Find a person by number, or by name when it fits exactly one person."""
        if isinstance(change.get("person"), int):
            row = db.execute("SELECT * FROM people WHERE id = ?", (change["person"],)).fetchone()
            if not row:
                raise Problem("This person was not found. Reload the page.", 404)
            return row
        name = clean(change.get("person"), 80)
        here = db.execute("SELECT * FROM people WHERE status != 'left'").fetchall()
        same = [p for p in here if p["name"].lower() == name.lower()]
        found = same or [p for p in here if name and name.lower() in p["name"].lower().split()]
        if len(found) != 1:
            why = "fits more than one person" if found else "is not in the People list. Add them"
            raise Problem(f"“{name or 'Nobody'}” {why}{'. Use the full name.' if found else '.'}")
        return found[0]

    def out(self, db, item: int) -> int:
        sql = "SELECT COALESCE(SUM(quantity), 0) FROM loans WHERE item = ? AND returned = ''"
        return db.execute(sql, (item,)).fetchone()[0]

    # Equipment

    def do_add_item(self, db, change: dict) -> str:
        values = {k: clean(change.get(k), 1000 if k == "notes" else 200) for k in WORDS}
        if not values["name"]:
            raise Problem("Give the item a name.")
        amount = change.get("quantity")
        values["quantity"] = whole(1 if amount in (None, "") else amount, "Quantity", 1)
        values["broken"] = whole(change.get("broken") or 0, "Broken")
        if values["broken"] > values["quantity"]:
            raise Problem(f"{values['name']}: more are broken than there are.")
        values["updated"] = date.today().isoformat()
        marks = ", ".join("?" * len(values))
        db.execute(
            f"INSERT INTO items ({', '.join(values)}) VALUES ({marks})", tuple(values.values())
        )
        where = f" in {values['location']}" if values["location"] else ""
        return f"Added {values['quantity']} × {values['name']}{where}"

    def do_update_item(self, db, change: dict) -> str:
        old = self.item(db, change)
        new = {
            k: clean(change[k], 1000 if k == "notes" else 200)
            for k in WORDS
            if change.get(k) is not None
        }
        for k in NUMBERS:
            if change.get(k) is not None:
                new[k] = whole(change[k], k.capitalize())
        new = {k: v for k, v in new.items() if v != old[k]}
        if not new:
            return f"{old['name']}: nothing changed"
        if new.get("name") == "":
            raise Problem("Give the item a name.")
        quantity, broken = new.get("quantity", old["quantity"]), new.get("broken", old["broken"])
        lent = self.out(db, old["id"])
        if broken > quantity:
            raise Problem(f"{old['name']}: more are broken than there are.")
        if lent > quantity:
            raise Problem(
                f"{old['name']}: {lent} are lent out, so there cannot be only {quantity}."
            )
        what = ", ".join(f"{k} {old[k] or 'empty'} → {v or 'empty'}" for k, v in new.items())
        new["updated"] = date.today().isoformat()
        sets = ", ".join(f"{k} = ?" for k in new)
        db.execute(f"UPDATE items SET {sets} WHERE id = ?", (*new.values(), old["id"]))
        return f"{old['name']}: {what}"

    def do_remove_item(self, db, change: dict) -> str:
        old = self.item(db, change)
        if self.out(db, old["id"]):
            raise Problem(f"{old['name']} is lent out. Take it back first.")
        db.execute("DELETE FROM loans WHERE item = ?", (old["id"],))
        db.execute("DELETE FROM items WHERE id = ?", (old["id"],))
        return f"Removed {old['quantity']} × {old['name']} from the list"

    def do_lend(self, db, change: dict) -> str:
        item, person = self.item(db, change), self.person(db, change)
        if person["status"] == "left":
            raise Problem(f"{person['name']} has left the lab.")
        amount = whole(change.get("quantity") or 1, "Quantity", 1)
        free = item["quantity"] - item["broken"] - self.out(db, item["id"])
        if amount > free:
            raise Problem(f"{item['name']}: only {max(free, 0)} can be lent out now.")
        due = day(change.get("due"))
        db.execute(
            "INSERT INTO loans (item, person, quantity, since, due) VALUES (?, ?, ?, ?, ?)",
            (item["id"], person["id"], amount, date.today().isoformat(), due),
        )
        until = f" until {due}" if due else ""
        return f"Lent {amount} × {item['name']} to {person['name']}{until}"

    def do_give_back(self, db, change: dict) -> str:
        """Take back one loan. The amount can be smaller than what was lent."""
        sql = "SELECT * FROM loans WHERE returned = ''"
        if change.get("loan"):
            loans = db.execute(f"{sql} AND id = ?", (change["loan"],)).fetchall()
        else:
            item, person = self.item(db, change), self.person(db, change)
            loans = db.execute(
                f"{sql} AND item = ? AND person = ? ORDER BY id", (item["id"], person["id"])
            ).fetchall()
        if not loans:
            raise Problem("This is not lent out to this person.")
        total = sum(x["quantity"] for x in loans)
        left = amount = whole(change.get("quantity") or total, "Quantity", 1)
        if amount > total:
            raise Problem(f"Only {total} were lent out.")
        today = date.today().isoformat()
        for loan in loans:
            part = min(left, loan["quantity"])
            if part == loan["quantity"]:
                db.execute("UPDATE loans SET returned = ? WHERE id = ?", (today, loan["id"]))
            elif part:
                keep = loan["quantity"] - part
                db.execute("UPDATE loans SET quantity = ? WHERE id = ?", (keep, loan["id"]))
            left -= part
        item = self.item(db, {"item": loans[0]["item"]})
        person = self.person(db, {"person": loans[0]["person"]})
        return f"{person['name']} returned {amount} × {item['name']}"

    # People

    def add_tasks(self, db, person: int, kind: str) -> None:
        db.executemany(
            "INSERT INTO tasks (person, kind, text) VALUES (?, ?, ?)",
            [(person, kind, text) for text in self.lists()[kind]],
        )

    def do_join(self, db, change: dict) -> str:
        """Add a person. New people get the joining list, people who were already here do not."""
        name = clean(change.get("person"), 80)
        if not name:
            raise Problem("Give the person's name.")
        sql = "SELECT 1 FROM people WHERE name = ? COLLATE NOCASE AND status != 'left'"
        if db.execute(sql, (name,)).fetchone():
            raise Problem(f"{name} is already in the list.")
        new = not change.get("already_here")
        cursor = db.execute(
            "INSERT INTO people (name, project, status, joined) VALUES (?, ?, 'here', ?)",
            (name, clean(change.get("project")), date.today().isoformat() if new else ""),
        )
        if new:
            self.add_tasks(db, cursor.lastrowid, "joining")
        return f"{name} joined the lab" if new else f"Added {name}, who was already here"

    def do_leave(self, db, change: dict) -> str:
        person = self.person(db, change)
        if person["status"] != "here":
            raise Problem(f"{person['name']} already has a leaving list.")
        db.execute("UPDATE people SET status = 'leaving' WHERE id = ?", (person["id"],))
        self.add_tasks(db, person["id"], "leaving")
        return f"Started the leaving list of {person['name']}"

    def do_stay(self, db, change: dict) -> str:
        person = self.person(db, change)
        if person["status"] != "leaving":
            raise Problem(f"{person['name']} is not leaving.")
        db.execute("UPDATE people SET status = 'here' WHERE id = ?", (person["id"],))
        db.execute("DELETE FROM tasks WHERE person = ? AND kind = 'leaving'", (person["id"],))
        return f"{person['name']} stays. The leaving list was removed"

    def do_left(self, db, change: dict) -> str:
        person = self.person(db, change)
        if person["status"] != "leaving":
            raise Problem("Start the leaving list first.")
        sql = "SELECT COUNT(*) FROM loans WHERE person = ? AND returned = ''"
        lent = db.execute(sql, (person["id"],)).fetchone()[0]
        sql = "SELECT COUNT(*) FROM tasks WHERE person = ? AND kind = 'leaving' AND done = ''"
        open_tasks = db.execute(sql, (person["id"],)).fetchone()[0]
        if lent or open_tasks:
            raise Problem(
                f"{person['name']} still has {open_tasks} open steps and {lent} borrowed items."
            )
        db.execute(
            "UPDATE people SET status = 'left', left_on = ? WHERE id = ?",
            (date.today().isoformat(), person["id"]),
        )
        return f"{person['name']} left the lab. Everything was handed over"

    def do_person(self, db, change: dict) -> str:
        """Change the project or the links to the handed over work."""
        person = self.person(db, change)
        project, handoff = clean(change.get("project")), clean(change.get("handoff"), 2000)
        db.execute(
            "UPDATE people SET project = ?, handoff = ? WHERE id = ?",
            (project, handoff, person["id"]),
        )
        return f"Changed the notes about {person['name']}"

    def do_task(self, db, change: dict) -> str:
        sql = (
            "SELECT tasks.*, people.name FROM tasks JOIN people ON people.id = tasks.person"
            " WHERE tasks.id = ?"
        )
        task = db.execute(sql, (change.get("task"),)).fetchone()
        if not task:
            raise Problem("This step was not found. Reload the page.", 404)
        done = date.today().isoformat() if change.get("done") else ""
        db.execute("UPDATE tasks SET done = ? WHERE id = ?", (done, task["id"]))
        return f"{task['name']}: {'done' if done else 'open again'}: {task['text']}"

    def save_readme_check(self, person: int, result: dict) -> None:
        with closing(self.open()) as db, db:
            found = self.person(db, {"person": person})
            db.execute(
                "UPDATE people SET readme_check = ? WHERE id = ?",
                (json.dumps(result, ensure_ascii=False), found["id"]),
            )
