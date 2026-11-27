"""ActivityWatch yerel sunucusu için salt okunur istemci.

Güvenlik ve gizlilik:
- Yalnızca döngü adresine (127.0.0.1, localhost, ::1) bağlanır; ayarlar bunu zorlar.
- Yalnızca GET isteği gönderir. ActivityWatch verisi değiştirilmez/silinmez.
- Yönlendirme izlenmez, sistem vekili (proxy) kullanılmaz, yanıt boyutu sınırlıdır.
- Pencere başlığı, URL ve belge adı alanları okunduğu anda atılır; yalnızca
  uygulama (süreç) adı ve süre saklanır.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

from ..core import intervals as iv

LOOPBACK = ("127.0.0.1", "localhost", "::1")
MAX_RESPONSE_BYTES = 8_000_000
_BUCKET_ID = re.compile(r"^[A-Za-z0-9._\-]{1,120}$")
_TS = re.compile(r"^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2}):(\d{2})(?:\.(\d+))?(Z|[+-]\d{2}:?\d{2})?$")
_APP = re.compile(r"[^a-z0-9._ \-+]")


class AwError(Exception):
    """kind: unreachable | timeout | http | bad_response | too_large | missing_buckets | config"""

    def __init__(self, kind: str, detail: str = ""):
        super().__init__(f"{kind}: {detail}" if detail else kind)
        self.kind = kind
        self.detail = detail


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # noqa: D401
        return None


@dataclass(frozen=True)
class Buckets:
    window: tuple[str, ...]
    afk: tuple[str, ...]
    hostname: str = ""


def parse_ts(value: Any) -> float | None:
    """ISO 8601 zaman damgası -> epoch saniyesi. Saat dilimi yoksa UTC varsayılır."""
    if not isinstance(value, str):
        return None
    match = _TS.match(value.strip())
    if not match:
        return None
    y, mo, d, h, mi, s, frac, tz = match.groups()
    try:
        micro = int((frac or "0")[:6].ljust(6, "0"))
        offset = dt.timezone.utc
        if tz and tz != "Z":
            sign = 1 if tz[0] == "+" else -1
            digits = tz[1:].replace(":", "")
            offset = dt.timezone(sign * dt.timedelta(hours=int(digits[:2]), minutes=int(digits[2:4])))
        return dt.datetime(int(y), int(mo), int(d), int(h), int(mi), int(s), micro, tzinfo=offset).timestamp()
    except (ValueError, OverflowError):
        return None


def _iso_utc(ts: int) -> str:
    return dt.datetime.fromtimestamp(ts, tz=dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")


def clean_app(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    name = value.strip().replace("\\", "/").rsplit("/", 1)[-1].casefold()
    name = _APP.sub("", name)[:64].strip()
    return name or None


class AwClient:
    def __init__(self, host: str = "127.0.0.1", port: int = 5600, timeout: float = 2.0, opener=None):
        if host not in LOOPBACK:
            raise AwError("config", "yalnızca yerel adres kullanılabilir")
        if not isinstance(port, int) or not 1 <= port <= 65535:
            raise AwError("config", "geçersiz bağlantı noktası")
        self.base = f"http://[{host}]:{port}" if ":" in host else f"http://{host}:{port}"
        self.timeout = timeout
        self._opener = opener or urllib.request.build_opener(_NoRedirect, urllib.request.ProxyHandler({}))

    def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        url = self.base + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        request = urllib.request.Request(url, method="GET", headers={"Accept": "application/json"})
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                body = response.read(MAX_RESPONSE_BYTES + 1)
        except urllib.error.HTTPError as exc:
            raise AwError("http", str(exc.code)) from None
        except urllib.error.URLError as exc:
            reason = getattr(exc, "reason", None)
            kind = "timeout" if isinstance(reason, TimeoutError) or "timed out" in str(reason) else "unreachable"
            raise AwError(kind) from None
        except TimeoutError:
            raise AwError("timeout") from None
        except OSError:
            raise AwError("unreachable") from None
        if len(body) > MAX_RESPONSE_BYTES:
            raise AwError("too_large")
        try:
            return json.loads(body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise AwError("bad_response", "JSON değil") from None

    # -- uç noktalar -------------------------------------------------------------
    def info(self) -> dict:
        data = self._get("/api/0/info")
        if not isinstance(data, dict):
            raise AwError("bad_response", "info")
        return data

    def discover(self) -> Buckets:
        info = self.info()
        hostname = info.get("hostname") if isinstance(info.get("hostname"), str) else ""
        data = self._get("/api/0/buckets/")
        if not isinstance(data, dict):
            raise AwError("bad_response", "buckets")
        window: list[str] = []
        afk: list[str] = []
        for bucket_id, meta in data.items():
            if not isinstance(bucket_id, str) or not _BUCKET_ID.match(bucket_id) or not isinstance(meta, dict):
                continue
            kind = meta.get("type")
            if kind == "currentwindow":
                window.append(bucket_id)
            elif kind == "afkstatus":
                afk.append(bucket_id)

        def prefer_host(ids: list[str]) -> tuple[str, ...]:
            if hostname:
                same = [i for i in ids if isinstance(data[i], dict) and data[i].get("hostname") == hostname]
                if same:
                    return tuple(sorted(same))
            return tuple(sorted(ids))

        if not window or not afk:
            missing = "pencere" if not window else "AFK"
            raise AwError("missing_buckets", missing)
        return Buckets(prefer_host(window), prefer_host(afk), hostname)

    def events(self, bucket_id: str, start: int, end: int, limit: int = 20000) -> list[dict]:
        if not _BUCKET_ID.match(bucket_id):
            raise AwError("config", "geçersiz bucket")
        data = self._get(f"/api/0/buckets/{urllib.parse.quote(bucket_id, safe='')}/events",
                         {"start": _iso_utc(start), "end": _iso_utc(end), "limit": limit})
        if not isinstance(data, list):
            raise AwError("bad_response", "events")
        return [e for e in data if isinstance(e, dict)]


# ---- Olay -> aralık dönüşümü ---------------------------------------------------

def _event_interval(event: dict, lo: int, hi: int) -> tuple[int, int] | None:
    start = parse_ts(event.get("timestamp"))
    duration = event.get("duration")
    if start is None or isinstance(duration, bool) or not isinstance(duration, (int, float)) or duration <= 0:
        return None
    s, e = max(int(start), lo), min(int(round(start + duration)), hi)
    return (s, e) if e > s else None


def compute_aw_rows(afk_events: list[dict], window_events: list[dict], lo: int, hi: int,
                    ) -> list[tuple[int, int, str, str | None]]:
    """AFK aralıklarını pencere olaylarıyla kesiştirir.

    Çıktı: (başlangıç, bitiş, durum, uygulama). Durum 'active' veya 'idle'.
    Ham pencere süresi doğrudan aktif sayılmaz: yalnızca 'not-afk' aralıkları
    içinde kalan kısım aktiftir. AFK olmayan ama pencere olayı bulunmayan süre
    'active' olarak, uygulama adı olmadan kaydedilir.
    """
    active_cover: list[tuple[int, int]] = []
    idle_cover: list[tuple[int, int]] = []
    for event in afk_events:
        interval = _event_interval(event, lo, hi)
        data = event.get("data")
        status = data.get("status") if isinstance(data, dict) else None
        if interval is None or status not in ("afk", "not-afk"):
            continue
        (idle_cover if status == "afk" else active_cover).append(interval)
    active_cover = iv.normalize(active_cover)
    idle_cover = iv.subtract(iv.normalize(idle_cover), active_cover)  # çelişkide aktif kazanır

    window_rows: list[tuple[int, int, str | None]] = []
    for event in window_events:
        interval = _event_interval(event, lo, hi)
        data = event.get("data")
        if interval is None or not isinstance(data, dict):
            continue
        window_rows.append((interval[0], interval[1], clean_app(data.get("app"))))  # başlık atılır
    window_rows = iv.trim_overlaps(window_rows)

    rows: list[tuple[int, int, str, str | None]] = []
    named_cover: list[tuple[int, int]] = []
    for start, end, app in window_rows:
        for s, e in iv.intersect([(start, end)], active_cover):
            rows.append((s, e, "active", app))
            named_cover.append((s, e))
    for s, e in iv.subtract(active_cover, named_cover):
        rows.append((s, e, "active", None))
    for s, e in idle_cover:
        rows.append((s, e, "idle", None))
    rows.sort(key=lambda r: (r[0], r[1]))
    return rows


def fetch_rows(client: AwClient, buckets: Buckets, lo: int, hi: int, slice_s: int = 6 * 3600,
               ) -> list[tuple[int, int, str, str | None]]:
    out: list[tuple[int, int, str, str | None]] = []
    cursor = lo
    while cursor < hi:
        nxt = min(hi, cursor + slice_s)
        afk_events: list[dict] = []
        window_events: list[dict] = []
        for bucket in buckets.afk:
            afk_events.extend(client.events(bucket, cursor, nxt))
        for bucket in buckets.window:
            window_events.extend(client.events(bucket, cursor, nxt))
        out.extend(compute_aw_rows(afk_events, window_events, cursor, nxt))
        cursor = nxt
    return out
