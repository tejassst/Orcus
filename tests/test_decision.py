from controller.decision.rules import RuleBasedEngine
from controller.decision.schemas import GestureEvent, KeyboardEvent, VoiceEvent

GESTURES = {"swipe_right": "next_workspace", "fist": "mute"}
KEYS = {"MEDIA_PLAY_PAUSE": "play_pause"}


def engine():
    return RuleBasedEngine(gesture_map=GESTURES, keyboard_map=KEYS)


def test_voice_switch_workspace_digit():
    intent = engine().decide(VoiceEvent(text="switch to workspace 3"))
    assert intent.action == "switch_workspace"
    assert intent.parameters == {"workspace": 3}


def test_voice_switch_workspace_word():
    intent = engine().decide(VoiceEvent(text="switch to workspace three"))
    assert intent.parameters == {"workspace": 3}


def test_voice_open_app():
    intent = engine().decide(VoiceEvent(text="open firefox"))
    assert intent.action == "open_app"
    assert intent.parameters == {"application": "firefox"}


def test_voice_open_app_handles_rambling_and_aliases():
    # Conversational speech: only the first clause, mapped through an alias.
    intent = engine().decide(VoiceEvent(text="Open my browser. Like it's not doing anything yet"))
    assert intent.action == "open_app"
    assert intent.parameters == {"application": "firefox"}
    intent = engine().decide(VoiceEvent(text="launch the file manager"))
    assert intent.parameters == {"application": "nautilus"}


def test_voice_volume_up():
    assert engine().decide(VoiceEvent(text="volume up")).action == "volume_up"


def test_gesture_maps_and_carries_confidence():
    intent = engine().decide(GestureEvent(name="swipe_right", confidence=0.91))
    assert intent.action == "next_workspace"
    assert intent.confidence == 0.91


def test_keyboard_maps_full_confidence():
    intent = engine().decide(KeyboardEvent(key="MEDIA_PLAY_PAUSE"))
    assert intent.action == "play_pause"
    assert intent.confidence == 1.0


def test_unmapped_voice_returns_none():
    assert engine().decide(VoiceEvent(text="do a barrel roll")) is None


def test_unmapped_gesture_returns_none():
    assert engine().decide(GestureEvent(name="wiggle", confidence=0.99)) is None


def test_gesture_carries_configured_parameters():
    rules = RuleBasedEngine(
        gesture_map={"one_finger": "switch_workspace"}, keyboard_map={},
        gesture_params={"one_finger": {"workspace": 1}},
    )
    intent = rules.decide(GestureEvent(name="one_finger", confidence=0.9))
    assert intent.action == "switch_workspace"
    assert intent.parameters == {"workspace": 1}


def test_config_gesture_mappings_pass_policy():
    # Every gesture in the shipped config must produce an intent the policy
    # accepts parameter-wise (a missing required param means it never works).
    from controller.main import build_rule_engine, load_config
    from controller.policy.validator import PolicyEngine

    rules = build_rule_engine(load_config())
    policy = PolicyEngine(platform="linux", confirm=lambda i, s: True)
    for name in rules.gesture_map:
        decision = policy.evaluate(rules.decide(GestureEvent(name=name, confidence=1.0)))
        assert decision.allowed, f"{name}: {decision.reason}"


def test_voice_open_app_keeps_multiword_names():
    from controller.decision.params import extract_app

    assert extract_app("open vs code") == "code"
    assert extract_app("launch google chrome") == "google chrome"
    assert extract_app("open firefox now") == "firefox"
