# Pera: ürün kapsamı

Amaç: bilgisayar kullanırken daha iyi ve daha kontrollü bir hayat. Gözetleme, utandırma ya da zorla
yönetme yok. Pera sürtünme ekler, kapı kilitlemez.

## İlkeler
1. Yerel öncelikli. Hesap, bulut, telemetri yok.
2. Dürüst ölçüm. PC açık, aktif, boşta ayrı gösterilir; bilinmeyen süre tahmin edilmez.
3. Kullanıcı kontrolü. Her hatırlatma ayrı kapatılır; sıkı kipte kapatmak bilinçli bir adımdır.
4. Suçlamayan dil. Puan, seri kaybı, utandırma yok.
5. Görünmez gözetim yok: klavye veya ekran içeriği okunmaz; pencere başlığı ve URL kalıcı olarak saklanmaz.

## Uyku kuralları (kullanıcı kararı)
- Yatma saati ve uyanma saati ilk açılışta bir kez sorulur.
- Kapanış önerisi = yatma saati - 30 dk (mavi ışığı en geç yatmadan yarım saat önce bırakmak).
- Kapanış, uyanma saatinden en fazla 6 saat öncesine ertelenebilir. 05:00 uyanış için en geç 23:00.
  Plan bu sınırın dışına taşamaz; yatma saati geç seçilirse kapanış öne çekilir ve kullanıcıya söylenir.
- Kapat'a basınca (ya da en geç saatte) 5 saniyelik geri sayım; Windows kapatması `/f` olmadan, kaydedilmemiş işler korunur.
- En geç saatteki geri sayım yalnızca "Bu geceyi iptal et" ile (gerekçeyle, kayda geçerek) durdurulabilir.

## Sıkı disiplin
Susturma süresi seçilir, gerekçe en az 20 karakter ve anlamlı olmalı. "Bugünlük" ertesi günün uyanma
saatinde biter. Çıkışta susturma/gece rutini açıksa kısa değerlendirme ve 5 sn gecikmeli ikinci onay.
Koruma kapatmak (kapanış önerisi, yoklama, yumuşak kipe geçiş) gerekçe ister. Görev Yöneticisi,
oturum kapatma ve Windows kapanışı hiçbir zaman engellenmez.

## Özellikler
Genel bakış, kullanım, odak ve mola (akıllı mola, 20-20-20, su, görevler, bahçe), gece rutini,
farkındalık anı, bağlama duyarlı maskot, veri dışa aktarma ve silme.
4.27.0 (sahip onayı, K-45; hepsi varsayılan kapalı): tarayıcı eklentisi (site türü), kendi listene göre +18 sayımı (şifreli, yerel), dosya/panoyla arkadaş kartı (hesap ve bulut yok).

## Kapsam dışı
Keylogger, ekran görüntüsü/kaydı, OCR, pencere başlığı/URL toplama (4.27.0 istisnası: tarayıcı eklentisi yalnızca site TÜRÜNÜ bildirir, adres göndermez; bkz. SECURITY.md), bulut eşitleme, uzaktan yönetim,
gizli çalışma, uygulama kapatma/engelleme, mobil uygulama (şimdilik), otomatik güncelleme.
