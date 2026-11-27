# Changelog

## 4.14.0 — Odak Köşesi çekirdeği (5. tur)
Spec: `context/07_ODAK_KOSESI.md`. Pear algısı, bildirim dizilimi, yakala kutusu ve `Ctrl+Alt+N/K` kısayolları Tur 7'dedir (bu sürümde yok).
- **Odak Köşesi penceresi (`ui/corner.py`):** Odak/mola sırasında köşede, her şeyin üstünde (Tool + çerçevesiz + hep üstte + odak çalmaz) küçük pencere. Üç görünüm: **mini** (176×52, yalnızca süre), **normal** (288×116: süre, odakta tek odak, ince ilerleme çubuğu), **mola** (288×içeriğe göre: nefes dairesi, söz, "aklıma takılanlar" ilk 3). Varsayılan konum sağ alt, görev çubuğunun hemen üstü, 16 px. Konum modeli köşe + mesafe: sürükleyip bırakınca en yakın köşe seçilir, mesafe yeniden hesaplanır, pencere yapışır; çözünürlük/monitör/ölçek/görev çubuğu değişince konum kayıtlı köşe + mesafeden yeniden üretilir ve ekran dışına taşmaz; kayıtlı monitör yoksa birincil monitöre düşer. 4 sn fare etkileşimi yoksa saydamlaşır (~0,45). Pencere kendi sayacını tutmaz: süre `FocusManager`'dan okunur. Bitince 8 sn "Tamamlandı", sonra kapanır ("Hep açık" ise boşta mini kalır). Tam ekran/sunumda ve gece kapanış kartı/zorunlu kapanış penceresi açıkken gizlenir. Gündüz temasında da koyu kalır; renkler: odak altın `#e8c872`, mola yeşil `#8fb8a8`.
- **Saf mantık:** `core/corner.py` (köşe/mesafe, en yakın köşe, taşmama, monitör seçimi, yeniden hesap, bildirim dizilimi `toast_stack`, Pear yüzeyi `pear_surface`/`surface_follow`, fiziksel↔mantıksal ölçek yardımcısı), `core/cornerview.py` (gösterme/gizleme kuralları, boyut, süre metni, son dakika nabzı, boşta saydamlık, nefes), `core/sozler.py`, `core/chime.py`. `FocusManager.last_done` ("Tamamlandı" için).
- **Aklıma takılanlar:** Yeni `parked` tablosu (**şema 7**, yükseltmede otomatik yedek). En çok 50 kayıt (dolunca yeni ekleme reddedilir ve söylenir, eski silinmez), metin ≤90 karakter. Günlüğe, dışa aktarmaya ve haftalık özete girmez; "Tüm veriyi sıfırla" siler. Odak sayfasında ekleme, "Göreve çevir" ve "Sil"; molada köşe penceresinde ilk 3 (ayarlanır) ve tıklayınca silinir.
- **Sözler (K-15):** `tools/import_sozler.py` HTML'deki sözleri Node ile çalıştırıp `pera/data/sozler.json` olarak aktardı (elle kopyalama yok): 89 çalışma sözü, 9 mola sözü, 75 not, 57 orijinal (19 Korece, 19 Japonca, 19 Çince; romanizasyon ve Türkçe okunuş). Araç sayıları ve her not/orijinalin bir söze bağlı olduğunu doğrular. Molada 2 dakikada bir tekrarsız karıştırılmış sırayla söz döner; "Orijinali gör"/"Notu gör" widget'ın üstünde ayrı küçük pencere açar (kart açıkken söz yenilenmesi bekler).
- **Ses (K-13):** Odak/mola bitince 528 Hz, 1,5 sn yumuşak ton; bellekte üretilen WAV'ı `winsound` çalar (yeni bağımlılık yok). Uyku bölgesinde, sunumda/tam ekranda ve `corner.sound` kapalıyken çalmaz.
- **Ayarlar:** Yeni `corner` bölümü (doğrulamalı): `enabled, corner, margin_x, margin_y, monitor, size, pinned, hide_time, fade_idle, sound, quotes, breath, show_parked`. Odak sayfasında "Odak Köşesi" bölümü ve "Köşeyi sıfırla".
- **Yazı tipi:** Anton (SIL OFL 1.1) `assets/fonts/` altına lisansıyla eklendi, `pera.spec` `datas`'a girdi; yoksa Windows'un Bahnschrift'i. Çalışma zamanında internetten yazı tipi yüklenmez. `sozler.json` da `datas`'ta.
- **Test ve araçlar:** 362 → 456 test (`test_corner`, `test_corner_data`, `test_corner_ui` (gerçek PySide6, alt süreç), `test_chime_flow`); `tests/test_store.py` şema numarası 6 → 7 olarak güncellendi (şema 7 kararı). `tools/smoke_ui.py` Odak Köşesi'nin dokuz durumunu (odak, mini, süre gizli, son dakika, mola, sade mola, tamamlandı, boşta, orijinal kartı) kaydeder.
- Sürüm 4.14.0.

## 4.13.0 — Günlük yaşam dokunuşları (4. tur)
Bu turun dört maddesi yalnızca adıyla biliniyordu; en küçük makul yorumla uygulandı (K-12, K-18…K-20).
- **Bildirim profili:** Ayarlar'da Sakin / Dengeli / Sıkı. Tek seçim `reminders.intensity`, `reminders.daily_budget`, `notifications.mode` ve yeni `reminders.escalation` ayarını birlikte değiştirir (Sakin: seyrek, günde 4, yalnız Pera kartı, tırmanış kapalı; Dengeli: varsayılan; Sıkı: günde 16). Profil ayrıca kaydedilmez; ayarlar bir profille birebir eşleşiyorsa o profil, yoksa "özel" görünür. Uyku, gece, disiplin, gözcü ayarlarına dokunmaz (testle sabitlendi). Yeni ayar `reminders.escalation` (varsayılan açık): kapalıysa yok sayılan akıllı mola uyarısı kararlı/ısrarcı dile geçmez.
- **Zor gün:** Günlük sayfasında "Bugün zor bir gün". İşaretliyken o gün: mesajlar yumuşak havuzlardan gelir (`SOFT_POOLS`: kapanış, mola, bütçe, uyanış vb. ~20 bağlam; alay yok), mola/farkındalık hatırlatma bütçesi yarıya iner (en az 1), bugünün işi tek küçük hedefe iner. **Gece kapanış kuralları, saatleri, çıkış kilidi ve zorunlu kapanış aynı kalır** (zor gün ve normal gün için aynı tick dizisi birebir aynı sonucu verir; testli). Bayrak yalnızca o güne aittir (`meta` tablosu, şema değişmedi), dışa aktarmaya girmez.
- **"Eğer X ise Y":** Günlük sayfasında kendi cümlenle en çok 8 niyet. Tetikleyiciler: saat (belirlenen andan sonra 10 dk içinde, günde bir kez), odak bitince, mola başlayınca, kapanış kartı gelince (günde bir kez). Odak bitişi, mola başlangıcı (otomatik molada) ve kapanış kuralları o kartın altına "Niyetin: …" satırı olarak eklenir (kartlar üst üste binmesin); saat kuralı ve elle başlatılan mola kendi kartıyla gelir. Odakta, susturmada ve uyku bölgesinde ayrı kart açılmaz; pencere süresi dolarsa kural o gün için düşer. Metin günlüğe, geçmiş tablosuna ve dışa aktarmaya girmez.
- **Açık işler:** Günlük sayfasında "Bugünün işleri"ne sığmayan bitmemiş işler "Açık işler" listesinde sırada (ilk eklenen önce) bekler; ekleme, tamamlama, silme. Bugün tamamlanan işler bugünün yerini doldurur. Tepsi paneli de zor günde tek hedefi gösterir. En çok 50 açık iş. Şema değişmedi (ayrım yalnızca sıralamadan); bugünün üç işi dolu olsa da yeni iş artık reddedilmez, sıraya girer.
- **Arayüz düzeltmesi:** Görev satırları yenilenirken eski satırlar kısa süre üst üste görünebiliyordu; satırlar artık hemen gizlenip kaldırılıyor.
- **Test ve araçlar:** 321 → 362 test (`tests/test_tur4.py`). `tools/smoke_ui.py` Günlük sayfasını (normal ve zor gün, `*-daily-full.png`, `*-daily-harddays-full.png`) ve Ayarlar > Bildirim profili görünümünü kaydeder.
- Sürüm 4.13.0.

## 4.12.0 — Mola tablosu, çoklu kısayol altyapısı, kurulum kaydı ve "Pera'yı kaldır" (3. tur)
- **Mola tablosu (K-03):** Odak süresine göre mola artık hazır tablodan gelir: 25 → 5, 45 → 15, 50 → 10, 60 → 15, 90 → 15 dk. Tabloda olmayan (özel) süreler eski dörtte bir formülüyle hesaplanır ve alt/üst sınıra sıkıştırılır. Uzun mola = en çok 30 dk, kısa molanın 3 katı. **Davranış değişti:** 45 dk odak artık 15 dk mola verir (eskiden 10), 50 dk odak 10 dk mola verir (eskiden 15); bu yüzden `tests/test_brain.py` içindeki beklenen değerler güncellendi.
- **Mola sınırları ve elle yazım:** Yeni ayarlar `focus.break_min_lo` (5) ve `focus.break_min_hi` (15), mutlak sınır 1–60; alt üstten büyük yazılırsa üst alta eşitlenir. Odak sayfasında alt/üst sınır kutuları ve "Mola süresi (elle)" alanı (Otomatik = boş) var; yazılan değer sınırlara çekilir ve "X dk olarak ayarlandı" denir. `break_auto_len` kapalıysa eski sabit süre davranışı aynen sürer. Mevcut ayar dosyaları uyumludur (yeni anahtarlar varsayılanla gelir, `break_auto_len` tercihi korunur).
- **Çoklu kısayol altyapısı:** Global kısayollar tek kayıt listesinde (`hotkey_registry.py`: ad, kimlik, değiştirici, tuş, işlev); toplu kayıt/kaldırma ve kimliğe göre yönlendirme. `Ctrl+Alt+P` kimliği (0x5045) aynı. Bu sürümde yalnızca `Ctrl+Alt+P` bağlı; `N` ve `K` Tur 7'de eklenecek (kimlikler 0x5046 ve 0x5047 ayrıldı). Kayıt çağrısı `winapi.hotkey_register/unregister` içinde. Sağlık kontrolü sayfasında yeni "Kısayollar" satırı: `P ✔ · N ✖` biçiminde, çakışma uyarı olarak görünür.
- **Kurulum kaydı ve "Pera'yı kaldır":** `installer.iss` Denetim Masası kaydına ad, sürüm bilgisi ve açıklama ekler. `build_windows.bat` Inno Setup yoksa kurulum dosyasının üretilmediğini açıkça söyler ve `winget install JRSoftware.InnoSetup` önerir. Ayarlar'a **Bakım** bölümü: kurulum türü (kurulu / taşınabilir / geliştirme) ve kurulu ise "Pera'yı kaldır" düğmesi. Düğme **çıkış kapısından** geçer (gerekçe ≥ 60 karakter, 8 sn bekleme, kayıt); çıkış kilidinde ve uyku bölgesinde devre dışıdır ve nedenini yazar. Onaydan sonra Pera kaldırıcıyı (`unins000.exe`) ayrı süreç olarak başlatır, gözcüyü aynı oturumda durdurur ve kapanır. Kullanıcı verisi korunur. Kaldırıcı başlatılamazsa Pera açık kalır.
- **Belge düzeltmeleri:** README "Uyku planı" maddesi (başlatma varsayılanı ve zorunlu kapanış), Odak sayfasındaki mola açıklaması, 4.7.0 girdisindeki eski mola örneği için not.
- **Test düzeltmesi:** `test_guard` içindeki "meşru çıkıştan sonra gözcü hemen çıkar" testi gerçek saate bağlıydı; saat 01:00–07:00 (uyku bölgesi) arasındayken, gözcü kuralı gereği Pera'yı açmaya çalıştığı için düşüyordu (4.11.0'da da). Bu yüzden gece yapılan bir derleme durabilirdi. Test artık saatten bağımsız; bölge kuralı `must_ignore_legit_exit` testlerinde sabit saatlerle sınanmaya devam ediyor. Uygulama davranışı değişmedi.
- **Test ve araçlar:** 276 → 321 test. `tools/smoke_ui.py` uzun sayfaların tamamını (`*-full.png`) ve kaldırma penceresini (açık ve kilitli) kaydeder.
- Sürüm 4.12.0.

## 4.11.0 — Deneme haftası, sağlık kontrolü, telefon süresi (2. tur)
- **Deneme haftası (tek seferlik):** İlk 3 gece zorunlu kapanış kapatmaz; yalnızca "gerçek modda şimdi kapanırdı" uyarısı verir (gece başına bir kez). Bu sürede çıkış kilidi de yoktur. 3 gece bitince "Deneme bitti" bildirimi gelir ve zorunlu kapanış gerçek olur. Deneme kaydı iki yerde (veritabanı + kayıt defteri) saklanır; silmek denemeyi yeniden başlatmaz. Erken bitirmek gerekçe ister ve geri alınamaz. Gece sayfasında kalan gece görünür.
- **Sağlık kontrolü sayfası:** Gözcü görevi, Windows ile başlatma, Windows bildirimleri, zorunlu kapanış planı (ve anlamsız plan uyarısı), deneme haftası, saat tutarlılığı, korunan ayar kopyaları, izinsiz kapatma sayısı ve kapanış komutu testi tek ekranda. Düğmeler: yeniden kontrol, hata raporunu kopyala (sürüm, sistem, durumlar, günlüğün son 40 satırı; kullanıcı klasörü gizlenir), test bildirimi, **kapanış testi** (60 saniyelik gerçek kapanış komutu, iptal edilebilir; komutun çalıştığını ve iptalin işlediğini doğrular), gözcüyü yeniden kur, denemeyi bitir.
- **Telefon süresi:** Günlük sayfasının akşam bölümüne "bugün telefonda yaklaşık X dk" alanı. Haftalık özette günlük ortalama, bağlantı raporunda "önceki gün telefonda 3+ saat" ile "1,5 saat ve altı" sabahlarının uyanma puanı karşılaştırması (her grupta en az 3 sabah). Veritabanı şeması 6.
- Sürüm 4.11.0.
## 4.10.0 — Açıkları kapat (1. tur)
- **Meşru çıkış geceyi kapsamaz:** Gerekçeyle çıkış yapılsa bile zorunlu kapanış bölgesine 15 dk kala (ve bölge içinde) gözcü işareti yok sayıp Pera'yı geri açar. Önceki sürümde gece 22:00'de çıkınca sabaha kadar kapanma hiç çalışmıyordu.
- **Çıkış kilidi genişledi:** Zorunlu kapanışa 30 dk kala ve bölge boyunca tepsiden çıkış kapalı (haftalık hak gecesi iptal edildiyse açılır).
- **Saat geri alma koruması:** Windows saati geri alınırsa Pera "gölge saat" kullanarak son görülen andan devam eder; gerçek saat düzelince normale döner ve bildirim verir. Pera kapalıyken saat geri alınırsa da son görülen değer kayıtlı olduğu için yakalanır. (İleri atlamalar uykudan dönüşten ayırt edilemediği için izlenmez.)
- **Korunan ayarların bütünlüğü:** Uyku saatleri/günleri, zorunlu kapanış, disiplin kipi ve gözcü ayarları uygulama içinden değiştirilince iki yere (veritabanı ve kayıt defteri) kaydedilir; Pera kapalıyken ayar dosyası elle düzenlenirse açılışta son geçerli değerler geri yüklenir ve bildirim verilir.
- **Hak kayıtlarının ikinci kopyası:** Haftalık hak ve gecelik ek süre sayacı veritabanı silinse bile kayıt defterindeki kopyadan okunur; hak yenilenmez.
- **İzinsiz kapatma algılama:** Pera gerekçesiz ve kapanış kaydı bırakmadan kapanıp 20 dk içinde geri açılırsa (Görev Yöneticisi + gözcü) bu "izinsiz kapatma" olarak kaydedilir; uyku bölgesinde geri sayım 5 saniyeye iner. Gece sayfasında ve haftalık özette sayı görünür. Windows kapanışı ve gerekçeli çıkış sayılmaz.
- Sürüm 4.10.0.
## 4.9.0 — Gözcü: Pera kapatılırsa yeniden açılır
- **Gözcü görevi:** Pera, Windows Görev Zamanlayıcı'ya "Pera Guard" görevini kurar (yönetici izni gerekmez). Görev her 5 dakikada bir `Pera.exe --guard` çalıştırır: Pera açıksa hemen çıkar, kapalıysa arka planda başlatır. Pera Görev Yöneticisi'nden sonlandırılsa bile en geç 5 dakikada geri gelir; uyku saati bölgesindeyse açılışta hemen kapanma devreye girer. Pilde de çalışır, süre sınırı yoktur.
- **Gerekçeyle çıkış gözcüyü durdurur:** Tepsiden gerekçeyle çıkınca Pera "meşru çıkış" işareti bırakır; gözcü aynı açılış oturumunda (en fazla 12 saat) onu yeniden açmaz. Yeniden başlatma ya da Pera'yı kendin açman işareti siler.
- **Gözcü ayarı:** Gece rutini > Davranış > Gözcü. Varsayılan açık. Kapatmak gerekçe ister, uyku saatinde yapılamaz; kapatınca görev silinir. Bu bir güvenlik sınırı değildir: Görev Zamanlayıcı'dan görev elle silinebilir.
- **Kurulum/kaldırma:** Kurulum ve kaldırma sırasında görev geçici olarak devre dışı bırakılır (Pera yeniden açılıp kurulumu bozmasın); kaldırınca görev silinir. Geliştirme ortamında görev kurulmaz.
- Ek süreç yok: ayrı bir bekçi programı çalışmaz; Görev Zamanlayıcı işi yapar.
- Sürüm 4.9.0.
## 4.8.0 — Uyanış görevi, bağlantı raporu, gece uygulama duraklaması
- **Uyanış görevi + ikinci kontrol:** Sabah (planlı uyanıştan 1 saat önce – 4 saat sonra) bilgisayarı uzun bir aradan sonra ilk kullandığında "bugünün tek net hedefi" sorulur (en az 8 karakter). Hedef göreve eklenir ve sabah check-in'inde "Güne başladım" işaretlenir. 10 dk sonra "gerçekten kalktın mı?" diye sorar; "5 dk daha" dersen en fazla 3 kez tekrarlar. "Şimdi değil" 30 dk sonra bir kez daha sorar, sonra vazgeçer. Gece sayfasından kapatılabilir.
- **Bağlantı raporu (Gece sayfası):** Sabah uyanma hissin (Günlük'teki Zor/Orta/İyi) ile gece alışkanlıkların arasındaki ilişkiyi karşılaştırır: geç kaldığın geceler ve temiz geceler, tahmini uyku 6,5 saatten kısa ve 7 saat üstü. Her grupta en az 3 sabah olmadan yorum yapmaz; neden-sonuç kanıtlamadığını belirtir. Haftalık özette uyanış görevi ve farkındalık anı sayıları da var.
- **Gece uygulama duraklaması:** Ayarlar > Farkındalık anı'na "gece listesi" eklendi (örn. discord.exe). Bu uygulamalar yalnızca gece rutini başladıktan sonra açılınca alaycı bir mesajla ve daha uzun (varsayılan 15 sn, 5–60 ayarlanır) duraklama sunulur; "Bilerek açtım" düğmesi süre dolunca açılır. Hiçbir şeyi engellemez ya da kapatmaz. Gündüz bu liste sorulmaz.
- Sürüm 4.8.0.
## 4.7.0 — Odak/mola kuralı, ekran bütçesi, uyku borcu, bahçede ay
- **Odak süresi ve otomatik mola:** Odak sayfasında hazır süreler 25/45/50/60/90 dk + özel (5–180). Mola süresi odak süresinin dörtte biri, en yakın 5 dk'ya yuvarlanır, en az 5 en çok 15 dk (60 dk → 15, 45 dk → 10, 25 dk → 5). Uzun mola bunun 3 katı, en çok 30 dk. Mola, az önce biten odağın süresine göre hesaplanır; ayardan kapatılıp sabit süreye dönülebilir. (4.12.0'dan itibaren mola hazır tablodan gelir: 45 dk → 15, 50 dk → 10; bkz. 4.12.0.)
- **Windows odak modu:** Windows'un Rahatsız Etme/Odak modunu dışarıdan güvenle açıp kapatan resmî bir yol yok (durum kullanıcı profilindeki sistem deposunda tutuluyor), bu yüzden Pera onu otomatik değiştirmez. Odakta Pera kendi hatırlatmalarını susturur; Odak sayfasındaki düğme Windows bildirim ayarlarını açar.
- **Günlük ekran bütçesi (isteğe bağlı):** Hafta içi/sonu için aktif kullanım sınırı; %80, %100 ve +30/60/90 dk aşımda nazik uyarı. Yalnızca süre sayılır.
- **Tahmini uyku borcu:** Son 7 gece için, bilgisayar kullanımına dayalı tahmin (planlı yatma-uyanma içindeki en uzun kullanımsız aralık, hedef uyku süresine göre). Gece sayfasında ve haftalık özette görünür. Gerçek uyku ölçümü değildir.
- **Bahçede ay:** Yatma saatinden sonra bilgisayar açık kalmayan her gece bahçeye bir ay ve sabah maskotun sevincini kazandırır. Hiçbir şey azalmaz ya da solmaz.
- Sürüm 4.7.0.
## 4.6.0 — Windows bildirimleri ve gelen kutusu; mola tırmanışı, doğrulanmış mola, haftalık özet
- **Windows bildirimleri:** Pera'nın hatırlatmaları artık Windows bildirimi olarak da gelir (tepsi simgesi üzerinden; Bildirim Merkezi'nde okunmuş/okunmamış kalır). Windows bildirimine tıklamak Bildirimler sayfasını açar. Ayarlar > Disiplin > Bildirim biçimi: Windows + Pera kartı (varsayılan), yalnız Windows (bilgi kartları) ya da yalnız Pera kartı. Düğmesi gerekenler (mola, kapanış) yine kartla gelir.
- **Bildirimler sayfası (gelen kutusu):** Tüm hatırlatmalar okunmuş/okunmamış durumuyla listelenir; kenar çubuğunda ve tepsi ipucunda okunmamış sayısı görünür. Karttaki düğmeye basmak okundu sayar; süre dolup kaybolan bildirim okunmamış kalır. "Tümünü okundu say" ve "Temizle" var. Veri yalnızca yerelde, en fazla 300 bildirim, 90 gün.
- **Mola tırmanışı:** Akıllı mola uyarısı art arda yok sayılınca sertleşir (2 kez: kararlı, 4 kez: ısrarcı ve dalga geçen ton) ve seyrekleşmek yerine sıklaşır. Mola alınınca sıfırlanır.
- **Doğrulanmış mola:** Mola sırasında klavye/fare girdisi yoksa mola "gerçekten alındı" sayılır; ekran başında geçerse bildirim bunu söyler. Günlük sayaç Odak sayfasında görünür (kamera veya içerik okunmaz).
- **Haftalık özet:** Gece sayfasındaki "Haftalık özeti kopyala" düğmesi, son 7 günün özetini (geç kalma, zorunlu kapanış, hak kullanımı, odak, doğrulanmış mola) panoya kopyalar. Gerekçe metinleri ve uygulama adları içermez.
- Veritabanı şeması 5'e yükseltildi (yükseltmede otomatik yedek alınır).
- Sürüm 4.6.0.
## 4.5.0 — Gerekçe denetimi sadeleşti; yemek sonrası yürüyüş, sabah gece raporu, demir kip
- **Gerekçe artık yalnızca karakter sınırıyla denetlenir.** Gizli cümle/kelime denetimi (gerçek cümleleri de reddediyordu), kopya gerekçe denetimi ve Türkçe sözcük listesi tamamen kaldırıldı. Sınırlar: susturma/erteleme/koruma kapatma en az 30, Pera'dan çıkış en az 60, haftalık hak en az 100, ek süre en az 180 karakter; hepsi için en fazla 400. Yazarken sayaç görünür ve düğme sınır tutunca açılır.
- **Yemekten sonra yürüyüş:** Öğle (13:00) ve akşam (19:00) yemeği saatlerinden 15 dk sonra, bilgisayar başındaysan kısa yürüyüş çağrısı (kendi saatlerini ve gecikmeyi Odak sayfasından ayarlarsın). "Sonra" dersen 20 dk sonra bir kez daha hatırlatır. Odak oturumunda gelmez.
- **Sabah gece raporu:** Pera yatma saatinden sonra bilgisayarın ne kadar açık kaldığını (ve ne kadarının aktif olduğunu) yalnızca süre olarak sayar; uyanış sonrası ilk kullanımda özet gösterir, Gece sayfasında da görünür. Takip kapalı olsa da çalışır; uygulama veya içerik kaydedilmez.
- **Demir kip:** Ayarlar > Disiplin. Haftalık hak ve ek süre yoktur; kipten çıkmak ilk 24 saat engelli, sonrasında gerekçe ister ve uyku saatinde yapılamaz.
- Sürüm 4.5.0.
## 4.4.0 — Sağlıklı kullanım, 1. tur (üç kolay ekleme)
- **Göz kırpma yönergesi:** Göz molası mesajlarına "on kez tam ve yavaş göz kır" ve "20-20-20" yönergeleri eklendi (ekrana bakarken kırpma azalır).
- **Mikro egzersiz önerileri:** Mola mesajlarına somut hareketler eklendi (omuz, bilek, boyun, parmak ucu, sırt açma, kısa yürüyüş). Tıbbi iddia içermez; ağrı olursa durmayı söyler.
- **Telefon yatış listesi:** Gece kontrol listesine telefon maddeleri eklendi (şarja tak ve yataktan uzağa koy, Rahatsız Etme/yatma modunu aç, alarmı kur). Listeyi hiç değiştirmediysen yenisine geçer; kendi listen korunur.
- Duman testi artık çıkışta Qt kapanış çökmesine takılmaz (test sonucu yazıldıktan sonra doğrudan çıkar); derleme bu yüzden yanlışlıkla başarısız sayılmaz.
- Sürüm 4.4.0.
## 4.3.0 — Haftalık iptal hakkı, daha zorlu gerekçeler, alaycı mesajlar
- **Haftalık hak:** Zorunlu kapanış bölgesinde (uyku saati) haftada bir kez, çok zorlu bir gerekçeyle (en az 100 karakter, 8 kelime) o gecenin kapanışı iptal edilebilir. Hak ISO haftasına göre yenilenir ve geçmişi temizlemekle sıfırlanmaz.
- **Hak bittiyse:** Çok daha zorlu bir gerekçeyle (en az 180 karakter, 14 kelime) 15 dakikalık ek süre; gecede en fazla 2 kez. Gerekçe yazarken Windows geri sayımı 5 dakikaya uzatılır; geçersiz gerekçeyle 5 denemeden sonra 10 saniyede kapanır.
- **Zorlu kapılarda aynı gerekçeyi kopyalamak yok:** Çıkış, hak ve ek süre için daha önce kullanılan (ya da neredeyse aynı) gerekçe reddedilir; ret iletisi yine aynı genel metindir.
- Diğer kapılar da sıkılaştı: susturma/erteleme/koruma kapatma en az 30 karakter ve 4 kelime, Pera'dan çıkış en az 60 karakter ve 6 kelime.
- Kapanış mesajları "kontrol bende, senin uyuman lazım :P :D" tonuna çevrildi; hak/ek süre sonrası dalga geçen yeni mesajlar eklendi.
- Uyku saatinde "Tüm Pera verisini sıfırla" kapalı. Gece sayfasında haftalık hak durumu görünür; geçmişte hak ve çıkış kayıtları listelenir.
- Sürüm 4.3.0.
## 4.2.0 — Gece kilidi: zorunlu kapanış, zor çıkış, gizli gerekçe denetimi
- **Zorunlu kapanış:** En geç kapanış saatinden (uyanıştan 6 saat önce) uyanışa kadar bilgisayar açık kalamaz. Saat çalışırken sınıra gelinirse 60 sn uyarı + `shutdown /s /f`; bölge içinde açılırsa (veya uykudan dönülürse) 20 sn'lik argolu uyarı + kapanış. Kapanış `shutdown /a` ile iptal edilirse Pera 25 sn'de bir yeniden kurar. Susturma, sessiz kip ve erteleme bunu değiştirmez.
- Geceyi iptal etme kaçışı zorunlu kapanıştan kaldırıldı (soru sorulmaz). Bölge içinde: Pera'dan çıkış, korumaları kapatma ve uyku planını değiştirme engelli. Gece rutini başlayınca (hatırlatma penceresi) uyku saatleri/akşam seçimi o gece değişmez.
- **Çıkış zorlaştı:** Tepsi > Çık her zaman gerekçe ister (en az 40 karakter), 8 sn bekletir ve kayda geçer; gevşek kipte de geçerlidir.
- **Gizli gerekçe denetimi** (`core/reasoncheck.py`): en az üç farklı kelime, gerçek Türkçe kelimeler (çekimli biçimler dahil), uydurma/klavye yığması ve tekrar elenir, cümle olması için yüklem benzeri sözcük aranır. Arayüz sayaç/ipucu göstermez; her ret "Geçerli bir sebep yazmadın." der. Susturma, erteleme, ayar kapatma ve çıkışta geçerlidir.
- Gece kapanış mesajlarına "zorunlu kapanış" ve "uyku saatinde açıldı" havuzları eklendi.
- Pera'nın Windows ile başlaması gece kilidi için gerekli: yeni kurulumda ve yükseltmede açık (bir kez; Ayarlar'dan kapatılabilir). Kurulum sihirbazı artık eski başlatma kaydını silmez; son ekranda Pera'yı başlat varsayılan olarak kapalı kalır.
- Saçma plan koruması: yatma saatinden 3 saatten fazla önce başlayacak "zorunlu bölge" (ör. 30 dk uyku planı) uygulanmaz; gündüz kapatma olamaz.
- Sürüm 4.2.0.

## 4.1.5 — Derleme sırasında bilgisayarın kapanması düzeltildi
- **Asıl neden bulundu:** `tests/test_ui_stub_smoke.py` içindeki `test_dialogs_construct_and_submit` testi, `ShutdownDialog._start_shutdown()` fonksiyonunu sahteleştirmeden çağırıyordu. Gerçek Windows'ta bu, derleme (adım 3, testler) sırasında gerçek `shutdown /s /t 5` komutunu çalıştırıyordu; hemen ardından iptal komutu (`/a`) ayrı bir süreç olarak yarışıyor, geç kalırsa bilgisayar kapanıyordu. Uygulamanın kendisi veya kurulum dosyası değil, test paketi kapatma yapıyordu.
- Test artık Windows'ta bile `shutdown_start/abort` fonksiyonlarını sahtelerle değiştirir.
- Ek güvenlik kilidi: `PERA_BLOCK_OS_SHUTDOWN=1` iken `winapi.shutdown_start/abort` hiçbir komut çalıştırmaz. Bu değişken `tests/__init__.py`, `tools/smoke_ui.py` ve `build_windows.bat` içinde otomatik ayarlanır.
- `shutdown /s` ve `/a` komutları artık eşzamanlı çalışır (sıra garantili); "subprocess is still running" uyarıları kalktı. Uygulamada "Şimdi kapat" ve hemen ardından X/Esc yarışı da böylece kapandı.
- Yeni testler: kilidin çalıştığı, komut sırasının `/s` → `/a` olduğu, kapatma çağıran her testin sahtelediği ve `build_windows.bat` içinde kilidin bulunduğu doğrulanır.
- `build_windows.bat` 4.0.0'daki çalışan yapıya döndürüldü (sanal ortamı etkinleştirir, `python` kullanır); `pip -v` çıktısı kaldırıldı (ayrıntı `pip-install.log` içinde), log okunabilir.
- Sürüm 4.1.5.

## 4.1.4
- Fixed Windows CMD parsing in the build script by removing nested quoted `FOR /F` command substitution.
- Build version is now read through a temporary text file using the isolated build interpreter.
- Retained 4.1.3 shutdown safety: no operating-system shutdown is started without an explicit user click.

## 4.1.3 — Critical safety hotfix
- Fixed automatic Windows shutdown at the bedtime deadline. Shutdown now requires an explicit click on “Şimdi kapat”.
- X/Esc cancels an already-started shutdown countdown.
- Windows auto-start defaults to off; a one-time migration disables legacy Pera auto-start.
- Installer no longer launches Pera automatically by default and removes the legacy Run registry value during upgrade.


## 4.1.2

- Windows testlerinde SQLite migration depoları geçici klasör silinmeden önce kapatılıyor; WinError 32 dosya kilidi hatası giderildi.
- Testlerde oluşturulan geçici Store bağlantıları deterministik olarak kapatılıyor; ResourceWarning gürültüsü azaltıldı.
- Derleme betiği Python 3.10–3.15 aralığını açıkça doğruluyor ve geçersiz eski sanal ortamı yeniden oluşturuyor.
- Paket sürümü 4.1.2 olarak güncellendi.

## 4.1.1 — Windows build hotfix

- Windows BAT dosyaları CRLF satır sonlarıyla kaydedildi; CMD artık komutların ilk karakterini düşürmez.
- Derleme sırasında tüm Python/pip/test/smoke/PyInstaller çağrıları doğrudan `.venv-build\Scripts\python.exe` üzerinden yapılır; sistem Python karışıklığı önlenir.
- Qt duman testi artık varsayılan olarak çalışır ve atlanamaz; başarısızsa paketleme durur.
- `run_dev.bat` aynı izole yorumlayıcıyı kullanır.

# Değişiklikler

## 4.1.0

- Günlük üç işi, sabah/akşam mini yoklama ve yerel uyanma günlüğü eklendi.
- Odak oturumuna isteğe bağlı amaç ekleme ve tamamlanınca tek satırlık kapanış notu eklendi.
- Tek tıkla açılan kompakt tepsi paneli; hızlı odak, susturma ve günlük iş işaretleme eklendi.
- Ctrl+Alt+P global odak kısayolu eklendi (başka uygulamayla çakışma halinde sessizce devre dışı kalır).
- Ana ekrandan görev tekrarı kaldırıldı; görevler Günlük sayfasında ve tepsi panelinde toplandı.
- Haftalık nötr karşılaştırma eklendi; puan, seri ve ceza yok.
- Günlük yumuşak hatırlatma bütçesi eklendi; gece kapanışı bu bütçeye dahil değil.
- Kullanılmayan içerik koruma özelliği arayüz ve çalışma akışından çıkarıldı; eski rapor tablosu SQLite şema geçişinde kaldırılıyor.
- Yeni kurulumun varsayılanı koyu tema; mevcut kullanıcı teması korunuyor.
- Navigasyonun fare tıklamasında noktalı odak çerçevesi kaldırıldı; klavye gezinmesi için sade odak göstergesi korundu.
- Pear animasyon hataları artık sessizce yutulmuyor; sprite dosyaları doğrulanıyor, hata günlüğe yazılıyor ve maskot güvenle durduruluyor.
- Pear ekran rayı taraması seyrekleştirildi; çizim ve pencere konumu yalnızca değişince yenileniyor. Animasyon önbelleği ve kare hızı düşük kaynak kullanımı için azaltıldı.
- Ayrı Pear ayar sayfası eklendi; tam ekran uygulamalarda otomatik gizlenme seçeneği var.
- Tepsiye tek tık artık ana pencere görünür olsa da hızlı paneli açar; panel açıkken kapatır.
- Kullanıcının başlattığı kapatma geri sayımında pencere X/Esc ile kapatılırsa bekleyen Windows kapatma komutu iptal edilir.
- Kullanılmayan Qt WebEngine/PDF eklentileri derleme bağımlılıklarından çıkarıldı.
- Windows uyumluluğu: `time.tzset()` bağımlılığı kaldırıldı, DST testleri açık `ZoneInfo` ile çalışıyor.
- Eski 4.0.0 SQLite v1 veritabanı şemasından yükseltme ve eski görev verisini koruma test edildi; şema yedeği WAL uyumlu SQLite backup API ile alınır.
- Bozuk SQLite bağlantısının açık kalması ve Windows'ta temp dosyasını kilitlemesi düzeltildi.
- Gerçek PySide6 duman testi tüm sayfaları, maskot penceresini, tepsi panelini ve diyalogları kapsıyor. 73 sprite PNG dosyasının manifest/kare boyutları ayrıca test ediliyor.

## 4.0.0

- Arayüz Tkinter'dan PySide6'ya taşındı; özel koyu/gündüz görünüm ve Windows uyumlu pencere çerçevesi.
- İlk açılışta yatma ve uyanma saatleri sorulur; kapanış hedefi yatma saatinden 30 dk önce, son sınır uyanıştan 6 saat öncedir.
- Susturma/erteleme için gerekçe ve gecikmeli çıkış onayı.
- ActivityWatch + Windows yedek takipçisi; PC açık/aktif/boşta süreleri ayrı.
- Odak, mola, görevler, Pear bahçesi, farkındalık anı ve yerel istatistikler.
- Maskot ekran görüntüsü almadan yalnızca pencere geometrisi kullanır.
- SQLite yerel depo, güvenli dışa aktarma, saklama süresi ve kullanıcı başına kurulum.
