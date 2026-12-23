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
