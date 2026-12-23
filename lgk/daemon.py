"""Arka plan servisi: istekleri cihaz modüllerine yönlendirir."""
import asyncio
import logging
import signal

from lgk import autoswitch, config, ipc, macro

log = logging.getLogger("lgk")


def merge(old: dict, new: dict) -> dict:
    """Kısmi ayarı öncekinin üstüne işler (iç sözlükler birleşir)."""
    out = dict(old)
    for k, v in new.items():
        # "keys" (tuş tuş renkler) bütün olarak değişir, yoksa boya silinemez
        deep = k != "keys" and isinstance(v, dict) and isinstance(out.get(k), dict)
        out[k] = merge(out[k], v) if deep else v
    return out


def _dicts(data: dict, *keys: str) -> bool:
    return all(isinstance(data.get(k), dict) for k in keys)


def _valid_profiles(data: dict) -> bool:
    return (_dicts(data, "profiles") and isinstance(data.get("current"), str)
            and isinstance(data.get("default"), str)
            and all(isinstance(p, dict) and isinstance(p.get("name"), str) and isinstance(p.get("apps"), list)
                    and _dicts(p, "devices", "bindings") for p in data["profiles"].values()))


# panel/masaüstü/arama penceresi profil değiştirmesin
SHELL = {"plasmashell", "org.kde.plasmashell", "krunner", "org.kde.krunner", "kwin_wayland"}


class Daemon:
    def __init__(self, devices: list, inputs=None):
        self.inputs = inputs
        self.macros = config.load("makro", {"macros": {}, "bindings": {}},
                                  lambda d: _dicts(d, "macros", "bindings"))
        self.devices = {d.id: d for d in devices}
        self.last = config.load("son", {}, lambda d: all(isinstance(v, dict) for v in d.values()))
        self.profiles = config.load("profiller", {"profiles": {}, "current": "", "default": ""}, _valid_profiles)
        self.debounce = 1.0
        self.seen: list[str] = []  # görülen uygulama adları (arayüzde seçim için)
        self.switching = asyncio.Lock()
        self.wanted = ""
        self.locks = {d.id: asyncio.Lock() for d in devices}
        self.commands = {
            "devices.list": self.cmd_list,
            "device.state": self.cmd_state,
            "device.apply": self.cmd_apply,
            "profile.list": self.cmd_profile_list,
            "profile.save": self.cmd_profile_save,
            "profile.delete": self.cmd_profile_delete,
            "profile.activate": self.cmd_profile_activate,
            "profile.current": self.cmd_profile_current,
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
            try:  # elle düzenlenmiş dosyadaki geçersiz atama (ör. sol tık) atlanır
                macro.check_binding(int(code), b, self.macros["macros"])
                if b["type"] == "key":
                    out[int(code)] = {"remap": b["code"]}
                elif b["type"] == "none":
                    out[int(code)] = {"none": True}
                else:
                    out[int(code)] = macro.validate(self.macros["macros"][b["name"]])
            except Exception as e:
                log.warning("atama atlandı (%s): %s", code, e)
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

    async def activate(self, name: str) -> list[str]:
        """Profili uygular; uygulanamayan cihazlar hata listesi olarak döner."""
        profile = self.profiles["profiles"].get(name)
        if not profile:
            raise ValueError("Böyle bir profil yok")
        errors = []
        for id, settings in profile["devices"].items():
            if id in self.devices:
                try:
                    await self.apply(id, settings)
                except Exception as e:
                    errors.append(str(e))
        self.macros["bindings"] = profile["bindings"]
        self.save_macros()
        self.profiles["current"] = name
        config.save("profiller", self.profiles)
        return errors

    async def window_activated(self, app_class: str) -> None:
        if not app_class or app_class in autoswitch.OWN | SHELL:
            return
        if app_class not in self.seen:
            self.seen = [app_class, *self.seen][:30]
        profiles = list(self.profiles["profiles"].values())
        if not any(p["apps"] for p in profiles):
            return
        self.wanted = choose = autoswitch.choose(profiles, app_class, self.profiles["default"])
        await asyncio.sleep(self.debounce)  # hızlı pencere geçişlerinde yalnız sonuncusu
        async with self.switching:
            # beklerken başka pencereye geçildiyse eskisini uygulama
            if choose and choose == self.wanted and choose != self.profiles["current"]:
                for error in await self.activate(choose):
                    log.warning("%s: %s", choose, error)

    async def cmd_profile_list(self, args):
        return {**self.profiles, "seen": self.seen}

    async def cmd_profile_current(self, args):
        return self.profiles["current"]

    async def cmd_profile_activate(self, args):
        async with self.switching:
            return await self.activate(args["name"])

    async def cmd_profile_save(self, args):
        name = args["name"].strip()
        if not name:
            raise ValueError("Profile bir ad verin")
        devices = {}
        for id, dev in self.devices.items():
            if getattr(dev, "onboard", False):
                state = await self.cmd_state({"id": id})
                if state["connected"]:
                    devices[id] = state["settings"]
            elif self.stored(dev):
                devices[id] = self.stored(dev)
        self.profiles["profiles"][name] = {
            "name": name, "apps": [a.strip() for a in args.get("apps", []) if a.strip()],
            "devices": devices, "bindings": dict(self.macros["bindings"])}
        if args.get("default"):
            self.profiles["default"] = name
        elif self.profiles["default"] == name:
            self.profiles["default"] = ""
        self.profiles["current"] = name
        config.save("profiller", self.profiles)

    async def cmd_profile_delete(self, args):
        self.profiles["profiles"].pop(args["name"], None)
        for key in ("current", "default"):
            if self.profiles[key] == args["name"]:
                self.profiles[key] = ""
        config.save("profiller", self.profiles)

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
            if now and (heal := getattr(dev, "heal", None)):
                async with self.locks[id]:
                    try:
                        await heal()
                    except (OSError, ValueError) as e:
                        log.warning("%s denetlenemedi: %s", id, e)

    async def watch(self) -> None:
        seen = {}
        while True:
            try:
                await self.check_hotplug(seen)
                if self.inputs:
                    self.inputs.sync()
            except Exception:
                log.exception("aygıt izleme hatası")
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
    try:
        daemon.load_bindings()
    except Exception:
        log.exception("tuş atamaları yüklenemedi")
    try:
        bus = await autoswitch.serve(daemon.window_activated)
    except Exception as e:  # oturum veri yolu yoksa otomatik geçiş olmadan çalış
        bus = None
        log.warning("otomatik profil geçişi kapalı: %s", e)
    watcher = asyncio.create_task(daemon.watch())
    try:
        await stop.wait()
    finally:
        watcher.cancel()
        daemon.inputs.close()
        if bus:
            bus.disconnect()
        for dev in daemon.devices.values():
            if close := getattr(dev, "close", None):
                await close()
        server.close()
        ipc.socket_path().unlink(missing_ok=True)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    asyncio.run(run())
