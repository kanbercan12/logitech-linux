# Logitech Kontrol Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** G502 HERO SE, G512 RGB ve G432'yi tek bir Türkçe arayüzden yöneten Linux uygulaması.

**Architecture:** PySide6 arayüz, bir asyncio kullanıcı servisine unix soketinden JSON satırlarıyla bağlanır. Servis donanımla yalnızca cihaz modülleri üzerinden konuşur: fare için ratbagd (D-Bus), klavye ışığı için `openrgb` komutu, ses için PipeWire, makro için evdev/uinput.

**Tech Stack:** Python 3.14, PySide6 6.12, python-dbus-next, python-evdev 2.0, libratbag 0.18, openrgb 1.1, PipeWire 1.6, noise-suppression-for-voice, pytest.

**Spec:** `docs/superpowers/specs/2026-12-24-logitech-kontrol-design.md`

## Global Constraints
- Proje kökü `~/logitech-kontrol`, paket adı `lgk`; pip ya da AUR yok, yalnızca pacman depoları.
- Cihazlar: `046d:c08b` (fare), `046d:c33c` (klavye), `046d:0a9c` (kulaklık).
- Arayüzdeki bütün metinler Türkçe.
- Ayarlar `~/.config/logitech-kontrol/` altında JSON; soket `$XDG_RUNTIME_DIR/logitech-kontrol.sock`, izin 0600.
- Desteklenmeyen özellik arayüzde gösterilmez.
- Testler gerçek donanıma dokunmaz (sahte arka uç); donanım denemesi ayrı adımdır.
- Commit mesajlarının sonu: `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`

## Review Focus
1. Cihaz çekilip takılınca: servis çökmez, cihaz listeden düşer, takılınca ayarları yeniden uygulanır. (Görev 2)
2. Servis makro çalışırken ya da tuş yakalarken durursa: basılı tuş kalmaz, klavye normale döner. (Görev 5)
3. Bozuk ya da elle düzenlenmiş JSON: dosya `.bozuk` adıyla saklanır, varsayılanla açılır. (Görev 1)
4. Farenin sol tıkı başka işe atanmak istenirse ve sol tık kalmıyorsa: reddedilir. (Görev 2)
5. Arka uç yok ya da kapalı (ratbagd, openrgb): yalnızca o cihazın sekmesi açıklamalı hata gösterir. (Görev 2, 3)

## Dosyalar
| Dosya | Sorumluluk |
|---|---|
| `lgk/config.py` | ayar ve profil JSON'u |
| `lgk/ipc.py` | soket sunucusu ve istemcisi |
| `lgk/daemon.py` | servis, istek yönlendirme, profil uygulama |
| `lgk/devices/{mouse,keyboard,audio}.py` | cihaz modülleri |
| `lgk/macro.py` | makro kayıt, oynatma, tuş yakalama |
| `lgk/autoswitch.py`, `kwin/main.js` | aktif pencereye göre profil |
| `lgk/gui/{app,mouse_tab,keyboard_tab,audio_tab,macro_tab,profile_tab}.py` | arayüz |
| `install.sh`, `uninstall.sh`, `system/*` | kurulum |

## Ortak arayüz
Her cihaz modülü şunları sağlar; `daemon` ve arayüz yalnızca bunu bilir:

```python
class Device(Protocol):
    id: str                      # "mouse" | "keyboard" | "audio"
    async def state(self) -> dict        # {"connected": bool, "error": str | None, "caps": {...}, "settings": {...}}
    async def apply(self, settings: dict) -> None   # kısmi ayar; geçersizde ValueError(Türkçe mesaj)
```

İstek: `{"cmd": str, "args": dict}`. Yanıt: `{"ok": true, "data": ...}` ya da `{"ok": false, "error": str}`.

---

### Task 1: İskelet, ayarlar, servis, kurulum

**Files:** Create `lgk/__init__.py`, `lgk/config.py`, `lgk/ipc.py`, `lgk/daemon.py`, `lgk/gui/app.py`, `install.sh`, `uninstall.sh`, `system/70-logitech-kontrol.rules`, `system/lgk.service`, `system/logitech-kontrol.desktop`, `.gitignore`; Test `tests/test_config.py`, `tests/test_ipc.py`

**Interfaces — Produces:**
- `config.load(name: str, default: dict) -> dict`, `config.save(name: str, data: dict) -> None` (atomik; kök `XDG_CONFIG_HOME`)
- `ipc.serve(path: Path, handler: Callable[[str, dict], Awaitable[Any]]) -> asyncio.Server`
- `ipc.request(path: Path, cmd: str, args: dict | None = None) -> Any` (senkron; hata yanıtında `ipc.IpcError`)
- `daemon.Daemon(devices: list[Device])`, `async handle(cmd, args)`; komutlar `devices.list`, `device.state{id}`, `device.apply{id,settings}`

- [ ] **Step 1:** `git init`, yalnızca bu depo için kullanıcı kimliğini ayarla.
- [ ] **Step 2:** Başarısız testleri yaz:
  - `test_roundtrip`: `save("a",{"x":1}); assert load("a",{}) == {"x":1}`
  - `test_corrupt_file_is_kept`: `a.json` içine `{` yaz; `assert load("a",{"x":0}) == {"x":0}` ve `a.json.bozuk` var.
  - `test_ipc_error`: handler `ValueError("olmaz")` atar; `request` `IpcError("olmaz")` verir.
  - `test_socket_mode`: soket izni `0o600`.
- [ ] **Step 3:** `python -m pytest -q` → FAIL.
- [ ] **Step 4:** Modülleri yaz. Arayüz bu aşamada: sol listede cihazlar, sağda boş sekmeler, tepsi simgesi, servis kapalıysa uyarı.
- [ ] **Step 5:** Kurulum dosyaları. `install.sh` ayrıcalıklı işleri `pkexec` ile tek seferde yapar: `pacman -S --needed libratbag openrgb pyside6 python-evdev python-dbus-next python-pytest noise-suppression-for-voice`, udev kuralı, `/etc/modules-load.d/uinput.conf`, `ratbagd` servisini etkinleştirme. Kural dosyası:
  ```
  SUBSYSTEM=="hidraw", ATTRS{idVendor}=="046d", TAG+="uaccess"
  SUBSYSTEM=="input", KERNEL=="event*", ATTRS{idVendor}=="046d", TAG+="uaccess"
  KERNEL=="uinput", TAG+="uaccess", OPTIONS+="static_node=uinput"
  ```
  Kullanıcı tarafı: `systemctl --user enable --now lgk.service`, menü kısayolu, oturum açılışında tepside başlatma. `uninstall.sh` hepsini geri alır (paketleri bırakır).
- [ ] **Step 6:** `install.sh` çalıştır (kullanıcı parola penceresini onaylar). `python -m pytest -q` → PASS; `systemctl --user is-active lgk` → `active`.
- [ ] **Step 7:** Commit `iskelet ve kurulum`.

### Task 2: Fare

**Files:** Create `lgk/devices/mouse.py`, `lgk/gui/mouse_tab.py`; Modify `lgk/daemon.py`, `lgk/gui/app.py`; Test `tests/test_mouse.py`

**Interfaces — Consumes:** `Device`, `Daemon`. **Produces:** `Mouse(backend: RatbagBackend)`; `settings`:
```
{"profile": int, "report_rate": int,
 "dpi": [{"value": int, "enabled": bool}], "active_dpi": int, "default_dpi": int,
 "buttons": {"<index>": {"type": "none"|"button"|"special"|"key"|"macro", "value": ...}},
 "leds": {"<index>": {"mode": "off"|"on"|"cycle"|"breathing", "color": [r,g,b], "brightness": 0-255, "duration": ms}}}
```

- [ ] **Step 1:** `busctl introspect org.freedesktop.ratbag1 ...` ve `ratbagctl list` / `ratbagctl <ad> info` ile G502'nin açtığı gerçek özellikleri `docs/donanim.md`'ye yaz; sahte arka ucu bu çıktıya göre kur.
- [ ] **Step 2:** Testler:
  - `test_dpi_apply_commits_once`: iki DPI değişikliği → `fake.commits == 1`
  - `test_unsupported_dpi_rejected`: listede olmayan değer → `ValueError`, `commits == 0`
  - `test_last_left_click_protected`: sol tık veren tek tuşu `none` yapmak → `ValueError`
  - `test_disconnected`: cihaz yokken `state()["connected"] is False`, istisna yok
  - `test_backend_down`: ratbagd yokken `state()["error"]` dolu
- [ ] **Step 3:** Testler FAIL → `RatbagBackend` (dbus-next, sistem veri yolu) ve `Mouse` → PASS.
- [ ] **Step 4:** Servis: cihaz takılıp çıkarılınca yenile, takılınca son ayarları uygula.
- [ ] **Step 5:** Fare sekmesi: yalnızca `caps` içindekiler gösterilir.
- [ ] **Step 6:** Gerçek cihazda her ayarı dene, sonucu `docs/donanim.md`'ye işle. Commit `fare desteği`.

### Task 3: Klavye ışığı

**Files:** Create `lgk/devices/keyboard.py`, `lgk/gui/keyboard_tab.py`; Modify `lgk/daemon.py`, `lgk/gui/app.py`; Test `tests/test_keyboard.py`

**Interfaces — Produces:** `Keyboard(run: Callable[[list[str]], Awaitable[str]])`; `settings`: `{"mode": str, "color": [r,g,b], "brightness": 0-100, "speed": 0-100, "keys": {"<tuş adı>": [r,g,b]}}`; `parse_list(output: str) -> dict` (`modes`, `leds`).

- [ ] **Step 1:** `openrgb --noautoconnect -l` çıktısını `tests/data/openrgb_list.txt` olarak kaydet.
- [ ] **Step 2:** Testler: `test_parse_list` (kayıttaki mod ve tuş adları), `test_static_args` (`mode=static`, kırmızı → `--mode static --color FF0000`), `test_per_key` (tek tuş boyanınca diğerleri taban renginde, LED sırasıyla), `test_bad_mode` → `ValueError`, `test_openrgb_missing` → `error` dolu.
- [ ] **Step 3:** FAIL → yaz → PASS.
- [ ] **Step 4:** Sekme: mod, renk, parlaklık, hız; klavye yerleşimi üzerinde tıklayarak boyama.
- [ ] **Step 5:** Gerçek cihazda dene (açmayan modları `docs/donanim.md`'ye yaz). Commit `klavye ışığı`.

### Task 4: Kulaklık

**Files:** Create `lgk/devices/audio.py`, `lgk/gui/audio_tab.py`; Modify `lgk/daemon.py`, `lgk/gui/app.py`; Test `tests/test_audio.py`

**Interfaces — Produces:** `Audio(run, spawn)`; `settings`: `{"volume": 0-100, "muted": bool, "mic_volume": 0-100, "mic_muted": bool, "eq": [10 × -12..12 dB], "eq_on": bool, "surround": bool, "denoise": bool}`; `find_nodes(pw_dump: list) -> tuple[str|None, str|None]`; `filter_config(settings, sink: str) -> str`.

- [ ] **Step 1:** Testler: `test_find_g432` (kayıtlı `pw-dump` içinden `046d`/`0a9c` çıkış ve giriş), `test_eq_config` (10 adet `bq_peaking`, 31 Hz–16 kHz, verilen kazançlar, hedef = G432), `test_surround_uses_sofa` (`/usr/share/libmysofa/default.sofa`, 8 kanal giriş), `test_gain_out_of_range` → `ValueError`.
- [ ] **Step 2:** FAIL → yaz → PASS. Seviye için `wpctl`; EQ, 7.1 ve gürültü engelleme (`librnnoise_ladspa`) ayrı `pipewire -c` süreci olarak; özellik kapanınca ya da servis durunca süreç sonlandırılır ve önceki varsayılan aygıt geri gelir.
- [ ] **Step 3:** Sekme. Gerçek cihazda dinleyerek dene. Commit `kulaklık`.

### Task 5: Makrolar ve tuş atama

**Files:** Create `lgk/macro.py`, `lgk/gui/macro_tab.py`; Modify `lgk/daemon.py`, `lgk/gui/app.py`; Test `tests/test_macro.py`

**Interfaces — Produces:**
- Makro: `{"name": str, "repeat": "once"|"hold"|"toggle", "steps": [{"code": int, "down": bool, "delay_ms": int}]}`
- `Player(emit: Callable[[int, bool], None])`: `async press(macro)`, `release(macro)`, `stop_all()`
- `Grabber(bindings: dict[int, dict], player: Player)`: `handle(code: int, value: int) -> bool` (True = tuş yutuldu)
- Komutlar: `macro.list`, `macro.save`, `macro.delete`, `macro.record_start`, `macro.record_stop`

- [ ] **Step 1:** Testler: `test_once` (sıra ve gecikme), `test_hold_stops_on_release`, `test_toggle`, `test_stop_all_releases_keys` (basılı kalan her kod için `down=False`), `test_unbound_passes_through` (`handle` → False), `test_zero_delay_hold_yields` (gecikmesiz tekrar döngüsü servisi kilitlemez, en az 10 ms bekler).
- [ ] **Step 2:** FAIL → yaz → PASS. Yakalama yalnızca atama varken açılır; yakalanan cihazın diğer olayları uinput'a aynen iletilir; SIGTERM'de `stop_all` ve `ungrab`.
- [ ] **Step 3:** Sekme: kaydet, düzenle, klavye ve fare tuşuna ata.
- [ ] **Step 4:** Gerçek cihazda dene; makro çalışırken `systemctl --user stop lgk` → tuş takılı kalmıyor. Commit `makrolar`.

### Task 6: Profiller ve otomatik geçiş

**Files:** Create `lgk/autoswitch.py`, `kwin/main.js`, `kwin/metadata.json`, `lgk/gui/profile_tab.py`; Modify `lgk/daemon.py`, `lgk/gui/app.py`, `install.sh`, `uninstall.sh`; Test `tests/test_profiles.py`

**Interfaces — Produces:**
- Profil: `{"name": str, "devices": {"mouse": {...}, "keyboard": {...}, "audio": {...}}, "bindings": {...}, "apps": [str]}`
- `choose(profiles: list[dict], app_class: str, fallback: str) -> str`
- D-Bus: `org.lgk.Daemon`, `/org/lgk`, `WindowActivated(s)`
- Komutlar: `profile.list`, `profile.save`, `profile.delete`, `profile.activate{name}`, `profile.current`

- [ ] **Step 1:** Testler: `test_choose_match` (büyük/küçük harf duyarsız), `test_choose_fallback`, `test_same_profile_not_reapplied`, `test_missing_device_skipped` (klavye yokken fare ve ses yine uygulanır), `test_own_window_ignored` (uygulamanın kendi penceresi profil değiştirmez).
- [ ] **Step 2:** FAIL → yaz → PASS. KWin betiği `workspace.windowActivated` içinde `callDBus` ile `resourceClass` gönderir.
- [ ] **Step 3:** Sekme ve tepsi menüsünden profil seçimi.
- [ ] **Step 4:** İki uygulama arasında geçerek dene; `README.md` yaz; `python -m pytest -q` → PASS. Commit `profiller`.
