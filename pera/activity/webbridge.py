"""Tarayıcı eklentisi köprüsü (Tur 14, K-45): yalnızca bu bilgisayarda (127.0.0.1) dinleyen küçük sunucu.

Eklenti sitenin adresini göndermez; yalnızca bir tür etiketi (`{"cat": "video"}`) yollar. Bu dosya
gövdede yalnızca `cat` (ve +18 için isteğe bağlı `ev`: yönlendirme sayacı) alanlarını okur. Her istek gizli anahtarı (`X-Pera-Token`) ister; web
sayfaları anahtarı bilemez ve tarayıcı farklı kaynaktan gelen özel başlıklı isteği zaten engeller
(CORS başlığı verilmez). Sunucu başka bir adrese bağlanmaz ve dışarıya istek yapmaz.
"""
from __future__ import annotations

import hmac
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable

from ..core import webcat
from ..logs import get_logger

log = get_logger("webbridge")

BIND = "127.0.0.1"
MAX_BODY = 256
DRAIN_MAX = 4096                                  # erken reddedilen isteğin gövdesi en çok bu kadar okunup atılır
PATH = "/v1/cat"


def _handler(token: str, on_cat: Callable[[str], None], on_event: Callable[[str], None] | None):
    class Handler(BaseHTTPRequestHandler):
        server_version = "Pera"
        sys_version = ""

        def log_message(self, *_args) -> None:        # erişim günlüğü yazılmaz
            return

        def _drain(self) -> None:
            """Gövdeyi okuyup atar: Windows, okunmamış gövdeyle kapatılan bağlantıyı sıfırlar (WinError 10053)."""
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                return
            if 0 < length <= DRAIN_MAX and not getattr(self, "_drained", False):
                self._drained = True
                self.rfile.read(length)

        def _reply(self, code: int) -> None:
            self._drain()
            self.send_response(code)
            self.send_header("Content-Length", "0")
            self.send_header("Connection", "close")
            self.end_headers()

        def do_POST(self) -> None:
            if self.path != PATH:
                return self._reply(404)
            sent = self.headers.get("X-Pera-Token", "")
            if not token or not hmac.compare_digest(sent.encode("utf-8", "replace"), token.encode("utf-8")):
                return self._reply(403)
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                return self._reply(400)
            if not 0 < length <= MAX_BODY:
                return self._reply(413 if length > MAX_BODY else 400)
            try:
                raw = self.rfile.read(length)
                self._drained = True
                payload = json.loads(raw.decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                return self._reply(400)
            cat = webcat.valid_cat(payload.get("cat") if isinstance(payload, dict) else None)
            if cat is None:
                return self._reply(400)
            ev = payload.get("ev") if isinstance(payload, dict) else None
            if ev is not None:                                   # araya giren sayfa olayı: yalnızca +18 için, süre sayılmaz
                ev = webcat.valid_event(ev)
                if ev is None or cat != webcat.ADULT:
                    return self._reply(400)
                if on_event is not None:
                    on_event(ev)
                return self._reply(204)
            on_cat(cat)
            self._reply(204)

        def do_GET(self) -> None:
            self._reply(405)

        do_PUT = do_DELETE = do_OPTIONS = do_GET

    return Handler


class _Server(ThreadingHTTPServer):
    """Bağlantı noktası paylaşılmaz: Windows'ta SO_REUSEADDR aynı noktaya ikinci bağlanmaya izin verir (başka bir
    program noktayı çalabilir), bu yüzden kapatılır ve varsa SO_EXCLUSIVEADDRUSE kullanılır."""

    allow_reuse_address = False
    daemon_threads = True

    def server_bind(self) -> None:
        exclusive = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
        if exclusive is not None:
            self.socket.setsockopt(socket.SOL_SOCKET, exclusive, 1)
        super().server_bind()


class WebBridge:
    """Başlat/durdur; gelen türler `on_cat` ile (başka iş parçacığında) iletilir."""

    def __init__(self, port: int, token: str, on_cat: Callable[[str], None], on_event: Callable[[str], None] | None = None):
        self.port, self.token, self.on_cat, self.on_event = int(port), token, on_cat, on_event
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self._server is not None

    def start(self) -> bool:
        if self._server is not None:
            return True
        try:
            server = _Server((BIND, self.port), _handler(self.token, self.on_cat, self.on_event))
        except OSError as exc:
            log.error("tarayıcı köprüsü başlatılamadı (%s)", type(exc).__name__)
            return False
        server.daemon_threads = True
        self._server = server
        self._thread = threading.Thread(target=server.serve_forever, name="pera-webbridge", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        server, self._server = self._server, None
        if server is not None:
            try:
                server.shutdown()
                server.server_close()
            except OSError:
                pass
