"""G512 RGB: ışıklar openrgb komutuyla. Klavye durumu okunamaz, son uygulanan saklanır."""
import re
import shlex

from lgk.devices import usb

NAME = "G512"
COLOR_MODES = {"direct", "static", "breathing", "ripple"}
DEFAULT = {"mode": "static", "color": [0, 255, 255], "brightness": 100, "speed": 50, "keys": {}}


def parse_list(output: str) -> dict:
    for block in re.split(r"(?m)^(?=\d+: )", output):
        if NAME not in block.split("\n", 1)[0]:
            continue
        modes = re.search(r"(?m)^\s+Modes: (.*)$", block)
        leds = re.search(r"(?m)^\s+LEDs: (.*)$", block)
        if modes and leds:
            return {"modes": shlex.split(modes[1].replace("[", "").replace("]", "")),
                    "leds": re.findall(r"'(.*?)'(?= |$)", leds[1].rstrip())}
    return {}


def hex_color(rgb: list) -> str:
    return "".join(f"{max(0, min(255, int(c))):02X}" for c in rgb)


class Keyboard:
    id = "keyboard"
    onboard = False

    def __init__(self, run):
        self.run, self.info = run, None

    def present(self) -> bool:
        return usb.present("046d", "c33c")

    async def _info(self) -> dict:
        if not self.info:
            try:
                self.info = parse_list(await self.run(["openrgb", "--noautoconnect", "-ld"]))
            except OSError as e:
                raise ValueError(f"OpenRGB çalıştırılamadı: {e}") from None
        return self.info

    async def state(self) -> dict:
        out = {"connected": False, "error": None, "caps": {}, "settings": dict(DEFAULT)}
        if not self.present():
            self.info = None
            return out
        try:
            info = await self._info()
        except ValueError as e:
            out["error"] = str(e)
            return out
        out["connected"] = bool(info)
        out["caps"] = info
        return out

    async def apply(self, settings: dict) -> None:
        info = await self._info()
        if not info:
            raise ValueError("Klavye bağlı değil")
        s = {**DEFAULT, **settings}
        mode = next((m for m in info["modes"] if m.lower() == s["mode"].lower()), None)
        if mode is None:
            raise ValueError(f"Desteklenmeyen efekt: {s['mode']}")
        args = ["openrgb", "--noautoconnect", "--device", NAME, "--mode", mode]
        if mode.lower() == "direct":
            keys, level = s["keys"], s["brightness"] / 100  # direct modda parlaklık renge işlenir
            args += ["--color", ",".join(
                hex_color([c * level for c in keys.get(led, s["color"])]) for led in info["leds"])]
        else:
            if mode.lower() in COLOR_MODES:
                args += ["--color", hex_color(s["color"])]
            args += ["--brightness", str(s["brightness"]), "--speed", str(s["speed"])]
        try:
            await self.run(args)
        except OSError as e:
            raise ValueError(f"Klavye ayarlanamadı: {e}") from None
