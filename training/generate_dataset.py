"""Generate a domain dataset: voice utterances -> action label.

Templated paraphrases across the 15-action registry plus 'none' (unrelated
speech), so fine-tuning teaches Laya both the right action AND when to abstain.
Writes JSONL {"text", "action"} and a train/eval split.

The text comes from an STT stage, so surface forms are augmented to look like
real speech: politeness/filler prefixes, trailing words, and light ASR-style
noise (dropped letters, homophone swaps). 'none' includes *hard negatives* —
command-shaped phrases that are NOT one of our actions — so the model learns
where the abstain boundary is instead of only seeing obviously-unrelated text.

    python training/generate_dataset.py
"""

from __future__ import annotations

import json
import random
from pathlib import Path

random.seed(7)

OUT = Path(__file__).resolve().parent / "data"

APPS = [
    "firefox", "chrome", "the terminal", "kitty", "spotify", "vs code",
    "the file manager", "discord", "slack", "obsidian", "blender", "steam",
    "the browser", "the music player",
]

# action -> list of surface forms. {n} filled with a workspace number, {app} with APPS.
TEMPLATES: dict[str, list[str]] = {
    "open_app": [
        "open {app}", "launch {app}", "start {app}", "fire up {app}",
        "can you open {app}", "please launch {app}", "open up {app}",
        "run {app}", "bring up {app}", "get {app} going", "start up {app}",
        "i want to open {app}", "could you launch {app}", "let's open {app}",
        "pull up {app}", "boot up {app}", "give me {app}", "jump into {app}",
    ],
    "switch_workspace": [
        "switch to workspace {n}", "go to workspace {n}", "workspace {n}",
        "take me to workspace {n}", "move to desktop {n}", "switch to desktop {n}",
        "jump to workspace {n}", "show workspace {n}", "go to desktop {n}",
        "send me to workspace {n}", "bring up workspace {n}", "desktop {n} please",
        "flip to workspace {n}", "put me on workspace {n}",
    ],
    "next_workspace": [
        "next workspace", "go to the next workspace", "move to the next desktop",
        "switch to the next workspace", "workspace to the right", "next desktop please",
        "flip to the next workspace", "forward a workspace", "one workspace over",
        "advance to the next desktop",
    ],
    "previous_workspace": [
        "previous workspace", "go back a workspace", "previous desktop",
        "workspace to the left", "go to the last workspace",
        "switch to the previous workspace", "back one workspace",
        "move to the previous desktop", "one workspace back", "the workspace before this",
    ],
    "play_pause": [
        "play", "pause", "play the music", "pause the music", "toggle playback",
        "play the song", "pause the video", "resume playback", "hit play",
        "pause it", "play it", "resume the music", "start the music", "stop the music",
        "unpause", "pause the track", "play the track",
    ],
    "next_track": [
        "next track", "next song", "skip this song", "skip track",
        "play the next song", "go to the next track", "skip forward", "next tune",
        "skip this one", "move to the next song", "play something next",
    ],
    "previous_track": [
        "previous track", "previous song", "go back a song",
        "play the previous track", "last song", "back a track", "replay the previous song",
        "go back one song", "the song before this", "restart the previous track",
    ],
    "volume_up": [
        "volume up", "turn it up", "louder", "raise the volume",
        "increase the volume", "turn the volume up", "crank it up",
        "bump the volume", "make it louder", "pump up the volume",
        "turn it up a bit", "a little louder", "boost the volume",
    ],
    "volume_down": [
        "volume down", "turn it down", "quieter", "lower the volume",
        "decrease the volume", "turn the volume down", "make it quieter",
        "bring the volume down", "soften the sound", "turn it down a bit",
        "a little quieter", "drop the volume",
    ],
    "mute": [
        "mute", "unmute", "mute the sound", "mute it", "silence",
        "turn off the sound", "toggle mute", "mute the audio", "cut the sound",
        "kill the sound", "sound off", "no sound",
    ],
    "lock_screen": [
        "lock the screen", "lock my screen", "lock the computer", "lock it",
        "lock my pc", "secure the screen", "lock the session", "screen lock",
        "lock the machine", "lock up the computer",
    ],
    "close_app": [
        "close this app", "close the app", "close the window", "quit this application",
        "close the current app", "shut this app", "exit the application",
        "kill this app", "quit the app", "close this program", "close this window",
        "quit the program", "close the application", "shut down this app",
    ],
    "close_tab": [
        "close the tab", "close this tab", "close the current tab", "close tab",
        "close the browser tab", "shut this tab", "close out this tab",
        "close the open tab", "kill this tab", "close that tab", "exit this tab",
    ],
    "focus_window": [
        "focus the window", "focus on this window", "bring this window to the front",
        "give focus to the window", "put focus on the window", "focus the active window",
        "raise this window", "bring this to the front", "focus here",
    ],
    "move_window": [
        "move the window", "move this window", "move the window left",
        "move it to the other side", "reposition the window", "shift the window",
        "move the window to the right", "move this to the left", "push the window over",
        "move the window up", "move the window down",
    ],
    "resize_window": [
        "resize the window", "make the window bigger", "make this window smaller",
        "resize it", "shrink the window", "enlarge the window", "make the window wider",
        "grow the window", "make it bigger", "make it smaller", "expand this window",
    ],
    # 'none' = abstain. Two flavours: clearly unrelated, and HARD NEGATIVES that
    # look like our commands but map to no action (literal "window"/"play"/etc).
    "none": [
        # unrelated
        "what's the weather today", "tell me a joke", "what time is it",
        "who won the game last night", "how are you doing", "set an alarm for 7 am",
        "what's two plus two", "send an email to john", "what's on my calendar",
        "translate hello to french", "define serendipity", "how tall is mount everest",
        "what's the capital of france", "remind me to call mom", "order a pizza",
        "search for pasta recipes", "read me the news", "what's my schedule tomorrow",
        # hard negatives: command-shaped but not an action
        "open the window it's hot in here", "close the door please",
        "turn left at the next light", "play with the dog",
        "that's a big volume of work", "lock the front door",
        "move the couch to the other wall", "focus on your homework",
        "the next song on the radio was great", "raise your hand if you agree",
        "mute point, let's move on", "start the car", "open a bank account",
        "run to the store for me", "switch seats with me", "resize that photo for instagram",
    ],
}

WORD_NUM = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]

# Prefixes/suffixes that real speech picks up. Applied at low probability so the
# base template survives too.
FILLERS = ["um", "uh", "okay", "hey", "alright", "so", "yeah"]
POLITE = ["please", "can you", "could you", "would you", "i need you to", "i want to"]
TRAILERS = ["please", "now", "for me", "real quick", "thanks", "right now"]

# Homophone / common-ASR confusions (whole-word swaps) applied at low probability.
HOMOPHONES = {
    "to": "two", "four": "for", "next": "necks", "track": "trak",
    "lock": "loc", "mute": "moot", "close": "clothes", "pause": "paws",
    "workspace": "work space", "desktop": "desk top",
}


def _asr_noise(text: str, rng: random.Random) -> str:
    """Light STT-style corruption: an optional homophone swap and/or a dropped
    letter from one longer word. Returns text unchanged most of the time."""
    words = text.split()
    if rng.random() < 0.15:  # homophone swap
        for i, w in enumerate(words):
            if w in HOMOPHONES and rng.random() < 0.5:
                words[i] = HOMOPHONES[w]
                break
    if rng.random() < 0.10:  # drop a letter from a long word
        longs = [i for i, w in enumerate(words) if len(w) >= 5]
        if longs:
            i = rng.choice(longs)
            w = words[i]
            j = rng.randrange(1, len(w) - 1)
            words[i] = w[:j] + w[j + 1:]
    return " ".join(words)


def _augment(text: str, rng: random.Random) -> str:
    """Add realistic filler/politeness/trailers around a base utterance."""
    if rng.random() < 0.15:
        text = f"{rng.choice(FILLERS)} {text}"
    low = text.lower()
    if rng.random() < 0.15 and not low.startswith(
        ("can", "could", "would", "please", "i want", "i need", "let's")
    ):
        text = f"{rng.choice(POLITE)} {text}"
    if rng.random() < 0.12:
        text = f"{text} {rng.choice(TRAILERS)}"
    return _asr_noise(text, rng)


def _fill(template: str) -> list[str]:
    out = []
    if "{app}" in template:
        for app in APPS:
            out.append(template.replace("{app}", app))
    elif "{n}" in template:
        for n in range(1, 10):
            out.append(template.replace("{n}", str(n)))
            out.append(template.replace("{n}", WORD_NUM[n - 1]))
    else:
        out.append(template)
    return out


def generate(target: int = 60) -> list[dict]:
    """~`target` rows per action. Param actions (open_app, switch_workspace) have
    hundreds of fills -> we cap + subsample. Non-param actions have few unique
    forms -> we oversample them with distinct augmentations so every class lands
    near `target`. Balancing here (not via train-time class weights) keeps the
    eval set balanced too, so per-class accuracy is trustworthy."""
    rng = random.Random(7)
    rows: list[dict] = []
    for action, templates in TEMPLATES.items():
        variants: set[str] = set()
        for t in templates:
            variants.update(_fill(t))
        base = list(variants)
        rng.shuffle(base)
        if len(base) >= target:
            picked = [(t, _augment(t, rng)) for t in base[:target]]
        else:
            # Oversample: cycle the unique forms, re-augmenting, keeping only
            # distinct final strings so we don't just duplicate rows.
            seen: set[str] = set()
            picked = []
            attempts = 0
            while len(picked) < target and attempts < target * 20:
                t = base[attempts % len(base)]
                aug = _augment(t, rng)
                if aug not in seen:
                    seen.add(aug)
                    picked.append((t, aug))
                attempts += 1
        for _, text in picked:
            rows.append({"text": text, "action": action})
    rng.shuffle(rows)
    return rows


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rows = generate()

    # Stratified-ish split: 85/15 by shuffling (already shuffled).
    split = int(len(rows) * 0.85)
    train, evalset = rows[:split], rows[split:]

    (OUT / "commands.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    (OUT / "train.jsonl").write_text("\n".join(json.dumps(r) for r in train) + "\n")
    (OUT / "eval.jsonl").write_text("\n".join(json.dumps(r) for r in evalset) + "\n")

    from collections import Counter
    counts = Counter(r["action"] for r in rows)
    print(f"total={len(rows)} train={len(train)} eval={len(evalset)}")
    for a, c in sorted(counts.items()):
        print(f"  {a:20} {c}")


if __name__ == "__main__":
    main()
