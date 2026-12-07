"""The DecisionEngine interface.

The rest of the app depends on this, never on a concrete engine. Stage 1 ships
a rule-based engine; Laya slots in later behind the same interface.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from controller.decision.schemas import Event, Intent


class DecisionEngine(ABC):
    @abstractmethod
    def decide(self, event: Event) -> Intent | None:
        """Map a normalized event to a structured intent, or None if unmapped."""
        raise NotImplementedError

    def plan(self, event: Event) -> list[Intent]:
        """Map an event to an ordered list of intents (a chain). The default
        wraps `decide` as a 0- or 1-length plan; engines that split one
        utterance into several commands override this. The pipeline consumes
        plans, so multi-command chaining flows end-to-end without every engine
        needing to produce lists."""
        intent = self.decide(event)
        return [intent] if intent is not None else []
