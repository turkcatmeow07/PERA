# Güvenlik ve gizlilik incelemesi

## Tasarım ilkeleri

- **Yerel veri:** Ayarlar ve kullanım kayıtları `%APPDATA%\\Pera` altında tutulur. Hesap veya bulut servisi yoktur.
- **Ağ:** ActivityWatch kullanılırsa yalnızca `127.0.0.1` / `localhost` / `::1` adresine salt okunur GET istekleri yapılır. Pera uzaktaki sunucu adreslerini kabul etmez.
- **Veri minimizasyonu:** Pencere başlığı, web adresi, belge adı, metin içeriği, tuş vuruşu, ekran görüntüsü, mikrofon veya kamera verisi toplanmaz. Windows takipçisi yalnızca aktif/boşta/kilitli durumunu ve seçime bağlı olarak ön plandaki uygulamanın exe adını kullanır.
- **ActivityWatch:** Pera, yerel ActivityWatch bucket'larından gereken aktif/AFK aralıklarını alır. Başlık ve URL alanları kalıcı depoya yazılmaz.
- **SQL:** Parametreli sorgular; WAL kipi, bütünlük kontrolü, bozuk DB karantinası ve şema geçişi. Kullanılmayan eski içerik koruma rapor tablosu 3. şema geçişinde kaldırılır.
- **Dışa aktarma:** CSV formül enjeksiyonu için `=`, `+`, `-`, `@` ile başlayan hücreler etkisizleştirilir. Gerekçeler ve görev metinleri varsayılan dışa aktarıma dahil edilmez.
- **Kapatma:** `shutdown.exe` yalnızca kullanıcı açıkça “Şimdi kapat” düğmesine bastığında tam yol ve argüman listesiyle `shell=False` çağrılır; `/f` kullanılmaz. Gece son sınırı dahil hiçbir zamanlayıcı veya uygulama açılışı işletim sistemi kapatmasını başlatamaz. X/Esc çalışan geri sayımı iptal eder. Kurulumdan sonra uygulama otomatik başlatılmaz; 4.1.3 ve sonraki yükseltmeler eski Pera Run kaydını siler. Zamanlayıcı kaynaklı otomatik kapatma, doğru zaman penceresi ayrıca doğrulanana kadar devre dışıdır.
- **Kurulum:** Kullanıcı hesabına kurulur; yönetici yetkisi gerektirmez. Kaldırma, kullanıcı verisini silmez. Ayarlar > Bakım'daki “Pera'yı kaldır” düğmesi mevcut çıkış kapısından geçer (gerekçe, 8 sn bekleme, kayıt; çıkış kilidinde ve uyku bölgesinde kapalı) ve kaldırıcıyı yalnızca tam yolu verilmiş mevcut `unins*.exe` dosyasıyla, `shell=False` olarak başlatır. Windows'un kendi Uygulamalar sayfasından kaldırmak engellenemez.
- **Niyet kuralları ve zor gün (4.13.0):** "Eğer … ise …" cümleleri ayar dosyasında, zor gün işareti veritabanında yerel olarak tutulur; dışa aktarmaya, haftalık özete ve günlüğe girmez. Kart olarak gösterilen niyet metni, diğer bildirimler gibi yerel gelen kutusuna (300 kayıt/90 gün) ve Windows bildirimine yazılabilir. Zor gün yalnızca dili, hatırlatma bütçesini ve bugünün iş sayısını değiştirir; gece kilidini, çıkış kapısını ve zorunlu kapanışı etkilemez.
- **Odak Köşesi (4.14.0):** Köşe penceresi yalnızca odak/mola durumunu gösterir; başka pencerenin başlığını, içeriğini ya da ekran görüntüsünü okumaz, tuş dinlemez, ağa çıkmaz. Pencere kendi sayacını tutmaz (süre yerel odak kaydından gelir), gece kilidini, çıkış kapısını ve gözcüyü etkilemez; gece kapanış kartı açılınca gizlenir. "Aklıma takılanlar" (`parked` tablosu, ≤50 kayıt, ≤90 karakter) yalnızca yerel veritabanında durur; günlüğe, dışa aktarmaya ve haftalık özete girmez; "Tüm veriyi sıfırla" bunları da siler. Sözler pakete gömülü bir JSON dosyasıdır; yazı tipi (Anton, SIL OFL 1.1) pakete gömülüdür, çalışma zamanında internetten yazı tipi yüklenmez. Bitiş sesi Windows'un `winsound` kütüphanesiyle bellekte üretilen bir WAV'dır.
- **Günlük:** Dönen ve boyutu sınırlı dosya. Görev metinleri, susturma gerekçeleri, başlıklar ve URL'ler log'a yazılmaz.
- **Maskot:** Ekran görüntüsü almaz. Yalnızca Windows pencere dikdörtgenleri ve monitör çalışma alanları kullanılır. Sprite yükleme veya animasyon hatasında durur ve ayrıntıyı yerel günlüğe yazar.
- **Klavye kısayolu:** `RegisterHotKey` kullanılır; genel klavye hook'u veya tuş kaydı yoktur. Kısayollar tek bir kayıt listesinde (`hotkey_registry.py`) tutulur; çakışma kayıt hatası olarak Sağlık kontrolü sayfasında görünür.

## Bilinen sınırlar

- Aynı Windows kullanıcısı ayar dosyalarını, veritabanını veya uygulama sürecini değiştirebilir. Sıkı kip bir dürtüye karşı sürtünmedir; güvenlik sınırı değildir.
- Kurulum dosyası kod imzası olmadan dağıtılırsa SmartScreen uyarısı görülebilir.
- Otomatik güncelleme ve bulut hesabı yoktur.
- ActivityWatch'ın kendi güvenliği Pera'nın kapsamı dışındadır.
- Win32 ekran/pencere geometrisi, global kısayol ve karışık DPI çoklu monitör davranışı gerçek Windows sisteminde ayrıca doğrulanmalıdır.
- Yerel veritabanı şifrelenmez. Windows kullanıcı hesabı ve disk şifrelemesi (ör. BitLocker) cihaz seviyesinde koruma sağlar; Pera kendi başına uygulama kasası değildir.

## Önceki sürümlerde giderilenler

- Eski maskot kodundaki ekran yakalama kaldırıldı.
- Eski parola kapısı gerçek güvenlik sınırı olmadığı için kaldırıldı.
- Ayar dosyaları atomik yazılır; bozuk dosyalar yedeklenir.
- Bozuk SQLite dosyasını açarken oluşan başarısız bağlantı artık kapatılır; dosya karantinaya alınabilir.
