# Pear — Uygulama Yol Haritası

**Bu belge bir geliştirme sırasıdır; listedeki işlerin tamamlandığı anlamına gelmez.**

## Aşama 0 — Mevcut sürümü güvenceye al

- [ ] Gece Rutini 3.6.0 kaynak kodunu ve kullanıcı ayarlarını koru.
- [ ] Mevcut ayar dosyası için geriye uyumlu şema/migration testleri ekle.
- [ ] Windows 10/11 üzerinde başlangıç, tray, kapatma ve pencere çerçevesi regresyon testleri yap.
- [ ] Yeni özelliklerin tamamı ayrı modüller ve feature flag'lerle gelsin.

**Çıkış ölçütü:** Mevcut gece rutini, kullanıcı ayarları ve Pear maskotu regresyona uğramadan çalışır.

## Aşama 1 — Sıkı disiplin akışları

- [ ] Susturma süre seçenekleri ve özel süre.
- [ ] En az 20 karakterlik gerekçe doğrulaması.
- [ ] Yerel susturma geçmişi.
- [ ] “Bugünlük” bitişinin ertesi gün başlangıç saatine bağlanması.
- [ ] Susturma aktifken aşamalı çıkış onayı ve acil çıkış.
- [ ] Susturma sırasında kullanım sayacının çalışmaya devam ettiğini doğrulayan test.

**Çıkış ölçütü:** Bütün durum geçişleri ve uygulama yeniden başlatma senaryoları test edilmiş olur.

## Aşama 2 — Kullanım kaynağı ve yedek takipçi

- [ ] ActivityWatch yerel sunucu keşfi ve bağlantı testi.
- [ ] Bucket keşfi ve sürüm farkları için dayanıklı okuma katmanı.
- [ ] Pencere/uygulama olaylarını AFK aralıklarıyla kesiştirerek hesaplama.
- [ ] Windows uptime ve AFK yedek takipçisi.
- [ ] Kaynak geçişini, kesintileri ve bilinmeyen aralıkları işaretleme.
- [ ] Uygulama hariç tutma listesi ve pencere başlığını saklamama.

**Çıkış ölçütü:** ActivityWatch yokken, varken, kapatılıp açıldığında ve API hata verdiğinde sayılar tutarlı olur; çift sayım olmaz.

## Aşama 3 — Genel bakış ve istatistikler

- [ ] Günlük/haftalık panel.
- [ ] PC açık, aktif ve AFK süreleri.
- [ ] Uygulama bazlı özet ve zaman çizelgesi.
- [ ] Veri kaynağı etiketi ve veri eksikliği uyarısı.
- [ ] Yerel SQLite veri deposu, dışa aktarma ve silme akışları.

**Çıkış ölçütü:** Gösterilen her değerin kaynağı ve hesaplama anlamı anlaşılır olur.

## Aşama 4 — Odak, mola ve görevler

- [ ] Ayarlanabilir odak oturumu.
- [ ] Ayarlanabilir kısa/uzun mola hatırlatmaları.
- [ ] Tam ekran/oyun sırasında sessiz mod.
- [ ] Basit günlük görev listesi.
- [ ] Günlük özet ve isteğe bağlı su hatırlatması.

**Çıkış ölçütü:** Hatırlatmalar çakışmaz; kullanıcı kolayca erteleyebilir veya kapatabilir.

## Aşama 5 — Bağlama uyumlu Pear

- [ ] Sabah, odak, mola, AFK ve gece durum makinesi.
- [ ] Her duruma uygun animasyon eşlemesi.
- [ ] Ekran üzerinde hareket, çarpışma, DPI ve çoklu monitör testleri.
- [ ] Hareket azaltma ve sessiz davranış ayarları.

**Çıkış ölçütü:** Animasyonlar rastgele değil, olay/durum bağlamına göre oynar; Pear odak çalışmasını bölmez.

## Aşama 6 — İçerik koruma test modu

- [ ] Açık opt-in ve açıklayıcı izin ekranı.
- [ ] Yalnızca yerel test/tespit/raporlama.
- [ ] Yanlış pozitif işaretleme ve izin listesi.
- [ ] Engelleme davranışının bulunmadığını doğrulayan test.

**Çıkış ölçütü:** Test modu kullanıcı içeriğini gizlice toplamaz ve hiçbir şeyi otomatik engellemez.

## Aşama 7 — Görsel kalite ve erişilebilirlik

- [ ] Yeni gezinme yapısı ve sade ana ekran.
- [ ] Açık/koyu/sistem teması.
- [ ] Klavye ile erişim, odak göstergeleri ve ölçekleme.
- [ ] Hareket azaltma, bildirim yoğunluğu ve sessiz saat ayarları.
- [ ] Windows 10/11 temiz kurulum, yükseltme ve kaldırma testleri.

**Çıkış ölçütü:** Paketlenmiş Windows uygulaması gerçek Windows ortamında uçtan uca denenmiş olur.

## Öncelik kuralı

Bir aşama testleri geçmeden sonraki aşama tamamlanmış sayılmaz. Sürüm numarası yalnızca gerçek uygulama kodu ve testleri değiştiğinde yükseltilir. Tasarım belgesi eklenmesi tek başına yeni yazılım sürümü değildir.
