# Logitech Kontrol

G502 HERO SE, G512 RGB ve G432 için Linux (KDE Plasma) yönetim programı.

- Kur: `./install.sh` (parola penceresi açılır)
- Aç: uygulama menüsünde "Logitech Kontrol" ya da sistem tepsisindeki simge
- Kaldır: `./uninstall.sh`
- Sorun bakma: `journalctl --user -u lgk`
- Ayarlar: `~/.config/logitech-kontrol/` (farenin ilk hali: `fare-ilk-hali.txt`)
- Testler: `python -m pytest`

Bilinmesi gerekenler:
- Makro atamaları yalnız servis çalışırken geçerlidir. Farenin hafızasına yazılan
  tuş ayarları (Fare sekmesi) program olmadan da çalışır.
- Bir fare tuşuna makro atanınca fare sanal bir aygıt üzerinden geçer; KDE'deki
  fareye özel ayarlar (imleç hızı gibi) o sırada uygulanmayabilir.
- Profil açılınca farenin hafızasındaki ilgili profil yazılır. Fare sekmesinde
  sonradan yaptığın değişiklikleri profile de kaydet, yoksa geçişte eskisi döner.
- DTS 7.1 yerine açık bir sanal surround kullanılır. G432'de ışık yoktur.
