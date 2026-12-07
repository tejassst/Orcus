from controller.decision.schemas import Intent
from controller.os.linux.controller import LinuxController


def fake_runner(record):
    def run(argv):
        record.append(argv)
        return 0, ""
    return run


def test_switch_workspace_builds_hyprctl_command():
    calls = []
    ctrl = LinuxController(runner=fake_runner(calls))
    result = ctrl.execute(Intent(action="switch_workspace", parameters={"workspace": 3}, confidence=1.0))
    assert result.status == "success"
    assert calls == [["hyprctl", "dispatch", "workspace", "3"]]


def test_volume_up_uses_wpctl_with_amount():
    calls = []
    ctrl = LinuxController(runner=fake_runner(calls))
    ctrl.execute(Intent(action="volume_up", parameters={"amount": 10}, confidence=1.0))
    assert calls == [["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "10%+"]]


def test_close_app_kills_active():
    calls = []
    LinuxController(runner=fake_runner(calls)).execute(Intent(action="close_app", confidence=1.0))
    assert calls == [["hyprctl", "dispatch", "killactive"]]


def test_close_tab_sends_ctrl_w():
    calls = []
    LinuxController(runner=fake_runner(calls)).execute(Intent(action="close_tab", confidence=1.0))
    assert calls == [["hyprctl", "dispatch", "sendshortcut", "CTRL,W,activewindow"]]


def test_move_window_maps_direction():
    calls = []
    LinuxController(runner=fake_runner(calls)).execute(
        Intent(action="move_window", parameters={"direction": "left"}, confidence=1.0)
    )
    assert calls == [["hyprctl", "dispatch", "swapwindow", "l"]]


def test_resize_window_shrink():
    calls = []
    LinuxController(runner=fake_runner(calls)).execute(
        Intent(action="resize_window", parameters={"mode": "shrink"}, confidence=1.0)
    )
    assert calls == [["hyprctl", "dispatch", "resizeactive", "-100", "-100"]]


def test_still_unsupported_action_reports_unsupported():
    ctrl = LinuxController(runner=fake_runner([]))
    # move_window with no params uses the model default and IS supported now,
    # so use an action the adapter genuinely doesn't implement.
    result = ctrl.execute(Intent(action="switch_workspace_totally_fake", confidence=1.0))
    assert result.status == "unsupported"


def test_nonzero_exit_reports_error():
    def failing(argv):
        return 1, "boom"
    ctrl = LinuxController(runner=failing)
    result = ctrl.execute(Intent(action="mute", confidence=1.0))
    assert result.status == "error"
    assert result.detail == "boom"


def _desktop(directory, stem, name, exec_line, extra=""):
    (directory / f"{stem}.desktop").write_text(
        f"[Desktop Entry]\nType=Application\nName={name}\nExec={exec_line}\n{extra}"
    )


def _apps(tmp_path):
    from controller.os.linux.apps import AppIndex

    _desktop(tmp_path, "firefox", "Firefox", "/usr/lib/firefox/firefox %u")
    _desktop(tmp_path, "com.microsoft.VSCode", "Visual Studio Code", "/usr/bin/code %F")
    _desktop(tmp_path, "org.gnome.Nautilus", "Files", "nautilus --new-window %U")
    _desktop(tmp_path, "url-handler", "Handler", "handler %u", "NoDisplay=true\n")
    return AppIndex(dirs=[tmp_path])


def test_open_app_launches_resolved_desktop_entry_without_shell(tmp_path):
    calls = []
    ctrl = LinuxController(runner=fake_runner(calls), apps=_apps(tmp_path))
    result = ctrl.execute(
        Intent(action="open_app", parameters={"application": "firefox now"}, confidence=1.0)
    )
    assert result.status == "success"
    assert calls == [["gtk-launch", "firefox"]]


def test_open_app_matches_name_exec_and_id_parts(tmp_path):
    apps = _apps(tmp_path)
    assert apps.resolve("visual studio code") == "com.microsoft.VSCode"
    assert apps.resolve("code") == "com.microsoft.VSCode"  # Exec basename
    assert apps.resolve("nautilus") == "org.gnome.Nautilus"  # id suffix
    assert apps.resolve("studio code") == "com.microsoft.VSCode"  # partial name


def test_open_app_refuses_unknown_and_hidden_apps(tmp_path):
    calls = []
    ctrl = LinuxController(runner=fake_runner(calls), apps=_apps(tmp_path))
    for name in ("handler", "rm -rf ~", "zz"):
        result = ctrl.execute(
            Intent(action="open_app", parameters={"application": name}, confidence=1.0)
        )
        assert result.status == "error"
        assert "no installed application" in result.detail
    assert calls == []
