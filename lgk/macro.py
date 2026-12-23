"""Makro oynatma, tuş yakalama (evdev) ve gönderme (uinput)."""
import asyncio
import logging
import time

import evdev
from evdev import ecodes

log = logging.getLogger("lgk")
REPEATS = ("once", "hold", "toggle")
MIN_CYCLE = 0.01
DEVICES = ((0x046d, 0xc33c), (0x046d, 0xc08b))  # G512, G502
VIRTUAL = (0x1209, 0x0001)  # kendi sanal aygıtlarımız
MAX_RECORD = 500


class UInput(evdev.UInput):
    def _find_device(self, fd):
        # Sanal aygıtın düğümü okunamıyor; evdev onu ararken servisi ~2 sn dondurur.
        return None


def validate(macro: dict) -> dict:
    if not str(macro.get("name", "")).strip():
        raise ValueError("Makroya bir ad verin")
    if macro.get("repeat") not in REPEATS:
        raise ValueError("Geçersiz tekrar türü")
    steps = macro.get("steps")
    if not steps:
        raise ValueError("Makroda adım yok")
    for s in steps:
        if s.get("code") not in ecodes.keys or not 0 <= s.get("delay_ms", -1) <= 60000:
            raise ValueError("Geçersiz makro adımı (gecikme 0-60000 ms)")
    return macro


def check_binding(code: int, binding: dict, macros: dict) -> None:
    if code == ecodes.BTN_LEFT:
        raise ValueError("Sol tık başka işe atanamaz")
    kind = binding.get("type")
    if kind == "macro" and binding.get("name") not in macros:
        raise ValueError("Böyle bir makro yok")
    if kind == "key" and binding.get("code") not in ecodes.keys:
        raise ValueError("Geçersiz tuş")
    if kind not in ("macro", "key", "none"):
        raise ValueError("Geçersiz atama")


class Player:
    def __init__(self, emit):
        self.emit = emit
        self.tasks: dict[str, asyncio.Task] = {}

    def running(self, name: str) -> bool:
        task = self.tasks.get(name)
        return bool(task) and not task.done()

    def press(self, macro: dict) -> None:
        name = macro["name"]
        if self.running(name):
            if macro["repeat"] == "toggle":
                self.tasks[name].cancel()
            return
        self.tasks[name] = asyncio.create_task(self._play(macro))

    def release(self, macro: dict) -> None:
        if macro["repeat"] == "hold" and self.running(macro["name"]):
            self.tasks[macro["name"]].cancel()

    def stop(self, name: str) -> None:
        if self.running(name):
            self.tasks[name].cancel()

    def stop_all(self) -> None:
        for task in self.tasks.values():
            task.cancel()

    async def wait(self) -> None:
        await asyncio.gather(*self.tasks.values(), return_exceptions=True)

    async def _play(self, macro):
        held = set()
        try:
            while True:
                start = time.monotonic()
                for step in macro["steps"]:
                    (held.add if step["down"] else held.discard)(step["code"])
                    self.emit(step["code"], step["down"])
                    if step["delay_ms"]:
                        await asyncio.sleep(step["delay_ms"] / 1000)
                if macro["repeat"] == "once":
                    return
                await asyncio.sleep(max(0, MIN_CYCLE - (time.monotonic() - start)))
        finally:
            for code in held:  # iptalde basılı tuş kalmasın
                self.emit(code, False)


class Grabber:
    """bindings: {tuş kodu: {"remap": kod} | {"none": True} | makro sözlüğü}"""

    def __init__(self, bindings: dict, player: Player):
        self.bindings, self.player = bindings, player
        self.held: dict[tuple, dict] = {}  # (aygıt, kod) -> basarken geçerli atama

    def handle(self, code: int, value: int, source=None) -> bool:
        # bırakma, basarken geçerli olan atamayla yapılır (arada atama değişebilir)
        key = (source, code)
        target = self.held.get(key) if value != 1 else self.bindings.get(code)
        if target is None:
            return False
        if value == 2:
            return True
        down = value == 1
        if down:
            self.held[key] = target
        else:
            del self.held[key]
        if "remap" in target:
            self.player.emit(target["remap"], down)
        elif "steps" in target:
            if down:
                self.player.press(target)
            else:
                self.player.release(target)
        return True

    def release_source(self, source, keep=()) -> None:
        """Aygıt bırakılınca/çıkarılınca tetikleri serbest bırakır."""
        for key in [k for k in self.held if k[0] == source and k[1] not in keep]:
            target = self.held.pop(key)
            if "remap" in target:
                self.player.emit(target["remap"], False)
            elif "steps" in target:
                self.player.stop(target["name"])  # aç/kapa makrosu da durur: kapatacak tuş kalmadı


class InputManager:
    """Logitech giriş aygıtlarını açar; atama varsa yakalar, gerisini aynen iletir."""

    def __init__(self, ids=DEVICES):
        self.ids = ids
        self.out = None
        self.player = Player(self._emit)
        self.grabber = Grabber({}, self.player)
        self.open: dict[str, dict] = {}  # yol -> {dev, ui, task}
        self.recording = None
        self.closed = False

    def _output(self):
        if self.out is None:
            keys = list(range(1, 248)) + list(range(ecodes.BTN_LEFT, ecodes.BTN_TASK + 1))
            self.out = UInput({ecodes.EV_KEY: keys}, name="Logitech Kontrol makro",
                              vendor=VIRTUAL[0], product=VIRTUAL[1])
        return self.out

    def _emit(self, code, down):
        if self.closed:  # kapanışta iptal edilen makrolar yeni aygıt açmasın
            return
        out = self._output()
        out.write(ecodes.EV_KEY, code, int(down))
        out.syn()

    def set_bindings(self, bindings: dict) -> None:
        self.player.stop_all()
        self.grabber.bindings = bindings
        self.sync()

    def _wanted(self, dev) -> bool:
        keys = set(dev.capabilities().get(ecodes.EV_KEY, []))
        return bool(keys & set(self.grabber.bindings))

    def sync(self) -> None:
        """Takılan/çıkan aygıtları ve gereken yakalamaları günceller."""
        needed = bool(self.grabber.bindings) or self.recording is not None
        paths = set(evdev.list_devices()) if needed else set()
        for path, entry in list(self.open.items()):
            if path not in paths or entry["task"].done():
                self._close(path)
        for path in paths:
            try:
                entry = self.open.get(path)
                if entry is None:
                    dev = evdev.InputDevice(path)
                    if (dev.info.vendor, dev.info.product) not in self.ids:
                        dev.close()
                        continue
                    entry = self.open[path] = {"path": path, "dev": dev, "ui": None, "task": None, "down": set()}
                    entry["task"] = asyncio.get_running_loop().create_task(self._read(path, entry))
                wanted = self._wanted(entry["dev"])
                if wanted and entry["ui"] is None:
                    self._grab(entry)
                elif not wanted and entry["ui"] is not None:
                    self._ungrab(entry)
            except Exception as e:  # UInputError OSError değildir
                log.warning("%s açılamadı: %s", path, e)

    def _grab(self, entry):
        dev = entry["dev"]
        self._output()  # yakalamadan önce hazır olsun
        if dev.active_keys():  # basılı tuş varken yakalarsak takılı kalır; sonraki turda dene
            return
        caps = {k: v for k, v in dev.capabilities().items() if k not in (ecodes.EV_SYN, ecodes.EV_FF)}
        ui = UInput(caps, name=f"Logitech Kontrol: {dev.name}"[:79], vendor=VIRTUAL[0], product=VIRTUAL[1])
        try:
            dev.grab()
            if dev.active_keys():  # tam yakalarken basıldıysa bırakması bize gelirdi: vazgeç
                dev.ungrab()
                ui.close()
                return
        except OSError:
            ui.close()
            raise
        entry["ui"] = ui

    def _ungrab(self, entry):
        ui, entry["ui"] = entry["ui"], None
        entry["down"].clear()
        if ui is None:
            return
        try:
            entry["dev"].ungrab()
        except OSError:
            pass
        ui.close()  # çekirdek sanal aygıtta basılı kalan tuşları bırakır
        self.grabber.release_source(entry["path"])

    def _close(self, path):
        entry = self.open.pop(path, None)
        if entry:
            entry["task"].cancel()
            self._ungrab(entry)
            try:
                entry["dev"].close()
            except OSError:
                pass

    async def _read(self, path, entry):
        try:
            async for ev in entry["dev"].async_read_loop():
                if ev.type == ecodes.EV_SYN and ev.code == ecodes.SYN_DROPPED:
                    self._resync(entry)
                    continue
                if ev.type == ecodes.EV_KEY:
                    self._record(ev.code, ev.value)
                    if entry["ui"] is not None:
                        if self.grabber.handle(ev.code, ev.value, path):
                            continue
                        (entry["down"].add if ev.value else entry["down"].discard)(ev.code)
                if entry["ui"] is not None:
                    entry["ui"].write_event(ev)
        except OSError:  # aygıt çıkarıldı
            pass
        except Exception:
            log.exception("%s okunurken hata; aygıt bırakılıyor", path)
        finally:  # okuyan kalmayan aygıt asla yakalı bırakılmaz
            if self.open.get(path) is entry:
                self._close(path)

    def _resync(self, entry):
        """Çekirdek olay düşürdüyse bırakılmış sayılan tuşları serbest bırakır."""
        if entry["ui"] is None:
            return
        active = set(entry["dev"].active_keys())
        for code in entry["down"] - active:
            entry["ui"].write(ecodes.EV_KEY, code, 0)
        entry["ui"].syn()
        entry["down"] &= active
        self.grabber.release_source(entry["path"], keep=active)

    def record_start(self) -> None:
        self.recording = []
        self.sync()

    def _record(self, code, value):
        if (self.recording is None or value == 2 or code == ecodes.BTN_LEFT
                or len(self.recording) >= MAX_RECORD):
            return
        now = time.monotonic()
        if self.recording:
            self.recording[-1][1]["delay_ms"] = min(60000, round((now - self.recording[-1][0]) * 1000))
        self.recording.append((now, {"code": code, "down": value == 1, "delay_ms": 0}))

    def record_stop(self) -> list:
        steps = [s for _, s in self.recording or []]
        self.recording = None
        self.sync()
        # kayıt başlarken basılı olup yalnız bırakılması görülen tuşları at
        down, out = set(), []
        for s in steps:
            if s["down"]:
                down.add(s["code"])
            elif s["code"] not in down:
                continue
            out.append(s)
        return out

    def close(self) -> None:
        self.player.stop_all()
        self.closed = True
        for path in list(self.open):
            self._close(path)
        if self.out:
            self.out.close()
            self.out = None
