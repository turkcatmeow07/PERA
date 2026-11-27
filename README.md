# Pera

**Bilgisayar kullanırken daha dengeli bir hayat.** Pera, Windows'ta yerel çalışan bir masaüstü yol arkadaşıdır. Geceyi zamanında bitirmeyi, odaklanmayı, mola vermeyi ve ekran başında geçen zamanı dürüstçe görmeyi kolaylaştırır. Hesap yok, bulut yok, ekran kaydı yok.

Önceki adı Gece Rutini / Pear (3.x). Eski ayarlar ilk açılışta güvenle içe aktarılır.

## Windows'ta EXE oluşturma

1. ZIP dosyasını tek bir klasöre tamamen çıkart.
2. Python 3.10–3.15 (64-bit) kur; kurulumda **Add python.exe to PATH** seçili olsun.
3. İsteğe bağlı: kurulum sihirbazı için [Inno Setup 6](https://jrsoftware.org/isdl.php) kur.
4. `paketle_exe.bat` dosyasına çift tıkla. Bu dosya `build_windows.bat` betiğini başlatır.

Betik ayrı bir `.venv-build` oluşturur, gerekli hafif Qt paketlerini yükler, tüm testleri ve gerçek PySide6 arayüz duman testini çalıştırır, simgeleri üretir ve PyInstaller ile paketler. Inno Setup bulunursa kurulum dosyası da oluşturur; bulunamazsa bunu açıkça söyler ve `winget install JRSoftware.InnoSetup` komutunu önerir. Pera'nın Ayarlar > Uygulamalar listesinde görünmesi yalnızca kurulum dosyasıyla olur; doğrudan `Pera.exe` kayıt oluşturmaz. Hata olursa derleme durur; `build.log` ve `pip-install.log` gibi günlükler tanılamaya yardımcı olur.

| Çıktı | Yol |
|---|---|
| Çalıştırılabilir | `dist\\Pera\\Pera.exe` |
| Kurulum sihirbazı | `dist-installer\\Pera-Setup-4.14.0.exe` (Inno Setup gerekir) |
| Taşınabilir paket | `dist-installer\\Pera-tasinabilir-4.14.0.zip` |
| Gerçek Qt arayüz test görüntüleri | `build\\smoke\\*.png` |

Geliştirme için `run_dev.bat` kullanılabilir. Paketleme betiği gerçek PySide6 arayüz duman testini her zaman çalıştırır; test başarısızsa EXE üretimini durdurur. Tüm komutlar `.venv-build` içindeki Python yorumlayıcısıyla çalıştırılır.

## Gece kilidi (4.14.0)

- **Önce sorar:** Kapanış saatinde (yatmadan 30 dk önce) kapanış önerisi gelir; "Şimdi kapat" sen basınca çalışır. Ertelemek ve susturmak gerekçe ister.
- **Zorunlu kapanış:** Uyanıştan 6 saat öncesi (örn. uyanış 07:00 ise 01:00) ertelenebilecek son andır. O saatten uyanışa kadar bilgisayar açık kalamaz:
  - Pera çalışırken saat gelirse 60 saniyelik uyarıdan sonra Windows zorla kapanır (açık uygulamalar kapatılır; kaydetme süresi geri sayımdır).
  - Bu saatler içinde bilgisayarı açarsan 20 saniyelik sert bir uyarıdan sonra geri kapatılır. Susturma ve sessiz kip bunu değiştirmez.
  - Bu bölgede Pera'dan çıkılamaz, korumalar kapatılamaz, uyku planı değiştirilemez.
  - **Haftada bir iptal hakkı:** Uyku saatinde açılırsan ya da süre dolarken "Haftalık hakkımı kullan" ile çok zorlu bir gerekçe yazarsan o gecenin kapanışı iptal olur. Gerekçe yazarken 5 dakika süre tanınır; geçerli değilse bilgisayar kapanır.
  - **Hak bittiyse:** En zorlu gerekçeyle (uzun, ayrıntılı, daha önce kullanılmamış) 15 dakikalık ek süre alınabilir; gecede en fazla 2 kez.
- **Pera'dan çıkmak zordur:** Her çıkışta bir gerekçe istenir, 8 saniye beklenir ve kayda geçer. Gerekçe için yalnızca alt ve üst karakter sınırı vardır; içeriği kullanıcının vicdanına kalmıştır.
- Pera'nın bu kilidi uygulayabilmesi için Windows ile başlaması gerekir (varsayılan açık). Görev Yöneticisi'nden sonlandırmak engellenmez.
- Ayarlardan "Kapanış ve zorunlu kapanış" kapatılırsa (gerekçeyle, bölge dışında) Pera hiçbir koşulda bilgisayarı kapatmaz.
- Derleme/test sırasında kapatma komutu kilitlidir (`PERA_BLOCK_OS_SHUTDOWN=1`).

## Neler yapar

- **Günlük tepsi paneli.** Tek tıkla küçük panel; odak başlatma, hatırlatmaları susturma, bugünün üç işi ve yatma planı. Ana pencereyi yalnızca ayrıntı gerektiğinde aç.
- **Uyku planı.** İlk açılışta yatma ve uyanma saatini bir kez sorar. Kapanış önerisi yatma saatinden 30 dakika öncedir. Kapanış, uyanıştan en fazla 6 saat öncesine ertelenebilir (05:00'te uyanılıyorsa en geç 23:00). Önerilen saatte kullanıcı seçim yapar; en geç sınırda sana bir seçenek sunulur. Önerilen saatte kapanış, “Şimdi kapat” düğmesine basınca seçtiğin geri sayımın ardından başlar; X/Esc ile geri sayım iptal edilir. Zorunlu kapanış bölgesinde ise Pera bilgisayarı kendisi kapatır (ilk 3 gece deneme haftasıdır, yalnızca uyarır); ayrıntı aşağıdaki “Gece kilidi” bölümündedir. Pera Windows ile varsayılan olarak başlar; bu ayar Ayarlar'dan kapatılabilir.
- **Günlük.** Günün en fazla üç işi, sabah tek dokunuşluk uyanma notu ve akşam kapanışı. Seri, puan veya ceza yok. Bugünün yerlerine sığmayan bitmemiş işler "Açık işler" listesinde sırada bekler (ekle, tamamla, sil); kaybolmaz.
- **Zor gün.** Günlük sayfasındaki "Bugün zor bir gün" anahtarı o güne özel olarak mesaj tonunu yumuşatır, mola/farkındalık hatırlatma bütçesini yarıya indirir ve bugünün işini tek küçük hedefe düşürür. Gece kapanış kuralları, saatleri ve çıkış kilidi değişmez; yarın kendiliğinden kapanır.
- **Niyetlerim (Eğer … ise …).** Kendi cümlenle yazdığın niyet (en çok 8) belirlediğin an gelince kartta gösterilir: saat, odak bitince, mola başlayınca ya da kapanış kartı gelince. Yalnızca bu bilgisayarda kalır; dışa aktarmaya ve özete girmez.
- **Bildirim profili.** Ayarlar'da Sakin / Dengeli / Sıkı: tek seçimle hatırlatma sıklığı, günlük bütçe, bildirim biçimi ve mola uyarısının sertleşmesi ayarlanır. Uyku, gece kapanışı ve disiplin ayarlarına dokunmaz.
- **Odak Köşesi.** Odak ya da mola başlayınca ekranın sağ alt köşesinde (görev çubuğunun hemen üstünde, 16 piksel boşlukla) her şeyin üstünde duran küçük bir pencere açılır: süre, odakta tek odağın ve ince ilerleme çubuğu; molada nefes dairesi (4 sn al, 6 sn ver), 2 dakikada bir değişen söz ve "aklıma takılanlar". Mini, normal ve mola olmak üzere üç görünümü vardır; sürükleyip başka bir köşeye bırakırsan en yakın köşeye yapışır, çözünürlük ya da monitör değişse de ekran dışına taşmaz. Boşta yarı saydam olur; tam ekran uygulamada ve gece kapanış kartı açıkken gizlenir. Odak ya da mola bitince 528 Hz yumuşak bir ses çalar (uyku bölgesinde ve sunumda çalmaz). Sözlerin çoğunda not ve "Orijinali gör" kartı (Korece, Japonca, Çince metin, romanizasyon ve Türkçe okunuş) vardır. Hepsi Odak sayfasındaki "Odak Köşesi" bölümünden açılıp kapatılır.
- **Aklıma takılanlar.** Odakta dikkatini dağıtan şeyi (en çok 90 karakter) Odak sayfasından yazarsın, molada köşe penceresinde görürsün; "Göreve çevir" ile göreve dönüştürülür, tıklayınca silinir. En çok 50 not; yalnızca yerel, günlüğe/dışa aktarmaya/özete girmez.
- **Odak ve mola.** Amacı isteğe bağlı kaydedilen odak oturumları; bitince tek satırlık kapanış notu; kesintisiz aktif kullanıma göre akıllı mola, 20-20-20 göz molası, isteğe bağlı su hatırlatması ve Pera bahçesi. Mola sayacı kullanım takibi kapalıyken de çalışır. Mola süresi hazır tabloya göredir (25 dk odak → 5, 45 → 15, 50 → 10, 60 → 15, 90 → 15 dk); tabloda olmayan süreler dörtte bir kuralıyla hesaplanır. Alt/üst sınır (varsayılan 5–15 dk) ve elle yazılan mola süresi Odak sayfasından ayarlanır.
- **Kullanım istatistikleri.** PC açık, aktif, boşta ve bilinmeyen süre ayrı gösterilir. ActivityWatch varsa yerel ve salt okunur bağlantı; yoksa Pera'nın Windows takipçisi. Kaynakların üst üste binen aralıkları çift sayılmaz, eksik geçmiş tahmin edilmez.
- **Farkındalık anı.** Kullanıcının seçtiği uygulama öne gelince isteğe bağlı beş saniyelik niyet kartı. Uygulamayı engellemez; pencere başlığı veya web adresi okunmaz.
- **Uyarlanabilir Pear.** Ayrı Pear sayfasından açılır; boyutu, hareketi ve tam ekran davranışı ayarlanır. Ekran görüntüsü almadan, yalnızca pencere dikdörtgenleri ve ekran geometrisiyle hareket eder. Odakta ve AFK durumunda sakinleşir; hata oluşursa durur, bildirim verir ve yerel günlüğe ayrıntı yazar.
- **Kısayol.** `Ctrl + Alt + P` odak oturumunu başlatır veya durdurur (başka programda kayıtlı değilse; çakışma varsa Sağlık kontrolü sayfasında “✖” görünür).
- **Kurulum ve kaldırma.** Kurulum dosyasıyla kurulan Pera, Denetim Masası ve Ayarlar > Uygulamalar listesinde görünür. Ayarlar > Bakım'daki “Pera'yı kaldır” düğmesi çıkış sayılır: gerekçe ister, 8 saniye bekletir, kayda geçer; çıkış kilidinde ve uyku bölgesinde kapalıdır. Ayarların, günlüğün ve kayıtların silinmez. Taşınabilir kopya klasörü silerek kaldırılır.
- **Görünüm.** Koyu tema varsayılandır; gündüz ve sistem teması seçilebilir. Hareket azaltma seçeneği vardır.

## Gizlilik ve güvenlik

Tüm kullanıcı verisi yerel bilgisayardadır. Pencere başlığı, URL, belge adı, tuş vuruşu, ekran görüntüsü, mikrofon veya kamera verisi toplanmaz. ActivityWatch'a yalnızca `127.0.0.1` üzerindeki yerel bağlantıdan salt okunur istek yapılır. İçerik koruma özelliği kapsamdan çıkarılmıştır. Ayrıntı: `docs/SECURITY.md`.

## Klasörler

```
pera/core        arayüzden bağımsız iş kuralları, gece planı, depo, ayarlar
pera/activity    ActivityWatch istemcisi, Windows yedek takipçisi
pera/mascot      Pear fiziği, raylar ve Windows pencere geometrisi
pera/ui          PySide6 masaüstü arayüzü, tepsi paneli, bildirimler ve Odak Köşesi
pera/data        Odak Köşesi sözleri (sozler.json)
assets/          Pear animasyonları, marka simgeleri ve Anton yazı tipi (SIL OFL, lisansıyla)
tests/           birim ve Python düzeyi arayüz testleri
tools/           simge üretimi, gerçek Qt arayüz duman testi ve sözlerin tek seferlik aktarma aracı
packaging/       PyInstaller ve Inno Setup
```

## Doğrulama durumu

Çekirdek ve sahte Qt testleri geliştirme ortamında çalıştırılır. Windows derleme betiği ayrıca gerçek PySide6 ile tüm sayfaları, tepsi panelini, diyalogları, simgeleri ve Pear sprite'larını ekransız ortamda açıp doğrular. Windows'a özgü pencere geometrisi, global kısayol, çoklu monitör ve gerçek masaüstü animasyonu yine Windows üzerinde son kullanım testi gerektirir. Pera bu ortamda Windows üzerinde çalıştırılmadığı için bu davranışlar burada doğrulanmış gibi sunulmaz.
