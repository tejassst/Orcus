"""Command chaining: one utterance -> an ordered list of intents.

"open spotify then mute" or "open youtube on workspace two" are two commands in
one breath. SequencingEngine splits the utterance into clauses and resolves each
through the underlying engine, producing a plan the pipeline runs in order.

Two kinds of split:
  * connectors — "then", "and then", "after that", commas, and "and";
  * placement — "<command> on workspace/desktop N" is rewritten to
    ["switch to workspace N", "<command>"] so the command lands on that
    workspace (switch first, then act).

A split is only accepted if EVERY clause independently resolves to an intent.
Otherwise the original utterance is handled whole — this protects search/nav
phrases that happen to contain "and"/"on" (e.g. "search cats and dogs on
youtube") from being chopped into nonsense.
"""

from __future__ import annotations

import re

from controller.decision.base import DecisionEngine
from controller.decision.schemas import Event, Intent, VoiceEvent

# Sequence connectors. "and then"/"after that" before "and"/"then" so the longer
# phrase wins. Commas too. Kept deliberately small.
_CONNECTORS = re.compile(r"\s*(?:,|\band then\b|\bafter that\b|\bthen\b|\band\b)\s*")

# "<command> on workspace|desktop <token>" -> switch there first, then run cmd.
_PLACEMENT = re.compile(r"^(.*\S)\s+on\s+(?:workspace|desktop)\s+(\w+)\s*$", re.I)


def _rewrite_placement(clause: str) -> list[str]:
    m = _PLACEMENT.match(clause.strip())
    if not m:
        return [clause.strip()]
    command, workspace = m.group(1).strip(), m.group(2).strip()
    return [f"switch to workspace {workspace}", command]


def split_utterance(text: str) -> list[str]:
    """Break an utterance into ordered command clauses (connectors + placement).
    Returns [text] when there's nothing to split."""
    text = text.strip()
    if not text:
        return []
    parts = [p.strip() for p in _CONNECTORS.split(text) if p and p.strip()]
    clauses: list[str] = []
    for part in parts or [text]:
        clauses.extend(_rewrite_placement(part))
    return clauses


class SequencingEngine(DecisionEngine):
    """Wraps an inner engine and turns chained utterances into multi-intent
    plans. Non-voice events and single-clause utterances pass straight through."""

    def __init__(self, inner: DecisionEngine):
        self.inner = inner

    def decide(self, event: Event) -> Intent | None:
        # Single-intent view (first of the plan), for callers using the old API.
        plan = self.plan(event)
        return plan[0] if plan else None

    def plan(self, event: Event) -> list[Intent]:
        if not isinstance(event, VoiceEvent):
            return self.inner.plan(event)

        clauses = split_utterance(event.text)
        if len(clauses) <= 1:
            return self.inner.plan(event)

        intents: list[Intent] = []
        for clause in clauses:
            intent = self.inner.decide(VoiceEvent(text=clause))
            if intent is None:
                # Not a real chain — resolve the whole utterance instead.
                return self.inner.plan(event)
            intents.append(intent)
        return intents
