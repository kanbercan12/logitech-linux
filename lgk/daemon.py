"""Arka plan servisi: istekleri cihaz modüllerine yönlendirir."""
import asyncio
import logging
import signal

from lgk import config, ipc, macro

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
    def __init__(self, devices: list, inputs=None):
        self.inputs = inputs
        self.macros = config.load("makro", {"macros": {}, "bindings": {}})
        self.devices = {d.id: d for d in devices}
        self.last = config.load("son", {})
        self.locks = {d.id: asyncio.Lock() for d in devices}
        self.commands = {
            "devices.list": self.cmd_list,
            "device.state": self.cmd_state,
            "device.apply": self.cmd_apply,
            "macro.list": self.cmd_macro_list,
            "macro.save": self.cmd_macro_save,
            "macro.delete": self.cmd_macro_delete,
            "macro.bind": self.cmd_macro_bind,
            "macro.record_start": self.cmd_record_start,
            "macro.record_stop": self.cmd_record_stop,
        }

    async def handle(self, cmd: str, args: dict):
        if cmd not in self.commands:
            raise ValueError(f"Bilinmeyen komut: {cmd}")
        return await self.commands[cmd](args)

    def device(self, id: str):
        if id not in self.devices:
            raise ValueError(f"Bilinmeyen cihaz: {id}")
        return self.devices[id]

    def stored(self, dev) -> dict:
        """Saklanan ayarlar; sistemden canlı okunanlar hariç."""
        live = getattr(dev, "live", ())
        return {k: v for k, v in self.last.get(dev.id, {}).items() if k not in live}

    def resolve(self, bindings: dict) -> dict:
        out = {}
        for code, b in bindings.items():
            if b["type"] == "key":
                out[int(code)] = {"remap": b["code"]}
            elif b["type"] == "none":
                out[int(code)] = {"none": True}
            elif b["name"] in self.macros["macros"]:
                out[int(code)] = self.macros["macros"][b["name"]]
        return out

    def load_bindings(self) -> None:
        if self.inputs:
            self.inputs.set_bindings(self.resolve(self.macros["bindings"]))

    def save_macros(self) -> None:
        config.save("makro", self.macros)
        self.load_bindings()

    async def cmd_macro_list(self, args):
        return self.macros

    async def cmd_macro_save(self, args):
        m = macro.validate(args["macro"])
        self.macros["macros"][m["name"]] = m
        self.save_macros()

    async def cmd_macro_delete(self, args):
        self.macros["macros"].pop(args["name"], None)
        self.macros["bindings"] = {c: b for c, b in self.macros["bindings"].items()
                                   if b.get("name") != args["name"]}
        self.save_macros()

    async def cmd_macro_bind(self, args):
        for code, b in args["bindings"].items():
            macro.check_binding(int(code), b, self.macros["macros"])
        self.macros["bindings"] = args["bindings"]
        self.save_macros()

    async def cmd_record_start(self, args):
        self.inputs.record_start()

    async def cmd_record_stop(self, args):
        return self.inputs.record_stop()

    async def cmd_list(self, args):
        return list(self.devices)

    async def cmd_state(self, args):
        dev = self.device(args["id"])
        async with self.locks[dev.id]:
            state = await dev.state()
        if not getattr(dev, "onboard", False):  # cihazdan okunamayan ayarlar
            state["settings"] = merge(state["settings"], self.stored(dev))
        return state

    async def cmd_apply(self, args):
        await self.apply(args["id"], args["settings"])

    async def check_hotplug(self, seen: dict, settle: float = 2.0) -> None:
        """Açılışta ve takılınca, ayarı kendinde saklamayan cihaza son ayarları uygular."""
        for id, dev in self.devices.items():
            now = dev.present()
            before, seen[id] = seen.get(id), now
            if now and before is not True and not dev.onboard and self.stored(dev):
                await asyncio.sleep(settle)
                try:
                    await self.apply(id, self.stored(dev))
                except Exception as e:
                    log.warning("%s yeniden ayarlanamadı: %s", id, e)

    async def watch(self) -> None:
        seen = {}
        while True:
            await self.check_hotplug(seen)
            if self.inputs:
                self.inputs.sync()
            await asyncio.sleep(3)

    async def apply(self, id: str, settings: dict) -> None:
        dev = self.device(id)
        async with self.locks[id]:
            if not getattr(dev, "onboard", False):
                settings = merge(self.stored(dev), settings)
            await dev.apply(settings)
        self.last[id] = merge(self.last.get(id, {}), settings)
        config.save("son", self.last)


def build_devices() -> list:
    from lgk.devices.mouse import Mouse
    from lgk.devices.ratbag import RatbagBackend
    from lgk.devices.keyboard import Keyboard
    from lgk.devices.audio import Audio
    from lgk.devices.proc import run, spawn_filter
    return [Mouse(RatbagBackend()), Keyboard(run), Audio(run, spawn_filter)]


async def run() -> None:
    daemon = Daemon(build_devices(), macro.InputManager())
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)
    server = await ipc.serve(ipc.socket_path(), daemon.handle)
    daemon.load_bindings()
    watcher = asyncio.create_task(daemon.watch())
    try:
        await stop.wait()
    finally:
        watcher.cancel()
        daemon.inputs.close()
        for dev in daemon.devices.values():
            if close := getattr(dev, "close", None):
                await close()
        server.close()
        ipc.socket_path().unlink(missing_ok=True)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    asyncio.run(run())
