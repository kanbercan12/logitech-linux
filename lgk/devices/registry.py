"""Bulunan cihazlar için nesne üretir; çıkarılanın nesnesi (ve açık süzgeçleri) saklanır."""
import json
import logging

from lgk import config

from lgk.devices.audio import Audio
from lgk.devices.discover import headsets, scan_inputs
from lgk.devices.keyboard import Keyboard
from lgk.devices.mouse import Mouse

log = logging.getLogger("lgk")


class Registry:
    def __init__(self, run, spawn, mouse_backend, root="/sys/class/input"):
        self.run, self.spawn, self.mouse_backend, self.root = run, spawn, mouse_backend, root
        self.devices = {}

    def _make(self, found):
        id = f"{found.kind}:{found.product}"
        if found.kind == "mouse":
            backend = self.mouse_backend(found.product) if self.mouse_backend else None
            return Mouse(backend, id=id, product=found.product, name=found.name)
        if found.kind == "keyboard":
            return Keyboard(self.run, id=id, product=found.product, name=found.name,
                            config=config.directory() / "openrgb")
        # G432'nin süzgeç adları eskisi gibi kalır; diğerleri çakışmasın diye model eki alır
        suffix = "" if found.product == "0a9c" else f"_{found.product}"
        return Audio(self.run, self.spawn, id=id, product=found.product, name=found.name, suffix=suffix)

    async def refresh(self) -> None:
        found = scan_inputs(self.root)
        try:
            found += headsets(json.loads(await self.run(["pw-dump"])))
        except (OSError, ValueError) as e:
            log.warning("ses aygıtları okunamadı: %s", e)
        online = set()
        for f in found:
            id = f"{f.kind}:{f.product}"
            online.add(id)
            if id not in self.devices:
                self.devices[id] = self._make(f)
        for id, dev in self.devices.items():
            dev.online = id in online
