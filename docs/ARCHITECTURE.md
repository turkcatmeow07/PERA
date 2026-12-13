# Mimari

```
Windows (ctypes)  ──►  activity.winapi ─┐
ActivityWatch :5600 ─►  activity.aw_client ─► activity.service ─► core.store (SQLite)
                                                   │ snapshot()            │
                                                   ▼                       ▼
                          core.brain  ◄── settings, sleepplan, snooze, focus, reminders, messages
                              │ tick() → [Effect]                core.usage (birleştirme, rapor)
                              ▼
                       ui.app.Controller ─► toast / dialogs / window (Qt)   ui.pet ─► mascot.body (fizik)
```

- `core` Qt ve Windows'a bağlı değildir; tüm kurallar burada ve testlidir. `Brain.tick(now)` saniyede bir çağrılır, arayüzün göstereceği `Effect` listesini döndürür.
- Zaman: plan mantığı yerel duvar saatiyle (saat dilimsiz), depolama UTC epoch ile çalışır; gün sınırları yaz/kış saatinde 23/25 saat olabilir (testli).
- Aralıklar yarı açık `[başlangıç, bitiş)`; `usage.effective_rows` ActivityWatch'ı öncelikli sayar, Pera kayıtlarından AW'nin örttüğü kısmı çıkarır, böylece çift sayım olmaz.
- Kaynak geçişleri `source_events`'e, veri boşlukları `gap` olarak yazılır; tahmin yapılmaz.
- Arayüz: çerçevesiz Qt penceresi, kod ile çizilen simgeler ve grafikler, tek stil sayfası (`ui/theme.py`), gündüz/gece sistemle uyumlu.
- Mascot: `mascot.body.PetBody` saf fizik (ray, yerçekimi, zıplama, sürükleyip fırlatma); `ui.pet.PetWindow` yalnızca zaman verir ve çizer. Odakta masa sahnesi (4.20.0): `mascot.ritual` saf durum makinesi (giriş, oturma, hareket molası, çıkış; sahne tuvali ve `plan_site` yerleşimi), `PetWindow` sahneyi katmanlı (arka prop, Pear, ön prop) çizer; sahnede fizik durur, gövde sahnedeki Pear'la senkron tutulur.
- Ad değişikliği: `pera/brand.py` ve `packaging/` içindeki `Pera` geçtiği yerler.
