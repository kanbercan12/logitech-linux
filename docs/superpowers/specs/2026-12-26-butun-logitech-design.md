# Tasarım: bütün Logitech fare, klavye ve kulaklıkları

## Amaç
Program yalnız G502 HERO SE, G512 ve G432'yi değil, takılan her Logitech fare,
klavye ve kulaklığı tanıyacak. İlk tasarımdaki "başka model yok" kararını değiştirir.

## Kurallar
- Üretici kodu 046d ve türüne göre tanıma; her model ayrı, gerçek adıyla listelenir.
- Fare ayarı libratbag'in, klavye ışığı OpenRGB'nin desteklediği kadar; makrolar hepsinde.
- Web kamerası mikrofonu ve hoparlör kulaklık sayılmaz.
- Desteklenmeyen cihaz listelenir, yapamadığı ayar gösterilmez.
- Mevcut profiller ve kayıtlı ayarlar korunur.

## Yaklaşım
Hazır arka uçlar (libratbag, OpenRGB, PipeWire) + çekirdeğin aygıt listesi (sysfs).
HID++'ı sıfırdan yazmak elendi (uzun iş, cihaza yanlış komut riski).

## Sınır
Aynı modelden iki adet tek cihaz görünür. Gerçek donanım denemesi yalnız üç cihazla.
