"""Gezinme haritası ve arama dizini (K-41, saf mantık: Qt yok).

Kullanıcı bir şeyi aramak ya da tahmin etmek zorunda kalmasın diye: her sayfanın sekmeleri burada tek yerde tanımlıdır,
her ayar/özellik bir giriş olarak (sayfa, sekme) ile indekslenir ve `search()` Türkçe karakterlere bakmadan eşleştirir.
Arayüz yalnızca bu haritayı kullanır; testler her girişin gerçek bir sayfaya ve sekmeye gittiğini doğrular.
"""
from __future__ import annotations

from dataclasses import dataclass

PAGE_NAMES = {
    "overview": "Bugün", "daily": "Plan", "focus": "Odak", "night": "Gece", "usage": "Geçmiş", "mascot": "Pear",
    "notifications": "Bildirimler", "settings": "Ayarlar", "health": "Sistem sağlığı",
}

PAGE_TABS = {
    "focus": ["Oturum", "Hareket molası", "Ayarlar"],
    "night": ["Bu gece", "Plan ve kilit", "Geçmiş"],
    "usage": ["Kullanım", "Gün dokusu ve raporlar"],
    "settings": ["Görünüm ve hareket", "Bildirim ve hatırlatmalar", "Takip ve gizlilik", "Veriler", "Sistem ve bakım"],
}


@dataclass(frozen=True)
class Entry:
    title: str          # sonuçta görünen ad
    page: str
    tab: str | None
    keywords: str = ""  # aranabilir ek sözcükler (eş anlamlılar, eski adlar)

    @property
    def where(self) -> str:
        """\"Odak › Hareket molası\" biçiminde yer bilgisi."""
        base = PAGE_NAMES[self.page]
        return f"{base} › {self.tab}" if self.tab else base


ENTRIES: tuple[Entry, ...] = (
    # Bugün
    Entry("Kapanışa kalan süre", "overview", None, "gece kapanış sustur ertele geri sayım"),
    # Plan
    Entry("Günün üç işi", "daily", None, "görev iş yapılacak liste"),
    Entry("Taban hedef (zor günde)", "daily", None, "minimum küçük hedef"),
    Entry("Günün odak planı", "daily", None, "bugün kaç saat odak plan gerçek"),
    Entry("Sınav ve teslim geri sayımı", "daily", None, "deadline tarih kalan gün"),
    Entry("Yatış öncesi geri sayım", "daily", None, "kafein yemek içecek ekran 6-3-2-1"),
    Entry("Gün tipine göre plan (hafta içi, hafta sonu, özel)", "daily", None, "gün tipi odak planı mola ekran bütçesi bugün özel"),
    Entry("Önümüzdeki 7 gün (ileri tarihli plan)", "daily", None, "yarın için iş ata hafta planı"),
    Entry("Kendi sabit saatlerin (ders, vardiya, namaz)", "daily", None, "çıpa blok ders vardiya namaz saat"),
    Entry("Bugünün enerjisi", "daily", None, "enerji işaretle gün dokusu 1-5"),
    Entry("Bugün zor bir gün", "daily", None, "kötü gün yumuşak ton"),
    Entry("Eğer X ise Y (niyet kuralları)", "daily", None, "niyet cümlesi tetikleyici"),
    # Odak
    Entry("Odağı başlat", "focus", "Oturum", "süre 25 45 50 60 90 başlat durdur"),
    Entry("Dağıldım düğmesi", "focus", "Oturum", "dikkat kesinti"),
    Entry("Aklıma takılanlar", "focus", "Oturum", "park not yakala"),
    Entry("Hareket molası (aç/kapat)", "focus", "Hareket molası", "oturum modu blok yürüyüş kalk yürü"),
    Entry("Hareket molası blok süresi", "focus", "Hareket molası", "30 dk blok bölme"),
    Entry("Hareket molası süresi", "focus", "Hareket molası", "2 dk 5 dk hafif mola"),
    Entry("Hareket molası uyarıları (5 ve 1 dakika)", "focus", "Hareket molası", "uyarı ses son dakika bildirim"),
    Entry("Uyarı sesi", "focus", "Hareket molası", "ses sakin dinle"),
    Entry("Mola süreleri (odak sonrası)", "focus", "Ayarlar", "mola tablosu alt üst sınır otomatik mola"),
    Entry("Odak Köşesi (köşe penceresi)", "focus", "Ayarlar", "widget köşe pencere konum boyut sabitle"),
    Entry("Köşe penceresinde söz", "focus", "Ayarlar", "alıntı söz odakta"),
    Entry("Nefes düzeni (4-6, 4-7-8)", "focus", "Ayarlar", "nefes daire mola"),
    # Gece
    Entry("Yatma ve uyanma saati", "night", "Plan ve kilit", "uyku planı yatış uyanış gün"),
    Entry("Disiplin kipi", "night", "Plan ve kilit", "demir sıkı yumuşak gerekçe"),
    Entry("Gece kapanışı ve zorunlu kapanış", "night", "Plan ve kilit", "kapat bilgisayar uyku bölgesi"),
    Entry("Gözcü", "night", "Plan ve kilit", "guard koruma görev zamanlayıcı"),
    Entry("Uyanış görevi", "night", "Plan ve kilit", "sabah ilk hedef"),
    Entry("Hazırlık listesi", "night", "Plan ve kilit", "kapanış kartı madde"),
    Entry("Bu gece ve haftalık özet", "night", "Bu gece", "özet kopyala"),
    Entry("Susturma ve erteleme geçmişi", "night", "Geçmiş", "kayıt temizle"),
    Entry("Uyku ilişkileri raporu", "night", "Geçmiş", "bağlantılar insights"),
    # Geçmiş / Pear / Bildirimler
    Entry("Kullanım (aktif, boşta)", "usage", "Kullanım", "ekran süresi uygulama bugün dün hafta"),
    Entry("Gün dokusu takvimi", "usage", "Gün dokusu ve raporlar", "takvim enerji zor gün ay hücre"),
    Entry("Etki raporu", "usage", "Gün dokusu ve raporlar", "odak uyku telefon ilişki birliktelik"),
    Entry("Oyun süreleri", "usage", "Gün dokusu ve raporlar", "oyun exe steam süre"),
    Entry("Haftalık kart (görsel)", "usage", "Gün dokusu ve raporlar", "kart png kaydet kopyala paylaş özet"),
    Entry("Pear ayarları", "mascot", None, "maskot armut görünür dolaşır"),
    Entry("Masa ritüeli", "mascot", None, "odakta masa kurma pear desk"),
    Entry("Tam ekranda Pear", "mascot", None, "tam ekran oyun sunum gizle göster peek"),
    Entry("Pear'ın yaşamı (ihtiyaç, solma, küsme)", "mascot", None, "yeme içme ruh hali solma küsme"),
    Entry("Gelen kutusu", "notifications", None, "bildirim kayıt okunmamış"),
    # Ayarlar
    Entry("Tema (gece, gündüz)", "settings", "Görünüm ve hareket", "renk koyu açık görünüm"),
    Entry("Hareket seviyesi (Tam, Sakin, Kapalı)", "settings", "Görünüm ve hareket", "hareketi azalt animasyon reduce motion"),
    Entry("Bildirim profili", "settings", "Bildirim ve hatırlatmalar", "sakin dengeli sıkı"),
    Entry("Hatırlatma sıklığı ve bildirim biçimi", "settings", "Bildirim ve hatırlatmalar", "windows kart seyrek bütçe sessiz"),
    Entry("Akıllı mola, göz, su, yürüyüş hatırlatmaları", "settings", "Bildirim ve hatırlatmalar", "20-20-20 yemek sonrası"),
    Entry("Windows odak modu", "settings", "Bildirim ve hatırlatmalar", "rahatsız etme"),
    Entry("Gizlilik: Pera neyi okur", "settings", "Takip ve gizlilik", "veri güvenlik okumaz"),
    Entry("Kullanım takibi (ActivityWatch)", "settings", "Takip ve gizlilik", "kaynak boşta saklama hariç"),
    Entry("Günlük ekran bütçesi", "settings", "Takip ve gizlilik", "ekran süresi sınır"),
    Entry("Uygulama duraklaması", "settings", "Takip ve gizlilik", "farkındalık anı steam discord"),
    Entry("Verileri dışa aktar veya sil", "settings", "Veriler", "json csv sıfırla yedek"),
    Entry("Sistem sağlığı ve hata raporu", "health", None, "sağlık kontrolü kısayol kapanış testi pear raporu"),
    Entry("Pera'yı kaldır", "settings", "Sistem ve bakım", "kaldır uninstall bakım"),
)


_TR = str.maketrans({"İ": "i", "I": "i", "ı": "i", "ş": "s", "Ş": "s", "ğ": "g", "Ğ": "g", "ü": "u", "Ü": "u", "ö": "o", "Ö": "o", "ç": "c", "Ç": "c"})


def fold(text: str) -> str:
    """Küçük harfe çevirir ve Türkçe karakterleri sadeleştirir (\"gözcü\" ve \"gozcu\" aynı eşleşir)."""
    return text.translate(_TR).lower().replace("̇", "")


def search(query: str, limit: int = 8) -> list[Entry]:
    """Dizinde arama: başlık başı > başlıkta sözcük başı > anahtar sözcük. Boş sorgu boş liste döner."""
    words = [w for w in fold(query).split() if w]
    if not words:
        return []
    scored: list[tuple[int, int, Entry]] = []
    for order, e in enumerate(ENTRIES):
        title, kw = fold(e.title), fold(e.keywords)
        total = 0
        for w in words:
            if title.startswith(w):
                total += 4
            elif any(t.startswith(w) for t in title.replace("(", " ").replace(")", " ").replace(",", " ").split()):
                total += 3
            elif w in title:
                total += 2
            elif any(k.startswith(w) for k in kw.split()) or w in kw:
                total += 1
            else:
                total = 0
                break
        if total:
            scored.append((-total, order, e))
    scored.sort(key=lambda x: (x[0], x[1]))
    return [e for _s, _o, e in scored[:limit]]


def valid(entry: Entry) -> bool:
    """Giriş gerçek bir sayfaya (ve varsa sekmeye) işaret ediyor mu."""
    if entry.page not in PAGE_NAMES:
        return False
    if entry.tab is None:
        return True
    return entry.tab in PAGE_TABS.get(entry.page, [])
