"""Arka plan servisi: istekleri cihaz modüllerine yönlendirir."""
import asyncio
import logging
import signal

from lgk import config, ipc

log = logging.getLogger("lgk")


def merge(old: dict, new: dict) -> dict:
    """Kısmi ayarı öncekinin üstüne işler (iç sözlükler birleşir)."""
    out = dict(old)
    for k, v in new.items():
        # "keys" (tuş tuş renkler) bütün olarak değişir, yoksa boya silinemez
        deep = k != "keys" and isinstance(v, dict) and isinstance(out.get(k), dict)
        out[k] = merge(out[k], v) if deep else v
    return out


class Daemon:
    def __init__(self, devices: list):
        self.devices = {d.id: d for d in devices}
        self.last = config.load("son", {})
        self.locks = {d.id: asyncio.Lock() for d in devices}
        self.commands = {
            "devices.list": self.cmd_list,
            "device.state": self.cmd_state,
            "device.apply": self.cmd_apply,
        }

    async def handle(self, cmd: str, args: dict):
        if cmd not in self.commands:
            raise ValueError(f"Bilinmeyen komut: {cmd}")
        return await self.commands[cmd](args)

    def device(self, id: str):
        if id not in self.devices:
            raise ValueError(f"Bilinmeyen cihaz: {id}")
        return self.devices[id]

    async def cmd_list(self, args):
        return list(self.devices)

    async def cmd_state(self, args):
        dev = self.device(args["id"])
        async with self.locks[dev.id]:
            state = await dev.state()
        if not getattr(dev, "onboard", False):  # cihazdan okunamayan ayarlar
            state["settings"] = merge(state["settings"], self.last.get(dev.id, {}))
        return state

    async def cmd_apply(self, args):
        await self.apply(args["id"], args["settings"])

    async def check_hotplug(self, seen: dict, settle: float = 2.0) -> None:
        """Yeni takılan, ayarı kendinde saklamayan cihaza son ayarları uygular."""
        for id, dev in self.devices.items():
            now = dev.present()
            before, seen[id] = seen.get(id), now
            if now and before is False and not dev.onboard and self.last.get(id):
                await asyncio.sleep(settle)
                try:
                    await self.apply(id, self.last[id])
                except Exception as e:
                    log.warning("%s yeniden ayarlanamadı: %s", id, e)

    async def watch(self) -> None:
        seen = {}
        while True:
            await self.check_hotplug(seen)
            await asyncio.sleep(3)

    async def apply(self, id: str, settings: dict) -> None:
        dev = self.device(id)
        async with self.locks[id]:
            if not getattr(dev, "onboard", False):
                settings = merge(self.last.get(id, {}), settings)
            await dev.apply(settings)
        self.last[id] = merge(self.last.get(id, {}), settings)
        config.save("son", self.last)


def build_devices() -> list:
    from lgk.devices.mouse import Mouse
    from lgk.devices.ratbag import RatbagBackend
    from lgk.devices.keyboard import Keyboard
    from lgk.devices.proc import run
    return [Mouse(RatbagBackend()), Keyboard(run)]


async def run() -> None:
    daemon = Daemon(build_devices())
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)
    server = await ipc.serve(ipc.socket_path(), daemon.handle)
    watcher = asyncio.create_task(daemon.watch())
    try:
        await stop.wait()
    finally:
        watcher.cancel()
        server.close()
        ipc.socket_path().unlink(missing_ok=True)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    asyncio.run(run())
