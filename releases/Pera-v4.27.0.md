# Pera v4.27.0

Bu sürüm notu, mevcut **4.27.0** sürümünü yayımlamak için hazırlanmıştır.

## Yenilikler

- **Tarayıcı eşlikçisi:** Chrome ve Edge eklentisi; sitenin adresini veya içeriğini değil, yalnızca kategorisini Pera'ya gönderir. Varsayılan olarak kapalıdır.
- **+18 süre sayımı:** Kullanıcı tarafından belirlenen siteler için yerel sayım; desteklenen Windows ortamında DPAPI ile şifrelenir. Varsayılan olarak kapalıdır.
- **Arkadaş kartı:** Kullanıcının seçtiği sınırlı istatistikleri metin olarak paylaşma; hesap, bulut veya sıralama yoktur.
- **Gizlilik ve güvenlik:** Yeni özellikler isteğe bağlıdır; web köprüsü yalnızca yerel `127.0.0.1` adresinde dinler.

## Platform ve doğrulama

- **Resmî hedef:** Windows 64-bit masaüstü.
- **CI'da doğrulanan ortam:** Windows Server 2025 x64, Python 3.12.10.
- **Son Windows CI sonucu:** 937 birim testi geçti, 1 test atlandı; gerçek PySide6 arayüz duman testi ve simge üretimi geçti. PyInstaller, `Pera.exe` oluşturdu ve taşınabilir ZIP başarıyla üretildi.
- CI doğrulaması Windows 10/11 üzerinde son kullanıcı kabul testi değildir. Sürümün Windows 10/11'deki her yapılandırması ayrıca doğrulanmış sayılmaz.
- Linux ve macOS için bu sürümde resmî paket veya destek yoktur. Windows'a özgü izleme ve sistem özellikleri bu platformlara taşınmamıştır.

## Paket

Windows CI çıktısı `Pera-Windows-portable` adlı taşınabilir ZIP'tir ve başarılı [Windows CI çalıştırmasının](https://github.com/turkcatmeow07/pera/actions/runs/49110359335) Artifacts bölümünden indirilebilir. Bu CI artefaktı 14 gün saklanır; kalıcı GitHub Release için ZIP ayrıca release varlığı olarak yüklenmelidir.

## Kurulum

ZIP'i bir klasöre tamamen çıkarın ve `Pera.exe` dosyasını çalıştırın. Kullanıcı verileri uygulama dosyalarından ayrı, yerel kullanıcı veri klasöründe tutulur.
