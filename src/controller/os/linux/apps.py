"""Installed-application index built from XDG .desktop entries.

open_app must never hand a spoken (or model-generated) string to a shell. This
index turns a spoken name into the id of an installed desktop entry, and the
adapter launches only that id via `gtk-launch` (argv, no shell). A name that
matches nothing installed is refused rather than guessed.
"""

from __future__ import annotations

import configparser
import difflib
import os
import re
from pathlib import Path

# Close enough for light mis-hearings ("fire fox"), strict enough that
# unrelated names don't collide.
_FUZZY_CUTOFF = 0.82
_FILLER = {"the", "a", "an", "my", "app", "application", "please", "now"}
# Exec wrappers whose basename says nothing about the app itself.
_WRAPPERS = {"env", "flatpak", "sh", "bash", "snap", "gtk-launch", "dex"}


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9+ ]+", " ", text.lower())).strip()


def _data_dirs() -> list[Path]:
    home = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    dirs = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    return [Path(d) / "applications" for d in [home, *dirs.split(":")] if d]


def _exec_name(exec_line: str) -> str | None:
    for token in exec_line.split():
        if "=" in token or token.startswith("%"):
            continue  # env assignments, field codes
        name = Path(token.strip("\"'")).name
        return None if name in _WRAPPERS else name
    return None


class AppIndex:
    """Spoken name -> desktop id. Loaded lazily on first use; earlier data dirs
    (the user's own) win over system ones, matching XDG precedence."""

    def __init__(self, dirs: list[Path] | None = None):
        self._dirs = dirs
        self._keys: dict[str, str] | None = None

    def _load(self) -> dict[str, str]:
        keys: dict[str, str] = {}
        seen: set[str] = set()
        for directory in self._dirs if self._dirs is not None else _data_dirs():
            if not directory.is_dir():
                continue
            for path in sorted(directory.glob("*.desktop")):
                desktop_id = path.stem
                if desktop_id in seen:
                    continue
                seen.add(desktop_id)
                entry = self._read_entry(path)
                if entry is None:
                    continue
                candidates = [entry.get("name", ""), desktop_id,
                              desktop_id.rsplit(".", 1)[-1]]
                exec_name = _exec_name(entry.get("exec", ""))
                if exec_name:
                    candidates.append(exec_name)
                for candidate in candidates:
                    key = _normalize(candidate)
                    if key:
                        keys.setdefault(key, desktop_id)
        return keys

    @staticmethod
    def _read_entry(path: Path) -> dict[str, str] | None:
        parser = configparser.ConfigParser(interpolation=None, strict=False)
        try:
            parser.read(path, encoding="utf-8")
        except (configparser.Error, OSError, UnicodeDecodeError):
            return None
        if not parser.has_section("Desktop Entry"):
            return None
        section = parser["Desktop Entry"]
        if section.get("Type") != "Application":
            return None
        if section.get("NoDisplay", "").lower() == "true" or \
                section.get("Hidden", "").lower() == "true":
            return None
        return {"name": section.get("Name", ""), "exec": section.get("Exec", "")}

    @property
    def keys(self) -> dict[str, str]:
        if self._keys is None:
            self._keys = self._load()
        return self._keys

    def resolve(self, spoken: str) -> str | None:
        """Desktop id for a spoken app name, or None if nothing installed matches.
        Tries the whole phrase, then shorter leading prefixes ("firefox now" ->
        "firefox"), then a fuzzy match on the whole phrase."""
        words = [w for w in _normalize(spoken).split() if w not in _FILLER]
        if not words:
            return None
        for end in range(len(words), 0, -1):
            hit = self.keys.get(" ".join(words[:end]))
            if hit:
                return hit
        phrase = " ".join(words)
        close = difflib.get_close_matches(phrase, list(self.keys), n=1, cutoff=_FUZZY_CUTOFF)
        if close:
            return self.keys[close[0]]
        # Partial names ("binding of isaac" -> "the binding of isaac rebirth"):
        # whole-word containment, shortest name wins. Short phrases are skipped
        # so a word like "go" can't land on some arbitrary app.
        if len(phrase) < 4:
            return None
        partial = sorted((k for k in self.keys if f" {phrase} " in f" {k} "), key=len)
        return self.keys[partial[0]] if partial else None
