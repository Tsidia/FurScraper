import os
import sys
import json
import copy
from pathlib import Path

APP_NAME = "FurScraper"
APPDATA = Path(os.environ.get("APPDATA", Path.home())) / APP_NAME
APPDATA.mkdir(parents=True, exist_ok=True)

CONFIG_PATH = APPDATA / "config.json"
SEEN_DB_PATH = APPDATA / "seen.db"
LOG_PATH = APPDATA / "scraper.log"
# The web UI's access key, kept out of config.json so that exporting or sharing
# a config never leaks it, and so rewriting config cannot lose it.
UI_KEY_PATH = APPDATA / "ui.key"
# Paired-device session tokens, same reasoning: never part of config.json.
SESSIONS_PATH = APPDATA / "sessions.json"
# Outcome of recent runs, scheduled and manual, for the dashboard (runlog.py).
RUNS_PATH = APPDATA / "runs.json"
CA_BUNDLE_PATH = APPDATA / "cacert.pem"


def pin_ca_bundle():
    """Point requests at a copy of its CA bundle that Windows will not delete.

    A packaged build unpacks certifi's cacert.pem into %TEMP% with everything
    else, and requests checks that the file still exists on every HTTPS call.
    Storage Sense and Disk Cleanup empty %TEMP% on a schedule, skipping only
    files that are locked, which this one is not. The interface stays up from
    log-in onwards, so given enough uptime the file goes and every scrape it
    starts fails with "Could not find a suitable TLS CA certificate bundle".
    (webapp._load_assets is the same problem for the UI files.) A copy under
    APPDATA outlives that.

    Does nothing from source, where certifi's file lives in site-packages, or
    when the user has pointed requests at a bundle of their own.
    """
    if not getattr(sys, "frozen", False):
        return
    if os.environ.get("REQUESTS_CA_BUNDLE") or os.environ.get("CURL_CA_BUNDLE"):
        return
    import certifi

    tmp = CA_BUNDLE_PATH.with_name(f"cacert.{os.getpid()}.tmp")
    try:
        data = Path(certifi.where()).read_bytes()
        if not CA_BUNDLE_PATH.exists() or CA_BUNDLE_PATH.read_bytes() != data:
            # Written aside and swapped in, so a --run and a --serve starting
            # together never read half a file.
            tmp.write_bytes(data)
            os.replace(tmp, CA_BUNDLE_PATH)
    except OSError:
        tmp.unlink(missing_ok=True)
        if not CA_BUNDLE_PATH.exists():
            return
    os.environ["REQUESTS_CA_BUNDLE"] = str(CA_BUNDLE_PATH)

DEFAULT_CONFIG = {
    "output_dir": str(Path.home() / "Pictures" / "FurScraper"),
    "interval_minutes": 60,
    # Fixed so the UI's address never changes and can be bookmarked. Below
    # 49152, which is where Windows starts handing out ephemeral ports, so it
    # will not be taken at random by something else.
    "ui_port": 47821,
    # Keep the interface reachable at that address from log-in onwards, so the
    # bookmark always works. Off means the UI only exists while you have it
    # open, and closes with the tab.
    "keep_ui_running": True,
    # Off means the server binds loopback only, exactly as it always has. On
    # means it also listens on the LAN so phones and other computers can reach
    # the gallery; those devices authenticate by pairing, never by default.
    "lan_enabled": False,
    # The mDNS hostname the Tsidia hub advertises: <hub_name>.local. One name
    # serves every Tsidia app on this machine, so it is a machine-level choice
    # that happens to live in each app's config.
    "hub_name": "tsidia",
    "blacklist": [],
    "fa_auth": {"cookie_a": "", "cookie_b": ""},
    "modules": {
        "e621": {
            "enabled": False,
            "username": "",
            "api_key": "",
            "searches": [],
        },
        "fa_artists": {"enabled": False, "artists": []},
        "fa_watchlist": {"enabled": False},
        "fa_search": {"enabled": False, "queries": []},
    },
}


def _migrate_v1(data):
    """Old flat schema (pre-modules) → nested schema. No-op if already migrated."""
    if "modules" in data:
        return data
    return {
        "output_dir": data.get("output_dir", DEFAULT_CONFIG["output_dir"]),
        "interval_minutes": data.get("interval_minutes", 60),
        "blacklist": data.get("blacklist", []),
        "fa_auth": {"cookie_a": "", "cookie_b": ""},
        "modules": {
            "e621": {
                "enabled": True,  # existing users had e621 configured — keep enabled
                "username": data.get("username", ""),
                "api_key": data.get("api_key", ""),
                "searches": data.get("searches", []),
            },
            "fa_artists": {"enabled": False, "artists": []},
            "fa_watchlist": {"enabled": False},
            "fa_search": {"enabled": False, "queries": []},
        },
    }


def _merge_defaults(cfg):
    merged = copy.deepcopy(DEFAULT_CONFIG)

    def merge(dst, src):
        for k, v in src.items():
            if isinstance(v, dict) and isinstance(dst.get(k), dict):
                merge(dst[k], v)
            else:
                dst[k] = v

    merge(merged, cfg)
    return merged


def load_config():
    if not CONFIG_PATH.exists():
        return copy.deepcopy(DEFAULT_CONFIG)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return _merge_defaults(_migrate_v1(data))
    except Exception:
        return copy.deepcopy(DEFAULT_CONFIG)


def save_config(cfg):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
