"""Entry point.

    FurScraper.exe            opens the web UI in your browser
    FurScraper.exe --run      performs one scrape and exits
    FurScraper.exe --serve    starts the interface without opening a browser

Two scheduled tasks use the latter two: --run on an interval to scrape, and
--serve at log-in so the bookmarked address is always live. From source the
equivalents are `python furscraper.py`, `--run` and `--serve`.

Startup is wrapped so an unexpected failure produces a dialog rather than
nothing at all: a windowed build has no console, so without this an early crash
would look exactly like the program refusing to open. The exception is --run,
which reports to the dashboard's run history like any other failed run (see
runlog.py for why a scheduled run must never wait on a dialog).
"""
import sys

import dialogs


def _record_run_failure(exc, detail):
    """Log a --run startup failure and add it to the run history. True if that
    worked; False sends the caller back to the dialog."""
    try:
        import time

        import runlog
        from common import LOG_PATH

        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} ERROR run failed to start\n{detail}")
        runlog.record("scheduled", time.time(), fatal=f"Failed to start: {exc}")
        return True
    except Exception:
        return False


def _fatal(exc, args):
    import traceback

    detail = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    if "--run" in args and _record_run_failure(exc, detail):
        sys.exit(1)
    dialogs.error("FurScraper failed to start", f"{exc}\n\n{detail[-1200:]}")
    sys.exit(1)


def main():
    args = sys.argv[1:]
    try:
        from common import pin_ca_bundle

        pin_ca_bundle()
        if "--run" in args:
            import scraper

            scraper.main()
        elif "--serve" in args:
            import webapp

            webapp.main(open_browser=False)
        else:
            import webapp

            webapp.main()
    except SystemExit:
        raise
    except BaseException as e:  # noqa: BLE001 - last resort, must not fail silently
        _fatal(e, args)


if __name__ == "__main__":
    main()
