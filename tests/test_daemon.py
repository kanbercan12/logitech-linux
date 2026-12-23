import asyncio
from lgk.daemon import Daemon


class Fake:
    id = "mouse"

    def __init__(self):
        self.applied = []

    async def state(self):
        return {"connected": True, "error": None, "caps": {}, "settings": {}}

    async def apply(self, settings):
        self.applied.append(settings)


def test_apply_reaches_device_and_is_remembered(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    dev = Fake()
    d = Daemon([dev])
    asyncio.run(d.handle("device.apply", {"id": "mouse", "settings": {"report_rate": 500}}))
    assert dev.applied == [{"report_rate": 500}]
    assert d.last["mouse"] == {"report_rate": 500}


def test_settings_applied_at_start_and_on_replug(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    dev = Fake()
    dev.onboard = False
    plugged = [True, False, True]
    dev.present = lambda: plugged.pop(0)
    d = Daemon([dev])
    d.last = {"mouse": {"x": 1}}

    async def main():
        seen = {}
        for _ in range(3):
            await d.check_hotplug(seen, settle=0)

    asyncio.run(main())
    assert dev.applied == [{"x": 1}, {"x": 1}]
