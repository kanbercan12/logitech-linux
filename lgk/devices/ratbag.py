"""ratbagd D-Bus istemcisi."""
from dbus_next import BusType, Variant
from dbus_next.aio import MessageBus

from lgk.devices.mouse import MODES, TYPES

NAME = "org.freedesktop.ratbag1"


class RatbagBackend:
    def __init__(self, product: str = "c08b"):
        self.model, self.bus = f":046d:{product}:", None

    async def _object(self, path):
        if self.bus is None or not self.bus.connected:
            self.bus = await MessageBus(bus_type=BusType.SYSTEM).connect()
        return self.bus.get_proxy_object(NAME, path, await self.bus.introspect(NAME, path))

    async def _props(self, path, kind):
        obj = await self._object(path)
        iface = obj.get_interface("org.freedesktop.DBus.Properties")
        return {k: v.value for k, v in (await iface.call_get_all(f"{NAME}.{kind}")).items()}

    async def _device(self):
        manager = await self._props("/org/freedesktop/ratbag1", "Manager")
        for path in manager["Devices"]:
            device = await self._props(path, "Device")
            if self.model in device["Model"] + ":":
                return path, device
        return None

    async def read(self):
        found = await self._device()
        if not found:
            return None
        profiles = []
        for path in found[1]["Profiles"]:
            p = await self._props(path, "Profile")
            resolutions, buttons, leds = [], [], []
            for x in p["Resolutions"]:
                r = await self._props(x, "Resolution")
                value = r["Resolution"].value
                resolutions.append({
                    "index": r["Index"], "value": value if isinstance(value, int) else value[0],
                    "values": r["Resolutions"], "active": r["IsActive"], "default": r["IsDefault"],
                    "disabled": r["IsDisabled"]})
            for x in p["Buttons"]:
                b = await self._props(x, "Button")
                kind, value = b["Mapping"]
                kind = TYPES[kind] if kind < len(TYPES) else "none"
                value = None if kind == "none" else value.value
                if kind == "macro":
                    value = [list(ev) for ev in value]
                buttons.append({"index": b["Index"], "type": kind, "value": value,
                                "types": b["ActionTypes"]})
            for x in p["Leds"]:
                l = await self._props(x, "Led")
                leds.append({
                    "index": l["Index"], "mode": MODES[l["Mode"]], "modes": [MODES[m] for m in l["Modes"]],
                    "color": list(l["Color"]), "brightness": l["Brightness"],
                    "duration": l["EffectDuration"]})
            profiles.append({
                "index": p["Index"], "path": path, "active": p["IsActive"],
                "report_rate": p["ReportRate"], "report_rates": p["ReportRates"],
                "resolutions": resolutions, "buttons": buttons, "leds": leds})
        return profiles

    async def write(self, index: int, ops: list) -> None:
        path, device = await self._device()
        profile_path = device["Profiles"][index]
        p = await self._props(profile_path, "Profile")

        async def put(obj_path, kind, prop, signature, value):
            obj = await self._object(obj_path)
            iface = obj.get_interface("org.freedesktop.DBus.Properties")
            await iface.call_set(f"{NAME}.{kind}", prop, Variant(signature, value))

        for op in ops:
            if op[0] == "activate":
                obj = await self._object(profile_path)
                await obj.get_interface(f"{NAME}.Profile").call_set_active()
            elif op[0] == "report_rate":
                await put(profile_path, "Profile", "ReportRate", "u", op[1])
            elif op[0] == "resolution":
                _, i, prop, value = op
                if prop == "value":
                    await put(p["Resolutions"][i], "Resolution", "Resolution", "v", Variant("u", value))
                else:
                    await put(p["Resolutions"][i], "Resolution", "IsDisabled", "b", value)
            elif op[0] in ("set_default", "set_active"):
                obj = await self._object(p["Resolutions"][op[1]])
                iface = obj.get_interface(f"{NAME}.Resolution")
                await (iface.call_set_default() if op[0] == "set_default" else iface.call_set_active())
            elif op[0] == "button":
                _, i, kind, value = op
                inner = (Variant("a(uu)", [list(ev) for ev in value]) if kind == "macro"
                         else Variant("u", 0 if kind == "none" else value))
                await put(p["Buttons"][i], "Button", "Mapping", "(uv)", [TYPES.index(kind), inner])
            elif op[0] == "led":
                _, i, prop, value = op
                name, signature = {"mode": ("Mode", "u"), "color": ("Color", "(uuu)"),
                                   "brightness": ("Brightness", "u"),
                                   "duration": ("EffectDuration", "u")}[prop]
                if prop == "mode":
                    value = MODES.index(value)
                await put(p["Leds"][i], "Led", name, signature, value)
        manager = await self._object(path)
        await manager.get_interface(f"{NAME}.Device").call_commit()
