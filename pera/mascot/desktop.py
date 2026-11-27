"""Win32 pencere geometrisi: monitörler ve görünür pencerelerin üst kenarları.

Ekran görüntüsü ALINMAZ, pencere başlığı ve içeriği okunmaz. Yalnızca dikdörtgen
koordinatları ve pencere sınıfı (görev çubuğu gibi sistem pencerelerini ayıklamak için)
kullanılır. Koordinatlar fiziksel pikseldir (süreç DPI duyarlı çalışır).
"""
from __future__ import annotations

import os

from ..logs import get_logger
from .rails import Rail, merge_rails, subtract_occluded_segments

log = get_logger("desktop")
_SKIP_CLASSES = {
    "Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Windows.UI.Core.CoreWindow",
    "NotifyIconOverflowWindow", "TopLevelWindowForOverflowXamlIsland", "XamlExplorerHostIslandWindow",
}


def monitor_work_areas() -> list[tuple[int, int, int, int]]:
    """Her monitörün çalışma alanı (görev çubuğu hariç): (sol, üst, sağ, alt)."""
    if os.name != "nt":
        return []
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                        ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

        proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC,
                                       ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
        user32.EnumDisplayMonitors.argtypes = [wintypes.HDC, ctypes.POINTER(wintypes.RECT), proc_type, wintypes.LPARAM]
        user32.EnumDisplayMonitors.restype = wintypes.BOOL
        user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MONITORINFO)]
        user32.GetMonitorInfoW.restype = wintypes.BOOL
        found: list[tuple[int, int, int, int]] = []

        @proc_type
        def callback(handle, _hdc, _rect, _lparam):
            info = MONITORINFO()
            info.cbSize = ctypes.sizeof(info)
            if user32.GetMonitorInfoW(handle, ctypes.byref(info)):
                w = info.rcWork
                found.append((w.left, w.top, w.right, w.bottom))
            return True

        user32.EnumDisplayMonitors(None, None, callback, 0)
        return found
    except Exception as exc:  # pragma: no cover - Windows'a özgü
        log.error("monitörler okunamadı (%s)", type(exc).__name__)
        return []


def floor_rails(areas: list[tuple[int, int, int, int]]) -> list[Rail]:
    """Her monitörün çalışma alanı tabanı (görev çubuğu üstü) bir yüzeydir."""
    return [Rail(l, r, b, "floor") for l, _t, r, b in areas]


def window_rails(areas: list[tuple[int, int, int, int]], ignored_hwnds: set[int], min_width: int = 145) -> list[Rail]:
    """Görünür pencerelerin açıkta kalan üst kenarları (üstteki pencerelerce örtülenler çıkarılır)."""
    if os.name != "nt" or not areas:
        return []
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        dwm = ctypes.WinDLL("dwmapi", use_last_error=True)
        proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        user32.EnumWindows.argtypes = [proc_type, wintypes.LPARAM]
        user32.EnumWindows.restype = wintypes.BOOL
        user32.IsWindowVisible.argtypes = [wintypes.HWND]
        user32.IsWindowVisible.restype = wintypes.BOOL
        user32.IsIconic.argtypes = [wintypes.HWND]
        user32.IsIconic.restype = wintypes.BOOL
        user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        user32.GetWindowRect.restype = wintypes.BOOL
        user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetClassNameW.restype = ctypes.c_int
        get_long = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
        get_long.argtypes = [wintypes.HWND, ctypes.c_int]
        get_long.restype = ctypes.c_ssize_t
        dwm.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
        dwm.DwmGetWindowAttribute.restype = ctypes.c_long

        left_all = min(a[0] for a in areas)
        top_all = min(a[1] for a in areas)
        right_all = max(a[2] for a in areas)
        bottom_all = max(a[3] for a in areas) + 200
        windows: list[tuple[int, int, int, int]] = []

        def rect_for(hwnd) -> tuple[int, int, int, int] | None:
            rect = wintypes.RECT()
            if dwm.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(rect), ctypes.sizeof(rect)) != 0:
                if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                    return None
            return rect.left, rect.top, rect.right, rect.bottom

        @proc_type
        def callback(hwnd, _lparam):
            try:
                handle = int(hwnd or 0)
                if handle in ignored_hwnds or not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
                    return True
                buf = ctypes.create_unicode_buffer(128)
                user32.GetClassNameW(hwnd, buf, 128)
                if buf.value in _SKIP_CLASSES:
                    return True
                if get_long(hwnd, -20) & (0x80 | 0x08000000):       # TOOLWINDOW | NOACTIVATE
                    return True
                cloaked = wintypes.DWORD(0)
                if dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked)) == 0 and cloaked.value:
                    return True
                rect = rect_for(hwnd)
                if not rect:
                    return True
                l, t, r, b = rect
                if r - l < min_width or b - t < 45 or r <= left_all or l >= right_all or b <= top_all or t >= bottom_all:
                    return True
                windows.append(rect)
            except Exception:
                pass
            return True

        user32.EnumWindows(callback, 0)
        rails: list[Rail] = []
        for index, (l, t, r, _b) in enumerate(windows):          # z sırası: öndekiler önce
            area = next((a for a in areas if a[0] <= (l + r) // 2 < a[2]), areas[0])
            if t <= area[1] + 2 or t >= area[3] - 40:
                continue                                          # ekranın tepesi / tabanı yüzey değil
            cl, cr = max(area[0], l), min(area[2], r)
            if cr - cl < min_width:
                continue
            blockers = [(max(cl, ol), min(cr, orr)) for ol, ot, orr, ob in windows[:index]
                        if ot <= t <= ob and orr > cl and ol < cr]
            for s_left, s_right in subtract_occluded_segments(cl, cr, blockers):
                if s_right - s_left >= min_width:
                    rails.append(Rail(s_left, s_right, t, "window"))
        return merge_rails(rails, y_tolerance=4, gap=18)
    except Exception as exc:  # pragma: no cover - Windows'a özgü
        log.error("pencere geometrisi okunamadı (%s)", type(exc).__name__)
        return []
