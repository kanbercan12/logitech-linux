"""Öne gelen uygulamaya göre profil: KWin betiği D-Bus ile bildirir."""
from dbus_next.aio import MessageBus
from dbus_next.service import ServiceInterface, method

OWN = {"logitech-kontrol", "python", "python3"}


def choose(profiles: list[dict], app_class: str, fallback: str) -> str:
    wanted = app_class.casefold()
    for p in profiles:
        if wanted in (a.casefold() for a in p["apps"]):
            return p["name"]
    return fallback


class _Service(ServiceInterface):
    def __init__(self, on_window):
        super().__init__("org.lgk.Daemon")
        self.on_window = on_window

    @method()
    async def WindowActivated(self, app_class: "s"):
        await self.on_window(app_class)


async def serve(on_window) -> MessageBus:
    bus = await MessageBus().connect()
    bus.export("/org/lgk", _Service(on_window))
    await bus.request_name("org.lgk.Daemon")
    return bus
