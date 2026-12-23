import asyncio
import copy
import pytest
from lgk.devices.mouse import Mouse


def profile(i, active):
    values = list(range(100, 25600, 100))
    return {
        "index": i, "active": active, "report_rate": 1000, "report_rates": [125, 250, 500, 1000],
        "resolutions": [{"index": n, "value": v, "values": values, "disabled": n == 4,
                         "active": n == 1, "default": n == 1}
                        for n, v in enumerate([800, 1600, 2400, 3200, 100])],
        "buttons": [{"index": 0, "type": "button", "value": 1, "types": [0, 1, 2, 3, 4]},
                    {"index": 1, "type": "button", "value": 2, "types": [0, 1, 2, 3, 4]}],
        "leds": [{"index": 0, "mode": "on", "modes": ["off", "on", "cycle", "breathing"],
                  "color": [0, 0, 0], "brightness": 255, "duration": 5000}],
    }


class Fake:
    def __init__(self, connected=True, down=False):
        self.connected, self.down = connected, down
        self.commits, self.ops = 0, []

    async def read(self):
        if self.down:
            raise OSError("yok")
        return [profile(0, True), profile(1, False)] if self.connected else None

    async def write(self, index, ops):
        self.ops.append((index, ops))
        self.commits += 1


def apply(fake, settings):
    asyncio.run(Mouse(fake).apply(settings))


def dpi(*values):
    return [{"value": v, "enabled": i != 4} for i, v in enumerate(values)]


def test_dpi_apply_commits_once():
    f = Fake()
    apply(f, {"dpi": dpi(900, 1700, 2400, 3200, 100)})
    assert f.commits == 1
    assert f.ops == [(0, [("resolution", 0, "value", 900), ("resolution", 1, "value", 1700)])]


def test_unsupported_dpi_rejected():
    f = Fake()
    with pytest.raises(ValueError):
        apply(f, {"dpi": dpi(850, 1600, 2400, 3200, 100)})
    assert f.commits == 0


def test_disabling_default_dpi_rejected():
    f = Fake()
    with pytest.raises(ValueError):
        apply(f, {"dpi": [{"value": v, "enabled": v == 800} for v in (800, 1600, 2400, 3200, 100)]})


def test_last_left_click_protected():
    f = Fake()
    with pytest.raises(ValueError):
        apply(f, {"buttons": {"0": {"type": "none", "value": None}}})
    assert f.commits == 0


def test_left_click_can_move_to_another_button():
    f = Fake()
    apply(f, {"buttons": {"0": {"type": "button", "value": 2}, "1": {"type": "button", "value": 1}}})
    assert f.commits == 1


def test_other_profile_is_targeted():
    f = Fake()
    apply(f, {"profile": 1, "report_rate": 500})
    assert f.ops == [(1, [("activate",), ("report_rate", 500)])]


def test_disconnected():
    state = asyncio.run(Mouse(Fake(connected=False)).state())
    assert state["connected"] is False and state["error"] is None


def test_backend_down():
    state = asyncio.run(Mouse(Fake(down=True)).state())
    assert state["error"]
