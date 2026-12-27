# Logitech Kontrol

**Logitech G HUB Linux'ta yok; bu program onun işini yapıyor.** Fare DPI ve tuşları,
klavye RGB ışığı, kulaklık ekolayzeri ve makrolar tek pencerede. (Linux · KDE Plasma)

It's a Linux (KDE Plasma) control app for Logitech mice, keyboards and headsets;
the interface is in Turkish.

[**⬇ İndir (v1.0.0, zip)**](https://github.com/kanbercan12/logitech-linux/archive/refs/tags/v1.0.0.zip) · [Kurulum](#kurulum)

![Klavye ışığı ayarı](docs/ekran/klavye.png)

## Neler yapabiliyor?

| | |
|---|---|
| 🖱️ **Fare** | DPI kademeleri, tepki hızı, tuş atama |
| ⌨️ **Klavye** | RGB efektleri, parlaklık, tuş tuş boyama |
| 🎧 **Kulaklık** | Ekolayzer, sanal 7.1, mikrofonda gürültü engelleme |
| ⚡ **Makrolar** | Kaydet, düzenle, istediğin tuşa ata |
| 🗂️ **Profiller** | Uygulama öne gelince profil kendiliğinden değişir |

## Ekran görüntüleri

### Fare
![Fare ayarları](docs/ekran/fare.png)

### Kulaklık
![Kulaklık ayarları](docs/ekran/kulaklik.png)

### Makrolar
![Makro ekranı](docs/ekran/makrolar.png)

### Profiller
![Profil ekranı](docs/ekran/profiller.png)

## Desteklenen cihazlar

Takılan her Logitech cihazı tanınır. Fare ayarları libratbag'in, klavye ışığı
OpenRGB'nin desteklediği modellerde açılır; makrolar hepsinde çalışır. Gerçek
cihazda yalnız G502 HERO SE, G512 RGB ve G432 ile denendi.

**Gereksinim:** Arch tabanlı bir dağıtım (CachyOS, Arch, EndeavourOS…) ve KDE
Plasma. `install.sh` paketleri `pacman` ile kurar; gerçek makinede yalnız CachyOS
üzerinde denendi.

## Kurulum

Yukarıdaki zip'i kalıcı bir klasöre aç, ya da:

```bash
git clone https://github.com/kanbercan12/logitech-linux.git && cd logitech-linux
```

Sonra klasörün içinde:

```bash
./install.sh
```

- Kurulum sırasında parola penceresi açılır; klasörü sonradan silme ya da taşıma
- Aç: uygulama menüsünde "Logitech Kontrol" ya da sistem tepsisindeki simge
- Kaldır: `./uninstall.sh`
- Sorun bakma: `journalctl --user -u lgk`
- Ayarlar: `~/.config/logitech-kontrol/` (farenin ilk hali: `fare-ilk-hali.txt`)
- Testler: `python -m pytest`

## Bilinmesi gerekenler

- Makro atamaları yalnız servis çalışırken geçerlidir. Farenin hafızasına yazılan
  tuş ayarları (Fare sekmesi) program olmadan da çalışır.
- Bir fare tuşuna makro atanınca fare sanal bir aygıt üzerinden geçer; KDE'deki
  fareye özel ayarlar (imleç hızı gibi) o sırada uygulanmayabilir.
- Profil açılınca farenin hafızasındaki ilgili profil yazılır. Fare sekmesinde
  sonradan yaptığın değişiklikleri profile de kaydet, yoksa geçişte eskisi döner.
- DTS 7.1 yerine açık bir sanal surround kullanılır. G432'de ışık yoktur.
- Bu resmi bir Logitech ürünü değildir. Lisans: MIT.
- Güvenlik: kurulumun verdiği cihaz izinleri, oturumundaki programların Logitech
  klavyenin tuşlarını okuyabilmesine olanak verir.
