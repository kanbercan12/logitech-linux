"""Klavye: ışıklar openrgb komutuyla. Klavye durumu okunamaz, son uygulanan saklanır."""
import json
import re
import shlex
from pathlib import Path


COLOR_MODES = {"direct", "static", "breathing", "ripple"}
DEFAULT = {"mode": "static", "color": [0, 255, 255], "brightness": 100, "speed": 50, "keys": {}}


def _plain(name: str) -> str:
    return re.sub(r"logitech|[^a-z0-9]", "", name.lower())


def parse_list(output: str, name: str = "G512") -> dict:
    wanted = _plain(name)
    for block in re.split(r"(?m)^(?=\d+: )", output):
        title = block.split("\n", 1)[0].partition(": ")[2].strip()
        kind = re.search(r"(?m)^\s+Type:\s+(.*)$", block)
        # aynı adlı fare/alıcı kayıtları klavye sayılmaz
        if (kind and kind[1].strip() != "Keyboard") or not _plain(title):
            continue
        if wanted not in _plain(title) and _plain(title) not in wanted:
            continue
        modes = re.search(r"(?m)^\s+Modes: (.*)$", block)
        leds = re.search(r"(?m)^\s+LEDs: (.*)$", block)
        if modes and leds:
            return {"name": title,
                    "modes": shlex.split(modes[1].replace("[", "").replace("]", "")),
                    "leds": re.findall(r"'(.*?)'(?= |$)", leds[1].rstrip())}
    return {}


def only_logitech(config: Path) -> bool:
    """Ayar dosyasında Logitech dışındaki algılayıcıları kapatır; değişiklik olduysa True.

    Her openrgb çağrısı donanımı baştan tarar; RAM ve ekran kartı taraması saniyeler sürer.
    """
    file = config / "OpenRGB.json"
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
        detectors = data["Detectors"]["detectors"]
        wanted = {name: on and name.startswith("Logitech") for name, on in detectors.items()}
        if wanted == detectors:
            return False
        data["Detectors"]["detectors"] = wanted
        file.write_text(json.dumps(data, indent=4), encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False  # dosya yok ya da biçimi farklı: tam tarama ile çalışmayı sürdür
    return True


def hex_color(rgb: list) -> str:
    return "".join(f"{max(0, min(255, int(c))):02X}" for c in rgb)


class Keyboard:
    kind = "keyboard"
    onboard = False

    def __init__(self, run, id="keyboard", product="c33c", name="G512", config=None):
        self.run, self.info, self.config = run, None, config
        self.id, self.product, self.name = id, product, name
        self.online = None  # tarayıcı doldurur

    def present(self) -> bool:
        return self.online is not False

    async def _openrgb(self, *args) -> str:
        own = ["--config", str(self.config)] if self.config else []
        return await self.run(["openrgb", *own, "--noautoconnect", *args])

    async def _info(self) -> dict:
        if not self.info:
            try:
                if self.config:
                    self.config.mkdir(parents=True, exist_ok=True)
                    only_logitech(self.config)
                listing = await self._openrgb("-ld")
                if self.config:
                    only_logitech(self.config)  # ilk çalışmada dosyayı openrgb yeni yazdı
                self.info = parse_list(listing, self.name)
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
        if not info and self.online:
            out["error"] = ("Bu klavyede ışık ayarı yok (OpenRGB tanımıyor). "
                            "Makro atamaları yine çalışır.")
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
        args = ["--device", info["name"], "--mode", mode]
        if mode.lower() == "direct":
            keys, level = s["keys"], s["brightness"] / 100  # direct modda parlaklık renge işlenir
            args += ["--color", ",".join(
                hex_color([c * level for c in keys.get(led, s["color"])]) for led in info["leds"])]
        else:
            if mode.lower() in COLOR_MODES:
                args += ["--color", hex_color(s["color"])]
            args += ["--brightness", str(s["brightness"]), "--speed", str(s["speed"])]
        try:
            await self._openrgb(*args)
        except OSError as e:
            raise ValueError(f"Klavye ayarlanamadı: {e}") from None
