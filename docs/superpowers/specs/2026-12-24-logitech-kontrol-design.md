# Logitech Kontrol: tasarım

## Amaç
Linux'ta G Hub yok. G502 HERO SE, G512 RGB ve G432'nin Linux'tan ayarlanabilen
bütün özellikleri tek bir programdan yönetilecek.

## Hedefler
- **Fare (G502 HERO SE):** DPI kademeleri, polling rate, bütün tuşlara atama
  (tuş, fare işlevi, makro), ışık bölgeleri ve efektleri, farenin kendi
  hafızasındaki profiller.
- **Klavye (G512 RGB):** renk, efekt, parlaklık, hız, tuş tuş boyama,
  klavye tuşlarına makro ve yeniden atama.
- **Kulaklık (G432):** çıkış ve mikrofon seviyesi, sessize alma, ekolayzer,
  sanal 7.1, mikrofon gürültü engelleme.
- **Makrolar:** kaydetme, düzenleme, gecikmeler, tekrar (bir kez, basılı
  tutunca, aç/kapa).
- **Profiller:** isimle kaydetme, tek tıkla geçiş, öne gelen oyuna göre
  otomatik geçiş.
- Sistem tepsisinde çalışma, oturum açılınca başlama. Arayüz Türkçe.

## Hedef olmayanlar
- Başka marka ya da elde olmayan Logitech modelleri için destek.
- Bulut hesabı, profil paylaşımı, ürün yazılımı (firmware) güncelleme.
- DTS Headphone:X'in kendisi. Yerine açık bir sanal surround kullanılır.

## Başarısızlık sayılacaklar
- Arayüzde görünüp cihazda hiçbir şey yapmayan bir ayar.
- Programın çökmesi ya da kapanması yüzünden klavye veya farenin kullanılamaz hale gelmesi.

## Kısıtlar
- CachyOS, KDE Plasma, Wayland, Python 3.14.
- /dev/hidraw* yalnızca root'a açık; kurulum bir kez sudo ister.
- Bir özelliği cihaz ya da arka uç desteklemiyorsa arayüzde gösterilmez,
  eksik olarak kullanıcıya bildirilir.

## Yaklaşımlar
1. **Seçilen: tek arayüz, hazır arka uçlar.** libratbag (fare), OpenRGB
   (klavye ışığı), PipeWire (ses), evdev/uinput (makro). Cihaz protokolü
   denenmiş koddan gelir; karşılığında ek paket gerekir.
2. **Her şeyi HID++ ile sıfırdan yazmak.** Ek paket azalır; çok daha uzun
   sürer ve cihaza yanlış komut gönderme riski var.
3. **Piper, OpenRGB, EasyEffects'i ayrı ayrı kurmak.** En hızlısı; istenen
   tek programı vermez, makro ve otomatik profil eksik kalır.

Kullanıcı kapsamı belirtti, yapım yolunu bize bıraktı; 1 numara seçildi.

## Yapı
- **Arayüz (PySide6):** solda cihazlar ve profiller, sağda cihazın sekmeleri.
- **Arka plan servisi (kullanıcı servisi):** profilleri uygular, makroları
  çalıştırır, aktif pencereyi izler. Arayüz kapalıyken de çalışır.
- **Cihaz modülleri:** fare, klavye, ses. Her biri ayrı ve sahte arka uçla
  test edilebilir.
- **Pencere izleme:** KWin betiği aktif uygulamayı D-Bus ile servise bildirir.
- **Makro:** evdev ile tuş yakalama, uinput ile gönderme. Servis durursa
  yakalama kendiliğinden bırakılır.
- **Ayarlar:** ~/.config/logitech-kontrol/ altında JSON.
- **Kurulum betiği:** paketler, udev kuralı, servisler, menü kısayolu;
  kaldırma betiği de olur.

## Yapım sırası
1. İskelet ve kurulum  2. Fare  3. Klavye ışığı  4. Kulaklık
5. Makrolar  6. Profiller ve otomatik geçiş

Her adım gerçek cihazda denenir.

## Yapana bırakılanlar
Dosya düzeni, arayüz yerleşiminin ayrıntıları, servis-arayüz iletişimi.

## Henüz doğrulanmadı
libratbag'in G502 HERO SE'de ve OpenRGB'nin G512'de hangi özellikleri
açtığı, paketler kurulunca gerçek cihazda kontrol edilecek. Paketlerin
depoda olduğu doğrulandı.
