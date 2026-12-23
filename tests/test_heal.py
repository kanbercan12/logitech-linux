import asyncio

from lgk.daemon import Daemon


class Dev:
    id, onboard = "audio", False

    def __init__(self, there=True):
        self.there, self.heals = there, 0

    def present(self):
        return self.there

    async def heal(self):
        self.heals += 1


def test_watch_heals_only_present_devices(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    here, gone = Dev(), Dev(False)
    gone.id = "gone"
    asyncio.run(Daemon([here, gone]).check_hotplug({}, settle=0))
    assert (here.heals, gone.heals) == (1, 0)
