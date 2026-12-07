# Orcus — project log for Claude sessions

Read this first. It is the hand-off log between Claude sessions on this repo.
**At the end of any session that changes something meaningful, append a dated
entry to the Session log at the bottom** and fix any section above that went stale.
Keep the file under ~300 lines; summarize old log entries rather than letting it grow.

---

## What it is

Orcus is a local-first multimodal OS controller (hackUMBC hackathon project,
package name `multimodal-os-controller`). Voice, hand gestures, and keyboard
events are normalized into typed **events** → a decision layer turns them into
a structured **Intent** → a **policy** layer validates it → a platform **OS
adapter** executes it from a hard-coded command table. Every step is audited
and streamed to a web dashboard.

- Primary target: **Arch Linux + Hyprland + PipeWire** (the user's machine). macOS
  adapter is a stub that returns `unsupported` for everything.
- Repo: `github.com/suhaani-2414/Orcus` (git user `tejassst`). The project used to
  live at `~/Documents/Projects/Controtal/` and older docs still say "Controtal".
- Original spec: `OUTLINE.txt` (1000+ lines, the design brief). `TECH_STACK.md` is
  the original plan. `STABILIZATION.md` describes a reliability pass but is **partly
  stale** (see Doc drift below).

## Hard rule (security boundary)

The decision layer may only pick an action from `actions/registry.py`; params are
validated by strict Pydantic models (`extra="forbid"`); shell commands exist only
in the OS adapter. **There is deliberately no "run shell command" action. Never
add one**, and never let model output reach `argv` unvalidated.

## Architecture map (`src/controller/`)

```
inputs/ ──Event──> decision/ ──Intent(s)──> policy/ ──> os/<platform>/ ──> audit/ + web observer
```

| Path | Role |
|---|---|
| `decision/schemas.py` | `VoiceEvent` / `GestureEvent` / `KeyboardEvent` (discriminated union) and `Intent{action, parameters, confidence}` |
| `actions/registry.py` | `REGISTRY` of `ActionSpec`s (param model, min_confidence, platforms, destructive). `LAYA_TRAINED_ACTIONS` = the subset Laya chooses from (excludes `web_search`, `open_url`) |
| `pipeline.py` | `Pipeline.handle(event)`: `engine.plan()` → for each intent: policy → execute → audit. Denied/failed/confirmation step stops the chain. Destructive actions park in `_pending` until `confirm_pending()`; expires after `confirmation_timeout_seconds` |
| `policy/validator.py` | Checks registry membership, param validation, confidence via `action_threshold()` = max(global `min_confidence` or 0.65, action's own `min_confidence`); `gesture_confidence` per-gesture overrides raise it further. Then platform support, destructive→confirmation |
| `decision/base.py` | `DecisionEngine.decide()` → Intent or None; `plan()` → list (default wraps `decide`) |
| `decision/chaining.py` | `SequencingEngine`: splits "X then Y", "X and Y", "X on workspace 2"; accepts the split only if every clause resolves, otherwise handles the utterance whole |
| `decision/composite.py` | `CompositeEngine`: first engine returning an intent wins |
| `decision/web_commands.py` | Regex engine for "go to …", "open youtube", "search X on youtube" → `open_url` / `web_search`. "open X" only navigates for a known site/domain, else defers (so "open firefox" launches the app) |
| `decision/rules.py` | Deterministic engine: gesture/keyboard via config maps, voice via keyword regexes. Order matters (e.g. `close_tab` before `close_app`) |
| `decision/laya.py`, `laya_loader.py` | Laya classifier adapter + loader (fine-tuned checkpoint if present, else base `Router`) |
| `decision/gemini.py` | Optional last-resort voice parser + URL resolver for unknown site names (needs `GEMINI_API_KEY`) |
| `decision/params.py` | Shared param extraction (workspace number, app name + aliases, direction, grow/shrink) |
| `sites.py` | `SiteStore`: spoken name → URL. Defaults + learned entries in `config/sites.json` (gitignored). Fuzzy match with descriptors ("the video site" → youtube) |
| `os/linux/controller.py` | Action → argv table: `hyprctl`, `wpctl`, `playerctl`, `loginctl`, `xdg-open`, `gtk-launch`. Runner (new session, no shell) is injectable for tests |
| `os/linux/apps.py` | `AppIndex`: spoken app name → installed `.desktop` id (Name / id / Exec basename, prefix-trim, fuzzy, partial). `open_app` launches only a resolved id via `gtk-launch`; unknown names are refused |
| `audit/log.py` | JSONL audit records; thread-safe, rotates at 5 MB. Dashboard writes to `default_audit_path()` |
| `os/factory.py`, `os/platform.py` | Pick adapter once at startup; detect platform/WM |
| `inputs/voice.py` | `WhisperRecognizer` (local faster-whisper, CPU int8, `base.en`), endpointed `arecord` capture, `AlwaysOnVoiceInput` (wake word + STT-variant matching, or `always_active` mode) |
| `inputs/gestures.py` | Webcam + MediaPipe Hands. `gesture_detector.SwipeDetector` (dependency-free swipes) + `static_gestures` KNN (`models/gesture_knn.pkl`, labels in `gesture_labels.py`; open palm intentionally ignored so it can swipe) |
| `web/server.py` | FastAPI app (~850 lines): WebSocket `/ws`, `/listen*`, `/api/voice/always-on/*`, `/api/pause`, `/api/status`, `/api/metrics`, `/api/setup`, `/api/devices`, `/api/actions`, `/api/gesture-mappings` (atomic YAML write), `/api/sites`, `/api/confirm`, `/camera` (MJPEG) |
| `web/static/` | Vanilla JS dashboard: `app.js`, `voice.js`, `actions.js`, `mappings.js`, `sites.js`, `camera.js`, `pause.js` |
| `cli.py` | `orcus` entry point: loads `.env`, sets `ORCUS_EXECUTE/ALWAYS_ON/GESTURE=1` defaults, single-instance lock (`/tmp/orcus.lock`), serves on 127.0.0.1:8000, opens browser |
| `main.py` | `osctl` CLI (`--input demo|gesture|voice|always-on`, `--engine rules|laya`, `--execute`) and `build_engine()` — the one place the engine stack is assembled |
| `ui/status.py` | Older Textual TUI dashboard (`python -m controller.ui`) |

**Runtime engine stack** (Laya mode, which the web server always uses):
`SequencingEngine(CompositeEngine([WebCommandEngine, RuleBasedEngine, LayaDecisionEngine, (Gemini)]))`.
Order is for speed: exact web phrases → deterministic rules → Laya → Gemini.
Server code that needs a specific engine must unwrap via `_leaf_engines()`.

### Laya
`convaiinnovations/laya` — a non-generative ModernBERT-large classifier
(`system_one(state, questions)` → typed answers with calibrated confidence, ~33 ms).
We ask one `choice` question whose options are the registry actions + `none`.
It picks the action only; params come from `decision/params.py`.
Fine-tuned (head-only) checkpoint lives in `training/laya-finetuned/` (gitignored,
~1.6 GB fp32; also on HF as `Tejassst/orcus-laya`). When it exists, `allow_none=True`
(it abstains well); the base model over-picks `none`, so base runs with `allow_none=False`.
**If you add an action to `LAYA_TRAINED_ACTIONS`, the dataset must be regenerated and
Laya re-fine-tuned** — otherwise its option list no longer matches training.

## Running

Always use the project venv. **Never bare `pip`** (Arch PEP 668) — use `uv pip` or `.venv/bin/pip`.

```bash
.venv/bin/orcus                                   # full app: dashboard + always-on voice + gestures, REAL execution
ORCUS_EXECUTE=0 .venv/bin/orcus                   # same, dry-run
.venv/bin/python -m controller.web                # server only, all flags default off
.venv/bin/osctl                                   # mock demo through the pipeline (dry-run)
.venv/bin/osctl --engine laya --input always-on --execute
.venv/bin/python -m pytest -q                     # tests (pure Python, no torch/camera needed)
```

Extras: `uv pip install -e '.[dev,web,voice,gesture,gemini,tui]'`. Laya needs `laya` + torch
(installed in `.venv`). System tools: `hyprctl wpctl playerctl loginctl xdg-open arecord`.

Env vars (`.env` at repo root is auto-loaded and never overrides the shell; it is gitignored):
`ORCUS_EXECUTE`, `ORCUS_GESTURE`, `ORCUS_ALWAYS_ON`, `ORCUS_ALWAYS_ACTIVE` (no wake word),
`ORCUS_WAKE_WORD` (default `omega`), `ORCUS_WHISPER_MODEL` (`base.en`), `ORCUS_WHISPER_THREADS`,
`ORCUS_COMMAND_TIMEOUT`, `ORCUS_LOCK_FILE`, `ORCUS_AUDIT_FILE` (default `~/.local/state/orcus/audit.jsonl`, rotates at 5 MB; empty disables), `ORCUS_NO_BROWSER`, `ORCUS_TTS`, `ORCUS_GESTURE_DEBUG`,
`GEMINI_API_KEY`, `GEMINI_MODEL`. `.env` still holds ElevenLabs keys that nothing reads anymore.

Config: `config/config.yaml` — `min_confidence` (global gate, currently 0.50; per-action bars in the
registry can only raise it, e.g. `lock_screen` 0.80), gesture→action maps (with optional fixed
`parameters`; the dashboard editor preserves them and refuses param-requiring actions without them),
key→action maps, gesture tuning, per-gesture thresholds.

## Gotchas (learned the hard way)

- "Success but nothing happened" usually means dry-run: `ORCUS_EXECUTE` wasn't `1`.
- **mediapipe must be 0.10.14** — newer versions drop the `solutions` API we use.
- cv2 `imshow` (CLI `--input gesture`) crashes on Wayland; use `QT_QPA_PLATFORM=xcb` or the web path.
- `arecord -d` only takes whole seconds.
- Hyprland dwindle: `movewindow` silently no-ops; we use `swapwindow`.
- **Do not run fine-tuning on this laptop (`t-rex-as`)** — sustained load triggers CPU machine-check
  exceptions and hard crashes. Train on the M1 Mac (MPS) or the GTX 1650 box (see `training/README.md`).
- Wake word has changed many times (orcus → computer → orca → omega). Variant lists for STT
  mis-hearings are hard-coded per word in `AlwaysOnVoiceInput._strip_wake_phrase`; a new wake
  word needs its own variants there.
- The user's login shell is fish; env exported there may not reach non-interactive shells.
- Never commit secrets: `.env.example` was removed from git because it contained a real key.

## Training (`training/`)

`generate_dataset.py` → templated, ASR-noised utterances incl. hard-negative `none` examples →
`data/{commands,train,eval}.jsonl`. `finetune.py` freezes the encoder, caches outputs, trains the
head, fits temperature; writes `training/laya-finetuned/`. Shares `build_action_question()` with
the runtime so option text/order match exactly.

## Doc drift (known stale text)

- `STABILIZATION.md`, `TECH_STACK.md`, the `web/server.py` module docstring and the `osctl --input`
  help still say voice uses **ElevenLabs Scribe**. Since commit `134bdbf` STT is **local
  faster-whisper**; server TTS returns empty and the dashboard falls back to browser speech.
- `STABILIZATION.md` says "72 tests"; there are 89 as of 2026-11-08.
- `training/README.md` says "15-action vocabulary"; with `close_tab` it is 16.

## Known issues / open threads

- `close_tab` was added to `LAYA_TRAINED_ACTIONS` (uncommitted, 2026-11-08); dataset/finetune
  scripts were updated in the same working tree — confirm Laya was actually re-fine-tuned with it.
- `open_app` via `gtk-launch` is unit-tested but was not exercised live on Hyprland yet.
- `extract_app` drops "fire" as a stopword ("fire up"), so "fire fox" → "fox" (no match).
- Roadmap (agreed 2026-11-08, not started): voice reliability (real wake-word detector, continuous
  capture, Whisper `hotwords`/`initial_prompt`), training loop from the audit log + "that's wrong"
  button, gesture arm/disarm, active-window context, voice confirmation, split `web/server.py`,
  pin `mediapipe==0.10.14` + `laya` extra in pyproject, CI, remove dead ElevenLabs code.

---

## Session log

Newest last. One short entry per session: date, what changed, what's left.

- **2025-09 (pre-log, from git history)** — Built stage-1 pipeline, rules engine, Linux/Hyprland
  adapter, Textual TUI, then FastAPI web dashboard. Added Laya (zero-shot, then head-only
  fine-tune on M1), ElevenLabs Scribe voice, always-on wake word, MediaPipe swipes (4 directions),
  static KNN poses, camera preview, actions/mappings modals, Gemini fallback, web search/open-url,
  site store, pause toggle, stabilization pass. Later swapped ElevenLabs STT for local faster-whisper.
- **2026-11-08** — Uncommitted working tree at session start: multi-command chaining
  (`decision/chaining.py`, `DecisionEngine.plan`, pipeline runs plans), `close_tab` action,
  fuzzy `SiteStore.match` + Sites modal (`/api/sites`, `sites.js`), `--always-active` / `ORCUS_ALWAYS_ACTIVE`,
  new gesture mappings (`one_finger`, `fist`), regenerated training data. Tests: 89 passed.
  This session: read the whole project and created this `CLAUDE.md` log. Nothing committed.
- **2026-11-08 (b)** — Fixed the "fix now" list: (1) `open_app` no longer goes through
  `hyprctl dispatch exec` (a shell) — new `os/linux/apps.py` index + `gtk-launch`, and
  `OpenAppParams.application` is pattern-restricted (Gemini output could previously inject shell);
  (2) `extract_app` keeps multi-word names ("vs code" → code, was "vs"); (3) gestures can carry
  `parameters` (`one_finger` → workspace 1; was always denied); (4) web app now persists the audit
  log; (5) global threshold is a floor, `lock_screen` has its own 0.80. Tests: 101 passed. Not committed.
