import asyncio
import json
import pytest
from lgk.devices.audio import Audio, find_nodes, filter_config, FREQS

SINK = "alsa_output.usb-Logitech_G432.analog-stereo"
SOURCE = "alsa_input.usb-Logitech_G432.mono-fallback"


def node(id, cls, name, device):
    return {"id": id, "type": "PipeWire:Interface:Node",
            "info": {"props": {"media.class": cls, "node.name": name, "device.id": device}}}


DUMP = [
    {"id": 45, "type": "PipeWire:Interface:Device",
     "info": {"props": {"device.vendor.id": "0x046d", "device.product.id": "0x0a9c"}}},
    node(53, "Audio/Sink", "hdmi", 43),
    node(93, "Audio/Sink", SINK, 45),
    node(200, "Audio/Source", SOURCE, 45),
]
OFF = {"eq": [0.0] * 10, "eq_on": False, "surround": False, "denoise": False}


def graphs(text):
    return [m["args"] for m in json.loads(text)["context.modules"]
            if m["name"] == "libpipewire-module-filter-chain"]


def test_find_g432():
    assert find_nodes(DUMP) == (SINK, SOURCE)


def test_eq_config():
    gains = [float(i) for i in range(10)]
    g, = graphs(filter_config({**OFF, "eq": gains, "eq_on": True}, "eq", SINK))
    nodes = g["filter.graph"]["nodes"]
    assert [n["label"] for n in nodes] == ["bq_peaking"] * 10
    assert (nodes[0]["control"]["Freq"], nodes[-1]["control"]["Freq"]) == (31, 16000)
    assert [n["control"]["Gain"] for n in nodes] == gains
    assert g["playback.props"]["target.object"] == SINK


def test_surround_uses_sofa():
    g, = graphs(filter_config(OFF, "surround", SINK))
    assert g["capture.props"]["audio.channels"] == 8
    files = {n["config"]["filename"] for n in g["filter.graph"]["nodes"] if n["type"] == "sofa"}
    assert files == {"/usr/share/libmysofa/default.sofa"}


class Rig:
    def __init__(self):
        self.commands, self.spawned, self.killed, self.default = [], [], [], SINK

    async def run(self, args):
        self.commands.append(args)
        if args[0] == "pw-dump":
            extra = [node(300 + i, "Audio/Sink", n, None) for i, n in enumerate(("lgk_eq", "lgk_surround"))]
            return json.dumps(DUMP + extra + [node(400, "Audio/Source", "lgk_mic", None)])
        if args[:2] == ["pactl", "get-default-sink"]:
            return self.default + "\n"
        if args[:2] == ["pactl", "set-default-sink"]:
            self.default = args[2]
        if args[:2] == ["pactl", "get-default-source"]:
            return SOURCE + "\n"
        if args[:2] == ["wpctl", "get-volume"]:
            return "Volume: 0.40 [MUTED]\n"
        return ""

    async def spawn(self, name, text):
        self.spawned.append(name)
        return lambda: self.killed.append(name)


def test_gain_out_of_range():
    rig = Rig()
    with pytest.raises(ValueError):
        asyncio.run(Audio(rig.run, rig.spawn).apply({"eq": [13] * 10, "eq_on": True}))
    assert rig.spawned == []


def test_state_reads_real_volume():
    rig = Rig()
    s = asyncio.run(Audio(rig.run, rig.spawn).state())["settings"]
    assert (s["volume"], s["muted"]) == (40, True)


def test_effects_off_restores_default():
    rig = Rig()
    rig.default = "hdmi"
    audio = Audio(rig.run, rig.spawn)

    async def main():
        await audio.apply({**OFF, "eq_on": True, "surround": True})
        assert rig.default == "lgk_surround" and rig.spawned == ["eq", "surround"]
        await audio.apply(OFF)

    asyncio.run(main())
    assert sorted(rig.killed) == ["eq", "surround"] and rig.default == "hdmi"


def healed(default, settings={**OFF, "eq_on": True, "surround": True}):
    rig = Rig()
    audio = Audio(rig.run, rig.spawn)

    async def main():
        await audio.apply(settings)
        rig.default = default
        await audio.heal()

    asyncio.run(main())
    return rig.default


def test_heal_restores_effects_when_output_fell_back_to_headset():
    assert healed(SINK) == "lgk_surround"


def test_heal_leaves_another_output_chosen_by_user():
    assert healed("hdmi") == "hdmi"


def test_heal_does_nothing_with_effects_off():
    assert healed(SINK, OFF) == SINK


def test_heal_restores_denoised_mic():
    rig = Rig()  # Rig varsayılan mikrofon olarak hep gerçek aygıtı bildirir
    audio = Audio(rig.run, rig.spawn)

    async def main():
        await audio.apply({**OFF, "denoise": True})
        rig.commands.clear()
        await audio.heal()

    asyncio.run(main())
    assert ["pactl", "set-default-source", "lgk_mic"] in rig.commands
