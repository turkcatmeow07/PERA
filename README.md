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
| Kurulum sihirbazı | `dist-installer\\Pera-Setup-4.28.0.exe` (Inno Setup gerekir) |
| Taşınabilir paket | `dist-installer\\Pera-tasinabilir-4.28.0.zip` |
| Gerçek Qt arayüz test görüntüleri | `build\\smoke\\*.png` |

Geliştirme için `run_dev.bat` kullanılabilir. Paketleme betiği gerçek PySide6 arayüz duman testini her zaman çalıştırır; test başarısızsa EXE üretimini durdurur. Tüm komutlar `.venv-build` içindeki Python yorumlayıcısıyla çalıştırılır.

## Pear ve tarayıcı düzeltmeleri (4.28.0)

- Masada çalışan Pear'ın havada sallanan elleri kalktı; eller masanın üstünde, kitabın iki yanında dönüşümlü tıkırdar.
- Pear soldukça (`pet.wilt` açıkken) solgunluk her animasyonda görünür (yürüme, oturma, egzersiz…).
- Eklenti: kendi +18 listendeki sitelere girince "araya sayfa koy" (bekle, sonra istersen gir; sakin ya da takılan ton) ya da "yeni sekmeye gönder" seçilebilir. Adres Pera'ya gitmez; yalnızca kaç kez yönlendirildiği sayılır.
- Windows'ta bağlantı noktası başka bir programla paylaşılamaz hâle getirildi (4.27.0'da paylaşılabiliyordu).

## Tarayıcı, +18 ve arkadaş kartı (4.27.0, hepsi varsayılan kapalı)

- **Tarayıcı eşlikçisi:** `extension` klasöründeki Chrome/Edge eklentisi, açık sitenin yalnızca TÜRÜNÜ (video, sosyal medya, oyun, diğer) Pera'ya bildirir. Adres ve sayfa içeriği gönderilmez; tür eklentinin içinde hesaplanır. Pera yalnızca bu bilgisayarda dinler ve gizli bir anahtar ister. Kurulum: `extension\OKU.txt`.
- **+18 sayımı:** yalnızca eklentide kendi yazdığın sitelerde geçen süreyi sayar; sayı Windows hesabına bağlı şifreli kayıtta durur ve dışa aktarmaya, haftalık özete, arkadaş kartına girmez.
- **Arkadaş kartı:** hesap ve bulut yok; kartını metin olarak kopyalar, arkadaşın panodan eklersin. Yalnızca takma ad ve seçtiğin sayılar (haftalık odak, tamamlanan iş) girer; sıralama yoktur.
- Hepsi Ayarlar › Takip ve gizlilik'te.

## Güvence (4.26.0)

- **Yedek al / Yedekten geri yükle** (Ayarlar › Veriler): tüm veri tek zip dosyasında. Geri yükleme bir sonraki açılışta uygulanır; uyku kuralların, haftalık hakkın, ek süre sayacın, deneme kaydın ve izinsiz kapatma kayıtların **sıfırlanmaz**. Eski verin `pera.db.once-N` olarak saklanır.
- **Çökme güvenliği:** 15 dakikada 3 beklenmedik kapanma olursa Pera güvenli moda girer; kapanış geri sayımı kısaltılmaz.
- **Gözcü dakikada bir** kontrol eder (eski kurulumlarda görev açılışta yenilenir).
- **İzinsiz kapalı kalma:** Gece sayfası ve haftalık özet, Pera'nın kaç kez ve yaklaşık ne kadar kapalı kaldığını gösterir.
- **Pera'yı temizle** (yalnızca kurulmamış kopya): klasörü silmeden önce başlangıç kaydını ve gözcü görevini siler; çıkış kapısından geçer.
- **PIN (isteğe bağlı, varsayılan kapalı):** çıkış, kaldırma/temizleme ve yedekten geri yükleme öncesi sorar. Güvenlik sınırı değildir ve gece kilidindeki kapıların yerine geçmez.

## Köşe etkileşimi (4.25.0)

- **Odak Köşesi'nde "Dağıldım":** odakta köşedeki küçük düğmeye dokun; Odak sayfasındakiyle aynı kayıt.
- **`Ctrl+Alt+N`:** küçük yazı kutusu; "Aklıma takılan" ya da "Tek odak" yaz, Enter ile kaydet, Esc ile vazgeç. Kapanınca odak önceki penceresine döner.
- **`Ctrl+Alt+K`:** Odak Köşesi'ni gizle/göster.
- **Bildirim kartları** köşe penceresinin yanına, Pear'ın üstüne binmeden açılır (Windows'un kendi bildirimi taşınamaz).
- **Pear:** masa ritüeli kapalıyken odak başlayınca köşe penceresinin üstüne çıkar; pencere taşınırsa birlikte taşınır.

## Plan ve ölçüm (4.24.0)

- **Gün tipine göre plan:** Plan sayfasında hafta içi, hafta sonu ve "bugün özel" için ayrı odak planı, odak süresi, mola ve ekran bütçesi (varsayılan kapalı; 0 = Ayarlar'daki değer). Uyku saatlerine ve gece kilidine dokunmaz.
- **Önümüzdeki 7 gün:** işi bir güne ata; günü gelene kadar bugünün yerlerini doldurmaz.
- **Kendi sabit saatlerin:** ders, vardiya, namaz gibi saatleri sen yazarsın; Pera günü bloklara böler ve odağın sığmıyorsa söyler. Hiçbir vakit çekilmez.
- **Geçmiş › Gün dokusu ve raporlar:** aylık gün dokusu takvimi (enerji / zor gün), etki raporu, seçtiğin oyunların süresi, haftalık kart (PNG kaydet ya da kopyala). Her şey yerelde; kartta yalnızca sayılar var.

## Hareket molası ve yeni gezinme (4.23.0)

- **Hareket molası ayrıdır:** Odak sayfasında kendi sekmesi var (Oturum · Hareket molası · Ayarlar). 90 dk'lık odakta ana sayaç 90:00'dan geriye sayar, altında "Hareket molasına 24:10" yazar; hareket molası gelince odak süresi durur, mola bitince kaldığı yerden devam eder. Hareket molasında roller yer değişir: büyük sayı molanın kalanı, küçük satır "Odak 60:00 · bekliyor".
- **Sakin uyarı:** Hareket molasına son 5 ve 1 dakika kala kısa, alçak bir ses çalar ve köşe penceresindeki satır yumuşakça belirginleşir. Kart, bildirim ya da pencere açılmaz. Her eşik ve ses ayrı kapatılır; sunumda ve uyku saatinde ses çalmaz.
- **Daha anlaşılır menü:** Bugün · Plan · Odak · Gece | Geçmiş · Pear | Bildirimler · Ayarlar. Her sayfa amacını tek cümleyle söyler; Ayarlar 5 sekmeye ayrıldı, disiplin kipi Gece sayfasına, hatırlatmalar ve ekran bütçesi Ayarlar'a taşındı, Sağlık kontrolü Ayarlar › Sistem ve bakım içine girdi.
- **Bul ve anla:** Menünün üstündeki arama kutusu (Ctrl+K, yalnızca pencere açıkken) sayfaları ve ayarları Türkçe karakter gözetmeden bulur; zor ayarların yanındaki **i** düğmesi ne yaptığını, ne zaman açılacağını ve neye dokunmadığını kısaca söyler.
- **Hareket seviyesi:** Tam · Sakin · Kapalı. Windows'ta animasyonlar kapalıysa Pera ilk açılışta Sakin başlar. Menü göstergesi yaylanarak kayar, sayfalar kısa solmayla açılır.

## Gece kilidi (4.23.0)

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
- **Oturum modu (hareket molası).** Seçtiğin odak süresi net çalışma süresidir; uzunsa araya kısa hareket molaları girer (90 dk → 30 + 30 + 30 dk, aralarda 5 dk, sonda 15 dk mola). Hareket molasında sayaç durur, kartta "kalk, yürü, su iç" yazar, "Atla" ile geçilebilir; kapatmak gerekçe istemez, kapalıyken odak tek parça sürer ve sondaki mola yine gelir. Pera hareketi ölçemez, metinler öneridir; süreler ayarlanabilir varsayılandır, tıbbi bir kural değildir. Odakta köşe penceresinde 5 dakikada bir kısa söz görünür (kapatılabilir), molada nefes düzeni 4-6 ya da 4-7-8 seçilebilir.
- **Pear ve tam ekran uygulamalar.** Pear sayfasında "Tam ekranda" için üç seçenek: **gizle** (varsayılan, eskisi gibi), **tam ekran uygulamalarda göster** (WhatsApp gibi uygulama olduğu anlaşılan tam ekran pencerelerde Pear ekranın alt kenarından dakikada bir 10 saniye bakar; oyun ve sunumda yine gizli) ve **yalnızca oyun ve sunumda gizle**. Tam ekran uygulamanın içeriğini okumaz: yalnızca Windows'un bildirim durumuna ve ön plandaki pencerenin sınıf adına bakılır (başlık ve içerik okunmaz). Pear görünmüyorsa Sağlık kontrolü sayfasındaki **Pear raporunu kopyala** düğmesi nedenini gösteren kısa bir rapor üretir. Pear görünürken başka bir pencerenin altında kalırsa odağı çalmadan yeniden en üste alınır (kapatılabilir).
- **Pear'ın hayatı.** Pear canlı bir pet gibi davranır ve kendi başının çaresine bakar: tokluk, enerji, hareket ve ilgi ihtiyaçları vardır; ruh hâline göre neşeli, meraklı, uykulu ya da huysuz görünür. Gün saatine göre kendi kendine çay içer, simit yer, ayran içer, çekirdek çıtlatır; kışın üşür. Uzun süre ilgi görmezse ya da hareket molaları art arda atlanırsa en çok 2 dakika somurtur, okşayınca hemen barışır. Hareket molasında seksek ve ip atlama gibi mahalle oyunları da oynar (skor yok). İsteğe bağlı **solma** (varsayılan kapalı): 90 dakikadan uzun süre hareket molası vermezsen Pear yavaş yavaş solar, tek bir hareket molası onu toparlar; ölmez, hiçbir şey kaybolmaz. Odakta, uyku saatinde, sunumda ve "zor gün"de Pear bunların hiçbirini yapmaz. Hepsi yerel ve internetsizdir; Pera ya da Pear kapalıyken ihtiyaçlar ilerlemez. Ayarlar: Pear sayfası > "Pear'ın hayatı".
- **Pear'ı tutma ve hareket molası.** Pear'ı gövdesinden tuttuğunda imleç tuttuğun noktada kalır (sıçrama yok) ve gövdeden tutulmuş hâliyle sallanır; yaprağından tutarsan eskisi gibi saptan sarkar. Hareket molasında Pear belirgin çıkıp egzersiz yapar (açma-kapama, kol çevirme, çömelme, esneme, boyun, pazı, su yudumlama), molanın sonunda nefes nefese kalıp toparlanır; "Atla" ile ya da kısayolla geçebilirsin, hiçbir şey engellenmez. Pera hareketi ölçemez; Pear yalnızca öneriyi gösterir. Pear'ın duyguları (kıkırdama, kahkaha, korku, ağlama vb.) yalnızca kendi olaylarından doğar (çok dürtülme, yüksekten düşürülme gibi), aynı duygu 10 dakikada bir en çok bir kez görünür, günde en çok 12; odakta, uyku bölgesinde ve sunumda hiç görünmez. "Bugün zor bir gün" işaretliyse Pear sakin kalır.
- **Odakta masa kurma ritüeli (Pear sayfasında açılıp kapanır, varsayılan açık).** Odak başlayınca Pear masayı iterek getirir, sandalyeyi bırakır, kitabı açar, masaya oturur ve gözlüğünü takıp çalışır (en çok ~6 sn; tıklarsan atlanır). Masa, Odak Köşesi'nin ekran ortasına bakan tarafında kurulur. Hareket molasında masa kalır: gözlük çıkar, Pear iner ve masanın yanında mat üzerinde egzersiz yapar; yeni blok başlarken geri oturur. Ritüelin tersi (kitap kapanır, sandalye kalkar, masa itilerek götürülür) yalnızca oturum tamamen bitince oynar. Odakta Pear başka bir şey yapmaz. Hareketi azalt açıksa geçiş yok, hazır sahne sabit görünür.
- **Odak ölçümleri.** Odak amacını yazıp Başlat'a basana kadar geçen süre ("planlama süresi"), odakta tek dokunuşluk **Dağıldım** düğmesi (kaç kez ve ilk dağılmanın başlangıçtan kaç dakika sonra olduğu) ve buradan çıkan ortalama kesintisiz odak süresi Odak sayfasında ve haftalık özette görünür. Pera dağılmayı ölçemez; sayılar senin dokunuşlarındır, metin suçlamaz. Odak bitince kapanış notu için "kaynağı kapat, 2 dakika ne hatırladığını yaz" önerilir; bu not bir sonraki odakta "Kaldığın yer" olarak gösterilir (48 saat içinde, bir kez). Notlar ve amaçlar varsayılan dışa aktarmaya ve haftalık özete girmez; yalnızca sayılar girer.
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
