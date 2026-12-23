import asyncio
import pytest
from evdev import ecodes as e
from lgk import macro as macro_module
from lgk.macro import Player, Grabber, validate, check_binding


def macro(repeat="once", delay=0, name="m"):
    return {"name": name, "repeat": repeat, "steps": [
        {"code": e.KEY_A, "down": True, "delay_ms": delay},
        {"code": e.KEY_A, "down": False, "delay_ms": 0}]}


def run(body):
    out = []
    player = Player(lambda c, d: out.append((c, d)))
    asyncio.run(body(player))
    return out


def test_once():
    async def body(p):
        start = asyncio.get_running_loop().time()
        await p.press(macro(delay=30))
        await p.wait()
        assert asyncio.get_running_loop().time() - start >= 0.025
    assert run(body) == [(e.KEY_A, True), (e.KEY_A, False)]


def test_hold_stops_on_release():
    async def body(p):
        await p.press(macro("hold"))
        await asyncio.sleep(0.05)
        p.release(macro("hold"))
        await p.wait()
    out = run(body)
    assert len(out) >= 4 and out[-1] == (e.KEY_A, False)


def test_toggle():
    async def body(p):
        await p.press(macro("toggle"))
        p.release(macro("toggle"))
        await asyncio.sleep(0.03)
        assert p.running("m")
        await p.press(macro("toggle"))
        await p.wait()
        assert not p.running("m")
    run(body)


def test_stop_all_releases_keys():
    async def body(p):
        await p.press(macro(delay=10_000))
        await asyncio.sleep(0.01)
        p.stop_all()
        await p.wait()
    assert run(body) == [(e.KEY_A, True), (e.KEY_A, False)]


def test_zero_delay_hold_yields():
    async def body(p):
        await p.press(macro("toggle"))
        await asyncio.sleep(0.1)
        p.stop_all()
        await p.wait()
    assert len(run(body)) <= 2 * 12


def test_unbound_passes_through():
    async def body(p):
        g = Grabber({e.KEY_F1: {"remap": e.KEY_B}}, p)
        assert g.handle(e.KEY_C, 1) is False
        assert g.handle(e.KEY_F1, 1) and g.handle(e.KEY_F1, 2) and g.handle(e.KEY_F1, 0)
    assert run(body) == [(e.KEY_B, True), (e.KEY_B, False)]


def test_left_click_cannot_be_bound():
    with pytest.raises(ValueError):
        check_binding(e.BTN_LEFT, {"type": "none"}, {})


def test_bad_macro_rejected():
    with pytest.raises(ValueError):
        validate({"name": "", "repeat": "once", "steps": []})


class FakeDev:
    name = "G512"

    def __init__(self, held=()):
        self.info = type("I", (), {"vendor": 0x046d, "product": 0xc33c})
        self.held, self.grabbed, self.queue = list(held), False, asyncio.Queue()

    def capabilities(self):
        return {e.EV_KEY: [e.KEY_A, e.KEY_F1]}

    def active_keys(self):
        return self.held

    def grab(self):
        self.grabbed = True

    def ungrab(self):
        self.grabbed = False

    def close(self):
        pass

    async def async_read_loop(self):
        while True:
            yield await self.queue.get()


class FakeUInput:
    made = []

    def __init__(self, *a, **k):
        self.written, self.closed = [], False
        FakeUInput.made.append(self)

    def write_event(self, ev):
        self.written.append((ev.code, ev.value))

    def write(self, t, c, v):
        self.written.append((c, v))

    def syn(self):
        pass

    def close(self):
        self.closed = True


def manager_with(monkeypatch, dev):
    FakeUInput.made = []
    monkeypatch.setattr(macro_module, "UInput", FakeUInput)
    monkeypatch.setattr(macro_module.evdev, "list_devices", lambda: ["/dev/x"])
    monkeypatch.setattr(macro_module.evdev, "InputDevice", lambda p: dev)
    return macro_module.InputManager()


def key(code, value):
    return macro_module.evdev.InputEvent(0, 0, e.EV_KEY, code, value)


def test_grabbed_keyboard_forwards_unbound_keys(monkeypatch):
    async def main():
        dev = FakeDev()
        m = manager_with(monkeypatch, dev)
        m.set_bindings({e.KEY_F1: {"none": True}})
        assert dev.grabbed
        for ev in (key(e.KEY_A, 1), key(e.KEY_F1, 1), key(e.KEY_A, 0)):
            dev.queue.put_nowait(ev)
        await asyncio.sleep(0.01)
        assert FakeUInput.made[0].written == [(e.KEY_A, 1), (e.KEY_A, 0)]
        m.close()
        assert not dev.grabbed and FakeUInput.made[0].closed
    asyncio.run(main())


def test_no_grab_without_binding_or_while_key_held(monkeypatch):
    async def main():
        dev = FakeDev(held=[e.KEY_A])
        m = manager_with(monkeypatch, dev)
        m.set_bindings({})
        assert m.open == {}
        m.set_bindings({e.KEY_F1: {"none": True}})
        assert not dev.grabbed
        dev.held.clear()
        m.sync()
        assert dev.grabbed
        m.close()
    asyncio.run(main())
