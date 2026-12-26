import asyncio
from lgk.autoswitch import choose
from lgk.daemon import Daemon

PROFILES = [{"name": "oyun", "apps": ["CS2"]}, {"name": "iş", "apps": []}]


class Dev:
    def __init__(self, id, broken=False):
        self.id, self.broken, self.applied, self.onboard = id, broken, [], False

    async def state(self):
        return {"connected": True, "error": None, "caps": {}, "settings": {}}

    async def apply(self, settings):
        if self.broken:
            raise ValueError("bağlı değil")
        self.applied.append(settings)


def daemon(tmp_path, monkeypatch, *devices):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    d = Daemon(list(devices))
    d.profiles["profiles"]["oyun"] = {"name": "oyun", "apps": ["cs2"], "bindings": {},
                                      "devices": {"mouse": {"a": 1}, "keyboard": {"b": 2}, "audio": {"c": 3}}}
    return d


def test_choose_match():
    assert choose(PROFILES, "cs2", "iş") == "oyun"


def test_choose_fallback():
    assert choose(PROFILES, "firefox", "iş") == "iş"


def test_same_profile_not_reapplied(tmp_path, monkeypatch):
    mouse = Dev("mouse")
    d = daemon(tmp_path, monkeypatch, mouse)

    async def main():
        await d.window_activated("cs2")
        await d.window_activated("cs2")

    asyncio.run(main())
    assert mouse.applied == [{"a": 1}]


def test_missing_device_skipped(tmp_path, monkeypatch):
    mouse, kb, audio = Dev("mouse"), Dev("keyboard", broken=True), Dev("audio")
    d = daemon(tmp_path, monkeypatch, mouse, kb, audio)
    errors = asyncio.run(d.handle("profile.activate", {"name": "oyun"}))
    assert mouse.applied and audio.applied and len(errors) == 1


def test_own_window_ignored(tmp_path, monkeypatch):
    mouse = Dev("mouse")
    d = daemon(tmp_path, monkeypatch, mouse)
    d.profiles["default"] = "oyun"
    asyncio.run(d.window_activated("logitech-kontrol"))
    assert mouse.applied == []


def test_save_captures_current_settings(tmp_path, monkeypatch):
    d = daemon(tmp_path, monkeypatch, Dev("keyboard"))

    async def main():
        await d.handle("device.apply", {"id": "keyboard", "settings": {"mode": "static"}})
        await d.handle("profile.save", {"name": "yeni", "apps": ["x"], "default": True})
        return await d.handle("profile.list", {})

    data = asyncio.run(main())
    assert data["profiles"]["yeni"]["devices"] == {"keyboard": {"mode": "static"}}
    assert data["default"] == "yeni"


def test_old_settings_move_to_model_ids(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    old = Daemon([])
    old.profiles["profiles"]["oyun"] = {"name": "oyun", "apps": [], "bindings": {},
                                        "devices": {"mouse": {"a": 1}, "audio": {"c": 3}}}
    from lgk import config
    config.save("profiller", old.profiles)
    config.save("son", {"keyboard": {"b": 2}})
    d = Daemon([])
    assert d.profiles["profiles"]["oyun"]["devices"] == {"mouse:c08b": {"a": 1}, "audio:0a9c": {"c": 3}}
    assert d.last == {"keyboard:c33c": {"b": 2}}
