import json

from controller.audit.log import AuditLog, default_audit_path


def _record(log):
    return log.record(platform="linux", input_type="voice", raw_input={"text": "mute"},
                      decision="mute", parameters={}, confidence=0.9,
                      policy="allowed", execution="success")


def test_writes_jsonl_and_creates_directory(tmp_path):
    path = tmp_path / "nested" / "audit.jsonl"
    log = AuditLog(path=path, stream=None)
    _record(log)
    _record(log)
    lines = path.read_text().splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["decision"] == "mute"


def test_rotates_when_full(tmp_path):
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path=path, stream=None, max_bytes=100)
    _record(log)  # one record is > 100 bytes, so the next write rotates
    _record(log)
    assert (tmp_path / "audit.jsonl.1").exists()
    assert len(path.read_text().splitlines()) == 1


def test_unwritable_path_does_not_raise(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("")
    log = AuditLog(path=blocker / "audit.jsonl", stream=None)  # parent is a file
    assert _record(log)["decision"] == "mute"


def test_default_path_respects_env(monkeypatch, tmp_path):
    monkeypatch.setenv("ORCUS_AUDIT_FILE", str(tmp_path / "a.jsonl"))
    assert default_audit_path() == tmp_path / "a.jsonl"
    monkeypatch.setenv("ORCUS_AUDIT_FILE", "")
    assert default_audit_path() is None
    monkeypatch.delenv("ORCUS_AUDIT_FILE")
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    assert default_audit_path() == tmp_path / "orcus" / "audit.jsonl"
