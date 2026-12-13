"""Bilgi butonu (ℹ) metinleri (K-41, saf veri). Kalıp: ne yapar · ne zaman aç · neye dokunmaz. Her metin kısa kalır (en çok MAX_CHARS).

Anahtar, arayüzde `setting_row(..., info=\"anahtar\")` ile bağlanır. Tıbbi iddia kurulmaz; Pera hareketi, uykuyu ya da içtiğini ölçemez.
"""
from __future__ import annotations

MAX_CHARS = 330

HELP: dict[str, tuple[str, str, str]] = {
    "motion": ("Animasyonların ne kadar oynayacağını seçer: Tam, Sakin ya da Kapalı.",
               "Hareket seni rahatsız ediyorsa ya da bilgisayar yavaşsa Sakin veya Kapalı seç.",
               "Sakin'de Pear dolaşmaz ve masa ritüeli oynamaz; masa hazır görünür. Gece kilidine dokunmaz."),
    "move_break": ("Uzun odağı kısa kalk-yürü molalarıyla bloklara böler. Ana sayaç toplam çalışma süresini sayar, hareket molasında durur.",
                   "Uzun süre kıpırdamadan çalışıyorsan aç.",
                   "Pera hareketi ölçemez; bu bir öneridir. Kapatırsan odak tek parça sürer, sondaki mola yine gelir."),
    "move_block": ("Bir çalışma bloğunun hedef uzunluğu. Hiçbir blok 15 dakikadan kısa olmaz.",
                   "Daha sık kalkmak istersen kısalt, daha uzun odak istersen uzat.",
                   "Toplam çalışma süresini değiştirmez; yalnızca nasıl bölündüğünü."),
    "move_warn": ("Hareket molasına 5 ve 1 dakika kala sakin, kısa bir ses çalar ve köşe penceresindeki satır belirginleşir.",
                  "Molaya hazırlanmak, işi güvenle bırakabilmek için aç.",
                  "Kart, pencere ya da Windows bildirimi açmaz; sunumda ve uyku saatinde ses çalmaz."),
    "move_sound": ("Uyarı seslerini açar ya da kapatır.",
                   "Kulaklıkta müzik, ders ya da görüşme varken kapatmak isteyebilirsin.",
                   "Kapalıyken uyarı yalnızca köşe penceresinde görünür."),
    "break_auto": ("Mola süresini odak süresinden otomatik hesaplar (25 dk → 5, 45 → 15, 50 → 10, 60 → 15, 90 → 15).",
                   "Mola süresiyle uğraşmak istemiyorsan açık bırak.",
                   "Sonuç her zaman alt ve üst sınırın içinde kalır. Hareket molasından ayrıdır."),
    "discipline": ("Gece kapanışının ne kadar sıkı işleyeceğini belirler: Yumuşak, Sıkı ya da Demir.",
                   "Kendine verdiğin sözü tutmakta zorlanıyorsan Sıkı ya da Demir seç.",
                   "Uyku saatinde kip değiştirilemez. Pera'yı Görev Yöneticisi'nden kapatmanı engellemez; gözcü onu bir dakika içinde yeniden açar."),
    "shutdown": ("Zorunlu kapanış saatinden uyanışa kadar bilgisayarın açık kalmasını engeller; önce 60 saniyelik uyarı verir.",
                 "Uyku düzenin için güçlü bir sınır istiyorsan açık tut.",
                 "Denemeler sırasında gerçek kapanış olmaz. Kapatmak gerekçe ister."),
    "guard": ("Gözcü, Pera kapatılırsa bir dakika içinde onu yeniden açan küçük bir arka plan görevidir.",
              "Gece kilidinin kolayca atlatılmasını istemiyorsan açık bırak.",
              "Gerekçeli çıkış yaptığında aynı oturumda devre dışı kalır. Güvenlik sınırı değil, sürtünmedir."),
    "wake_task": ("Sabah bilgisayar ilk açıldığında tek bir hedef yazdırır, 10 dakika sonra \"gerçekten kalktın mı?\" diye sorar.",
                  "Sabah telefonla yatakta kalıyorsan işe yarar.",
                  "Yalnızca yazdığın cümleyi saklar; seni uyandırmaz ya da kontrol etmez."),
    "awareness": ("Seçtiğin bir uygulama açılınca kısa bir duraklama gösterir: \"şimdi bunu gerçekten istiyor muyum?\".",
                  "Vakit kaybettiren uygulamalar için kullan.",
                  "Hiçbir şeyi engellemez ya da kapatmaz; yalnızca uygulamanın program adına bakar."),
    "budget": ("Günlük aktif ekran süresi için bir üst sınır koyar. %80'inde, dolunca ve aşınca nazikçe haber verir.",
               "Ekran süresini kontrol altında tutmak istiyorsan aç.",
               "Yalnızca süreyi sayar; hiçbir içerik kaydetmez."),
    "smart_break": ("Kesintisiz aktif kullanım seçtiğin süreyi aşınca nazikçe mola önerir.",
                    "Farkında olmadan saatlerce oturuyorsan aç.",
                    "Odak oturumu sırasında gelmez; 3 dakikalık ara sayacı sıfırlar."),
    "eye_break": ("Her aralıkta 20 saniye uzağa bakmayı hatırlatır (20-20-20).",
                  "Gözün yoruluyorsa aç.",
                  "Odak sırasında gelmez."),
    "source": ("Kullanım verisinin nereden okunacağını seçer: ActivityWatch ya da Pera'nın kendi takipçisi.",
               "ActivityWatch kullanmıyorsan Otomatik seç.",
               "ActivityWatch'a yalnızca bu bilgisayardan (127.0.0.1) ve yalnızca okumak için bağlanır."),
    "store_level": ("Hangi ayrıntının saklanacağını seçer: uygulama adı, yalnızca kategori ya da hiçbiri.",
                    "Daha az iz bırakmak istiyorsan Kategori ya da Hiçbiri seç.",
                    "Pencere başlığı, web adresi ve belge adı hiçbir seçenekte saklanmaz."),
    "corner": ("Odak ve mola sırasında ekranın bir köşesinde duran küçük süre penceresi.",
               "Süreyi hep görmek istiyorsan açık bırak.",
               "Gece kilidini ya da çıkış kapısını etkilemez; tam ekranda gizlenir."),
    "desk": ("Odak başlayınca Pear ekranın dışından masayı getirir, kurar ve yanınızda çalışır.",
             "Pear'ın canlı kalmasını istiyorsan aç.",
             "Hareket seviyesi Sakin ya da Kapalıysa ritüel oynamaz; masa hazır görünür."),
    "fullscreen": ("Tam ekran uygulamada Pear'ın gizlenip gizlenmeyeceğini seçer.",
                   "WhatsApp gibi tam ekran uygulamalarda Pear'ı görmek istersen Göster seç.",
                   "Oyunda ve sunumda her seçenekte gizli kalır; ekran içeriği okunmaz."),
    "wilt": ("Hareket molası vermeden uzun süre geçince Pear yavaşça solar.",
             "Pear'ın sana hareketi hatırlatmasını istersen aç.",
             "Ölmez, kalıcı kayıp yok; tek bir molayla toparlanır. Varsayılan kapalıdır."),
    "daytype": ("Hafta içi, hafta sonu ve \"bugün özel\" için ayrı odak planı, odak süresi, mola süresi ve ekran bütçesi tutar.",
                "Hafta içi ve hafta sonu düzenin çok farklıysa aç.",
                "0 yazdığın alan Ayarlar'daki değeri kullanır. Uyku saatlerine, gece kilidine ve çıkış kapısına dokunmaz."),
    "anchors": ("Ders, vardiya, namaz gibi kendi yazdığın saatleri tutar ve günü bu saatler arasındaki bloklara böler.",
                "Günün sabit parçalarını görmek ve odağın boşluğa sığıp sığmadığını bilmek istersen ekle.",
                "Vakitleri kendisi çekmez, hiçbir şeyi ölçmez. Odağı engellemez; yalnızca sığmıyorsa söyler."),
    "energy": ("Günün enerjisini 1 ile 5 arasında tek dokunuşla işaretlersin.",
               "Gün dokusu takvimini ve etki raporunu doldurmak istersen işaretle.",
               "Puan ya da seri yoktur; işaretlemediğin gün eksik sayılmaz."),
    "games": ("Seçtiğin uygulamaların (örn. cs2.exe) aktif kullanım süresini gösterir.",
              "Oyun süreni görmek istiyorsan oyunların uygulama adını ekle.",
              "Pencere başlığı ya da içerik okunmaz; yalnızca zaten toplanan uygulama adına bakılır. Takip kapalıysa süre yoktur."),
    "card": ("Son 7 günün özetini küçük bir görsel olarak üretir; kaydedebilir ya da panoya kopyalayabilirsin.",
             "Haftanı bir yere not etmek ya da biriyle paylaşmak istersen.",
             "Yalnızca sayılar ve süreler vardır; uygulama, görev ve sınav adı yok. Hiçbir yere kendiliğinden gönderilmez."),
}


def parts(key: str) -> tuple[str, str, str]:
    return HELP[key]


def text(key: str) -> str:
    """Bilgi balonunda gösterilecek düz metin (üç satır: ne yapar, ne zaman aç, neye dokunmaz)."""
    what, when, never = HELP[key]
    return f"{what}\n\nNe zaman: {when}\nNeye dokunmaz: {never}"


# Ayar satırının başlığından bilgi anahtarına: `setting_row` başlığı burada varsa ℹ kendiliğinden eklenir (tek yerden yönetim).
TITLE_INFO: dict[str, str] = {
    "Hareket (animasyonlar)": "motion", "Hareket molası": "move_break", "Blok süresi": "move_block",
    "Son 5 dakika": "move_warn", "Son 1 dakika": "move_warn", "Uyarı sesi": "move_sound",
    "Mola süresini odak süresinden hesapla": "break_auto", "Kip": "discipline",
    "Kapanış ve zorunlu kapanış": "shutdown", "Gözcü": "guard", "Uyanış görevi": "wake_task",
    "Akıllı mola": "smart_break", "Göz molası (20-20-20)": "eye_break", "Kaynak": "source", "Neyi saklasın": "store_level",
    "Ekran bütçesi": "budget", "Uygulama duraklaması açık": "awareness", "Odak Köşesi açık": "corner",
    "Tam ekranda": "fullscreen", "Gün tipini kullan": "daytype", "Odakta masa kurma": "desk", "Solma (isteğe bağlı)": "wilt",
}


def info_key(title: str) -> str | None:
    return TITLE_INFO.get(title)
