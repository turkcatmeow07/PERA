"""Hatırlatma metinleri.

İlkeler: kısa, sakin, suçlamayan. Aynı cümle üst üste gelmez; sıra hafta
numarasına göre kayar, böylece birkaç hafta sonra da tanıdık bir kalıba
dönüşmez. {alanlar} biçimlendirme içindir.
"""
from __future__ import annotations

import datetime as dt

POOLS: dict[str, list[tuple[str, str]]] = {
    "pre_long": [
        ("Kapanışa {left} var", "Yarım kalan işi şimdi toparlamaya başlayabilirsin."),
        ("Akşamın son bölümü", "{shutdown} gibi kapatacağız. Açık kalan bir şey varsa şimdi not al."),
        ("Bir saat kaldı", "Yeni bir iş açmak yerine mevcut olanı bitirmek için güzel bir zaman."),
        ("{shutdown}'de kapanış", "Henüz vakit var; sadece haberin olsun."),
        ("Kapanışa az var", "Dosyaları kaydedip yarın ilk yapacağın işi bir satıra yaz."),
        ("Gün sona yaklaşıyor", "{shutdown}'de ekranı bırakacaksın. Şimdiden yavaşlamak kolaylaştırır."),
    ],
    "pre_short": [
        ("Kapanışa {left}", "Açık dosyalarını kaydet."),
        ("Son çeyrek", "Yeni bir şeye başlama; var olanı bağla."),
        ("{left} sonra kapanış", "Kaydedilmemiş bir şey kaldı mı?"),
        ("Neredeyse vakit", "Şimdi kaydedersen kapanış sorunsuz geçer."),
        ("Kapanış yaklaşıyor", "Sekmeleri ve belgeleri toparla."),
        ("Az kaldı", "Sıradaki adım: kaydet, kapat, ışıkları kıs."),
    ],
    "due": [
        ("Mavi ışığı bırakma vakti", "Yatmadan önceki son yarım saatte ekranı ve parlak ışığı azaltmak, uykuya hazırlanmayı kolaylaştırabilir."),
        ("Ekranı bırakma vakti", "Yatmaya yarım saat var. Bilgisayarı şimdi kapatalım mı?"),
        ("Kapanış zamanı", "Gün yeterince uzadı. Kapatıp dinlenmeye geçelim."),
        ("Gece rutini", "Işık azalırken uyku hazırlanır. Bilgisayarı kapatalım mı?"),
        ("Bugünlük bu kadar", "Kalan iş yarına. Kapatmak için hazırsan söyle."),
    ],
    "late": [
        ("Kapanış saati geçti", "Bilgisayarı şimdi kapatmak hâlâ iyi bir fikir."),
        ("Geç oldu", "Uyku vaktin yaklaşıyor ya da geçiyor olabilir. Kapatalım mı?"),
        ("Hâlâ buradasın", "Önemli bir iş yoksa bilgisayarı kapatıp dinlenebilirsin."),
    ],
    "nag": [
        ("Hâlâ açıksın", "Bir işin varsa sorun değil. Yoksa kapatmak için uygun bir an."),
        ("Küçük bir yoklama", "Şu an yaptığın şey yarına kalamaz mı?"),
        ("Saat ilerliyor", "Uyku süren kısalıyor. Kapatmayı düşünür müsün?"),
        ("Bir mola ver", "Kalkıp su iç, sonra bilgisayarı kapatmayı tekrar düşün."),
        ("Yarınki sen", "Yarın daha dinlenmiş olmak ister. Kapatalım mı?"),
        ("Hatırlatma", "Kapanış saati geçti. İstersen biraz daha ertele ya da kapat."),
        ("Şimdi iyi bir an", "Bir şeyi bitirdiysen kaydet ve kapat."),
    ],
    "forced_deadline": [
        ("Saat doldu, kontrol bende :P", "Kaydet kaydedeceğini, birazdan kapatıyorum. Senin uyuman lazım :D"),
        ("Mesai bitti kanka", "Pazarlık yok. Dosyalar kaydedildiyse sorun yok, değilse acele et :P"),
        ("Tık tık, kapanış vakti :D", "Uyku sınırı geldi. Yastık seni bekliyor, ben de bilgisayarı kapatıyorum."),
        ("Ben dedim, sen yaptın :P", "Sınır saati geldi, kapatıyorum. Yarın sağ olsun diyeceksin."),
    ],
    "intruder": [
        ("Kontrol bende :P", "Bilgisayarı neden açtın ki, geri kapatıcam ben? Yatsana oğlum! :D"),
        ("Yakalandın :D", "Bu saatte bilgisayar açmak da neyin nesi? Kapatıyorum şunu, yat uyu :P"),
        ("Hadi hadi, yatağa :D", "Pazarlık yok, kontrol bende. Senin uyuman lazım, kapanıyorum."),
        ("Ben uyumuyorum ama sen uyuyacaksın", "Kapatıyorum şimdi. Sabah bana dua edersin :P"),
        ("Bir daha mı denedin? :P", "Her açışında kapatırım, yorulan ben olmam. Uykuya!"),
        ("Yine mi sen? :D", "Gecenin bu saatinde ekran başında ne arıyorsun? Yat lan, kapanıyorum :P"),
    ],
    "pass_used": [
        ("Tamam, hakkını yaktın :P", "Bu hafta bir daha yok. Bu gece serbestsin ama bence yine de yat :D"),
        ("İyi sebepti, geçtin :D", "Haftalık hakkın bitti. Bir dahaki hafta görüşürüz :P"),
    ],
    "grace_given": [
        ("Hadi bir kerelik :P", "15 dakika sonra yine kapatıyorum. Süre işliyor, yat artık :D"),
        ("Zor ikna ettin :D", "15 dakika. Bitince kontrol yine bende, haberin olsun :P"),
    ],
    "walk": [
        ("Yemekten sonra kısa yürüyüş", "Beş dakikalık hafif bir yürüyüş genelde iyi gelir. Telefonu masada bırak."),
        ("Biraz yürüyelim", "Yemekten sonra kalkıp birkaç dakika dolaşmak rahatlatır. Ekran bekleyebilir."),
        ("Ayaklarını hatırla", "Yemek sonrası beş dakika yürü; dönünce işe daha taze devam edersin."),
        ("Kısa tur", "Koridorda ya da dışarıda küçük bir tur at, sonra kaldığın yerden devam."),
    ],
    "night_report_late": [
        ("Dün gece", "Yatma saatinden sonra bilgisayar {open} açık kaldı ({active} aktif). En son {last} civarındaydı."),
        ("Gece özeti", "Yatma saatini {open} aşmışsın; son hareket {last} civarı. Bu gece daha erken deneyelim mi?"),
        ("Sabah raporu", "Dün gece yatma saatinden sonra {open} açık kaldın, {active} kadarı aktif kullanım."),
    ],
    "night_report_ok": [
        ("Güzel gece", "Yatma saatinde bilgisayar kapalıydı. Böyle devam."),
        ("Kapanış tamam", "Dün gece zamanında kapandın. Günaydın."),
        ("Temiz gece", "Yatma saatinden sonra bilgisayar açık kalmadı. Aferin sana :D"),
    ],
    "smart_break_firm": [
        ("Mola vakti geçti", "{minutes} dakikadır kesintisiz ekrandasın ve iki uyarıyı geçtin. Beş dakika kalk, sonra devam."),
        ("Ciddi söylüyorum", "Ekran başında {minutes} dakika oldu. Kalk, su iç, biraz gerin; iş bekler."),
        ("Bir dakika dur", "Mola uyarısını iki kez geçtin. Şimdi kısa bir ara ver, sonra kaldığın yerden devam."),
    ],
    "smart_break_hard": [
        ("Bu artık ısrar :P", "{minutes} dakika oldu, dört uyarıyı geçtin. Kalk şu sandalyeden, beş dakika sonra buradayım :D"),
        ("Kontrol bende :P", "{minutes} dakikadır kıpırdamıyorsun. Hadi kalk, mola benden sana emir :D"),
        ("Pes etmiyorum", "Her seferinde 'sonra' diyorsun ama ben de vazgeçmiyorum. Kalk, beş dakika uzaklaş :P"),
    ],
    "break_done_verified": [
        ("Mola gerçekten alındı", "Mola boyunca ekrandan uzak kaldın. Aferin, devam etmeye hazırsın."),
        ("Temiz mola", "Klavye ve fare sessizdi, bu gerçek bir mola. Güzel."),
    ],
    "break_done_busy": [
        ("Mola dolu dolu olmadı", "Mola boyunca ekrandaydın. Bir dahaki sefere kalkıp biraz uzaklaşmayı dene."),
        ("Ekran bırakılmadı", "Bu molanın çoğunda bilgisayar başındaydın. Kısa da olsa ayağa kalkmak fark eder."),
    ],
    "screen_80": [
        ("Ekran bütçesi %80", "Bugünkü ekran bütçenin %80'ine geldin ({used} / {limit}). Kalan zamanı akıllıca kullan."),
        ("Bütçe daralıyor", "Bugün {used} ekran başında geçti, bütçen {limit}. Sona yaklaşıyorsun."),
    ],
    "screen_100": [
        ("Ekran bütçesi doldu", "Bugünkü bütçen {limit} idi ve doldu. Bundan sonrası fazla mesai :P"),
        ("Bütçe bitti", "{limit} bütçeyi doldurdun. Kapatıp başka bir şey yapmaya ne dersin?"),
    ],
    "screen_over": [
        ("Bütçeyi {over} aştın", "Ekran bütçesini {over} aştın. Kontrol bende, biraz ara ver :D"),
        ("Hâlâ buradasın :P", "Bütçen bitti, {over} fazla mesai yapıyorsun. Kalk biraz."),
    ],
    "wake_prompt": [
        ("Günaydın!", "Güne tek net hedefle başla. Bugün neyi bitirmen lazım?"),
        ("Kalktın, harika :D", "Bilgisayarı açtın; şimdi bugünün tek hedefini yaz, sonra gazla."),
        ("Hadi güne başlayalım", "Tek bir şey seç ve yaz: bugün bitirirsen memnun olacağın şey ne?"),
    ],
    "wake_check": [
        ("Gerçekten kalktın mı? :P", "Hedefin: {goal}. Ayağa kalktın, su içtin, ışığı açtın mı?"),
        ("İkinci kontrol", "Hâlâ yatakta değilsin, değil mi? Hedefin: {goal}."),
    ],
    "awareness_night": [
        ("Bu saatte mi?", "{app} şimdi mi gerçekten? Nefes al, sonra karar ver :P"),
        ("Gece yarısı projesi mi?", "{app} açıldı ama saat geç. Uyku seni bekliyor, kontrol bende :D"),
        ("Dur bakalım", "{app} için en iyi saat bu değil. Biraz düşün, sonra karar senin."),
    ],
    "trial_zone": [
        ("Deneme gecesi", "Gerçek modda bilgisayar şimdi kapanırdı (zorunlu kapanış {latest}). Saatler doğruysa böyle devam; yanlışsa Gece sayfasından düzelt."),
        ("Bu gece sadece uyarı", "Zorunlu kapanış {latest} idi; deneme sürdüğü için kapatmıyorum. {left} deneme gecesi kaldı."),
    ],
    "trial_done": [
        ("Deneme bitti", "Bundan sonra zorunlu kapanış gerçek: uyku bölgesinde bilgisayar kapanır. Kontrol bende :P"),
    ],
    "smart_break": [
        ("{minutes} dakikadır aralıksızsın", "Birkaç dakika kalkıp gerinmek iyi gelir."),
        ("Kısa bir mola", "Omuzlarını gevşet, pencereden dışarı bak."),
        ("Ara verme zamanı", "{minutes} dakika oldu. Suyunu tazele, sonra devam."),
        ("Gözlerin ve sırtın", "Ekrandan başını kaldırıp ayağa kalkma zamanı."),
        ("Mola önerisi", "Beş dakikalık bir yürüyüş sonraki saati kolaylaştırır."),
        ("Omuzlarını çevir", "Omuzlarını on kez yavaşça geriye çevir, sonra boynunu nazikçe iki yana eğ. Ağrıtırsa dur."),
        ("Bilek molası", "Kollarını öne uzat, bileklerini yavaşça yukarı ve aşağı bük. Klavye ve fare sonrası iyi gelir."),
        ("Ayağa kalk", "Ayağa kalk, parmak uçlarında yükselip yavaşça in. On tekrar yeter."),
        ("Sırtını aç", "Ellerini başının üstünde kenetle, yavaşça yukarı uzan ve hafifçe yana eğil."),
        ("Kısa bir yürüyüş", "Odanda ya da koridorda birkaç dakika yürü. Telefonu masada bırak."),
        ("Boynunu dinlendir", "Çeneni göğsüne doğru yavaşça indir, bir iki nefes bekle, sonra başını toparla."),
    ],
    "eye": [
        ("20 saniye uzağa bak", "Yaklaşık altı metre ötedeki bir noktaya odaklan."),
        ("Göz molası", "Ekrandan uzaklaş, birkaç kez yavaşça göz kırp."),
        ("Gözlerini dinlendir", "20 saniye boyunca uzak bir yere bak."),
        ("Yavaş yavaş göz kır", "Kapakların tam kapanacak şekilde on kez yavaşça göz kır. Ekrana bakarken kırpma azalır."),
        ("20-20-20", "Yaklaşık altı metre uzağa yirmi saniye bak, sonra birkaç tam göz kırp."),
        ("Göze mola", "Uzağa bak, on kez tam ve yavaş göz kır. Sonra kaldığın yerden devam."),
        ("Ekranı bırak, uzağa bak", "Pencereden dışarı bak; gözlerin odağı bir an uzakta dinlensin. Birkaç kez yavaşça göz kır."),
    ],
    "water": [
        ("Bir bardak su", "Son suyunu ne zaman içtin?"),
        ("Su molası", "Kalkıp bir bardak su doldur."),
        ("Su vakti", "Küçük bir yudum bile yeter, devam et."),
    ],
    "awareness": [
        ("{app} açılıyor", "Şu an bunu bilerek mi açıyorsun?"),
        ("Kısa bir durup bakış", "{app} için bir amacın var mı?"),
        ("{app}", "Ne kadar kalmak istediğine karar verdin mi?"),
    ],
    "focus_done": [
        ("Odak tamamlandı", "{minutes} dakika bölünmeden çalıştın."),
        ("Süre doldu", "Güzel bir blok oldu. Mola zamanı."),
        ("Bitti", "{minutes} dakikalık odak kayda geçti."),
    ],
    "focus_done_move": [          # kısa (bölünmeyen) oturum sonu: son mola aynı zamanda hareket molası
        ("Odak tamamlandı", "{minutes} dakika çalıştın. Kalk, yürü, su iç; mola senin."),
        ("Süre doldu", "Bir tur bitti. Ayağa kalkıp birkaç adım atmak için güzel an."),
        ("Bitti", "{minutes} dakikalık odak kayda geçti. Biraz yürü, bir bardak su al."),
    ],
    "move_break": [               # bölünmüş oturumda blok arası hareket molası başlıyor
        ("Hareket molası", "Kalk, yürü, su iç. Süre durdu; döndüğünde kaldığın yerden devam."),
        ("Blok bitti", "{minutes} dakika dolu. Birkaç dakika ayaktayken bacaklarını açmak iyi gelir."),
        ("Ayağa kalk", "Kısa bir yürüyüş, bir bardak su. Sayaç hareket molasında bekliyor."),
    ],
    "move_done": [                # hareket molası bitti, yeni blok başladı
        ("Yeni blok başladı", "{minutes} dakika sürecek. Masana dönebilirsin."),
        ("Devam", "Hareket molası bitti, sıradaki blok {minutes} dakika."),
    ],
    "break_done": [
        ("Mola bitti", "Hazırsan yeni bir odak oturumu başlatabilirsin."),
        ("Döndün", "Sıradaki işe geçebiliriz."),
    ],
    "morning": [
        ("Günaydın", "Dün {yesterday} aktif kullanım kaydedildi."),
        ("Yeni gün", "Bugünün planı hazır: {tasks} görev açık."),
    ],
}


# Zor gün tonu (T4.2, K-12): "Bugün zor bir gün" işaretliyken aynı bağlamlar bu yumuşak metinlerle gelir. Kurallar, süreler ve
# kapanış saatleri değişmez; yalnızca dil. Her havuz, normal havuzun kullandığı alanlarla aynı {alanları} kullanır.
SOFT_POOLS: dict[str, list[tuple[str, str]]] = {
    "late": [
        ("Saat geç oldu", "Bugün zor geçtiyse dinlenmek daha da önemli. Kapatalım mı?"),
        ("Dinlenme vakti", "Yoruldun, anlaşılır. Kalan iş yarına; bilgisayarı kapatabiliriz."),
    ],
    "nag": [
        ("Nazik bir hatırlatma", "Bugün yeterince uğraştın. Hazır olunca kapatabiliriz."),
        ("Bir nefes al", "Kapanış saati geçti. İstersen biraz ertele, istersen şimdi kapat; ikisi de olur."),
        ("Yarın yeni bir gün", "Kalan şey yarın da duracak. Kapatıp dinlenmek iyi gelir."),
    ],
    "forced_deadline": [
        ("Uyku sınırı geldi", "Zor bir gündü, biliyorum. Birazdan bilgisayarı kapatıyorum; açık işini kaydetmeye vaktin var."),
        ("Dinlenme zamanı", "Sınır saati geldi, kapatıyorum. Kaydet, derin bir nefes al; yarın yeniden deneriz."),
    ],
    "intruder": [
        ("Bu saatte buradasın", "Uyku saati içindesin; bilgisayarı kapatıyorum. Bugün zor geçmiş olabilir, bari dinlen."),
        ("Şimdi dinlenme vakti", "Bu saatte açık kalmasın; kapatıyorum. Yarın daha iyi olur."),
    ],
    "pass_used": [
        ("Hakkın kullanıldı", "Bu hafta bir daha yok. Bu gece serbestsin; yine de mümkünse dinlen."),
    ],
    "grace_given": [
        ("15 dakika ek süre", "Bitince tekrar kapatacağım. İşini toparla, sonra dinlen."),
    ],
    "smart_break_firm": [
        ("Kısa bir ara iyi gelir", "{minutes} dakikadır ekrandasın. Bugün zor bir gün olsa bile beş dakika kalkmak seni rahatlatır."),
        ("Biraz uzaklaş", "Ekran başında {minutes} dakika oldu. Su iç, omuzlarını bırak; sonra devam edersin."),
    ],
    "smart_break_hard": [
        ("Kendine nazik ol", "{minutes} dakikadır aralıksızsın. Beş dakikalık bir mola bugün özellikle yararlı."),
        ("Kalkıp bir nefes al", "{minutes} dakika oldu. Kısa bir yürüyüş ya da bir bardak su yeter."),
    ],
    "break_done_busy": [
        ("Mola kısa kaldı", "Olsun. Bir dahaki molada birkaç dakika uzaklaşmayı dene, acele yok."),
    ],
    "screen_100": [
        ("Ekran bütçesi doldu", "Bugünkü bütçen {limit} idi. Bugün zor geçtiyse yormadan bitirebilirsin."),
    ],
    "screen_over": [
        ("Bütçeyi {over} aştın", "Bugün için yeter bile. Bir ara verip dinlenebilirsin."),
    ],
    "awareness_night": [
        ("Bu saatte", "{app} şimdi mi gerçekten? Bugün zor geçtiyse dinlenmek de bir seçenek; karar senin."),
    ],
    "wake_prompt": [
        ("Günaydın", "Bugün küçük tut: tek, kolay bir hedef yaz. Gerisi zaten bir bonus."),
    ],
    "wake_check": [
        ("Nasılsın?", "Hedefin: {goal}. Yavaş başla; kalktın, su içtin, ışığı açtın mı?"),
    ],
    "trial_done": [
        ("Deneme bitti", "Bundan sonra zorunlu kapanış gerçek: uyku bölgesinde bilgisayar kapanır."),
    ],
    "night_report_late": [
        ("Dün gece", "Yatma saatinden sonra bilgisayar {open} açık kaldı ({active} aktif). Zor bir dönem olabilir; bu gece biraz daha erken denersin."),
    ],
    "night_report_ok": [
        ("Güzel gece", "Yatma saatinde bilgisayar kapalıydı. Dinlenmek iyi geldi umarım."),
    ],
}


def iso_week(now: dt.datetime) -> int:
    return now.isocalendar()[1]


class MessageBook:
    """Son kullanılanları tekrarlamadan, haftaya göre kaydırarak seçim yapar."""

    def __init__(self, store=None, recent: int = 3, soft_when=None):
        self.store = store
        self.recent = recent
        self.soft_when = soft_when          # İsteğe bağlı: (now) -> bool; doğruysa yumuşak havuzlar kullanılır
        self._memory: dict[str, list[int]] = {}

    def _history(self, context: str) -> list[int]:
        if self.store is None:
            return self._memory.get(context, [])
        value = self.store.get_json(f"msg:{context}", [])
        return [int(x) for x in value if isinstance(x, int)] if isinstance(value, list) else []

    def _save(self, context: str, history: list[int]) -> None:
        if self.store is None:
            self._memory[context] = history
        else:
            self.store.set_json(f"msg:{context}", history)

    def pick(self, context: str, now: dt.datetime, **fields: str) -> tuple[str, str]:
        pool = POOLS[context]
        key = context
        if context in SOFT_POOLS and self.soft_when is not None and self.soft_when(now):
            pool, key = SOFT_POOLS[context], "soft:" + context
        context = key
        history = self._history(context)
        blocked = set(history[-min(self.recent, len(pool) - 1):]) if len(pool) > 1 else set()
        candidates = [i for i in range(len(pool)) if i not in blocked]
        index = candidates[(iso_week(now) + len(history)) % len(candidates)]
        self._save(context, (history + [index])[-8:])
        title, body = pool[index]
        safe = {k: str(v) for k, v in fields.items()}
        return _fill(title, safe), _fill(body, safe)


def _fill(text: str, fields: dict[str, str]) -> str:
    out = text
    for key, value in fields.items():
        out = out.replace("{" + key + "}", value)
    return out


def backoff_minutes(base_min: float, ignored: int, intensity: str = "normal") -> float:
    """Yok sayılan hatırlatmaların aralığı uzar (en fazla 3 kat); 'low' yoğunlukta 1,5 kat daha seyrek."""
    factor = min(3.0, 1.0 + 0.5 * max(0, ignored))
    if intensity == "low":
        factor *= 1.5
    return base_min * factor
