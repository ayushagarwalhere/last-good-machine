"""SQLite controller journal. Never stored in a checkpointed workbench."""

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .common import LGMError, identifier, now, valid_id


class Store:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / "journal.sqlite3"
        self.listeners = []  # called as listener(store, run_id, kind, body) after each journal event
        with self.connect() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS objects (
                    kind TEXT NOT NULL, id TEXT NOT NULL, body TEXT NOT NULL,
                    updated TEXT NOT NULL, PRIMARY KEY(kind,id));
                CREATE TABLE IF NOT EXISTS events (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL,
                    kind TEXT NOT NULL, body TEXT NOT NULL, created TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS locks (
                    name TEXT PRIMARY KEY, owner TEXT NOT NULL, created TEXT NOT NULL);
            """)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        try:
            with db:
                yield db
        finally:
            db.close()

    def put(self, kind, key, value):
        valid_id(key)
        with self.connect() as db:
            db.execute(
                "INSERT INTO objects VALUES(?,?,?,?) ON CONFLICT(kind,id) DO UPDATE SET body=excluded.body,updated=excluded.updated",
                (kind, key, json.dumps(value), now()),
            )

    def get(self, kind, key):
        valid_id(key)
        with self.connect() as db:
            row = db.execute(
                "SELECT body FROM objects WHERE kind=? AND id=?", (kind, key)
            ).fetchone()
        if not row:
            raise LGMError("Object not found")
        return json.loads(row[0])

    def list(self, kind):
        with self.connect() as db:
            rows = db.execute(
                "SELECT body FROM objects WHERE kind=? ORDER BY updated DESC", (kind,)
            ).fetchall()
        return [json.loads(row[0]) for row in rows]

    def event(self, run_id, kind, body):
        with self.connect() as db:
            cursor = db.execute(
                "INSERT INTO events(run_id,kind,body,created) VALUES(?,?,?,?)",
                (run_id, kind, json.dumps(body), now()),
            )
            key = f"event-{cursor.lastrowid}"
        for listener in self.listeners:
            try:
                listener(self, run_id, kind, body)
            except Exception:
                pass  # listeners (audit export) never break the journal
        return key

    def events(self, run_id):
        with self.connect() as db:
            rows = db.execute(
                "SELECT seq,kind,body,created FROM events WHERE run_id=? ORDER BY seq",
                (run_id,),
            ).fetchall()
        return [
            {
                "id": f"event-{seq}",
                "kind": kind,
                "body": json.loads(body),
                "created_at": created,
            }
            for seq, kind, body, created in rows
        ]

    def recent_events(self, kinds, limit):
        """The newest events of these kinds across all runs, newest first."""
        marks = ",".join("?" * len(kinds))
        with self.connect() as db:
            rows = db.execute(
                f"SELECT seq,run_id,kind,body,created FROM events WHERE kind IN ({marks}) ORDER BY seq DESC LIMIT ?",
                (*kinds, limit),
            ).fetchall()
        return [
            {
                "id": f"event-{seq}",
                "run_id": run_id,
                "kind": kind,
                "body": json.loads(body),
                "created_at": created,
            }
            for seq, run_id, kind, body, created in rows
        ]

    @contextmanager
    def lock(self, name):
        owner = identifier("lease")
        try:
            with self.connect() as db:
                db.execute("INSERT INTO locks VALUES(?,?,?)", (name, owner, now()))
        except sqlite3.IntegrityError as error:
            raise LGMError(
                "Workbench is locked; an interrupted lease needs explicit operator recovery"
            ) from error
        try:
            yield
        finally:
            with self.connect() as db:
                db.execute("DELETE FROM locks WHERE name=? AND owner=?", (name, owner))

    def locks(self):
        with self.connect() as db:
            return [
                dict(zip(("name", "owner", "created_at"), row, strict=True))
                for row in db.execute("SELECT name,owner,created FROM locks")
            ]

    def release_lock(self, name, owner):
        # CLI operator recovery only, never exposed as an agent tool or voice action.
        with self.connect() as db:
            count = db.execute(
                "DELETE FROM locks WHERE name=? AND owner=?", (name, owner)
            ).rowcount
        if not count:
            raise LGMError("Lease changed or was not found")
