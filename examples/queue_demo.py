"""queue_demo.py: one main process starts worker processes that share a SQLite task queue.

Run it:   python queue_demo.py

What you'll see:
  - 3 worker processes (different PIDs) pulling tasks from the same table.
  - "crash-me": a worker dies while holding it. Its lease runs out, and another worker finishes it.
  - "freeze-me": a worker freezes past its lease. Another worker takes over and finishes it.
    When the frozen one wakes up, its result is REJECTED by the attempt number (fencing token).
"""
import os
import random
import sqlite3
import subprocess
import sys
import time

DB = "demo_queue.db"
LEASE_SECONDS = 2          # a worker owns a task for at most this long
FREEZE_SECONDS = 6         # how long "freeze-me" hangs on its first attempt


def log(msg):
    print(msg, flush=True)  # flush so output from several processes shows up right away


def connect():
    conn = sqlite3.connect(DB, timeout=10, isolation_level=None)  # autocommit
    conn.execute("PRAGMA journal_mode=WAL")  # lets several processes share the file
    conn.row_factory = sqlite3.Row
    return conn


# ---------- the queue: three functions over one table ----------

def setup():
    for suffix in ("", "-wal", "-shm"):
        if os.path.exists(DB + suffix):
            os.remove(DB + suffix)
    conn = connect()
    conn.execute("""
        CREATE TABLE tasks (
            id          INTEGER PRIMARY KEY,
            name        TEXT,
            status      TEXT DEFAULT 'pending',   -- pending -> running -> done
            attempt     INTEGER DEFAULT 0,        -- the fencing token
            lease_until REAL,                     -- unix time the current owner's lease ends
            done_by     INTEGER                   -- PID of the worker whose result was accepted
        )""")
    names = ["task-1", "crash-me", "task-3", "freeze-me", "task-5", "task-6"]
    for name in names:
        conn.execute("INSERT INTO tasks (name) VALUES (?)", (name,))
    conn.close()


def claim(conn):
    """Atomically take one task: a pending one, or one whose owner's lease ran out."""
    now = time.time()
    rows = conn.execute("""
        UPDATE tasks
        SET status = 'running', attempt = attempt + 1, lease_until = ?
        WHERE id = (
            SELECT id FROM tasks
            WHERE status = 'pending'
               OR (status = 'running' AND lease_until < ?)
            ORDER BY id LIMIT 1
        )
        RETURNING *""", (now + LEASE_SECONDS, now)).fetchall()
    return rows[0] if rows else None


def finish(conn, task):
    """Save the result ONLY if nobody has claimed the task again since we did."""
    cur = conn.execute(
        "UPDATE tasks SET status = 'done', done_by = ? WHERE id = ? AND attempt = ?",
        (os.getpid(), task["id"], task["attempt"]))
    return cur.rowcount == 1


# ---------- the worker process ----------

def worker():
    pid = os.getpid()
    conn = connect()
    log(f"  [worker {pid}] started")
    idle_polls = 0
    while True:
        task = claim(conn)
        if task is None:
            idle_polls += 1
            if idle_polls > 12:                 # nothing to do for ~6 s: stop, so the demo ends
                log(f"  [worker {pid}] queue empty, exiting")
                return
            time.sleep(0.5)
            continue
        idle_polls = 0
        name, attempt = task["name"], task["attempt"]
        log(f"  [worker {pid}] claimed {name} (attempt {attempt})")

        if name == "crash-me" and attempt == 1:
            log(f"  [worker {pid}] !!! CRASHING while holding {name}")
            os._exit(1)                         # die instantly, like kill -9

        if name == "freeze-me" and attempt == 1:
            log(f"  [worker {pid}] ... frozen on {name} for {FREEZE_SECONDS}s (lease is {LEASE_SECONDS}s)")
            time.sleep(FREEZE_SECONDS)
        else:
            time.sleep(random.uniform(0.5, 1.0))  # pretend we're waiting on the LLM API

        if finish(conn, task):
            log(f"  [worker {pid}] finished {name} (attempt {attempt}) -> ACCEPTED")
        else:
            log(f"  [worker {pid}] finished {name} (attempt {attempt}) -> REJECTED, a newer attempt took over")


# ---------- the main process ----------

def main():
    setup()
    log(f"[main {os.getpid()}] queued 6 tasks, starting 3 worker processes")
    # Same program, different argument: this is "agent-runtime" vs "agent-runtime worker".
    workers = [subprocess.Popen([sys.executable, __file__, "worker"]) for _ in range(3)]
    for p in workers:
        p.wait()

    log(f"\n[main {os.getpid()}] final state of the queue:")
    conn = connect()
    for row in conn.execute("SELECT name, status, attempt, done_by FROM tasks ORDER BY id"):
        log(f"  {row['name']:<10} {row['status']:<5} attempts={row['attempt']}  done_by={row['done_by']}")


if __name__ == "__main__":
    if sys.argv[1:] == ["worker"]:
        worker()
    else:
        main()
