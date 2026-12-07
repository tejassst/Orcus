"""Policy / safety layer.

Never execute a decision directly. Every intent passes through here first:
  1. the action must exist in the registry
  2. its parameters must validate against the action's strict model
  3. confidence must meet the action's threshold
  4. the action must be supported on the current platform
  5. destructive actions require confirmation

The result is a PolicyDecision; the caller executes only if `allowed`.
"""

from __future__ import annotations

from typing import Callable

from pydantic import BaseModel, ValidationError

from controller.actions.registry import DEFAULT_MIN_CONFIDENCE, ActionSpec, get_action
from controller.decision.schemas import Intent

# Called for destructive actions. Returns True to permit. Default denies, so a
# missing confirmation handler fails safe.
ConfirmFn = Callable[[Intent, ActionSpec], bool]


def _deny(_intent: Intent, _spec: ActionSpec) -> bool:
    return False


class PolicyDecision(BaseModel):
    allowed: bool
    reason: str
    requires_confirmation: bool = False
    # Parameters re-validated/normalized by the action's model, when allowed.
    normalized_parameters: dict = {}


def action_threshold(spec: ActionSpec, global_min: float | None) -> float:
    """Confidence an intent for `spec` must reach: the global gate, raised (never
    lowered) by the action's own bar."""
    base = DEFAULT_MIN_CONFIDENCE if global_min is None else global_min
    return max(base, spec.min_confidence or 0.0)


class PolicyEngine:
    def __init__(
        self,
        platform: str,
        confirm: ConfirmFn | None = None,
        min_confidence: float | None = None,
        confidence_overrides: dict[str, float] | None = None,
    ):
        self.platform = platform
        self.confirm = confirm or _deny
        # Global confidence gate from config. None -> DEFAULT_MIN_CONFIDENCE.
        # Per-action bars (registry) and per-gesture overrides only raise it.
        self.min_confidence = min_confidence
        self.confidence_overrides = confidence_overrides or {}

    def evaluate(self, intent: Intent, source_name: str | None = None) -> PolicyDecision:
        spec = get_action(intent.action)
        if spec is None:
            return PolicyDecision(allowed=False, reason=f"unknown action: {intent.action}")

        try:
            params = spec.param_model(**intent.parameters)
        except ValidationError as e:
            return PolicyDecision(allowed=False, reason=f"invalid parameters: {e.errors()}")

        threshold = action_threshold(spec, self.min_confidence)
        if source_name in self.confidence_overrides:
            threshold = max(threshold, self.confidence_overrides[source_name])
        if intent.confidence < threshold:
            return PolicyDecision(
                allowed=False,
                reason=f"confidence {intent.confidence:.2f} below threshold {threshold:.2f}",
            )

        if self.platform not in spec.supported_platforms:
            return PolicyDecision(
                allowed=False,
                reason=f"action '{intent.action}' unsupported on {self.platform}",
            )

        if spec.destructive and not self.confirm(intent, spec):
            return PolicyDecision(
                allowed=False,
                reason=f"destructive action '{intent.action}' requires confirmation (not confirmed)",
                requires_confirmation=True,
                normalized_parameters=params.model_dump(),
            )

        return PolicyDecision(
            allowed=True, reason="allowed", normalized_parameters=params.model_dump()
        )
