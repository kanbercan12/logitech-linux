import asyncio
from pathlib import Path
import pytest
from lgk.devices.keyboard import Keyboard, parse_list

LISTING = (Path(__file__).parent / "data" / "openrgb_list.txt").read_text()
BASE = {"mode": "static", "color": [255, 0, 0], "brightness": 100, "speed": 50, "keys": {}}


def keyboard(calls):
    async def run(args):
        calls.append(args)
        return LISTING if "-ld" in args else ""
    return Keyboard(run)


def test_parse_list():
    info = parse_list(LISTING)
    assert info["modes"] == ["Direct", "Off", "Static", "Breathing", "Spectrum Cycle", "Color Wave", "Ripple"]
    assert {"Key: Escape", "Key: '", "Key: #", "Key: Number Pad ."} <= set(info["leds"])
    assert "Primary Logo" not in info["leds"]


def test_static_args():
    calls = []
    asyncio.run(keyboard(calls).apply(BASE))
    assert calls[-1][calls[-1].index("--mode"):calls[-1].index("--color") + 2] == \
        ["--mode", "Static", "--color", "FF0000"]


def test_per_key():
    calls = []
    kb = keyboard(calls)
    asyncio.run(kb.apply({**BASE, "mode": "direct", "keys": {"Key: F1": [0, 255, 0]}}))
    colors = calls[-1][calls[-1].index("--color") + 1].split(",")
    assert len(colors) == len(parse_list(LISTING)["leds"])
    assert colors[:3] == ["FF0000", "00FF00", "FF0000"]


def test_bad_mode():
    with pytest.raises(ValueError):
        asyncio.run(keyboard([]).apply({**BASE, "mode": "disko"}))


def test_openrgb_missing():
    async def run(args):
        raise OSError("yok")
    state = asyncio.run(Keyboard(run).state())
    assert state["error"]
