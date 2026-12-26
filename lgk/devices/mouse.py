"""Fare: ayarlar farenin kendi hafızasına ratbagd ile yazılır."""
MODES = ["off", "on", "cycle", "breathing"]
TYPES = ["none", "button", "special", "key", "macro"]


class Mouse:
    kind = "mouse"
    onboard = True  # ayarlar cihazda saklanır, takılınca yeniden yazmak gerekmez

    def __init__(self, backend, id="mouse", product="c08b", name="Logitech G502 HERO"):
        self.backend, self.id, self.product, self.name = backend, id, product, name
        self.online = None  # tarayıcı doldurur

    def present(self) -> bool:
        return self.online is not False

    async def _read(self):
        try:
            return await self.backend.read()
        except Exception as e:
            raise ValueError(f"Fare servisine (ratbagd) ulaşılamıyor: {e}") from None

    async def state(self) -> dict:
        out = {"connected": False, "error": None, "caps": {}, "settings": {}}
        try:
            profiles = await self._read()
        except ValueError as e:
            out["error"] = str(e)
            return out
        if not profiles:
            if self.online:
                out["error"] = ("Bu farede ayar desteği yok (libratbag tanımıyor). "
                                "Makro atamaları yine çalışır.")
            return out
        active = next((p for p in profiles if p["active"]), profiles[0])
        out["connected"] = True
        out["caps"] = {
            "profiles": len(profiles),
            "report_rates": active["report_rates"],
            "dpi_values": active["resolutions"][0]["values"] if active["resolutions"] else [],
            "model": self.product,
            "buttons": [{"index": b["index"], "types": b["types"]} for b in active["buttons"]],
            "leds": [{"index": l["index"], "modes": l["modes"]} for l in active["leds"]],
        }
        out["settings"] = self._settings(active)
        out["profiles"] = [self._settings(p) for p in profiles]
        return out

    @staticmethod
    def _settings(p: dict) -> dict:
        res = p["resolutions"]
        out = {
            "profile": p["index"],
            "report_rate": p["report_rate"],
            "dpi": [{"value": r["value"], "enabled": not r["disabled"]} for r in res],
            "buttons": {str(b["index"]): {"type": b["type"], "value": b["value"]} for b in p["buttons"]},
            "leds": {str(l["index"]): {k: l[k] for k in ("mode", "color", "brightness", "duration")}
                     for l in p["leds"]},
        }
        # kapalı görünen etkin/varsayılan kademe kaydedilmez, yoksa profil uygulanamaz
        for key, flag in (("active_dpi", "active"), ("default_dpi", "default")):
            index = next((r["index"] for r in res if r[flag] and not r["disabled"]), None)
            if index is not None:
                out[key] = index
        return out

    async def apply(self, settings: dict) -> None:
        profiles = await self._read()
        if not profiles:
            raise ValueError("Fare bağlı değil")
        wanted = settings.get("profile")
        if wanted is None:
            target = next((p for p in profiles if p["active"]), profiles[0])
        else:
            target = next((p for p in profiles if p["index"] == wanted), None)
            if target is None:
                raise ValueError("Böyle bir fare profili yok")
        ops = [] if target["active"] else [("activate",)]
        ops += self._dpi_ops(target, settings)
        rate = settings.get("report_rate")
        if rate is not None and rate != target["report_rate"]:
            if rate not in target["report_rates"]:
                raise ValueError(f"Desteklenmeyen tepki hızı: {rate}")
            ops.append(("report_rate", rate))
        ops += self._button_ops(target, settings.get("buttons") or {})
        ops += self._led_ops(target, settings.get("leds") or {})
        if ops:
            await self.backend.write(target["index"], ops)

    @staticmethod
    def _dpi_ops(p: dict, s: dict) -> list:
        res = p["resolutions"]
        wanted = s.get("dpi") or []
        if len(wanted) > len(res):
            raise ValueError("Fazla DPI kademesi")
        ops, enabled = [], [not r["disabled"] for r in res]
        for i, new in enumerate(wanted):
            if new["value"] != res[i]["value"]:
                if new["value"] not in res[i]["values"]:
                    raise ValueError(f"Desteklenmeyen DPI: {new['value']}")
                ops.append(("resolution", i, "value", new["value"]))
            if new["enabled"] != enabled[i]:
                ops.append(("resolution", i, "disabled", not new["enabled"]))
                enabled[i] = new["enabled"]
        for key, flag, op in (("default_dpi", "default", "set_default"), ("active_dpi", "active", "set_active")):
            current = next((r["index"] for r in res if r[flag]), None)
            index = s.get(key, current)
            if index is None:
                continue
            if not 0 <= index < len(res):
                raise ValueError("Böyle bir DPI kademesi yok")
            newly_disabled = not enabled[index] and not res[index]["disabled"]
            explicit = key in s and index != current
            if newly_disabled or (explicit and not enabled[index]):
                raise ValueError("Kullanılan ya da varsayılan DPI kademesi kapatılamaz")
            if explicit:
                ops.append((op, index))
        return ops

    @staticmethod
    def _button_ops(p: dict, wanted: dict) -> list:
        final = {b["index"]: (b["type"], b["value"]) for b in p["buttons"]}
        types = {b["index"]: b["types"] for b in p["buttons"]}
        ops = []
        for key, new in wanted.items():
            i = int(key)
            if i not in final:
                raise ValueError("Böyle bir fare tuşu yok")
            pair = (new["type"], new["value"])
            if pair == final[i]:
                continue
            if new["type"] not in TYPES or TYPES.index(new["type"]) not in types[i]:
                raise ValueError("Bu tuş bu işlevi desteklemiyor")
            final[i] = pair
            ops.append(("button", i, new["type"], new["value"]))
        if ops and ("button", 1) not in final.values():
            raise ValueError("En az bir tuş sol tık olarak kalmalı")
        return ops

    @staticmethod
    def _led_ops(p: dict, wanted: dict) -> list:
        leds = {l["index"]: l for l in p["leds"]}
        ops = []
        for key, new in wanted.items():
            led = leds.get(int(key))
            if led is None:
                raise ValueError("Böyle bir fare ışığı yok")
            if "mode" in new and new["mode"] not in led["modes"]:
                raise ValueError("Desteklenmeyen ışık efekti")
            for prop in ("mode", "color", "brightness", "duration"):
                if prop in new and new[prop] != led[prop]:
                    ops.append(("led", led["index"], prop, new[prop]))
        return ops
