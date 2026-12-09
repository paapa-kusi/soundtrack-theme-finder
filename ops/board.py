#!/usr/bin/env python3
"""Soundtrack Theme Finder crew ledger: tasks, leases, notes, artifacts, hand-offs, run log.

Adapted from the board scripts the other T3 crews use (~/.t3/swarm/*-board.py).
One SQLite file (WAL) in the main checkout, shared by every worktree:
  <root>/.crew/board.db   (gitignored)
Limits come from <root>/ops/limits.json. Workers read it; only Paapa edits it.

Typical worker loop:
  board.py claim R1 r1-mir            # atomic; fails if deps open, wind-down, or cap
  board.py read r1-mir                # constraints/notes addressed to you
  ... work inside your file scope ...
  board.py artifact R1 docs/research/r1-mir.md --kind research --summary "..."
  board.py consume 3 B1 --how "used R2 split manifest for dev-only fixtures"
  board.py log R1 --provider antigravity --model gemini-4-hydrogen --skills '["superpowers:writing-plans"]' --outcome ok
  board.py guard r1-mir               # pre-submit: fails while notes to you are unread
  board.py finish R1 r1-mir --status review
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import sqlite3
import subprocess
import time
from pathlib import Path

ROOT = Path(os.environ.get("STF_ROOT", Path.home() / "Projects" / "soundtrack-theme-finder"))
DB = ROOT / ".crew" / "board.db"
LIMITS = ROOT / "ops" / "limits.json"
STATUSES = ("open", "leased", "review", "blocked", "done", "cancelled")

SCHEMA = f"""
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS tasks (
 id TEXT PRIMARY KEY, title TEXT NOT NULL, lane TEXT,
 owner TEXT, provider TEXT, model TEXT, t3_thread TEXT,
 deps TEXT NOT NULL DEFAULT '[]' CHECK(json_valid(deps)),
 file_scope TEXT NOT NULL DEFAULT '[]' CHECK(json_valid(file_scope)),
 base_commit TEXT, acceptance TEXT, handoff_to TEXT,
 status TEXT NOT NULL DEFAULT 'open' CHECK(status IN {STATUSES}),
 attempts INTEGER NOT NULL DEFAULT 0, lease_expires_at INTEGER,
 created_at INTEGER NOT NULL DEFAULT (unixepoch()), updated_at INTEGER
);
CREATE TABLE IF NOT EXISTS notes (
 id INTEGER PRIMARY KEY, task TEXT NOT NULL, author TEXT NOT NULL, recipient TEXT,
 text TEXT NOT NULL CHECK(length(text) BETWEEN 1 AND 1200),
 read_at INTEGER, created_at INTEGER NOT NULL DEFAULT (unixepoch())
);
CREATE TABLE IF NOT EXISTS artifacts (
 id INTEGER PRIMARY KEY, task TEXT NOT NULL, path TEXT NOT NULL, sha256 TEXT NOT NULL,
 kind TEXT, summary TEXT, commit_sha TEXT, created_at INTEGER NOT NULL DEFAULT (unixepoch()),
 UNIQUE(task, path, sha256)
);
CREATE TABLE IF NOT EXISTS consumptions (
 id INTEGER PRIMARY KEY, artifact_id INTEGER NOT NULL REFERENCES artifacts(id),
 consumer_task TEXT NOT NULL, how TEXT NOT NULL,
 created_at INTEGER NOT NULL DEFAULT (unixepoch()), UNIQUE(artifact_id, consumer_task)
);
CREATE TABLE IF NOT EXISTS runlog (
 id INTEGER PRIMARY KEY, task TEXT NOT NULL, provider TEXT NOT NULL, model TEXT NOT NULL,
 t3_thread TEXT, skills TEXT NOT NULL DEFAULT '[]' CHECK(json_valid(skills)),
 outcome TEXT NOT NULL, minutes REAL, usage TEXT, created_at INTEGER NOT NULL DEFAULT (unixepoch())
);
CREATE TABLE IF NOT EXISTS events (
 id INTEGER PRIMARY KEY, kind TEXT NOT NULL, subject TEXT NOT NULL, detail TEXT,
 timestamp INTEGER NOT NULL DEFAULT (unixepoch())
);
CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events
BEGIN SELECT RAISE(ABORT,'events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events
BEGIN SELECT RAISE(ABORT,'events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS runlog_no_update BEFORE UPDATE ON runlog
BEGIN SELECT RAISE(ABORT,'run log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS runlog_no_delete BEFORE DELETE ON runlog
BEGIN SELECT RAISE(ABORT,'run log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS log_task_insert AFTER INSERT ON tasks
BEGIN INSERT INTO events(kind,subject,detail) VALUES ('task.add', NEW.id, NEW.title); END;
CREATE TRIGGER IF NOT EXISTS log_task_update AFTER UPDATE OF status, owner, provider ON tasks
BEGIN INSERT INTO events(kind,subject,detail) VALUES
 ('task.' || NEW.status, NEW.id, coalesce(NEW.owner,'') || ' ' || coalesce(NEW.provider,'')); END;
CREATE TRIGGER IF NOT EXISTS log_note AFTER INSERT ON notes
BEGIN INSERT INTO events(kind,subject,detail) VALUES
 ('note', NEW.task, NEW.id || ' ' || NEW.author || '->' || coalesce(NEW.recipient,'all')); END;
CREATE TRIGGER IF NOT EXISTS log_artifact AFTER INSERT ON artifacts
BEGIN INSERT INTO events(kind,subject,detail) VALUES
 ('artifact', NEW.task, NEW.id || ' ' || NEW.path || ' ' || substr(NEW.sha256,1,12)); END;
CREATE TRIGGER IF NOT EXISTS log_consume AFTER INSERT ON consumptions
BEGIN INSERT INTO events(kind,subject,detail) VALUES
 ('consume', NEW.consumer_task, 'artifact ' || NEW.artifact_id); END;
CREATE TRIGGER IF NOT EXISTS log_run AFTER INSERT ON runlog
BEGIN INSERT INTO events(kind,subject,detail) VALUES
 ('run', NEW.task, NEW.provider || '/' || NEW.model || ' ' || NEW.outcome); END;
"""


def limits():
    data = json.loads(LIMITS.read_text())
    start = dt.datetime.fromisoformat(data["started_at"]).timestamp()
    cap = start + float(data["wall_clock_hours"]) * 3600
    wind_down = start + float(data["wall_clock_hours"]) * 3600 * float(data["wind_down_fraction"])
    return data, start, wind_down, cap


def check_limits(conn):
    data, _, wind_down, cap = limits()
    now = time.time()
    if now >= cap:
        raise SystemExit("STOP: timebox cap reached; preserve runnable work, no new work")
    if now >= wind_down:
        raise SystemExit("WIND-DOWN: 90% of timebox used; no new claims, finish and preserve work")
    active = conn.execute("SELECT count(*) FROM tasks WHERE status='leased' AND lease_expires_at>unixepoch()").fetchone()[0]
    if active >= int(data["max_active_leases"]):
        raise SystemExit(f"Concurrency cap: {active} active leases (max {data['max_active_leases']})")
    return data


def main_head():
    try:
        return subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], text=True).strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def add(conn, a):
    with conn:
        conn.execute("""INSERT INTO tasks(id,title,lane,deps,file_scope,base_commit,acceptance,handoff_to,updated_at)
            VALUES(?,?,?,?,?,?,?,?,unixepoch()) ON CONFLICT(id) DO NOTHING""",
                     (a.id, a.title, a.lane, a.deps, a.scope, a.base or main_head(), a.acceptance, a.handoff_to))
    print(a.id)


def assign(conn, a):
    with conn:
        row = conn.execute("""UPDATE tasks SET provider=coalesce(?,provider), model=coalesce(?,model),
            t3_thread=coalesce(?,t3_thread), updated_at=unixepoch() WHERE id=? RETURNING id""",
                           (a.provider, a.model, a.thread, a.id)).fetchone()
    raise SystemExit(0 if row else f"No task {a.id}")


def claim(conn, a):
    data = check_limits(conn)
    with conn:
        row = conn.execute("""
         UPDATE tasks SET status='leased', attempts=attempts+(status='leased' AND owner IS NOT ?), owner=?,
           lease_expires_at=unixepoch()+?, updated_at=unixepoch()
         WHERE id=? AND attempts<? AND (status='open' OR (status='leased' AND (owner=? OR lease_expires_at<=unixepoch())))
         AND NOT EXISTS (SELECT 1 FROM json_each(tasks.deps) AS d LEFT JOIN tasks p ON p.id=d.value
            WHERE coalesce(p.status,'')!='done')
         RETURNING id, base_commit""", (a.owner, a.owner, int(data["lease_seconds"]), a.id, int(data["max_attempts"]), a.owner)).fetchone()
    if row is None:
        raise SystemExit("Task unavailable: leased by someone else, dependencies open, or attempts exhausted (rescope)")
    print(f"{row[0]} claimed by {a.owner}; base {row[1]}")


def renew(conn, a):
    data = limits()[0]
    with conn:
        row = conn.execute("""UPDATE tasks SET lease_expires_at=unixepoch()+?, updated_at=unixepoch()
           WHERE id=? AND owner=? AND status='leased' AND lease_expires_at>unixepoch() RETURNING id""",
                           (int(data["lease_seconds"]), a.id, a.owner)).fetchone()
    raise SystemExit(0 if row else "Lease lost; re-claim before continuing")


def finish(conn, a):
    with conn:
        row = conn.execute("""UPDATE tasks SET status=?, attempts=attempts+(?='blocked'), lease_expires_at=NULL,
           updated_at=unixepoch() WHERE id=? AND (owner=? OR ?='orch') RETURNING id""",
                           (a.status, a.status, a.id, a.owner, a.owner)).fetchone()
    raise SystemExit(0 if row else "Only the owner (or orch) can change this task")


def note(conn, a):
    with conn:
        nid = conn.execute("INSERT INTO notes(task,author,recipient,text) VALUES(?,?,?,?) RETURNING id",
                           (a.task, a.author, a.recipient, a.text)).fetchone()[0]
    print(nid)


def read(conn, owner, guard=False):
    rows = conn.execute("SELECT id,task,author,text FROM notes WHERE (recipient=? OR recipient='all') AND read_at IS NULL "
                        "AND author!=? ORDER BY id", (owner, owner)).fetchall()
    if guard and rows:
        raise SystemExit(f"Unread notes addressed to {owner}: {[r[0] for r in rows]} - run `read` first")
    for r in rows:
        print(f"#{r[0]} [{r[1]}] {r[2]}: {r[3]}")
    if not guard:
        with conn:
            conn.executemany("UPDATE notes SET read_at=unixepoch() WHERE id=?", ((r[0],) for r in rows))


def artifact(conn, a):
    path = Path(a.path).expanduser().resolve()
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    with conn:
        conn.execute("""INSERT INTO artifacts(task,path,sha256,kind,summary,commit_sha) VALUES(?,?,?,?,?,?)
            ON CONFLICT(task,path,sha256) DO NOTHING""", (a.task, str(path), digest, a.kind, a.summary, a.commit))
        aid = conn.execute("SELECT id FROM artifacts WHERE task=? AND path=? AND sha256=?", (a.task, str(path), digest)).fetchone()[0]
    print(f"artifact {aid} sha256 {digest}")


def consume(conn, a):
    with conn:
        conn.execute("INSERT INTO consumptions(artifact_id,consumer_task,how) VALUES(?,?,?) "
                     "ON CONFLICT(artifact_id,consumer_task) DO NOTHING", (a.artifact_id, a.task, a.how))
    print(f"{a.task} consumed artifact {a.artifact_id}")


def log(conn, a):
    with conn:
        conn.execute("INSERT INTO runlog(task,provider,model,t3_thread,skills,outcome,minutes,usage) VALUES(?,?,?,?,?,?,?,?)",
                     (a.task, a.provider, a.model, a.thread, a.skills, a.outcome, a.minutes, a.usage))
    print("logged")


def table(rows, headers):
    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    out += ["| " + " | ".join("" if v is None else str(v).replace("|", "/") for v in r) + " |" for r in rows]
    return "\n".join(out)


def show(conn, a):
    _, start, _, cap = limits()
    pct = 100 * (time.time() - start) / (cap - start)
    sections = [
        ("Tasks", "SELECT id,lane,status,owner,provider,model,t3_thread,base_commit,handoff_to,acceptance "
                  "FROM tasks ORDER BY created_at", (),
         ["task", "lane", "status", "owner", "provider", "model", "T3 thread", "base", "hands off to", "acceptance check"]),
        ("Artifacts and who picked them up",
         "SELECT a.id,a.task,a.path,substr(a.sha256,1,12),"
         "coalesce(group_concat(c.consumer_task || ': ' || c.how, '; '),'(not consumed yet)') "
         "FROM artifacts a LEFT JOIN consumptions c ON c.artifact_id=a.id GROUP BY a.id ORDER BY a.id", (),
         ["#", "from task", "path", "sha256", "consumed by"]),
        ("Run log", "SELECT task,provider,model,t3_thread,skills,outcome,minutes,usage FROM runlog ORDER BY id", (),
         ["task", "provider", "model", "T3 thread", "skills read", "outcome", "min", "usage"]),
        ("Latest events", "SELECT datetime(timestamp,'unixepoch','localtime'),kind,subject,detail "
                          "FROM events ORDER BY id DESC LIMIT ?", (a.events,), ["time", "kind", "subject", "detail"]),
    ]
    parts = [f"# Crew board ({dt.datetime.now():%Y-%m-%d %H:%M}) - timebox {pct:.0f}% used"]
    parts += [f"## {name}\n\n" + table(conn.execute(sql, args).fetchall(), headers) for name, sql, args, headers in sections]
    text = "\n\n".join(parts) + "\n"
    if a.write:
        (ROOT / ".crew" / "BOARD.md").write_text(text)
    print(text)


def parse():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    c = p.add_subparsers(dest="action", required=True)
    c.add_parser("init")
    s = c.add_parser("add")
    s.add_argument("id"); s.add_argument("--title", required=True); s.add_argument("--lane")
    s.add_argument("--deps", default="[]"); s.add_argument("--scope", default="[]", help="JSON list of paths/globs")
    s.add_argument("--base"); s.add_argument("--acceptance"); s.add_argument("--handoff-to")
    s = c.add_parser("assign")
    s.add_argument("id"); s.add_argument("--provider"); s.add_argument("--model"); s.add_argument("--thread")
    for name in ("claim", "renew"):
        s = c.add_parser(name); s.add_argument("id"); s.add_argument("owner")
    s = c.add_parser("finish")
    s.add_argument("id"); s.add_argument("owner"); s.add_argument("--status", default="review", choices=STATUSES)
    s = c.add_parser("note")
    s.add_argument("task"); s.add_argument("author"); s.add_argument("recipient"); s.add_argument("text")
    for name in ("read", "guard"):
        c.add_parser(name).add_argument("owner")
    s = c.add_parser("artifact")
    s.add_argument("task"); s.add_argument("path"); s.add_argument("--kind"); s.add_argument("--summary"); s.add_argument("--commit")
    s = c.add_parser("consume")
    s.add_argument("artifact_id", type=int); s.add_argument("task"); s.add_argument("--how", required=True)
    s = c.add_parser("log")
    s.add_argument("task"); s.add_argument("--provider", required=True); s.add_argument("--model", required=True)
    s.add_argument("--thread"); s.add_argument("--skills", default="[]"); s.add_argument("--outcome", required=True)
    s.add_argument("--minutes", type=float); s.add_argument("--usage")
    s = c.add_parser("show")
    s.add_argument("--events", type=int, default=15); s.add_argument("--write", action="store_true")
    return p.parse_args()


def main():
    a = parse()
    DB.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB, timeout=15) as conn:
        conn.executescript(SCHEMA)
        actions = {
            "init": lambda: print(DB), "add": lambda: add(conn, a), "assign": lambda: assign(conn, a),
            "claim": lambda: claim(conn, a), "renew": lambda: renew(conn, a), "finish": lambda: finish(conn, a),
            "note": lambda: note(conn, a), "read": lambda: read(conn, a.owner), "guard": lambda: read(conn, a.owner, True),
            "artifact": lambda: artifact(conn, a), "consume": lambda: consume(conn, a), "log": lambda: log(conn, a),
            "show": lambda: show(conn, a),
        }
        actions[a.action]()


if __name__ == "__main__":
    main()
