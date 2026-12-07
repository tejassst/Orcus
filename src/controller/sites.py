"""Preferred-sites store: spoken name -> URL, for direct navigation.

"go to youtube" opens youtube.com instead of googling "youtube". Seeded with
common sites; unknown names are resolved by Gemini and saved here so the next
request is instant.
"""

from __future__ import annotations

import difflib
import json
import re
from pathlib import Path

_STORE_PATH = Path(__file__).resolve().parents[2] / "config" / "sites.json"

# Words that carry no site identity — dropped before matching so "the video site"
# reduces to "video".
_FILLER = {"the", "a", "an", "my", "please", "site", "website", "page", "web"}

# Descriptor phrase -> canonical site name (must exist in the store). Lets vague
# speech resolve: "open the video site" -> youtube. Kept small and unambiguous.
_DESCRIPTORS: dict[str, str] = {
    "video": "youtube", "videos": "youtube",
    "search engine": "google",
    "code": "github", "repo": "github", "repos": "github", "repository": "github",
    "email": "gmail", "mail": "gmail",
    "encyclopedia": "wikipedia",
}

# How close a lexical match must be (0..1). High enough that "hacker noon" does
# NOT collide with "hacker news" (~0.73) — unknown names still reach the resolver.
_FUZZY_CUTOFF = 0.82

DEFAULT_SITES: dict[str, str] = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "github": "https://github.com",
    "twitter": "https://x.com",
    "x": "https://x.com",
    "reddit": "https://www.reddit.com",
    "maps": "https://maps.google.com",
    "google maps": "https://maps.google.com",
    "chatgpt": "https://chatgpt.com",
    "claude": "https://claude.ai",
    "netflix": "https://www.netflix.com",
    "amazon": "https://www.amazon.com",
    "wikipedia": "https://www.wikipedia.org",
    "stack overflow": "https://stackoverflow.com",
    "linkedin": "https://www.linkedin.com",
    "hacker news": "https://news.ycombinator.com",
    "twitch": "https://www.twitch.tv",
}


class SiteStore:
    def __init__(self, path: Path | str | None = None):
        self.path = Path(path) if path else _STORE_PATH
        self.sites = dict(DEFAULT_SITES)
        if self.path.exists():
            try:
                self.sites.update(json.loads(self.path.read_text()))
            except (OSError, ValueError):
                pass

    def get(self, name: str) -> str | None:
        return self.sites.get(name.strip().lower())

    def match(self, name: str) -> str | None:
        """Resolve a spoken name to a URL, tolerant of filler, descriptors, and
        light mis-hearings. Order: exact -> descriptor -> filler-stripped exact
        /descriptor/last-word -> lexical fuzzy. Returns None if nothing is close
        enough (so the caller can fall back to a resolver and learn it)."""
        norm = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", name.lower())).strip()
        if not norm:
            return None
        if norm in self.sites:
            return self.sites[norm]
        if norm in _DESCRIPTORS:
            return self.sites.get(_DESCRIPTORS[norm])

        tokens = [w for w in norm.split() if w not in _FILLER]
        stripped = " ".join(tokens)
        if stripped and stripped != norm:
            if stripped in self.sites:
                return self.sites[stripped]
            if stripped in _DESCRIPTORS:
                return self.sites.get(_DESCRIPTORS[stripped])
        # A descriptor word anywhere in the phrase ("the video site" -> youtube).
        for token in tokens:
            if token in _DESCRIPTORS:
                return self.sites.get(_DESCRIPTORS[token])
        if tokens and tokens[-1] in self.sites:
            return self.sites[tokens[-1]]

        close = difflib.get_close_matches(
            stripped or norm, list(self.sites), n=1, cutoff=_FUZZY_CUTOFF
        )
        return self.sites[close[0]] if close else None

    def add(self, name: str, url: str) -> None:
        self.sites[name.strip().lower()] = url
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.sites, indent=2, sort_keys=True))
        except OSError:
            pass

    def remove(self, name: str) -> bool:
        """Delete a saved site. Returns False if it wasn't present. Built-in
        defaults re-seed on next load, so removal only sticks for custom sites."""
        key = name.strip().lower()
        if key not in self.sites:
            return False
        del self.sites[key]
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.sites, indent=2, sort_keys=True))
        except OSError:
            pass
        return True

    def names(self) -> list[str]:
        return sorted(self.sites)
