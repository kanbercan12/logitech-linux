"""Kulaklık: ses seviyesi wpctl ile; ekolayzer, sanal 7.1 ve gürültü engelleme PipeWire filtre süreçleriyle."""
import asyncio
import json
import re

FREQS = [31, 63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]
SOFA = "/usr/share/libmysofa/default.sofa"
DEFAULT = {"volume": 50, "muted": False, "mic_volume": 80, "mic_muted": False,
           "eq": [0] * 10, "eq_on": False, "surround": False, "denoise": False}
NODE = {"eq": "lgk_eq", "surround": "lgk_surround", "denoise": "lgk_mic"}
# kanal -> sol/sağ açı (SOFA: 0 ön, artı yön sol)
SPEAKERS = [("FL", 30), ("FR", 330), ("FC", 0), ("LFE", None), ("RL", 150), ("RR", 210),
            ("SL", 90), ("SR", 270)]


def find_nodes(dump: list, product: str = "0a9c") -> tuple[str | None, str | None]:
    props = [(o, (o.get("info") or {}).get("props") or {}) for o in dump]
    devices = {o["id"] for o, p in props
               if str(p.get("device.vendor.id", "")).endswith("046d")
               and str(p.get("device.product.id", "")).endswith(product)}
    found = {p.get("media.class"): p.get("node.name") for o, p in props if p.get("device.id") in devices}
    return found.get("Audio/Sink"), found.get("Audio/Source")


def _eq_graph(gains):
    nodes = [{"type": "builtin", "label": "bq_peaking", "name": f"eq_{i}",
              "control": {"Freq": f, "Q": 1.41, "Gain": float(g)}}
             for i, (f, g) in enumerate(zip(FREQS, gains))]
    links = [{"output": f"eq_{i}:Out", "input": f"eq_{i + 1}:In"} for i in range(len(nodes) - 1)]
    return {"nodes": nodes, "links": links}


def _surround_graph():
    nodes = [{"type": "builtin", "label": "mixer", "name": n} for n in ("mixL", "mixR")]
    links, inputs = [], []
    for i, (name, azimuth) in enumerate(SPEAKERS, start=1):
        if azimuth is None:  # bas kanalı yönsüz: iki kulağa eşit
            nodes.append({"type": "builtin", "label": "copy", "name": name})
            outs = (f"{name}:Out", f"{name}:Out")
        else:
            nodes.append({"type": "sofa", "label": "spatializer", "name": name,
                          "config": {"filename": SOFA},
                          "control": {"Azimuth": float(azimuth), "Elevation": 0.0, "Radius": 3.0}})
            outs = (f"{name}:Out L", f"{name}:Out R")
        inputs.append(f"{name}:In")
        links += [{"output": outs[0], "input": f"mixL:In {i}"}, {"output": outs[1], "input": f"mixR:In {i}"}]
    return {"nodes": nodes, "links": links, "inputs": inputs, "outputs": ["mixL:Out", "mixR:Out"]}


def filter_config(settings: dict, kind: str, target: str, name: str | None = None) -> str:
    """`pipewire -c` için tam yapılandırma (JSON, SPA-JSON'un alt kümesidir)."""
    name = name or NODE[kind]
    # ikinci bir kulaklığın süzgeçleri adından ayırt edilsin
    extra = "" if name == NODE[kind] else f" ({name.rsplit('_', 1)[1]})"
    if kind == "denoise":
        args = {
            "filter.graph": {"nodes": [{"type": "ladspa", "name": "rnnoise", "plugin": "librnnoise_ladspa",
                                        "label": "noise_suppressor_mono",
                                        "control": {"VAD Threshold (%)": 50.0}}]},
            "audio.channels": 1,
            "capture.props": {"node.name": name + ".input", "node.passive": True,
                              "target.object": target, "audio.rate": 48000},
            "playback.props": {"node.name": name, "media.class": "Audio/Source", "audio.rate": 48000},
        }
        title = "Logitech Mikrofon (gürültüsüz)"
    else:
        surround = kind == "surround"
        positions = [n for n, _ in SPEAKERS] if surround else ["FL", "FR"]
        args = {
            "filter.graph": _surround_graph() if surround else _eq_graph(settings["eq"]),
            "capture.props": {"node.name": name, "media.class": "Audio/Sink",
                              "audio.channels": len(positions), "audio.position": positions},
            "playback.props": {"node.name": name + ".output", "node.passive": True, "target.object": target,
                               "audio.channels": 2, "audio.position": ["FL", "FR"]},
        }
        title = "Logitech Sanal 7.1" if surround else "Logitech Ekolayzer"
    title += extra
    args |= {"node.description": title, "media.name": title}
    base = [{"name": f"libpipewire-module-{m}"}
            for m in ("protocol-native", "client-node", "adapter")]
    return json.dumps({
        "context.properties": {"log.level": 0},
        "context.spa-libs": {"audio.convert.*": "audioconvert/libspa-audioconvert",
                             "support.*": "support/libspa-support"},
        "context.modules": [
            {"name": "libpipewire-module-rt", "flags": ["ifexists", "nofail"]}, *base,
            {"name": "libpipewire-module-filter-chain", "args": args}],
    }, ensure_ascii=False, indent=1)


class Audio:
    kind = "audio"
    onboard = False
    live = ("volume", "muted", "mic_volume", "mic_muted")  # sistemden okunur, saklanan değer geri yazılmaz

    def __init__(self, run, spawn, id="audio", product="0a9c", name="Logitech G432", suffix=""):
        self.run, self.spawn = run, spawn
        self.id, self.product, self.name, self.suffix = id, product, name, suffix
        self.nodes = {kind: node + suffix for kind, node in NODE.items()}
        self.online = None  # tarayıcı doldurur
        self.active = {}  # tür -> (imza, durdurma işlevi)
        self.previous = {}  # "sink"/"source" -> filtreden önceki varsayılan

    def present(self) -> bool:
        return self.online is not False

    async def _dump(self) -> list:
        try:
            return json.loads(await self.run(["pw-dump"]))
        except (OSError, ValueError) as e:
            raise ValueError(f"PipeWire'a ulaşılamıyor: {e}") from None

    @staticmethod
    def _ids(dump):
        return {(o.get("info") or {}).get("props", {}).get("node.name"): o["id"]
                for o in dump if o.get("type", "").endswith("Node")}

    async def state(self) -> dict:
        out = {"connected": False, "error": None, "caps": {"freqs": FREQS}, "settings": dict(DEFAULT)}
        try:
            dump = await self._dump()
            sink, source = find_nodes(dump, self.product)
            if not sink:
                return out
            out["connected"] = True
            ids = self._ids(dump)
            for name, volume, muted in ((sink, "volume", "muted"), (source, "mic_volume", "mic_muted")):
                if name:
                    text = await self.run(["wpctl", "get-volume", str(ids[name])])
                    match = re.search(r"Volume: ([\d.]+)", text)
                    if match:
                        out["settings"][volume] = round(float(match[1]) * 100)
                        out["settings"][muted] = "[MUTED]" in text
        except (ValueError, OSError) as e:
            out["error"] = str(e)
        return out

    async def apply(self, settings: dict) -> None:
        for key in ("volume", "mic_volume"):
            if key in settings and not 0 <= settings[key] <= 100:
                raise ValueError("Ses seviyesi 0-100 arasında olmalı")
        s = {**DEFAULT, **settings}
        if len(s["eq"]) != 10 or any(not -12 <= g <= 12 for g in s["eq"]):
            raise ValueError("Ekolayzer kazançları -12 ile 12 dB arasında 10 değer olmalı")
        dump = await self._dump()
        sink, source = find_nodes(dump, self.product)
        if not sink:
            raise ValueError("Kulaklık bağlı değil")
        ids = self._ids(dump)
        try:
            for name, volume, muted in ((sink, "volume", "muted"), (source, "mic_volume", "mic_muted")):
                if name and volume in settings:
                    await self.run(["wpctl", "set-volume", str(ids[name]), f"{settings[volume] / 100:.2f}"])
                if name and muted in settings:
                    await self.run(["wpctl", "set-mute", str(ids[name]), "1" if settings[muted] else "0"])
            if any(k in settings for k in ("eq", "eq_on", "surround", "denoise")):
                await self._effects(s, sink, source)
        except OSError as e:
            raise ValueError(f"Ses ayarlanamadı: {e}") from None

    async def _effects(self, s, sink, source):
        # zincir: uygulamalar -> 7.1 -> ekolayzer -> kulaklık
        wanted, target = {}, sink
        if s["eq_on"]:
            wanted["eq"] = filter_config(s, "eq", target, self.nodes["eq"])
            target = self.nodes["eq"]
        if s["surround"]:
            wanted["surround"] = filter_config(s, "surround", target, self.nodes["surround"])
        if s["denoise"] and source:
            wanted["denoise"] = filter_config(s, "denoise", source, self.nodes["denoise"])

        def running(kind):
            entry = self.active.get(kind)
            return entry is None or getattr(entry[1], "alive", lambda: True)()

        changed = [k for k in NODE if self.active.get(k, (None,))[0] != wanted.get(k) or not running(k)]
        if not changed:
            return
        for direction, kinds in (("sink", ("eq", "surround")), ("source", ("denoise",))):
            if direction not in self.previous and any(k in wanted for k in kinds):
                current = (await self.run(["pactl", f"get-default-{direction}"])).strip()
                if not current.startswith("lgk_"):
                    self.previous[direction] = current
        for kind in changed:
            if kind in self.active:
                self.active.pop(kind)[1]()
        for kind, text in wanted.items():
            if kind in changed:
                stop = await self.spawn(kind + self.suffix, text)
                try:
                    await self._wait_node(self.nodes[kind])
                except ValueError:
                    stop()
                    raise
                self.active[kind] = (text, stop)
        first_sink = "surround" if "surround" in wanted else "eq" if "eq" in wanted else None
        for direction, first, real in (("sink", first_sink, sink),
                                       ("source", "denoise" if "denoise" in wanted else None, source)):
            if first:
                await self.run(["pactl", f"set-default-{direction}", self.nodes[first]])
            elif direction in self.previous:
                await self.run(["pactl", f"set-default-{direction}", self.previous.pop(direction) or real])

    async def heal(self) -> None:
        """Varsayılan aygıt kendiliğinden düz kulaklığa dönmüşse efektlere geri alır."""
        chain = {"sink": ("surround", "eq"), "source": ("denoise",)}
        for index, (direction, kinds) in enumerate(chain.items()):
            first = next((self.nodes[k] for k in kinds if k in self.active), None)
            if not first:
                continue
            current = (await self.run(["pactl", f"get-default-{direction}"])).strip()
            # hoparlör gibi başka bir aygıt kullanıcının seçimidir, ona dokunulmaz
            if current != first and current == find_nodes(await self._dump(), self.product)[index]:
                await self.run(["pactl", f"set-default-{direction}", first])

    async def _wait_node(self, name):
        for _ in range(50):
            if name in self._ids(await self._dump()):
                return
            await asyncio.sleep(0.1)
        raise ValueError("Ses filtresi başlatılamadı")

    async def close(self) -> None:
        """Filtreleri durdurur, önceki varsayılan aygıtları geri getirir."""
        for kind in list(self.active):
            self.active.pop(kind)[1]()
        for direction in list(self.previous):
            try:
                await self.run(["pactl", f"set-default-{direction}", self.previous.pop(direction)])
            except OSError:
                pass
