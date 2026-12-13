# Changelog

## 4.28.0 — Pear ve tarayıcı düzeltmeleri
Sahibin Windows derlemesi 4.27.0'da 3 testte durdu (`test_tur14`); ikisi gerçek hata çıktı.
- **Düzeltme (güvenlik): köprü bağlantı noktası paylaşılabiliyordu.** Windows'ta `ThreadingHTTPServer` varsayılan `SO_REUSEADDR` ile aynı noktaya ikinci bağlanmaya izin verir (başka bir program noktayı çalabilirdi). `webbridge._Server`: `allow_reuse_address=False` + `SO_EXCLUSIVEADDRUSE`.
- **Düzeltme: WinError 10053.** Erken reddedilen (403/404/400) isteğin gövdesi okunmadan bağlantı kapanınca Windows isteği sıfırlıyordu; gövde artık en çok 4096 bayt okunup atılıyor.
- **Pear çalışma elleri:** `working`/`working_glasses` karelerinde gövdeden ayrı yüzen iki el dönüşümlü iniyordu ("havada el sallama"). Eller silindi (`tools/gen_work_still.py`; orijinaller `assets/pear/sprites_src/`), masa sahnesine düzensiz tıkırdayan `hands_type` propu eklendi (`ritual._hands`; reaksiyon ve ayakta pozlarda yok). Manifest/animasyon adları değişmedi.
- **Solma her animasyonda:** `SpriteBank.wilt` (0–3) + `apply_wilt` renk katmanı; `wilt_*`/`recover_perk` kendi çizimleri olduğu için hariç. Önbellek anahtarına solma seviyesi eklendi (`test_sprite_bank` güncellendi). Yapılmayan: solmada yaprak sarkması/gövde kırışması (yalnızca renk), kış bere/patik katmanının her animasyona bindirilmesi.
- **+18 araya giren sayfa (eklenti 1.1.0):** eklenti seçenekleri: yalnızca say / araya sayfa koy (`pause.html`: bekleme 5–120 sn, sakin ya da takılan ton, "Geri dön" yeni sekmeye, "Yine de gir" 10 dk geçiş izni) / doğrudan yeni sekme. Pera'ya yalnızca `{"cat":"adult","ev":"redirect|proceed"}` sayacı gider; şifreli blokta `{s,r,p}`. Ayarlar'da "araya giren sayfa N kez açıldı, M kez bekleyip girdin".
- Test sayısı 936 → 953 (`test_pear_fix` 11, `test_tur14` +6; `test_sprite_bank` anahtar güncellemesi). Windows'ta doğrulanmadı: eklenti yükleme, `chrome://newtab/` yönlendirmesi (Edge), DPAPI.

## 4.27.0 — Kapsam kapısındakiler (Tur 14)
Sahibin açık onayıyla (K-45) üç özellik; hepsi varsayılan kapalı. Önce `docs/PRODUCT_SCOPE.md`, `docs/SECURITY.md` ve gizlilik testleri güncellendi. Gece kilidine, çıkış kapısına, gözcüye dokunmaz.
- **Tarayıcı eklentisi:** `extension/` (Manifest V3, Chrome/Edge, gizli pencerede kapalı). Site türü (`video|social|game|adult|other`) eklentinin içinde hesaplanır; Pera'ya yalnızca `{"cat": ...}` gider, adres/başlık gitmez. Pera tarafı `activity/webbridge.py`: yalnızca `127.0.0.1`, gizli anahtar (`X-Pera-Token`), gövde ≤ 256 bayt, `cat` dışındaki alanlar okunmaz, CORS başlığı yok. Türe göre günlük saniye `meta` `web:<gün>` (≤ 60 gün). Saf mantık `core/webcat.py`, kayıt `core/webtrack.py`.
- **+18 sayımı:** yalnızca eklentide kullanıcının KENDİ listesindeki sitelerde süre sayılır (yerleşik +18 listesi yok). Sayı Windows DPAPI ile şifrelenir (`winapi.dpapi_protect`), `web_adult:<gün>`; şifrelenemezse (Windows dışı) kalıcı yazılmaz. Kapatınca kayıtlar silinir. Dışa aktarma, haftalık özet ve arkadaş kartında yok.
- **Arkadaş kartı (`core/friendcode.py`):** `PERA1.<base64>.<sağlama>` metni; takma ad + seçilen sayılar (haftalık odak dk, tamamlanan iş). Panodan eklenir, en çok 5 arkadaş, kendi kartın eklenmez, sıralama/yarış yok. Hesap/bulut yok.
- **Ayarlar › Takip ve gizlilik:** üç yeni bölüm; ayar bölümleri `web` (`enabled, port, token, adult_level`) ve `friends` (`nick, self_id, share_focus, share_tasks`). Şema değişmedi. `pera.spec` `datas`'ya `extension` eklendi.
- Test sayısı 905 → 936 (`test_tur14` 31: gerçek yerel bağlantıyla köprü testi, yanlış anahtar/yük/yol/yöntem, +18 şifreli kayıt, arkadaş kartı kuralları, ayar doğrulama, gizlilik sınırları: `http.server` yalnızca `webbridge.py`'de, eklenti yalnızca 127.0.0.1'e `{cat}` gönderir).
- **Yapılmayan:** QR ile kart, +18 için "duraklama/hatırlatma" basamağı (yalnızca sayım var), haftalık özete/Geçmiş sayfasına tarayıcı süresi grafiği (yalnızca Ayarlar'da bugünün özeti), Firefox eklentisi, eklenti mağaza paketi. Windows'ta doğrulanmadı (DPAPI, eklenti yükleme, bağlantı noktası çakışması, tarayıcıdan gerçek sinyal).

## 4.26.0 — Güvence (Tur 13)
Yedekleme, çökme güvenliği, daha sık gözcü, kapalı kalma süresi, taşınabilir temizlik ve isteğe bağlı PIN. Gece kilidini, çıkış kapısını, haftalık hakkı ve deneme haftasını gevşetmez.
- **T13.1 Yedekleme (`core/backup.py`):** Ayarlar › Veriler: "Yedek al" (SQLite yedekleme API'siyle tutarlı `pera.db` + `settings.json` + manifest, zip) ve "Yedekten geri yükle". Geri yükleme canlı veriye dokunmaz: `restore_pending.zip` bırakılır, Pera bir sonraki açılışta Store açılmadan önce uygular. K-06: korunan ayarlar (`integrity.PROTECTED`) şimdiki değerinde kalır; `trial`, `kills`, `pass:*`, `grace:*`, korunan ayar özeti, `snooze_records`, `night_state` şimdiki veritabanından taşınır. Eski veritabanı `pera.db.once-N`. Daha yeni şemalı yedek, bozuk zip ve yabancı dosya reddedilir. PIN açıksa geri yüklemeden önce sorar.
- **T13.2 Çökme güvenliği (`core/crashguard.py`):** `starts.json` (veritabanından ayrı) her açılışı ve temiz kapanışı kaydeder; 15 dk içinde ≥ 3 temizlik dışı kapanış = güvenli mod (`Brain.safe_mode`): `KILLED_COUNTDOWN_S` (5 sn) kısaltması uygulanmaz, normal geri sayım kalır, bildirim verilir. Bölge kuralı değişmez.
- **T13.3 Gözcü 1 dk:** `GUARD_INTERVAL_MIN` 5 → 1; kurulu görev kimliği `yol|aralık` (`guard.stored_key`), eski kayıt açılışta yeniden kurulur. Metinler (Gece, Sağlık, ℹ) güncellendi.
- **T13.4 İzinsiz kapalı kaldı:** `Brain.kill_downtime_s`; Gece sayfası ve haftalık özet "toplam yaklaşık N dk kapalı kaldı" der (kayıt çözünürlüğü: son canlı işaretinden yeniden açılışa).
- **T13.5 Taşınabilir temizlik:** Ayarlar › Sistem ve bakım: kurulmamış kopyada "Pera'yı temizle" (başlangıç kaydı + `Pera Guard` görevi silinir, `launch_on_login` kapanır, Pera çıkış kapısından geçip kapanır; veri korunur). Klasör zaten silinmişse yetim kayıt Pera tarafından silinemez (çalışmıyor); bu yüzden önce temizlemek önerilir.
- **T13.6 PIN (`core/pin.py`, K-11):** 4–8 rakam, PBKDF2-SHA256 (120.000 tur, rastgele tuz), 3 yanlış → 30 sn bekleme. Çıkış, kaldırma, temizleme, yedekten geri yükleme ve PIN değişikliği/kaldırma öncesi sorulur; mevcut gerekçe/bekleme kapıları aynen durur (çıkış kilitliyken PIN sorulmaz, kapı zaten kapalı). "PIN'i unuttum": gerekçe yazılır, kayda geçer, PIN silinir. Varsayılan kapalı, korunan ayar değil, güvenlik sınırı değil. Yeni ayar bölümü `security`.
- Test sayısı 887 → 905 (`test_tur13` 18; `test_guard` iki test 1 dk ve yeni görev kimliğine, `test_maintenance` sahte denetleyiciye `require_pin` eklendi).
- **Yapılmayan:** çökme sonrası otomatik "güvenli yeniden başlatma" ekranı, Ayarlar sayfasının PIN ile kilitlenmesi, silinmiş klasörden kalan yetim kaydı temizleme aracı. Windows'ta doğrulanmadı (1 dk gözcü görevi, dosya seçici, açılışta geri yükleme, PIN kutusu odağı).

## 4.25.0 — Köşe etkileşimi (Tur 11)
Odak Köşesi artık yazı yakalar, "Dağıldım" der, bildirimlere yer açar ve Pear'ın üstüne çıkabildiği bir yüzey olur. Gece kilidine, çıkış kapısına, gözcüye dokunmaz.
- **T11.0 Hareket etiketi:** hareket molasında köşe etiketi "Hareket" (4.23.0'da yapılmıştı; kayda geçti).
- **T11.0a "Dağıldım" köşede:** odakta, normal boyutta sağ üstte küçük "Dağıldım" metni; tek dokunuş Odak sayfasındakiyle aynı kaydı yapar (5 sn çift dokunuş tek), köşede kısa süre "Not aldım" yazar. Mini boyutta ve molada yok.
- **T11.3 Yakala kutusu (`Ctrl+Alt+N`):** küçük, odak alan pencere (`ui/capture.py`, mantık `core/capture.py`). İki tür: "Aklıma takılan" (≤ 90 karakter, 50 sınırı dolunca reddeder ve söyler) ve "Tek odak" (süren odağın amacı, ≤ 80; yalnızca odak sürerken). Enter kaydeder, Esc vazgeçer; kapanınca odak önceki pencereye geri verilir (`winapi.foreground_handle/restore_foreground`: yalnızca tutamaç sayısı, başlık/içerik okunmaz). Köşede kısa onay.
- **T11.4 Kısayollar:** `Ctrl+Alt+N` yakala kutusu, `Ctrl+Alt+K` Odak Köşesi'ni göster/gizle (`corner.enabled` ayarını çevirir). Başka uygulama tutuyorsa Sağlık sayfasında "N ✖"/"K ✖" görünür.
- **T11.1/T11.2 Bildirim yerleşimi:** kart Odak Köşesi açıkken onun ekran ortasına bakan yanına, Pear dikdörtgenine binmeden yerleşir (`core/corner.toast_stack`); köşe kapalıyken eski sağ alt konum. Köşe penceresi kart açıkken kaybolmaz. **Windows'un kendi bildirimi taşınamaz** (K-08).
- **T11.5 Pear algısı:** odakta ve **masa ritüeli kapalıyken** (`pet.desk` kapalı, hareketi azalt kapalı) Pear yürüyüp zıplayarak Odak Köşesi'nin üstüne çıkar (`PetBody.goto_surface`, `set_extra_rails`; sıçrama menzili yalnızca bu hedef için gevşer, rastgele dolaşma açılmaz). Widget ≤ 12 px oynarsa Pear yerinde kalır, daha fazla oynarsa birlikte taşınır, kaybolursa doğal düşer (`surface_follow`). Mevcut ray toleransı (−8…+12) değişmedi. Masa açıkken Pear masada çalışır (K-26).
- Test sayısı 873 → 887 (`test_tur11` 14). Smoke: köşe "Dağıldım" ve yakala kutusu PNG'leri gözle kontrol edildi.
- **Yapılmayan:** Pear'ın yüzeyde `working` dışı tepkileri (odak bitince `done`+`cheer` zaten var), kart açıkken Pear `alert` tepkisi, kartta kalan süre satırı, "Dağıldım" için Pear `approval` tepkisi. Pear köşeye normal yürüyüş hızıyla gider (uzaksa yavaş). Windows'ta doğrulanmadı (yakala kutusunun odak iadesi, `Ctrl+Alt+N/K` çakışması, Pear'ın widget'a çıkışı ve sürüklenince taşınması, çoklu monitör, bildirim yerleşimi).
## 4.24.0 — Plan ve ölçüm (Tur 10)
Gün tipine göre plan, ileri tarihli plan, kendi sabit saatlerin, oyun süreleri, haftalık kart, etki raporu ve gün dokusu takvimi. Hepsi yerel; gece kilidine, çıkış kapısına, gözcüye dokunmaz.
- **Gün tipine göre plan (T10.1):** Plan sayfasında hafta içi / hafta sonu / "bugün özel" için ayrı odak planı, odak süresi, mola süresi ve ekran bütçesi (`core/daytype.py`, ayar `daytype`, varsayılan kapalı; 0 = o alanda Ayarlar'daki değer). Odak süresi ve mola `Brain._focus_cfg()` ile ezilir (kayıtlı ayar değişmez), ekran bütçesi `screen_limit_s`'ten geçer, günün planı kullanıcı yazmadıysa gün tipinden gelir (kaydedilmez, gösterilir). "Bugün özel" işareti yalnızca o güne özeldir.
- **Önümüzdeki 7 gün (T10.2):** işi bir güne ata; günü gelene kadar bugünün üç yerini ve açık işleri doldurmaz (`tasks.plan_day`, `store.task_list(…, today)` / `task_upcoming`). "Bugüne al" ve "Sil" var.
- **Kendi sabit saatlerin (T10.7):** ders, vardiya, namaz gibi kullanıcının yazdığı saatler (`anchors` tablosu, en çok 20, günlere göre). Gün bloklara bölünür; Odak sayfasında "Şimdi: Ders (09:00–12:00)" ve seçilen odak sıradaki sabit saate sığmıyorsa nazik uyarı (engel yok). Vakit çekilmez, ağ yok (`core/anchors.py`).
- **Oyun süreleri (T10.3):** kullanıcı oyunların uygulama adını kendisi seçer (`games.apps`); yalnızca zaten toplanan ön plan exe adı kullanılır, başlık/URL okunmaz (`core/gamestats.py`). Geçmiş › Gün dokusu ve raporlar.
- **Haftalık kart (T10.4):** son 7 günün odak, temiz gece, ekran, telefon, mola, oyun ve enerji özeti küçük bir PNG olarak kaydedilir ya da panoya kopyalanır (`core/cardstats.py`, `ui/cardview.py`); yalnızca sayılar, ağ yok, kendiliğinden gönderilmez.
- **Etki raporu (T10.5):** geç gece/temiz gece, telefon süresi ve enerji ile ertesi günün (ya da aynı günün) odağı arasında nötr birliktelik satırları; her grupta en az 3 gün, yalnızca ardışık günler eşleşir, iki grupta da odak yoksa satır yok; neden-sonuç iddiası yok (`core/effects.py`, `core/history_views.py`).
- **Gün dokusu takvimi (T10.6):** aylık hücreli takvim; renk = Plan sayfasında işaretlenen enerji (1-5, `daily_checkins.energy`) ya da zor gün; işaretsiz gün eksik sayılmaz, seri/puan yok (`core/tiles.py`).
- **Şema 10:** `tasks.plan_day`, `daily_checkins.energy`, `anchors` tablosu; geçiş + `.v9.bak` yedeği testli. Yeni alanlar varsayılan dışa aktarmaya ve haftalık özete girmez.
- **Düzeltme:** "Tüm veriyi sil" (`wipe_everything`) Tur 8'den beri `deadlines` tablosunu silmiyordu; `deadlines` ve yeni `anchors` listeye eklendi (testli).
- **Arayüz:** Geçmiş sayfası iki sekmeli (Kullanım · Gün dokusu ve raporlar); Plan sayfasına Gün tipi, Önümüzdeki 7 gün, Sabit saatler, Bugünün enerjisi bölümleri; arama dizinine ve ℹ metinlerine yeni girişler.
- Test sayısı 830 → 873 (`test_tur10` 43). Smoke: Plan (tam) ve Geçmiş › Gün dokusu ve raporlar, haftalık kart PNG'leri gözle kontrol edildi.
- **Yapılmayan:** yıllık/Voronoi gün dokusu görünümü (yalnızca aylık ızgara), namaz vakti hesabı (kullanıcı kendisi yazar), kartın paylaşım düğmesi (yalnızca kaydet/kopyala), gün tipinde ayrı mola profili (yalnızca mola süresi), ileri tarihli planı tepsi panelinde gösterme. Windows'ta doğrulanmadı (tarih seçici, dosya kaydetme penceresi, pano görseli, uzun sayfaların düzeni).
## 4.23.0 — Hareket molası ayrı; daha anlaşılır arayüz (K-40, K-41)
Sahibin isteği: hareket molası ayrı bir kavram olsun, ana sayaç toplam çalışma süresini saysın, molaya 5 ve 1 dk kala sakin uyarı gelsin; menü ve ayarlar anlaşılır, aranabilir olsun.
- **Sayaç modeli (K-40):** bölünmüş oturumda ana sayaç kalan **net** çalışma süresidir (90:00'dan geriye), altında "Hareket molasına mm:ss"; hareket molasında roller yer değiştirir ("Odak 60:00 · bekliyor"). Köşe penceresi, Odak sayfası halkası ve Bugün sayfası aynı modeli gösterir; ilerleme çubuğunda hareket molası çentikleri, "Bitiş HH:MM" (hareket molaları dahil). Bölme hesabı ve kayıtlar değişmedi (`core/session.py`, blok satırları). Yeni saf mantık: `core/sessionclock.py`.
- **Uyarılar:** hareket molasına son 5 dk (tek yumuşak ton) ve son 1 dk (iki kısa ton); kart/bildirim/pencere yok. Her eşik blok başına bir kez; geç kalınmışsa (uygulama sonradan açıldı, bilgisayar uyudu) sessizce atlanır. Ayarlar: `focus.move_warn_5`, `move_warn_1`, `move_warn_sound` (varsayılan açık). Ses bitiş sesinden ayrı (daha kısa, yarı genlik); sunumda, tam ekran oyunda ve uyku bölgesinde çalmaz.
- **Odak sayfası sekmeleri:** Oturum · Hareket molası · Ayarlar. Hareket molası sekmesinde canlı plan şeridi, ayarlar ve uyarılar ("Dinle" düğmeleri). Hatırlatmalar (akıllı mola, göz, su, yürüyüş), ekran bütçesi ve Windows odak modu Ayarlar sayfasına taşındı.
- **Gezinme (K-41):** menü Bugün · Plan · Odak · Gece | Geçmiş · Pear | Bildirimler · Ayarlar; her sayfada amaç cümlesi; Gece sayfası Bu gece · Plan ve kilit · Geçmiş sekmeleri ve **Disiplin kipi** (Ayarlar'dan taşındı); Ayarlar 5 sekme; Sağlık kontrolü "Sistem sağlığı" adıyla Ayarlar › Sistem ve bakım altında (menüden çıktı). Ayarın değeri ve korumalı ayar yolu (guarded_toggle, iki-yere-yazma) değişmedi.
- **Arama ve bilgi:** menü üstünde arama (Ctrl+K, yalnızca pencere açıkken; genel kısayol değil), `core/navmap.py` dizini; ayar satırlarında **i** bilgi düğmesi (`core/helptext.py`, tıkla/Enter ile açılır, Esc kapatır).
- **Hareket seviyesi:** Tam · Sakin · Kapalı (`ui.reduce_motion` + yeni `ui.transitions`); Windows animasyonları kapalıysa ilk açılışta Sakin (`ui.os_motion_checked`). Yeni `core/motion.py` (yay fiziği, eğriler); menü göstergesi yayla kayar, sayfa geçişi kısa solma (Sakin'de yarısı, Kapalı'da anlık). Pear sayfasında hareket kısıtlıyken açıklayıcı not ("Pear masayı getirmiyor" şaşkınlığının nedeni).
- Test sayısı 769 → 830 (`test_sessionclock`, `test_nav_motion`). Smoke: oturum durumları, Odak/Gece/Ayarlar sekmeleri, arama ve bilgi balonu PNG'leri.
- **Yapılmayan:** Odak Köşesi boyut morph'u, Pear akıcı yürüme (ölçümle), ritüelin "Sakin" kısa solma varyantı, arayüz ve Pear hareketinin ayrı ayarı, Geçmiş sayfasına ilişki raporu taşıma. Windows'ta doğrulanmadı (ses seviyesi/sakinliği, animasyon akıcılığı, Ctrl+K, ℹ balonu konumu).
## 4.22.2 — Masa sahnesi yalnızca engellenince kayar (K-39)
- **Yerleşim kuralı değişti:** masa sahnesi bir kez yerleşir ve **yalnızca Odak Köşesi pencereye değerse** kayar. Köşe üstte ya da altta, ekranın neresinde olursa olsun, sahnenin taban çizgisindeki bandına girmedikçe sahne yerinde durur (eskiden sahne köşenin x konumunu her zaman izliyordu: köşeyi üstte sola sürüklesen bile Pear kayıyordu).
- Köşe sahneye değince sahne bulunduğu tarafa **yumuşakça** kayar (anında zıplamaz; hareketi azaltta anında). Köşe uzaklaşınca sahne geri gelmez, yerinde kalır. Sahne ekranın kenarına dayanıp yer kalmazsa köşenin öbür yanına geçer; yani köşe ekranın yarısını aşınca sahne sağa da kayabilir.
- İlk yerleşim: köşe alt bandındaysa onun ekran ortasına bakan yanı (eskisi gibi); üstteyse köşe sütununun dibi. Tuval, sahne ekranın sol yarısındaysa aynalanır (Pear en yakın ekran kenarından çıkar); artık köşe adına değil konuma bağlı.
- Pear sayfasındaki "Odakta masa kurma" açıklaması güncellendi: Hareketi azalt açıksa ritüel bilerek oynamaz (masa hazır görünür).
- Test sayısı 760 → 769 (`test_ritual`: `PlaceSceneTests`; `test_pet_stage_ui`: köşe taşıma senaryosu).
- Windows'ta doğrulanmadı.

## 4.22.1 — Masa ritüeli düzeltmesi: ışınlanma ve örtülme
Sahip "masa ritüeli olmuyor, Pear direkt masaya geçiyor, masa ışınlanıyor" dedi. İnceleme (gerçek Brain + gerçek odak başlatmasıyla sahne zaman çizelgesi) iki gerçek kusur buldu:
- **Pear ışınlanıyordu:** ritüel başlarken Pear bulunduğu yerden değil, masa yerinde (0,3 sn saydamlıktan) beliriyordu; yani asıl Pear kayboluyor, masanın yanında yeniden çıkıyordu. Şimdi Pear bulunduğu yerden koşarak ekran dışına gider; sahne penceresi onu kapsayacak kadar uzar (`Site.lead`), koşu süresi mesafeye göre 1,2–5 sn (toplam ≤ 12,7 sn; konum bilinmezse eski saydamlıkla belirme).
- **Koşu ve masa Odak Köşesi'nin arkasında kalıyordu (büyük olasılıkla Windows'ta görünen neden):** Odak Köşesi pencere odak başlayınca Pear penceresinden sonra açılır ve ikisi de "her şeyin üstünde" olduğundan köşe penceresi sağ kenara doğru koşuyu ve masanın girişini örtüyordu; Pear köşenin arkasında kaybolup masayla birlikte köşenin yanında "beliriyordu". Şimdi giriş sırasında Pear penceresi 0,4 sn'de bir en üste alınır (odak çalmadan).
- **Tanı:** Pear raporuna (Sağlık sayfası) "Masa sahnesi" satırları eklendi: istenen durum, mevcut durum, `pet.desk`, hareketi azalt, odak bağlamı, pencere boyutu, uzatma ve son sahne geçişleri. Ritüel yine başlamazsa neden bu satırlardan okunur.
- Not: Ayarlarda "Hareketi azalt" açıksa ritüel bilerek yoktur (masa anında kurulur); bu bir hata değildir.
- Test sayısı 752 → 760 (`test_ritual`: gerçek konumdan başlama, `lead`, tuval dönüşümü; `test_pet_stage_ui`: uzak Pear, üste alma, rapor).
- Windows'ta doğrulanmadı.

## 4.22.0 — Günlük plan dokunuşları (Tur 8)
- **Taban hedef (T8.1):** günün her işine isteğe bağlı "en kötü günde yapılacak minimum" yazılır (işin yanındaki "Taban" düğmesi). "Bugün zor bir gün" işaretliyken iş bu küçük hâliyle gösterilir.
- **Geri dönüş kartı (T8.2):** dün bilgisayar normal açıktıysa ama dün tamamlanan odak ve iş yoksa, ertesi sabah (uyanış saatinden sonra, 21'e kadar) tek kart: "Dün aksadı, sistem bitmedi." + bugünün taban hedefi. Günde en çok bir kez; odakta ve uyku bölgesinde gelmez; yeni kullanıcıya gelmez; seri/ceza yok; `daily.comeback` ile kapatılır.
- **Plan ve gerçek (T8.3):** Günlük sayfasında "Bugünün odak planı"; yanında gerçek odak süresi ve nötr oran ("planın %80'i"). Haftalık özete planlı günlerin ortalaması eklendi.
- **Sınav ve teslim geri sayımı (T8.4):** ad (≤ 40 karakter), tarih ve toplam hedef süre; kalan gün ve günlük pay (hedef ÷ kalan gün). En çok 20; tarihi geçenler arşive taşınır (en yeni 30 saklanır). Adlar varsayılan dışa aktarmada ve haftalık özette yok.
- **Yatış öncesi geri sayım (T8.5):** kafein, son yemek, son içecek, ekranı kısma için kendi süren ("yatıştan X dk önce", varsayılan 6-3-2-1) ya da sabit saatin; her biri ayrı açılıp kapanır, **varsayılan kapalı**. Saat gelince tek kart (pencere 10 dk; kaçarsa eski kart gelmez); odakta ve gece kapanış döneminde susar. Pera ne yaptığını göremez: metin yalnızca saatten söz eder, tıbbi iddia yok.
- **Şema 9** (yeni sütun/tablo, veri silinmez; yükseltme yedeği alınır): `tasks.floor_text`, `daily_checkins.plan_focus_min`, `deadlines`.
- Test sayısı 717 → 752 (`test_tur8` 35 yeni). Eski şema testleri şema 9 eklentilerini de geri alacak şekilde güncellendi.
- Windows'ta doğrulanmadı: Günlük sayfasındaki yeni bölümlerin gerçek yazı tipiyle düzeni, tarih seçici, kartların gerçek bildirimle görünümü ve gate/sessiz kip etkileşimi.

## 4.21.0 — Masa ritüeli v2: ekran dışından masa, yüksekte oturma, rahatsız etme tepkisi (T11.6b)
- Odak başlayınca Pear ekran kenarının dışına koşar, kısa süre görünmez kalır, masayı sola iterek getirir; sonra sandalye düşer, Pear sıçrayıp oturur, kitap açılır, gözlük takılır (≈10,4 sn, üst sınır 14; tıklayınca atlanır; hareketi azaltta anlık). Giriş sırasında Pear penceresi ekran kenarına kadar uzar (şeffaf, yalnızca çizilen parçalar tıklanır), oturunca normal sahne boyuna döner. Çıkış ritüeli (masayı sola iterek götürme) değişmedi.
- Oturan Pear sandalyede 10 sprite px yüksekte durur (4.20.0'da taslaktaki yükseklik koda taşınmamıştı; ayakta durduğu seviyede oturuyordu). Sıçrama varışı/kalkışı bu yüksekliğe göre.
- Odakta masada otururken Pear'a tıklayınca "rahatsız etme" tepkisi: 1. tıklama `impatient`, 2. `grumpy`, 3. ve sonrası `sulk_back` (60 sn içinde sayılır; tepki sırasında tıklama yok sayılır; sonra gözlük parıltısıyla işe döner). Yalnızca kullanıcının tıklamasına karşılık; hareketi azaltta ve hareket molasında yok; odak, mola, gece kilidi etkilenmez. Geçiş sürerken tıklama eskisi gibi atlar.
- Duygu geçişi mantıklı hale geldi: arka arkaya dürtülen Pear artık neşeden doğrudan ağlamaya atlamaz; sıra kıkırdama (3), sevgi (5), kahkaha (7), huysuzlanma (10, `grumpy`, sonra kendi nefesiyle toparlanır), ağlama (13+, sonra toparlanır). Negatif duygu hep toparlanmayla biter.
- Yeni çizim yok; mevcut sprite ve proplar kullanıldı. Toz katmanı ve lamba hâlâ kullanılmıyor.
- Test sayısı 696 → 717 (`test_ritual`: oturma yüksekliği, getirme, tıklama tepkisi, uzun tuval yerleşimi; `test_pet_stage_ui` güncellendi). Mevcut testlerdeki sabit zamanlar yeni giriş süresine göre kaydırıldı (davranış kararı değişti: giriş 5,9 → 10,4 sn).
- Windows'ta doğrulanmadı: ekran dışına çıkış/giriş, çoklu monitör ve karışık ölçekte uzun pencere, Pear'ın Odak Köşesi'nin arkasından geçişi, sol köşede aynalı giriş.

## 4.20.1 — Derleme düzeltmesi (test)
Yalnızca test düzeltmesi; program davranışı değişmedi. Windows'ta derleme `test_fullscreen.PetWindowFullscreenTests.test_peek_window_is_flush_with_screen_bottom` testinde durdu (`132 != 1050`). Neden: test pencere konumunu Qt `geometry()`'den okuyordu, oysa Windows'ta `PetWindow._place` `SetWindowPos` kullanıp Qt konumunu güncellemez; ayrıca beklenen değer çalışma alanının (görev çubuğu hariç) altıydı, oysa kenardan bakan Pear tam monitörün altına yaslanır (`peek_geometry`). Düzeltme: test sabit bir monitör (`monitor_full_areas`) ve `_place` kaydı kullanır, fiziksel pikselde tam monitör alt kenarıyla karşılaştırır; sonuç işletim sistemine ve ekrana bağlı değil.
- Test sayısı aynı: 696.
- Sürüm 4.20.1.

## 4.20.0 — Odakta Pear masa kurma ritüeli (T11.6)
Spec: `context/09_PEAR_DUZENLEME.md` §9, `context/10_PEAR_YASAM.md` §8; kararlar K-26, K-27, K-34. Gece kilidine, çıkış kapısına, gözcüye dokunulmadı. Windows'ta doğrulanmadı (aşağıdaki liste).
- **Ritüel:** odak başlayınca Pear masayı iterek getirir (`push_walk_r`), sandalyeyi bırakır, sandalyeye sıçrar, kitap açılır, gözlük takılır (parıltı), sonra `working_glasses`; toplam 5,9 sn (sınır 8 sn). Tıklayınca geçiş atlanır. Hareketi azalt açıksa geçiş yok, hazır sahne sabit görünür.
- **Hareket molası:** masa kalır; gözlük çıkar, Pear masadan iner, masanın yanında mat üzerinde egzersiz yapar (mevcut `ex_*` rutini); yeni blok başlarken geri sıçrar ve gözlüğü takar (1,3 sn). "Atla" ve `Ctrl+Alt+P` aynen çalışır.
- **Çıkış (yalnızca oturum tamamen bitince, ya da elle mola/Durdur):** gözlük çıkar, kitap kapanır, Pear sağa iner, sandalye kalkar, Pear masayı iterek götürür (4,4 sn; hareket molasından çıkışta 4,0 sn).
- **Yerleşim:** masa Odak Köşesi'nin ekran ortasına bakan tarafında, monitörün taban çizgisinde (görev çubuğu üstü); sol köşelerde tuval aynalanır; köşe penceresi yoksa sağ alt. Sahne penceresi 262×128 sprite pikseline (≈360×176 mantıksal px, ölçek 1,0) genişler, yalnızca çizilen parçalar tıklanabilir (şeffaf alanlar altındaki pencereye geçer). Pear sahneye yumuşak girişle (saydamlıktan) gelir; sahnede fizik ve sürükleme yok.
- **Odakta tepki yok (K-26):** sahnede Pear yalnızca `push_walk`, `idle`, `jump_air`, `working`, `working_glasses` oynar; odakta gelen tepkiler (`done` hariç) düşer. Yeni ayar `pet.desk` (varsayılan açık; kapalıyken eski davranış: Pear yerde `working`).
- **Kod:** `mascot/ritual.py` (saf durum makinesi, zaman çizelgeleri, `plan_site`), `PetWindow` (sahne çizimi, `PropBank`, maske, gövde senkronu, bağlam yenileme 3 sn → 2 sn), `CornerWindow.stage_anchor`, `Controller._pet_anchor`, Pear sayfasında "Odakta masa kurma" anahtarı, `tools/smoke_ui.py` yeni PNG'ler (`*-pet-desk-seated/away.png`).
- **Test:** 666 → 696 (`tests/test_ritual.py` 29, `tests/test_pet_stage_ui.py` 1; `test_petlife` ayar sözlüğü `desk` ile güncellendi).
- Sürüm 4.20.0.

## 4.19.0 — Pear ve tam ekran (Tur 12)
Spec: `context/09_PEAR_DUZENLEME.md` §5, `context/10_PEAR_YASAM.md` §8; kararlar K-33. Yalnızca Windows'ta tam doğrulanabilir (aşağıdaki liste); tanı raporu bu yüzden eklendi. Gece kilidine dokunulmadı.
- **Tanı raporu (T12.1):** Sağlık kontrolü sayfasında "Pear raporunu kopyala": bildirim durumu (busy/fullscreen/presentation/ok), ön plandaki pencerenin **sınıf adı** (başlık, belge adı ve içerik okunmaz), pencere ekranı kaplıyor mu, Pear üstte (TOPMOST) mu, Pear görünür mü ve nedeni. Tam ekran durumlarındaki son 8 gözlem saklanır; böylece tam ekran uygulamadayken Pera'ya dönüp raporu kopyalamak yeterlidir.
- **Tam ekran seçeneği (T12.2):** `mascot.fullscreen_mode`: **hide** (varsayılan, bugünkü davranış: D3D tam ekranda gizli), **show** (tam ekran uygulama benzeri pencerede görünür; bilinmeyen sınıf oyun sayılır ve gizli kalır), **games_only** (oyunda ve sunumda gizli, diğer yerde görünür). Sunumda her seçenekte gizli. Eski `hide_fullscreen` ayarı ilk açılışta göç eder (açık → hide, kapalı → show).
- **Kenardan bakan Pear (T12.4, `pet.peek`, açık):** tam ekran pencereli uygulamada (Windows durumu `busy`) ve `show` seçeneğindeki uygulama benzeri tam ekranda Pear, içeriği örtmesin diye ekranın alt kenarından (`peek_bottom`, kenara yaslı) dakikada bir 10 saniye bakar; fizik ve dolaşma durur. Oyun ve sunumda görünmez.
- **Üstte kalma (T12.3, `mascot.keep_on_top`, açık):** Pear görünürken, WS_EX_TOPMOST yoksa ya da tam ekran uygulama varken 5 sn'de bir, odak çalmadan (SWP_NOACTIVATE) yeniden en üste alınır; zaten üstteyken dokunulmaz (Pera'nın kendi bildirim/köşe pencerelerinin önüne geçmesin).
- **Kod:** `mascot/fullscreen.py` (saf karar, peek döngüsü/geometrisi, gözlem günlüğü, rapor), `mascot/desktop.py` (`monitor_full_areas`, `foreground_class`, `foreground_covers_monitor`, `window_is_topmost`, `set_window_topmost`; yalnızca Windows'ta çalışır, başka yerde `None/False`), `PetWindow` (karar her 3 sn'de, peek adımı, `visibility_report`), `Controller.copy_pear_report`, Pear sayfası ve Sağlık sayfası düğmeleri. `Brain.mascot_context` yeni anahtar: `notification`.
- **Test:** 638 → 666 (`tests/test_fullscreen.py`).
- Sürüm 4.19.0.

## 4.18.0 — Pear yaşamı (Tur 9b)
Spec: `context/10_PEAR_YASAM.md` (K-27); kararlar K-32. Gece kilidine, çıkış kapısına, gözcüye, deneme haftasına dokunulmadı; Pear'da puan, seri, ölüm, kalıcı kayıp ve ceza yok.
- **Çekirdek (`core/petlife.py`, saf mantık):** ihtiyaçlar (tokluk 5 sa, hareket 4 sa aktif süre, ilgi 6 sa, enerji 16 sa), ruh hâli kural tablosu (küs > uykulu > huysuz > üzgün > neşeli > meraklı > sakin; üzgün durum suçluluk yaratmasın diye `idle_bored` ile gösterilir). Pera ya da Pear kapalıyken (ya da iki adım arası 5 dk'yı aşınca / saat geri alınınca) ihtiyaçlar ilerlemez. Durum yerelde `meta` anahtarı `pet_state` içindedir (şema değişmedi); varsayılan dışa aktarmaya ve haftalık özete girmez.
- **Yeme-içme ve mevsim:** Pear kendi başına gün dilimine göre yer/içer (sabah çay/simit, öğleden sonra çay/ayran, akşam çekirdek/çay), kışın üşür; tokluk %50'nin altına inince, en çok 90 dakikada bir. Kart ya da bildirim üretmez. Odakta, hareket molasında, sunumda, uyku bölgesinde, küskünken ve uzun boştayken yok.
- **Somurtma/küsme:** uzun ilgisizlik (ilgi < 15 ve 2 saat) ya da art arda 3 hareket molası atlama; en çok 2 dk, 30 dk içinde tekrarlanmaz, günlük en çok 3; okşayınca hemen biter, kendiliğinden bitince kendi nefesiyle toparlanır. Tek atlama hiçbir şey tetiklemez. Odakta, uyku bölgesinde, "zor gün"de, sunumda ve hareket molasında başlamaz.
- **Solma (isteğe bağlı, `pet.wilt` varsayılan kapalı):** 90 dk hareket molası yapılmadan geçen aktif süreden sonra artar, 4 saatte tavan; ölmez; uyku bölgesinde, zor günde, odakta, hareket molasında, sunumda ve boştayken ilerlemez; tek hareket molası toparlanmayı başlatır (≤ 10 dk, `recover_perk`); Pera açılınca eski solma yarıya iner.
- **Mahalle oyunları:** hareket molası egzersiz rutinine seksek ve ip atlama sahneleri eklendi (`pet.culture` açıkken, skorsuz). 128 px'lik sahne karelerinde Pear penceresi geçici genişler (176×132), merkez sabit kalır; kareler sprite yüksekliğine göre ölçeklenir. Beş taş, misket, saklambaç çizilmediği için yok.
- **Ayarlar:** yeni `pet` bölümü: `enabled`, `life`, `wilt` (kapalı), `sulk`, `culture`; Pear sayfasında "Pear'ın hayatı" bölümü (nedeni ve kapatma yolu suçsuz dille yazılı). `Brain.mascot_context` yeni anahtarlar: `pet_on`, `pet_mood`, `wilt_level`, `sulking`, `sulk_left_s`, `games`.
- **Test:** 579 → 638 (`tests/test_petlife.py`; `test_mascot_logic_table` yaşam bağlamları ve genişletilmiş tarama; `test_sprite_bank` oyun sahnesi ölçüsü).
- Sürüm 4.18.0.

## 4.17.0 — Pear düzeltmeleri (Tur 9)
Spec: `context/09_PEAR_DUZENLEME.md` §2–§4, §6, §9–§10. Sahibin isteği (K-24/K-26): Pear işleri sıradan önce yapıldı (K-31). Gece kilidine, çıkış kapısına, gözcüye dokunulmadı.
- **Tutma uyumu (T9.2):** basış noktası pencere içi ofset olarak saklanır; sürüklerken imleç tuttuğun noktada kalır (eskiden Pear imlece göre yeniden ortalanıp sıçrıyordu). Yaprak+sap bölgesinden tutma eskisi gibi `dragged` (sap sallanır); gövdeden tutma yeni `held_body` kareleriyle (tutma noktası [48, 60]); yana hızlı sürüklemede `dragged_l/r` ve `held_body_l/r`. Bırakma/konma/düşme/fırlatma kuralları aynı; ekran dışına taşma yok. Sarkaç dönüşü gerekmedi: gövdeden tutma çizimi hazır olduğundan T9.5 yoluna gidildi.
- **Optimizasyon (T9.3):** `SpriteBank` animasyon sayısı yerine **bayt bütçesiyle** (48 MB, büyük ölçekte 2,5 kata kadar) sınırlı; şerit bir kez çözülür, kareler ilk gösterildiğinde ölçeklenir (tembel); açılışta sık kullanılan 7 şerit boşta ısıtılır; Pear gizliyken adım 500 ms, uykuda 160 ms, diğerlerinde 80 ms. `tools/bench_pear.py` eklendi. Ölçüm (Linux, ölçek 1): ilk kare 1,5–3 ms (eski: tüm animasyon 5–38 ms), 10.000 fizik adımı 21 ms. Hedef sayılar `09_PEAR_DUZENLEME.md` §3'te.
- **Mantık denetimi (T9.1):** `choose_ambient` zor gün (sakin, `idle_dance` yok, daha yavaş) ve hareket molası bağlamlarını bilir; `tests/test_mascot_logic_table.py` bağlam × davranış tablosu ve 100.000 adımlık rastgele tarama (yasak çift yok).
- **Hareket molası egzersizleri (T9.6):** oturum modunda hareket molası başlayınca Pear yerinde egzersiz rutinine girer (`ex_jack, ex_arms, ex_squat, ex_bend, ex_neck, ex_curl, ex_tuck, drink_water`; 20 sn'de bir), molanın son 25 saniyesinde `tired_pant` → `calm_breath`; hareketi azaltta yalnızca sakin esneme. Hareket molası başlarken `wave`+`excited`, yeni blok başlarken `wave`. Kapanış notu kutusu açılınca `writing`.
- **Tepkiler (T9.4):** `mascot/reactions.py`: aynı duygu 10 dk içinde tekrarlanmaz, günlük en çok 12 duygu tepkisi; odakta, uyku bölgesinde, sunumda ve uzun boşta duygu yok; oturum tepkileri bütçeye girmez. Duygular yalnızca Pear'ın kendi olaylarından: yüksekten düşürülünce `scared` → `calm_breath`; dakikada 3–4 dokunuşta `giggle`, 5–6 `love`, 7–9 `laugh`, 10+ `cry` → `calm_breath_closed`; uzun aradan dönüşte `awe`. Negatif duygu her zaman toparlanmayla biter; ceza, küsme, kalıcı etki yok. Mevcut gece uyarısı/bitiş tepkileri (`alert`, `done`, `wave`, `hello`) kapıya takılmaz.
- **Brain:** `mascot_context`'e `move`, `move_left_s`, `move_elapsed_s`, `hard_day`, `sleep_zone`; blok/hareket molası geçişleri `mascot_cue` (`move_start`, `block_start`) üretir.
- **Test:** 526 → 579 (`test_mascot_logic_table`, `test_pet_grab`, `test_reactions`, `test_sprite_bank`; `test_mascot` bırakma testi yeni tutma anlamına göre güncellendi: ayaklar sprite'a göre hesaplanır).
- Sürüm 4.17.0. (Not: sıra numaraları teslim sırasına göre verilir; Tur 8 sonraya kaldı.)

## 4.16.1 — Pear assetleri projeye eklendi (yalnızca dosya)
Sahibin isteği: hazır asset taslağı (`Pear_asset_taslak.zip`, K-24/K-26/K-27) Pera projesine eklendi. **Davranışa bağlı değildir:** hiçbir yeni animasyon henüz oynatılmaz (bağlama Tur 9, 9b, 11, 12'de yapılır); bu sürümde Pear'ın görünür davranışı değişmez.
- **Sprite:** 46 yeni animasyon `assets/pear/sprites/` altına ve `manifest.json`'a eklendi (73 → 119 animasyon, 3657 → 6105 kare): hareket molası egzersizleri (`ex_jack, ex_tuck, ex_squat, ex_arms, ex_bend, ex_curl, ex_neck, drink_water, beckon`), nefes (`calm_breath, calm_breath_closed`), duygular (`giggle, proud, nudge, excited, awe, scared, cry, love, determined, impatient, tired_pant, laugh`), gözlüklü çalışma ve masada uyuklama (`working_glasses, desk_nod`), gövdeden tutma (`held_body, held_body_l, held_body_r`; tutma noktası [48, 60]), masa iterek yürüme (`push_walk_l/r`), çay/simit/ayran/çekirdek/kış (`drink_tea, eat_simit, sip_ayran, crack_seeds, shiver`), somurtma/küsme (`sulk_back, sulk_cheeks`), solma (`wilt_1..3, recover_perk`), kenardan bakma (`peek_bottom/left/right`), oyun sahneleri (`play_hopscotch_scene, play_rope_scene`).
- **Prop (katman) dosyaları:** `assets/pear/props/` (29 PNG: masa, sandalye arkalığı, kitap, mat, toz, ter, parıltı, dambıl, şişe, kupa, lamba, yiyecek-içecek, seksek zemini). `packaging/pera.spec` `datas` listesine eklendi.
- **Kod:** `SpriteBank` manifestteki isteğe bağlı `frame_w` alanını okur (oyun sahneleri 128 px genişliğinde kare; mevcut animasyonlar 96 px, değişmedi). Başka davranış değişikliği yok.
- **Test:** `test_mascot` manifest sayısı 73 → 119; şerit genişliği `frame_w` ile denetlenir; manifestte olmayan şerit PNG olamaz; yeni animasyon/prop varlığı; yeni animasyonların bağlam mantığınca seçilmediği. 524 → 526 test.
- **Üretim betikleri** (`gen_*.py`, `audit_mouth.py`) ve önizleme GIF'leri paketin parçası değildir; `Pear_asset_taslak.zip` içinde kalır. Assetler kodla üretilmiş taslaktır; piksel sanatı kalitesi sahibin gözüyle onaylanır, beğenilmeyen değiştirilir (K-24).
- Sürüm 4.16.1.

## 4.16.0 — Odak ölçümleri (7. tur)
Spec: `context/04_YOLHARITASI.md` Tur 7; kararlar K-29. Hepsi kullanıcının kendi, yerel verisi; metinler suçlamaz.
- **Başlama gecikmesi ("planlama süresi"):** Odak sayfasında amaç alanına ilk yazma ile Başlat arasındaki süre `focus_sessions.start_delay_s` sütununa yazılır (bölünmüş oturumda ilk bloğa). Amaç boşsa, kısayol/tepsiden başlatılırsa, alan boşaltılıp yeniden yazılırsa (sıfırlanır) ya da 1 saati aşarsa ölçülmez. Odak sayfasında "Son 7 gün" satırında ve haftalık özette ortalama görünür.
- **"Dağıldım" düğmesi:** Odak sırasında Odak sayfasında tek dokunuş. Kaç kez dokunulduğu ve ilk dokunuşun bloğun başından kaç sn sonra olduğu satıra yazılır; 5 sn içindeki ikinci dokunuş tek sayılır; molada/hareket molasında geçersizdir. Geri bildirim sakin: "Not aldım (n). Dönmen yeter, devam." Pera dağılmayı ölçemez: bunlar kullanıcının beyanıdır. Armut, seri ya da odak sonucunu etkilemez. Haftalık özette **blok başına ortalama kesintisiz odak** (ilk dokunuşa kadar, dokunuş yoksa bloğun tamamı; hareket molası zaten araya girdiği için bölünmüş oturumda her blok ayrı sayılır) ve toplam beyan sayısı. Köşe penceresinde düğme Tur 11'de (T11.0a).
- **Kaynağı kapat / kaldığın yer:** Odak sonu kapanış notu kutusuna "kaynağı kapat (kitap, sekme, dosya), 2 dakika içinde ne hatırladığını yaz" önerisi eklendi. Son not (en çok 48 saat eski, ondan sonra yeni odak başlamamışsa) boştaki Odak sayfasında "Kaldığın yer: …" olarak görünür; Pera penceresi kapalıyken yeni odak başlarsa (kısayol/tepsi) bir kez bilgi kartıyla gösterilir (gelen kutusuna yazılmaz). Not metni günlüğe, gelen kutusuna, dışa aktarmaya ve haftalık özete girmez.
- **Veri (şema 8):** `focus_sessions` tablosuna `start_delay_s INTEGER`, `distract_count INTEGER NOT NULL DEFAULT 0`, `first_distract_s INTEGER` sütunları eklendi (veri silinmez; yükseltmede otomatik yedek `.v7.bak`). Varsayılan dışa aktarmanın `odak_oturumlari` kaydına yalnızca bu üç sayı eklendi (`baslama_gecikmesi_sn`, `dagildim_sayisi`, `ilk_dagildim_sn`); amaç ve not metni yine yok.
- **Saf mantık:** `core/focusstats.py` (`StartTimer`, `planning_avg_s`, `uninterrupted_summary`, `resume_note`, metin satırları). `FocusManager.record_distraction`, `Store.focus_distraction`, `Store.latest_reflection`.
- **Test ve araçlar:** 494 → 524 test (`tests/test_focusstats.py`); `tests/test_corner_data.py` ve `tests/test_store.py` şema numarası 7 → 8 olarak güncellendi (şema 8 kararı), eski sürüm geçiş testi şema 8 sütunlarını da yok sayacak biçimde düzeltildi. `tools/smoke_ui.py` Odak sayfasının ölçüm durumlarını kaydeder (`*-focus-measures-idle.png`, `*-focus-measures-running.png`).
- Sürüm 4.16.0.

## 4.15.0 — Odak dokunuşları: oturum modu, odakta söz, nefes düzeni (6. tur)
Spec: `context/08_OTURUM_MODU.md`, `context/07_ODAK_KOSESI.md`. Kararlar: K-21 (oturum modu), K-22 (odakta söz), K-23 (nefes düzeni).
- **Oturum modu (hareket molası):** Seçilen odak süresi net çalışma süresi olur ve uzunsa hareket molalı bloklara bölünür: `n = ceil(T/30) − 1` mola, hiçbir blok 15 dk'dan kısa değil, 45 dk'ya kadar 2 dk, üstü 5 dk; sonda K-03 tablosundaki mola (90 dk → 30/5/30/5/30 + 15). Hareket molasında sayaç durur, kart "kalk, yürü, su iç" der ve "Atla" düğmesi vardır; `Ctrl+Alt+P` hareket molasında sıradaki bloğa geçer. Hareket molası açık gelir, kapatmak gerekçe istemez; kapalıyken eski davranış (tek parça + son mola) aynen sürer. 30 dk ve altı odakta sondaki mola kartı hareket mesajı taşır. Hareket molasında Pera kendi hatırlatmalarını (akıllı mola, göz, su, yemek sonrası yürüyüş) susturur. Bölünmüş oturum tek odak turu ve tek armut sayılır; yarıda durdurulursa dakikalar sayılır, armut yoktur. Elle mola ya da yeni odak oturumu bitirir; uygulama kapanıp açılırsa süren blok/hareket molası kaldığı yerden sürer, süresi dolmuşsa oturum sessizce biter. Pera hareketi ölçemez; metinler öneridir, "yaptın" denmez.
- **Veri:** Şema değişmedi (yedek gerekmedi). Bloklar `focus_sessions` satırıdır: son blok `focus`, önceki bloklar `focus_part`, hareket molaları `break`. Oturum planı `meta` içinde `focus_session` anahtarında (yalnızca sayılar; amaç/gerekçe metni yok). `garden.focus_minutes_for_day` ve Genel bakış `focus_part` dakikalarını da sayar. Odak bitiş kartındaki dakika artık gerçek toplam süredir (eskiden ayardaki süre yazıyordu).
- **Ayarlar (`focus`):** `move_break` (açık), `move_block_min` (30, 15–45), `move_break_min` (0 = otomatik, 1–10), `move_light_upto_min` (45). Odak sayfasında "Hareket molası (oturum modu)" bölümü: nedeni ve yararı temkinli dille yazılı, canlı önizleme ("90 dk → 3 × 30 dk, 2 hareket molası (5 dk), sonda 15 dk mola"), oturum sırasında "Blok 2/3" bilgisi ve "Hareket molasını atla" düğmesi. Yeni mesaj havuzları: `move_break`, `move_done`, `focus_done_move`.
- **Odakta söz (K-22):** `corner.quotes_focus` (açık). Odakta 5 dk'da bir (molada 120 sn) çalışma sözü; normal boyutta, süre gizli değilken, en çok 2 satır (uzunsa `…`), hareketi azalt açıksa oturum boyunca sabit. Normal boyut söz satırları için uzar (116 → en çok 149 px), alt-sağ köşe çapası korunur. K-22'deki "tek satır" varsayımı "en çok 2 satır" oldu (sözlerin 33'ü 45 karakteri aşıyor).
- **Nefes düzeni (T6.2):** `corner.breath_pattern` 4-6 (varsayılan) ya da 4-7-8 (4 al, 7 tut, 8 ver; 19 sn). Molada daire "Nefes tut" evresini gösterir; hareketi azaltta sabit. Gece kapanış önerisi kartının altına isteğe bağlı tek satır nefes önerisi (`corner.night_breath`, açık): 4 tur, "başın dönerse bırak"; kartın süresi, bekleme ve düğmeleri değişmedi. 4-7-8'in üstünlüğüne dair güçlü kanıt yoktur, metin bunu söylemez.
- **Test ve araçlar:** 456 → 494 test (`tests/test_session.py`; `test_corner_data` varsayılanları, `test_corner_ui` yükseklik ve köşe çapası güncellendi: normal boyut artık söz satırıyla uzayabilir). `tools/smoke_ui.py` odakta söz (normal, en uzun söz, amaçsız, kapalı), 4-7-8 tut evresi ve hareket molası görünümlerini kaydeder.
- Sürüm 4.15.0.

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
