# Pear — Ürün Kapsamı ve Davranış Şartnamesi

**Tarih:** 6 Kasım 2026  
**Başlangıç kod tabanı:** Gece Rutini 3.6.0  
**Belge türü:** Ürün tasarımı / uygulanacak kapsam  
**Uygulama durumu:** Bu belgeye eklenen yeni modüller henüz mevcut uygulamada çalışır özellik değildir.

## 1. Ürün fikri

Pear, bilgisayar başında geçirilen günü daha dengeli yönetmeye ve geceyi zamanında bitirmeye yardımcı olan, Windows üzerinde çalışan yerel-öncelikli bir masaüstü yol arkadaşıdır.

Pear'ın amacı kullanıcıyı gözetlemek, utandırmak veya bilgisayarı zorla yönetmek değildir. Küçük ve anlaşılır hatırlatmalarla kullanıcının kendi kararlarını uygulamasına yardım eder. Üslubu doğal Türkçe, sıcak, kısa ve saygılıdır. Kurumsal bir görev yöneticisi ya da kendini insan gibi tanıtan bir yapay zekâ değildir.

## 2. Tasarım ilkeleri

1. **Kullanıcı kontrolü:** Hatırlatmalar, takip, masaüstü maskotu ve koruma testleri ayrı ayrı kapatılabilir.
2. **Yerel-öncelikli gizlilik:** Günlük veriler bilgisayarda tutulur. Bulut hesabı veya veri yükleme zorunlu değildir.
3. **Doğru ölçüm:** PC'nin açık kaldığı süre, aktif kullanım ve AFK süresi birbirinden ayrılır. Bilinmeyen geçmiş tahmin edilmez.
4. **Kaynağı açıkça belirtme:** Her istatistik ActivityWatch'tan mı yoksa Pear'ın yerel takipçisinden mi geldiğini gösterir.
5. **Müdahalesiz yardım:** Bildirimler ayarlanabilir; odak sırasında ve tam ekran uygulamalarda gereksiz dikkat dağıtılmaz.
6. **Erişilebilir çıkış:** Sıkı disiplin akışı caydırıcı olabilir ama kullanıcıyı uygulamaya veya bilgisayarına kilitleyemez.
7. **Küçük, güvenilir özellikler:** Çalışmayan veya doğrulanmamış özellikler mevcutmuş gibi gösterilmez.

## 3. Bilgi mimarisi

Ana gezinme beş ana alana ayrılır:

- **Genel bakış:** Bugünün özeti, PC açık kalma süresi, aktif süre, AFK süresi, yaklaşan hatırlatmalar ve Pear.
- **Kullanım:** Günlük/haftalık grafikler, uygulama bazlı süreler, zaman çizelgesi ve veri kaynağı durumu.
- **Odak ve molalar:** Odak oturumları, mola planı, küçük görevler ve isteğe bağlı su hatırlatmaları.
- **Gece rutini:** Yatma saati, hazırlık listesi, erteleme gerekçeleri, tekrar eden hatırlatmalar ve planlı kapatma seçenekleri.
- **Ayarlar ve gizlilik:** Tema, bildirimler, izleme kaynağı, hariç tutulan uygulamalar, veri saklama/silme ve Pear davranışı.

İçerik koruma testi, ayarlarda ayrı ve açıkça “Deneysel” olarak işaretlenir. Varsayılan durumda kapalıdır.

## 4. Günlük panel ve kullanım istatistikleri

### 4.1 Birbirinden ayrılacak ölçümler

- **PC açık kalma süresi:** Windows'un son açılışından beri geçen süre. Kullanıcı bilgisayar başında olmasa da artar.
- **Aktif kullanım:** Kullanıcının AFK sayılmadığı, klavye/fare etkinliğinin bulunduğu süre.
- **AFK / kilitli / boşta:** Kullanıcının belirlenen hareketsizlik eşiğini aşması veya oturumun kilitli olması. Kaynak bunu ayırt edemiyorsa yalnızca “boşta” olarak raporlanır.
- **Uygulama süresi:** Ön planda kullanılan uygulamaların süreleri. Pencere başlığı veya yazılan içerik varsayılan olarak kaydedilmez.

Bu değerler toplanıp tek bir “bilgisayar kullanımı” sayısına dönüştürülmez; panelde ayrı gösterilir. Aynı zaman aralığı iki kaynaktan gelirse iki kez sayılmaz.

### 4.2 ActivityWatch bağlantısı

- Pear, ActivityWatch'ın yerel sunucusuna bağlanmayı dener. Varsayılan adres `http://127.0.0.1:5600` olacaktır; port ve adres ayarlardan değiştirilebilir.
- Önce sunucu bilgisi ve bucket listesi okunur; pencere ve AFK bucket'ları mevcutsa uygun zaman aralığındaki olaylar sorgulanır.
- Veri erişimi salt okunur olmalıdır. Pear, ActivityWatch verisini değiştirmez veya silmez.
- API'nin iki sunucu uygulamasında ve sürümlerde farklı davranışları olabileceğinden bağlantı testi yapılır; başarısız istekler kullanıcıya anlaşılır biçimde bildirilir.
- Etkinlik hesaplamasında AFK aralıkları pencere/uygulama aralıklarıyla kesiştirilir. Ham pencere süreleri doğrudan aktif kullanım kabul edilmez.
- Uygulama adı ve süre gibi toplulaştırılmış bilgi gösterilir. Pencere başlığı, URL, belge adı veya içerik kaydı varsayılan kapsama girmez.

### 4.3 Otomatik yedek takipçi

ActivityWatch bulunamazsa, kapalıysa veya verisi okunamıyorsa Pear yerel Windows takipçisini devreye alır.

- PC çalışma süresi Windows sistem açılış bilgisiyle hesaplanır.
- AFK tespiti Windows son kullanıcı girdisi zamanından yapılır.
- Uygulama bazlı izleme ayrı izin/ayar olarak sunulur; varsayılan kayıt yalnızca uygulama kimliği/işlem adı ve süreyle sınırlıdır.
- ActivityWatch geri geldiğinde kaynak geçişi zaman damgasıyla kaydedilir; aynı aralığın iki kez sayılmasını engelleyen tekilleştirme uygulanır.
- Kaynak geçişleri ve veri kesintileri panelde görünür. Eksik zaman aralıkları geriye dönük tahminle doldurulmaz.

## 5. Odak, mola ve küçük görevler

- Kullanıcı odak oturumu başlatabilir, durdurabilir veya erken bitirebilir.
- Süreler ve mola aralıkları ayarlanabilir; başlangıçta 25/5 gibi örnek bir plan sunulabilir ama zorunlu değildir.
- Mola bildirimleri erteletilebilir, sessize alınabilir veya tamamen kapatılabilir.
- Tam ekran, oyun veya sunum sırasında sessiz davranma seçeneği bulunur.
- Kullanıcı kısa günlük görevler ekleyebilir ve tamamlandı olarak işaretleyebilir.
- Günlük özet; tamamlanan odak oturumlarını, molaları ve görevleri nötr bir dille gösterir. Puan, seri kaybetme tehdidi veya suçluluk üreten mesajlar kullanılmaz.
- Su hatırlatmaları isteğe bağlıdır; tıbbi öneri veya zorunlu hedef gibi sunulmaz.

## 6. Sıkı disiplin ve hatırlatma susturma

Disiplin varsayılan ürün yaklaşımı olarak **sıkı** tasarlanır; kullanıcı ayarlardan daha hafif davranışa geçebilir.

### 6.1 Hatırlatmayı susturma

- Kullanıcı hazır seçeneklerden süre seçer (ör. 15 dakika, 30 dakika, 1 saat, 2 saat) veya özel süre girer.
- “Bugünlük” seçeneği gece yarısında değil, kullanıcının tanımlı ertesi gün başlangıç/uyanma saatinde sona erer.
- Susturma gerekçesi zorunludur ve en az 20 karakter olmalıdır.
- Seçilen bitiş zamanı ve gerekçe yerel geçmişe yazılır. Geçmişte kayıtları görüntüleme ve silme seçeneği bulunur.
- Susturma yalnızca hatırlatmaları etkiler; kullanım istatistiklerini, PC açık kalma sayacını veya açıkça başlatılmış odak oturumunu durdurmaz.

### 6.2 Uygulamadan çıkış akışı

- Susturma aktifken kullanıcı uygulamayı kapatmaya çalışırsa kısa bir değerlendirme ekranı ve ardından ikinci bir onay gösterilir.
- Kullanıcıya “hatırlatmaları kapat”, “uygulamayı arka planda tut” ve “yine de çık” seçenekleri anlaşılır biçimde sunulur.
- Sıkı modda son onay için bilinçli bir seçim gerekir; yanlışlıkla kapatmayı azaltır.
- Görev Yöneticisi, Windows oturum kapatma, sistem kapanışı veya acil durumlarda uygulamanın kapatılmasına engel olunmaz. Sonsuz döngü, zorla yeniden açılma veya sistemi kilitleme yoktur.

## 7. Pear masaüstü maskotu — bağlama uyumlu

Pear varsayılan olarak kapalı kalabilir; kullanıcı etkinleştirdiğinde bağlama göre davranır:

- Sabah: uyanık, hafif enerjik animasyonlar.
- Aktif odak: küçük alanda sakin duruş; gereksiz hareket ve ses yok.
- Uzun çalışma: mola vakti yaklaşınca kısa ve nazik tepki.
- Mola: uygun animasyonla eşlik etme.
- AFK: kendi hâlinde bekleme veya uyuma.
- Akşam/gece: yavaşlama, esneme ve uyku animasyonları.
- Kullanıcı etkileşimi: sürükleme, dokunma veya ayarlanan etkileşimlere uygun tepki.

Rastgele animasyon döngüsü yerine durum makinesi kullanılır. Pear'ın hareket sistemi pencere/masaüstü yüzeyleriyle çakışmamalı; çoklu monitör ve DPI ölçeklemesi ayrıca test edilmelidir. Ekran görüntüsü alma, OCR, metin okuma veya ekrandaki içeriği analiz etme bu davranış için gerekli değildir.

## 8. İçerik koruma — yalnızca test modu

- İlk sürümde engelleme yapılmaz.
- Özellik varsayılan olarak kapalıdır ve etkinleştirilirken neyi kontrol edeceği açıklanır.
- Test sonucu yalnızca yerel raporda gösterilir; yanlış pozitif işaretleme ve izin listesi bulunur.
- Ekran görüntüsü, tuş kaydı, gizli tarayıcı gözetimi veya buluta gezinme verisi gönderimi yoktur.
- Tarayıcı/alan adı verisine ihtiyaç duyulan olası entegrasyon, ayrı ve açık izin olmadan eklenmez.
- İleride engelleme düşünülürse ayrı ürün kararı, açık opt-in ve kolay devre dışı bırakma gerektirir.

## 9. Görsel dil ve metin tonu

- Modern, sade, sıcak ve sevimli görünüm; hafif derinlik/gölge ve ölçülü aydınlatma.
- Sistem, açık ve koyu tema desteği.
- Bilgi hiyerarşisi güçlü; ana ekranda en önemli 3–5 bilgi öne çıkar.
- Animasyon ve bildirimler ölçülü; hareket azaltma ayarı sunulur.
- Türkçe metinler kısa ve doğal olur. Örnek: “Biraz ara verelim mi?”; “Verilerin bu bilgisayarda kalıyor.”
- Kullanıcıyı küçümseyen, suçlayan, tehdit eden veya yapay zekâ gibi konuşan kalıplardan kaçınılır.

## 10. Veri, saklama ve kullanıcı denetimi

- Ayar dosyaları mevcut Gece Rutini verisini koruyacak şekilde taşınır; kullanıcı ayarları sessizce sıfırlanmaz.
- Yeni olay geçmişi için SQLite gibi işlemsel yerel bir veri deposu tercih edilir.
- Kullanıcı takip kaynağını ve uygulama hariç tutma listesini düzenleyebilir.
- Günlük özetleri dışa aktarma, seçili geçmişi silme ve tüm yerel kullanım geçmişini temizleme sunulur.
- Veri saklama süresi kullanıcı tarafından seçilebilir; sınırsız saklama varsayılanı olmamalıdır.
- Log dosyalarına hassas pencere başlıkları, URL'ler veya içerik dökülmez.

## 11. Başarı ölçütleri

- Aktivite kaynağı bağlantı kopunca uygulama çökmez ve doğru biçimde yedek kaynağa geçer.
- Uptime, aktif kullanım ve AFK ayrı hesaplanır; aynı aralıklar çift sayılmaz.
- Kaynak geçişi ve veri boşlukları kullanıcıya açıkça gösterilir.
- Susturma gerekçesi 20 karakterden kısa kabul edilmez; bitiş zamanı doğru uygulanır.
- Hatırlatmaların susturulması istatistik takibini durdurmaz.
- Kapatma akışı yanlışlıkla çıkışı azaltır, ancak acil çıkışı engellemez.
- Pear'ın durum/animasyon seçimi odak, AFK, mola ve zaman bağlamıyla tutarlıdır.
- İçerik koruma test modu engelleme yapmaz ve gizli veri toplamaz.
- Kullanıcı yerel verisini görüntüleyebilir, dışa aktarabilir ve silebilir.

## 12. Bu kapsamın dışında

- Bulut hesabı veya zorunlu senkronizasyon.
- Ekran kaydı, OCR, keylogging veya gizli gözetim.
- Kullanıcı adına izinsiz uygulama kapatma veya bilgisayarı zorla kilitleme.
- İlk içerik koruma sürümünde otomatik engelleme.
- Veriye dayanmayan üretkenlik puanları veya sahte kullanım geçmişi.
- Kullanıcı istemeden çalışan çevrimiçi yapay zekâ sohbeti.
