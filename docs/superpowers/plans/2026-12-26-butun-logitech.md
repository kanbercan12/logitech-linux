# Bütün Logitech cihazları: plan

Spec: ../specs/2026-12-26-butun-logitech-design.md

1. `lgk/devices/discover.py`: `scan_inputs(root) -> list[Found(kind, product, name)]` (sysfs),
   `headsets(pw_dump) -> list[Found]`. Test: `tests/test_discover.py`.
2. Cihaz sınıfları model parametresi alır (`id`, `product`, `name`, `online`);
   `lgk/devices/registry.py` cihazları bulup biriktirir. `usb.py` kalkar. macro.py bütün 046d.
3. Servis: kimlik `tür:ürün`; eski `mouse|keyboard|audio` anahtarları G502/G512/G432'ye taşınır;
   `devices.list` -> `[{id, kind, name}]` (yalnız takılı olanlar).
4. Arayüz: soldaki liste takılı cihazlardan oluşur.

Review Focus: fare üstündeki klavye arayüzü klavye sayılmamalı; OpenRGB'nin fare kayıtları
klavye sayılmamalı; kulaklık çıkarılınca nesne korunmalı; iki kulaklığın süzgeç adları
çakışmamalı; libratbag/OpenRGB yoksa liste yine dolmalı.
