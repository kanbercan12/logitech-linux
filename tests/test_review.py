import asyncio
import json
import os

import pytest
from evdev import ecodes as e

from lgk import macro as macro_module
from lgk.daemon import Daemon
from lgk.devices.audio import Audio
from lgk.devices.keyboard import Keyboard
from lgk.devices.mouse import Mouse
from tests.test_macro import FakeDev, FakeUInput, manager_with, key
from tests.test_mouse import Fake as MouseBackend, profile
from tests.test_audio import Rig, OFF
from tests.test_profiles import Dev, daemon

REMAP = {e.KEY_F1: {"remap": e.KEY_LEFTMETA}}
HOLD = {"name": "h", "repeat": "hold", "steps": [
    {"code": e.KEY_A, "down": True, "delay_ms": 5}, {"code": e.KEY_A, "down": False, "delay_ms": 5}]}


def out_writes():
    return [w for u in FakeUInput.made for w in u.written]


@pytest.mark.parametrize("how", ["bindings_removed", "unplugged"])
def test_held_remap_released_when_device_dropped(monkeypatch, how):
    async def main():
        dev = FakeDev()
        m = manager_with(monkeypatch, dev)
        m.set_bindings(REMAP)
        dev.queue.put_nowait(key(e.KEY_F1, 1))
        await asyncio.sleep(0.01)
        if how == "unplugged":
            monkeypatch.setattr(macro_module.evdev, "list_devices", lambda: [])
            m.sync()
        else:
            m.set_bindings({})
        assert out_writes()[-1] == (e.KEY_LEFTMETA, 0)
        m.close()
    asyncio.run(main())


@pytest.mark.parametrize("how", ["same_batch", "unplugged"])
def test_hold_macro_cannot_run_forever(monkeypatch, how):
    async def main():
        dev = FakeDev()
        m = manager_with(monkeypatch, dev)
        m.set_bindings({e.KEY_F1: HOLD})
        dev.queue.put_nowait(key(e.KEY_F1, 1))
        if how == "same_batch":
            dev.queue.put_nowait(key(e.KEY_F1, 0))
            await asyncio.sleep(0.05)
        else:
            await asyncio.sleep(0.03)
            monkeypatch.setattr(macro_module.evdev, "list_devices", lambda: [])
            m.sync()
            await asyncio.sleep(0.02)
        assert not m.player.running("h")
        m.close()
    asyncio.run(main())


def test_virtual_device_creation_does_not_search_for_node():
    assert macro_module.UInput._find_device(None, 0) is None


def test_key_pressed_during_grab_cancels_grab(monkeypatch):
    class Racy(FakeDev):
        def grab(self):
            super().grab()
            self.held = [e.KEY_A]

    async def main():
        dev = Racy()
        m = manager_with(monkeypatch, dev)
        m.set_bindings(REMAP)
        assert not dev.grabbed
        m.close()
    asyncio.run(main())


def test_reader_crash_releases_grab(monkeypatch):
    async def main():
        dev = FakeDev()
        m = manager_with(monkeypatch, dev)
        m.set_bindings({e.KEY_F1: {"remap": "bozuk"}})
        m.grabber.handle = lambda *a, **k: (_ for _ in ()).throw(TypeError("x"))
        dev.queue.put_nowait(key(e.KEY_F1, 1))
        await asyncio.sleep(0.01)
        assert not dev.grabbed and m.open == {}
        m.close()
    asyncio.run(main())


def test_dropped_events_release_forwarded_keys(monkeypatch):
    async def main():
        dev = FakeDev()
        m = manager_with(monkeypatch, dev)
        m.set_bindings({e.KEY_F1: {"none": True}})
        dev.queue.put_nowait(key(e.KEY_A, 1))
        dev.queue.put_nowait(macro_module.evdev.InputEvent(0, 0, e.EV_SYN, e.SYN_DROPPED, 0))
        await asyncio.sleep(0.01)
        assert (e.KEY_A, 0) in out_writes()
        m.close()
    asyncio.run(main())


def test_uinput_failure_does_not_escape_sync(monkeypatch):
    def boom(*a, **k):
        raise macro_module.evdev.uinput.UInputError("izin yok")

    async def main():
        dev = FakeDev()
        m = manager_with(monkeypatch, dev)
        monkeypatch.setattr(macro_module, "UInput", boom)
        m.set_bindings(REMAP)
        assert not dev.grabbed
        m.close()
    asyncio.run(main())


def test_recording_is_bounded(monkeypatch):
    async def main():
        m = manager_with(monkeypatch, FakeDev())
        m.record_start()
        for i in range(2000):
            m._record(e.KEY_A, i % 2 == 0)
        assert len(m.recording) <= 500
        m.close()
    asyncio.run(main())


@pytest.mark.parametrize("name,text", [
    ("makro", "{}"), ("makro", '{"macros": [], "bindings": {}}'),
    ("profiller", "{}"), ("son", '{"keyboard": 5}')])
def test_wrong_shape_config_is_set_aside(tmp_path, monkeypatch, name, text):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    d = tmp_path / "logitech-kontrol"
    d.mkdir()
    (d / f"{name}.json").write_text(text)
    Daemon([])
    assert (d / f"{name}.json.bozuk").exists()


def test_hand_edited_left_click_binding_is_dropped(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    d = Daemon([])
    assert d.resolve({str(e.BTN_LEFT): {"type": "none"}, "x": {"type": "none"}, "59": 5}) == {}


def test_unplugged_keyboard_reports_disconnected():
    async def run(args):
        raise AssertionError("çağrılmamalı")

    kb = Keyboard(run)
    kb.present = lambda: False
    kb.info = {"modes": [], "leds": []}
    assert asyncio.run(kb.state())["connected"] is False


def test_dead_filter_is_restarted():
    rig, alive = Rig(), [True]

    async def spawn(name, text):
        rig.spawned.append(name)
        stop = lambda: None
        stop.alive = lambda: alive[0]
        return stop

    async def main():
        audio = Audio(rig.run, spawn)
        await audio.apply({**OFF, "eq_on": True})
        alive[0] = False
        await audio.apply({**OFF, "eq_on": True})

    asyncio.run(main())
    assert rig.spawned == ["eq", "eq"]


def test_quick_window_changes_apply_only_the_last(tmp_path, monkeypatch):
    mouse = Dev("mouse")
    d = daemon(tmp_path, monkeypatch, mouse)
    d.profiles["default"] = "iş"
    d.profiles["profiles"]["iş"] = {"name": "iş", "apps": [], "bindings": {}, "devices": {"mouse": {"z": 1}}}
    d.debounce = 0.05

    async def main():
        first = asyncio.create_task(d.window_activated("cs2"))
        await asyncio.sleep(0.01)
        await d.window_activated("firefox")
        await first
        await d.window_activated("plasmashell")

    asyncio.run(main())
    assert mouse.applied == [{"z": 1}]


def test_disabled_active_dpi_is_not_saved():
    class Backend(MouseBackend):
        async def read(self):
            p = profile(0, True)
            for r in p["resolutions"]:
                r["active"] = r["index"] == 4  # kapalı kademe etkin görünüyor
            return [p]

    s = asyncio.run(Mouse(Backend()).state())["settings"]
    assert "active_dpi" not in s and s["default_dpi"] == 1


@pytest.fixture(scope="module")
def app():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_cancelled_combo_dialog_keeps_mapping(app, monkeypatch):
    from lgk.gui import mouse_tab
    monkeypatch.setattr(mouse_tab.QInputDialog, "getText", lambda *a: ("", False))
    box = mouse_tab.ActionBox({"type": "button", "value": 2})
    box.setCurrentIndex(box.count() - 1)
    box.chosen(0)
    assert box.mapping() == {"type": "button", "value": 2}


def test_wheel_does_not_change_values(app):
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QComboBox
    from lgk.gui.widgets import WheelGuard
    guard = WheelGuard()
    app.installEventFilter(guard)
    combo = QComboBox()
    combo.addItems(["a", "b", "c"])
    wheel = QWheelEvent(QPointF(1, 1), QPointF(1, 1), QPoint(), QPoint(0, -120),
                        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                        Qt.ScrollPhase.NoScrollPhase, False)
    app.sendEvent(combo, wheel)
    app.removeEventFilter(guard)
    assert combo.currentIndex() == 0


def test_typed_source_key_can_be_bound(app, monkeypatch):
    from PySide6.QtWidgets import QComboBox
    from lgk.gui.macro_tab import MacroTab
    tab = MacroTab()
    tab.load({"macros": {}, "bindings": {}})
    tab.target.setCurrentIndex(tab.target.findText("Hiçbir şey yapmasın"))
    sent = []
    monkeypatch.setattr(tab, "send_bindings", sent.append)
    tab.source.setEditText("f1")
    tab.bind()
    assert tab.source.insertPolicy() == QComboBox.InsertPolicy.NoInsert
    assert sent == [{str(e.KEY_F1): {"type": "none"}}]
