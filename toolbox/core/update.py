"""Update check: is a newer Toolbox release out, and install it on request.

``check()`` asks the GitHub releases API for the latest tag at most once a day
(the answer is cached in the state dir), so opening the Toolbox offline costs
nothing and the unauthenticated API limit is never close. Turn it off with
``"update_check": false`` in settings.json.

``run_update()`` does what the README's one-liner does: it downloads the NEW
release's ``install.sh`` and runs ``install.sh --update`` pinned to that tag.
``TOOLBOX_NO_ES_RESTART=1`` stops the installer killing EmulationStation while
the Toolbox (an ES Port) is still on screen; the launcher restarts ES after the
Toolbox closes instead, so the refreshed Port metadata loads.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import time

from . import config

REPO = "t3chnaztea/batocera-toolbox"
API_LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
CHECK_EVERY = 24 * 3600
_TAG = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")


def parse_version(v: str) -> tuple[int, int, int] | None:
    """``"v0.4.3"`` or ``"0.4.3"`` -> ``(0, 4, 3)``; None for anything else."""
    m = _TAG.match(v if v.startswith("v") else f"v{v}")
    return tuple(int(x) for x in m.groups()) if m else None


def is_newer(tag: str | None, current: str) -> bool:
    a, b = parse_version(tag or ""), parse_version(current)
    return bool(a and b and a > b)


def enabled(settings: dict | None = None) -> bool:
    settings = config.load_settings() if settings is None else settings
    return settings.get("update_check", True) is not False


def _cache_path():
    return config.app_state_dir() / "update.json"


def _read_cache() -> dict:
    try:
        data = json.loads(_cache_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _fetch_latest(timeout: int = 6) -> str | None:
    try:
        r = subprocess.run(
            ["curl", "-fsSL", "--max-time", str(timeout),
             "-H", "Accept: application/vnd.github+json", API_LATEST],
            capture_output=True, text=True, timeout=timeout + 4)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None
    try:
        tag = json.loads(r.stdout).get("tag_name", "")
    except (ValueError, AttributeError):
        return None
    return tag if parse_version(tag) else None


def check(force: bool = False, now: float | None = None, fetch=_fetch_latest) -> str | None:
    """Latest release tag (e.g. ``"v0.4.3"``), or None when unknown/disabled.

    Uses the cached answer while it's under a day old. A failed fetch keeps the
    last good tag and is retried at the next daily check, not on every open.
    """
    if not enabled():
        return None
    now = time.time() if now is None else now
    cache = _read_cache()
    try:
        fresh = "checked" in cache and 0 <= now - float(cache["checked"]) < CHECK_EVERY
    except (TypeError, ValueError):
        fresh = False
    if not force and fresh:
        return cache.get("tag") or None
    tag = fetch() or cache.get("tag") or None
    try:
        config.atomic_write_text(_cache_path(), json.dumps({"checked": now, "tag": tag or ""}))
    except OSError:
        pass
    return tag


def run_update(tag: str, timeout: int = 300) -> tuple[bool, str]:
    """Install release ``tag``. Returns ``(ok, last line of output)``.

    The tag must look like ``vX.Y.Z``: it goes into a URL and an env var, so
    anything else is refused before a single byte is downloaded.
    """
    if not parse_version(tag) or not tag.startswith("v"):
        return False, f"not a release tag: {tag!r}"
    url = f"https://raw.githubusercontent.com/{REPO}/{tag}/install.sh"
    fd, script = tempfile.mkstemp(prefix="toolbox-install-", suffix=".sh")
    os.close(fd)
    try:
        dl = subprocess.run(["curl", "-fsSL", "--max-time", "60", "-o", script, url],
                            capture_output=True, text=True, timeout=90)
        if dl.returncode != 0:
            return False, (dl.stderr.strip().splitlines() or ["download failed"])[-1]
        env = dict(os.environ, TOOLBOX_REF=tag, TOOLBOX_NO_ES_RESTART="1")
        r = subprocess.run(["bash", script, "--update"], capture_output=True, text=True,
                           env=env, timeout=timeout, stdin=subprocess.DEVNULL)
        lines = [ln for ln in (r.stdout + "\n" + r.stderr).splitlines() if ln.strip()]
        return r.returncode == 0, (lines[-1] if lines else "")
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, f"{type(e).__name__}: {e}"
    finally:
        try:
            os.unlink(script)
        except OSError:
            pass
