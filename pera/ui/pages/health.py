"""Sağlık kontrolü: Pera'nın kritik parçaları çalışıyor mu, tek bakışta."""
from __future__ import annotations

from PySide6.QtWidgets import QVBoxLayout

from ...core import health
from ..widgets import Section, button, hbox, label
from .common import Page, page_header

_SYMBOL = {health.OK: ("✔", "dusk"), health.WARN: ("!", "warn"), health.FAIL: ("✖", "warn"), health.INFO: ("i", "muted")}


class HealthPage(Page):
    title = "Sistem sağlığı"

    def __init__(self, ctx):
        super().__init__(ctx)
        self._last = 0.0
        self.add(page_header("Sistem sağlığı", "Pera'nın kritik parçaları çalışıyor mu? Bir şey ters giderse buradan teşhis edip rapor kopyalarsın. (Ayarlar › Sistem)"))
        head = Section("Her şey çalışıyor mu?", "Kritik parçaların durumu. Hiçbir kişisel içerik toplanmaz; yalnızca durum ve sayılar.")
        self.summary = label("", "dusk", wrap=True)
        head.add(self.summary)
        head.add(hbox(button("Yeniden kontrol et", "", lambda: self.refresh(True)),
                      button("Hata raporunu kopyala", "", lambda: ctx.controller.copy_health_report()), None, spacing=8))
        self.add(head)
        self.list_section = Section("Durum")
        self.rows = QVBoxLayout()
        self.rows.setSpacing(10)
        self.list_section.add(self.rows)
        self.add(self.list_section)
        tests = Section("Denemeler", "Her biri güvenli ve geri alınabilir.")
        tests.add(hbox(button("Test bildirimi gönder", "", lambda: ctx.controller.test_notification()),
                       button("Kapanış testi (60 sn, iptal edilebilir)", "", lambda: self._after(ctx.controller.run_shutdown_test)),
                       None, spacing=8))
        tests.add(hbox(button("Gözcüyü yeniden kur", "", lambda: self._after(ctx.controller.reinstall_guard)),
                       button("Denemeyi bitir (gerekçe ister)", "", lambda: self._after(ctx.controller.end_trial_dialog)),
                       None, spacing=8))
        self.add(tests)
        pear = Section("Pear tam ekranda görünmüyor mu?", "Bir uygulamayı (örneğin WhatsApp) tam ekran yap, birkaç saniye bekle, sonra buraya dönüp raporu kopyala. "
                       "Rapor yalnızca durum kodlarını ve pencerenin sınıf adını içerir; başlık, belge adı ya da ekran içeriği okunmaz.")
        pear.add(hbox(button("Pear raporunu kopyala", "", lambda: ctx.controller.copy_pear_report()), None, spacing=8))
        self.add(pear)
        self.finish()
        self.refresh(True)

    def _after(self, fn) -> None:
        fn()
        self.refresh(True)

    def checks(self) -> list[health.Check]:
        probe = getattr(self.ctx, "probe", None) or health.Probe()
        return health.collect(self.ctx.brain, probe, self.ctx.now(), getattr(self.ctx, "trusted", None))

    def refresh(self, force: bool = False) -> None:
        import time
        if not force and time.monotonic() - self._last < 10:
            return
        self._last = time.monotonic()
        checks = self.checks()
        problems = sum(c.status == health.FAIL for c in checks)
        warns = sum(c.status == health.WARN for c in checks)
        self.summary.setText("Her şey yolunda görünüyor." if not (problems or warns)
                             else f"{problems} sorun, {warns} dikkat edilecek şey var.")
        while self.rows.count():
            item = self.rows.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for c in checks:
            mark, style = _SYMBOL[c.status]
            self.rows.addWidget(label(f"{mark}  {c.name}", style, wrap=True))
            self.rows.addWidget(label(c.detail, "small", wrap=True))
