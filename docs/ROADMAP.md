# Yol haritası ve doğrulama durumu

| Aşama | Kapsam | Durum |
|---|---|---|
| Güvence | Eski ayarların içe aktarımı, atomik kayıt, bozuk DB karantinası ve şema geçişi | Yazıldı; birim testleri geçti |
| Gece ve disiplin | Yatma/uyanma, 30 dk öncesi kapanış, 6 saat sınırı, gerekçe ve çıkış akışı | Mantık testli; Windows zamanlayıcı akışı son kullanıcı testine açık |
| Kullanım kaynağı | ActivityWatch yerel API + Windows yedek takipçisi, çift sayım önleme | Mantık testli; gerçek ActivityWatch ile doğrulama gerekli |
| Günlük panel | Tepsi mini paneli, ilk üç iş, sabah/akşam check-in, bütçeli hatırlatmalar | Kodlandı; Windows Qt duman testi build sırasında çalışır |
| Odak ve mola | Ayarlanabilir odak, akıllı mola, 20-20-20, su, bahçe | Mantık testli; gerçek bildirim konumları Windows'ta denenmeli |
| Pear | Bağlam, fizik, ekran geometrisi, kaynak hatası bildirimi | Mantık testli; Win32, şeffaf pencere ve çoklu monitör Windows'ta denenmeli |
| Görsel kalite | Koyu varsayılan, gündüz/sistem teması, sade navigasyon, özel bildirim | Kodlandı; farklı DPI ve gerçek monitörde gözden geçirilmeli |
| Paketleme | PySide6 Essentials, PyInstaller, Inno Setup, paketleyici BAT | Build betiği hazır; kullanıcının Windows bilgisayarında EXE/kurulum oluşturulmalı |

## 4.1.0 ek kabul notları

- Tray tek tıkla mini paneli açmalı; çift tık ana pencereyi açmalı.
- Kullanıcı başlattığı kapanış önerisi geri sayımını pencereyi X/Esc ile kapatırsa Windows komutu iptal edilmeli. En geç 6 saat sınırındaki son geri sayım gerekçeli gece iptaline tabi kalmalı.
- Pear animasyon önbelleği 4 sprite ile sınırlandırılır; 12.5 FPS timer kullanılır ve tam ekranda gizleme denenir.
- 119 animasyon PNG'sinin her biri manifestteki kare sayısı ve 96x96 kare yüksekliğiyle eşleşmeli.
- Odak oturumu amacı ve isteğe bağlı tek satırlık bitiş notu yerel kayda geçmeli.

## Windows'ta ilk kabul kontrolü

1. `paketle_exe.bat` sonunda testlerin, gerçek Qt duman testinin ve paketlemenin geçtiğini doğrula.
2. Ana pencereyi aç/kapat, başlıktan taşı, büyüt/küçült ve tüm sayfalarda gezin.
3. Fare ile sekme seçince noktalı kutu olmadığını; Tab ile gezinince erişilebilir odak göstergesinin kaldığını kontrol et.
4. Tepsi simgesine tek tık: mini panel; çift tık: ana pencere.
5. Ctrl+Alt+P odak başlat/durdur.
6. Pear aç/kapat, sürükle-bırak, uyku/odak durumu ve hata günlüğü.
7. ActivityWatch açık/kapalı, yedek kaynak, kilitlenme ve bilgisayar uyandırma davranışı.
8. Kapanış önerisi, beş saniyelik iptal, erteleme sınırı ve susturma gerekçesi.
9. Görev, günlük check-in ve kullanım geçmişini silme/dışa aktarma.
