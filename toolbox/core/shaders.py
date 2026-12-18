"""Safe per-system shader picker.

Two mechanisms, picked by the installed Batocera version (``mode()``):

* Batocera 43 and older read ``<system>-renderer.shader`` from batocera.conf (a
  path to one preset, e.g. ``crt/crt-royale``), and that key beats the named
  ``shaderset``. ``get_renderer()``/``set_renderer()`` manage it.
* Batocera 44 dropped that key: a shader comes only from a shaderset's
  ``rendering-defaults.yml``. The Toolbox owns one set, ``toolbox``
  (``<user shaders>/configs/toolbox/rendering-defaults.yml``), writes the pick
  there, and points the system at it with ``<system>.shaderset=toolbox``. It
  never edits any other set. ``get_set_shader()``/``set_set_shader()``.

Either way it enumerates the shader presets that ACTUALLY EXIST under the
shader dirs and only ever writes one of those, which is what kills the
silent-fail trap (a typo'd preset name loads nothing, with no error).

`enumerate_presets()` returns the valid values; `entries()` turns that flat list
into a folder->preset browse tree; `get_renderer()`/`set_renderer()` read and
rewrite batocera.conf, preserving every other line and writing a capped,
timestamped backup before each edit (atomic write, via config).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import config

PRESET_EXTS = (".glslp", ".slangp")
# Sentinel value meaning "remove the override so the system inherits global".
INHERIT = "__inherit__"


def enumerate_presets() -> list[str]:
    """Valid ``-renderer.shader`` values: preset paths relative to the shader
    dir, without extension, merged from the system and user shader trees and
    de-duplicated (a preset may ship both .glslp and .slangp)."""
    found: set[str] = set()
    for root in (config.system_shaders_dir(), config.user_shaders_dir()):
        if not root.is_dir():
            continue
        for ext in PRESET_EXTS:
            for p in root.rglob(f"*{ext}"):
                rel = p.relative_to(root).with_suffix("")
                found.add(rel.as_posix())
    return sorted(found)


def entries(prefix: str = "", presets: list[str] | None = None) -> tuple[list[str], list[str]]:
    """Browse one level of the preset tree.

    Returns ``(subdirs, leaves)`` for the given path prefix ("" is the root):
    ``subdirs`` are child folder names that contain presets somewhere below,
    ``leaves`` are full preset paths selectable at this level.
    """
    presets = enumerate_presets() if presets is None else presets
    pre = prefix.strip("/")
    head = (pre + "/") if pre else ""
    subdirs: set[str] = set()
    leaves: list[str] = []
    for p in presets:
        if pre and not p.startswith(head):
            continue
        rest = p[len(head):]
        if "/" in rest:
            subdirs.add(rest.split("/", 1)[0])
        else:
            leaves.append(p)
    return (sorted(subdirs), sorted(leaves))


def _read_conf_text() -> str:
    """batocera.conf text. Empty only when genuinely absent; a present-but-
    unreadable conf RAISES so its snapshot is never rewritten over the real
    file (see config.read_conf_text)."""
    return config.read_conf_text()


def get_renderer(system: str, text: str | None = None) -> str | None:
    """Current ``<system>-renderer.shader`` value, or None if unset."""
    text = _read_conf_text() if text is None else text
    rx = re.compile(rf"^\s*{re.escape(system)}-renderer\.shader\s*=\s*(.*)$", re.MULTILINE)
    m = rx.search(text)
    return m.group(1).strip() if m else None


def set_renderer(system: str, value: str, *, presets: list[str] | None = None) -> None:
    """Write (or clear) the system's renderer shader in batocera.conf.

    ``value`` must be a real preset from ``enumerate_presets()``, or the
    ``INHERIT`` sentinel to remove the override. Anything else raises ValueError
    BEFORE the file is touched, so an invalid value can never reach the conf.
    Every other line is preserved; a timestamped backup is written once.
    """
    key = f"{system}-renderer.shader"
    if value != INHERIT:
        valid = enumerate_presets() if presets is None else presets
        if value not in valid:
            raise ValueError(f"not a valid shader preset: {value!r}")

    # Read the current conf up front. A failed read RAISES here (not "") so we
    # never rewrite an empty file over a real, momentarily-unreadable conf.
    text = _read_conf_text()
    lines = text.splitlines()
    rx = re.compile(rf"^\s*{re.escape(system)}-renderer\.shader\s*=")
    kept = [ln for ln in lines if not rx.match(ln)]
    if value != INHERIT:
        kept.append(f"{key}={value}")

    # Back up (capped) then write atomically, both handled by config.
    config.write_batocera_conf("\n".join(kept) + "\n")


# ---------------------------------------------------------------------------
# Batocera 44+: the Toolbox-owned shaderset
# ---------------------------------------------------------------------------
TOOLBOX_SET = "toolbox"


def mode(version: str | None = None) -> str:
    """``"shaderset"`` on Batocera 44+, ``"renderer"`` before. An unreadable
    version counts as new: the renderer key does nothing on 44+, while a
    shaderset at least exists on older releases."""
    if version is None:
        from . import bios
        version = bios.batocera_version()
    try:
        major = int(version.split(".")[0])
    except (ValueError, AttributeError):
        return "shaderset"
    return "renderer" if major < 44 else "shaderset"


def toolbox_set_path() -> Path:
    return config.user_shaders_dir() / "configs" / TOOLBOX_SET / "rendering-defaults.yml"


def read_set_entries(path: Path | None = None) -> dict[str, str]:
    """``{system: preset}`` from the Toolbox's own yml. It only ever holds what
    ``write_set_entries`` wrote (``<sys>:`` then ``  shader: "<preset>"``), so a
    line parser is enough and no YAML library is needed."""
    path = path or toolbox_set_path()
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    out: dict[str, str] = {}
    current = None
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not line.startswith((" ", "\t")):
            current = line.split(":", 1)[0].strip()
            continue
        key, _, val = line.strip().partition(":")
        if current and current != "default" and key == "shader":
            val = val.strip()
            try:
                val = json.loads(val) if val.startswith('"') else val
            except ValueError:
                pass
            if val and val != "null":
                out[current] = val
    return out


def write_set_entries(entries: dict[str, str], path: Path | None = None) -> None:
    """Rewrite the Toolbox yml. ``default: {}`` is always there: batocera-launch
    loads the file with ``yaml.load`` and an empty file would come back as None
    and crash the launch. Values are JSON strings, which are valid YAML and
    survive spaces, colons and ``#`` in preset paths."""
    path = path or toolbox_set_path()
    lines = ["## Written by Batocera Toolbox (Shaders). Edit it from the Toolbox:",
             "## it rewrites this file on every change.",
             "default: {}"]
    for system in sorted(entries):
        lines += [f"{system}:", f"  shader: {json.dumps(entries[system])}"]
    path.parent.mkdir(parents=True, exist_ok=True)
    config.atomic_write_text(path, "\n".join(lines) + "\n")


def _conf_value(key: str, text: str) -> str | None:
    rx = re.compile(rf"^\s*{re.escape(key)}\s*=\s*(.*)$", re.MULTILINE)
    m = rx.search(text)
    return m.group(1).strip() if m else None


def get_set_shader(system: str, text: str | None = None,
                   entries: dict[str, str] | None = None) -> str:
    """What the system uses on 44+, as a label for the system list."""
    text = _read_conf_text() if text is None else text
    own = _conf_value(f"{system}.shaderset", text)
    if own == TOOLBOX_SET:
        entries = read_set_entries() if entries is None else entries
        return entries.get(system) or "(toolbox set, no shader)"
    if own:
        return f"(set: {own})"
    glob = _conf_value("global.shaderset", text)
    return f"(global set: {glob})" if glob else "(inherit global)"


def set_set_shader(system: str, value: str, *, presets: list[str] | None = None) -> None:
    """44+: pick a preset for one system through the Toolbox set, or clear it.

    ``value`` must be a real preset or ``INHERIT``. Setting writes the yml entry
    and ``<system>.shaderset=toolbox``. INHERIT drops the yml entry and removes
    ``<system>.shaderset`` only when it names the Toolbox set, so a set you
    chose by hand is never touched. Validation happens before any write.
    """
    if value != INHERIT:
        valid = enumerate_presets() if presets is None else presets
        if value not in valid:
            raise ValueError(f"not a valid shader preset: {value!r}")

    text = _read_conf_text()       # raises on an unreadable conf: no rewrite
    entries = read_set_entries()
    if value == INHERIT:
        entries.pop(system, None)
    else:
        entries[system] = value
    write_set_entries(entries)

    rx = re.compile(rf"^\s*{re.escape(system)}\.shaderset\s*=\s*(.*)$")
    lines = text.splitlines()
    if value == INHERIT:
        kept = [ln for ln in lines if not ((m := rx.match(ln)) and m.group(1).strip() == TOOLBOX_SET)]
    else:
        kept = [ln for ln in lines if not rx.match(ln)] + [f"{system}.shaderset={TOOLBOX_SET}"]
    if kept != lines:
        config.write_batocera_conf("\n".join(kept) + "\n")


def current_label(system: str, text: str | None = None,
                  entries: dict[str, str] | None = None, *, how: str | None = None) -> str:
    """Label for the system list in whichever mode is active."""
    if (how or mode()) == "renderer":
        return get_renderer(system, text) or "(inherit global)"
    return get_set_shader(system, text, entries)


def set_shader(system: str, value: str, *, presets: list[str] | None = None,
               how: str | None = None) -> None:
    """Apply a pick in whichever mode is active."""
    if (how or mode()) == "renderer":
        set_renderer(system, value, presets=presets)
    else:
        set_set_shader(system, value, presets=presets)
