import io

from controller.audit.log import AuditLog
from controller.decision.chaining import SequencingEngine, split_utterance
from controller.decision.rules import RuleBasedEngine
from controller.decision.schemas import GestureEvent, VoiceEvent
from controller.os.base import ExecutionResult, OSController
from controller.pipeline import Pipeline
from controller.policy.validator import PolicyEngine


# --- splitter ---
def test_split_single_command_unchanged():
    assert split_utterance("open firefox") == ["open firefox"]


def test_split_on_then_and_comma():
    assert split_utterance("open spotify then mute") == ["open spotify", "mute"]
    assert split_utterance("open spotify and mute") == ["open spotify", "mute"]
    assert split_utterance("volume up, lock the screen") == ["volume up", "lock the screen"]


def test_placement_rewrites_to_switch_first():
    assert split_utterance("open youtube on workspace two") == [
        "switch to workspace two", "open youtube",
    ]
    assert split_utterance("open firefox on desktop 3") == [
        "switch to workspace 3", "open firefox",
    ]


# --- SequencingEngine ---
class FakeInner(RuleBasedEngine):
    def __init__(self):
        super().__init__(gesture_map={}, keyboard_map={})


def seq():
    return SequencingEngine(FakeInner())


def test_plan_chains_resolved_clauses():
    plan = seq().plan(VoiceEvent(text="switch to workspace 3 then volume up"))
    assert [i.action for i in plan] == ["switch_workspace", "volume_up"]
    assert plan[0].parameters == {"workspace": 3}


def test_plan_falls_back_when_a_clause_is_unresolved():
    # "dogs on youtube" doesn't resolve, so the whole phrase is handled as one
    # web search rather than being chopped up.
    from controller.decision.web_commands import WebCommandEngine

    engine = SequencingEngine(WebCommandEngine())
    plan = engine.plan(VoiceEvent(text="search cats and dogs"))
    assert len(plan) == 1 and plan[0].action == "web_search"
    assert plan[0].parameters["query"] == "cats and dogs"


def test_plan_passes_through_non_voice():
    engine = SequencingEngine(
        RuleBasedEngine(gesture_map={"swipe_right": "next_workspace"}, keyboard_map={})
    )
    plan = engine.plan(GestureEvent(name="swipe_right", confidence=0.95))
    assert [i.action for i in plan] == ["next_workspace"]


# --- pipeline executes a chain ---
class RecordingController(OSController):
    platform = "linux"

    def __init__(self):
        self.executed = []

    def execute(self, intent):
        self.executed.append(intent)
        return ExecutionResult(status="success", detail="ok")


def pipe(ctrl):
    engine = SequencingEngine(RuleBasedEngine(gesture_map={}, keyboard_map={}))
    return Pipeline(engine, PolicyEngine(platform="linux"), ctrl, AuditLog(stream=io.StringIO()))


def test_pipeline_runs_chain_in_order():
    ctrl = RecordingController()
    result = pipe(ctrl).handle(VoiceEvent(text="switch to workspace 2 then volume up"))
    assert result.status == "success"
    assert [i.action for i in ctrl.executed] == ["switch_workspace", "volume_up"]


def test_chain_stops_at_confirmation():
    ctrl = RecordingController()
    pipeline = pipe(ctrl)
    result = pipeline.handle(VoiceEvent(text="lock the screen then volume up"))
    assert result.status == "confirmation_required"
    # Chain halted before the destructive step ran; later steps never execute.
    assert ctrl.executed == []
