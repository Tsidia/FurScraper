"""Run history: how recent scrapes went, for the dashboard.

Scheduled runs happen in a separate, windowless process that nobody is
watching, so their outcome has to be left somewhere the interface can find it.
That used to be a message box, which was worse than useless on a schedule: the
box blocks the process until someone clicks OK, and the scheduled task skips a
new run while the old one is still alive, so one unanswered error stopped all
scraping until it was noticed. Each run now records itself here instead, and
the dashboard shows the result.

Both the --run process and the interface (manual runs) write, and the
interface reads every couple of seconds, so a write goes to a side file and is
swapped in: a reader never sees half a file. Windows refuses that swap while
another process has the file open, which a reader briefly does, hence the
retry.
"""
import json
import os
import time

from common import RUNS_PATH

KEEP = 50  # about two days at the default hourly interval


def recent(limit=KEEP):
    """Newest first. Never raises: a missing or damaged file is no history."""
    try:
        runs = json.loads(RUNS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(runs, list):
        return []
    return [r for r in runs if isinstance(r, dict)][:limit]


def record(kind, started_at, new=0, errors=0, failures=(), fatal=None):
    """Prepend one run's outcome. kind is "scheduled" or "manual".

    failures are module-level failures ("FA Watchlist: ..."); fatal is set when
    the run as a whole died before finishing. Raises OSError when the history
    cannot be written.
    """
    entry = {
        "kind": kind,
        "started_at": started_at,
        "finished_at": time.time(),
        "new": int(new),
        "errors": int(errors),
        "failures": list(failures),
        "fatal": fatal,
    }
    runs = [entry] + recent(KEEP - 1)
    tmp = RUNS_PATH.with_name(f"runs.{os.getpid()}.tmp")
    try:
        tmp.write_text(json.dumps(runs, indent=1), encoding="utf-8")
        for _ in range(20):
            try:
                os.replace(tmp, RUNS_PATH)
                return entry
            except PermissionError:
                time.sleep(0.05)
        os.replace(tmp, RUNS_PATH)  # last try; let its error through
        return entry
    finally:
        tmp.unlink(missing_ok=True)
