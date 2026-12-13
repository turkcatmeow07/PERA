# Pera hakkında

**Pera — Bilgisayar kullanırken daha dengeli bir hayat.**

Pera, bilgisayar başında geçirilen zamanı daha bilinçli yönetmeye yardımcı olan, Python ve PySide6 ile geliştirilmiş yerel öncelikli bir masaüstü uygulamasıdır. Odak oturumları, molalar, günlük plan, kullanım geçmişi ve bağlama duyarlı Pear maskotunu tek bir arayüzde bir araya getirir.

## İlkeler

- Hesap, bulut eşitlemesi, reklam ve telemetri yoktur.
- Veriler kullanıcının cihazında tutulur; dışa aktarma ve silme kullanıcı kontrolündedir.
- Klavye girdisi, ekran görüntüsü ve pencere başlığı okunmaz.
- Tarayıcı eşlikçisi açıkken Pera'ya sayfa adresi veya içeriği değil, yalnızca site kategorisi iletilir.
- Hatırlatmalar ve isteğe bağlı özellikler kullanıcının kontrolündedir.

## Platform

Pera'nın resmî hedefi **Windows 64-bit masaüstüdür**. Windows 2025 Server x64 üzerinde Python 3.12 ile CI testleri, PySide6 arayüz duman testi ve Windows EXE paketlemesi başarıyla çalışmıştır. Bu CI doğrulaması, Windows 10/11'in her sürümünde gerçek kullanıcı masaüstü testinin yapıldığı anlamına gelmez.

Linux ve macOS için yayımlanmış paket veya resmî destek yoktur. Arayüzün ve platformdan bağımsız bazı mantıkların çalışması, Windows'a özgü etkin pencere takibi, DPAPI ile korunan kayıtlar, başlangıç kaydı ve sistem entegrasyonlarının bu işletim sistemlerinde desteklendiği anlamına gelmez. Bu sistemlere yönelik bir port bu sürümün kapsamında değildir.

## Teknik bilgiler

- Giriş noktası: `main.py`
- Arayüz: PySide6 / Qt Widgets
- Uygulama sürümü: 4.27.0
- Python: proje paketleme betiği 64-bit Python 3.10 ve üzerini ister; CI Python 3.12 kullanır.
- Paketleme: Windows için PyInstaller; çıktısı taşınabilir `Pera.exe` klasörü ve ZIP'tir.

## Sürüm

Güncel sürümün özellikleri, doğrulama durumu ve bilinen platform sınırlamaları için [Pera v4.27.0 sürüm notlarına](releases/Pera-v4.27.0.md) bakın.
