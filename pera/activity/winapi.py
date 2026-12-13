"""Windows sistem çağrıları (ctypes). Windows dışında güvenli varsayılanlar döner.

Hiçbir işlev pencere başlığı, pencere içeriği, tuş basışı veya ekran görüntüsü
okumaz. Ön plandaki uygulamanın yalnızca çalıştırılabilir dosya adı alınır.
"""
from __future__ import annotations

import os
import subprocess
import sys

from ..logs import get_logger

log = get_logger("winapi")
IS_WINDOWS = os.name == "nt"
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_PERSONALIZE = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"


class WinApi:
    """Takipçinin ihtiyaç duyduğu sistem bilgileri. Testlerde sahtesi yazılır."""

    def __init__(self) -> None:
        self._ready = False
        self._u = self._k = self._s = None

    def _load(self) -> bool:
        if not IS_WINDOWS:
            return False
        if self._ready:
            return True
        try:
            import ctypes
            from ctypes import wintypes

            u = ctypes.WinDLL("user32", use_last_error=True)
            k = ctypes.WinDLL("kernel32", use_last_error=True)
            s = ctypes.WinDLL("shell32", use_last_error=True)

            class LASTINPUTINFO(ctypes.Structure):
                _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

            self._LASTINPUTINFO = LASTINPUTINFO
            u.GetLastInputInfo.argtypes = [ctypes.POINTER(LASTINPUTINFO)]
            u.GetLastInputInfo.restype = wintypes.BOOL
            u.GetForegroundWindow.argtypes = []
            u.GetForegroundWindow.restype = wintypes.HWND
            u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
            u.GetWindowThreadProcessId.restype = wintypes.DWORD
            u.OpenInputDesktop.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            u.OpenInputDesktop.restype = wintypes.HANDLE
            u.CloseDesktop.argtypes = [wintypes.HANDLE]
            u.CloseDesktop.restype = wintypes.BOOL
            k.GetTickCount.argtypes = []
            k.GetTickCount.restype = wintypes.DWORD
            k.GetTickCount64.argtypes = []
            k.GetTickCount64.restype = ctypes.c_ulonglong
            k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            k.OpenProcess.restype = wintypes.HANDLE
            k.CloseHandle.argtypes = [wintypes.HANDLE]
            k.CloseHandle.restype = wintypes.BOOL
            k.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                     ctypes.POINTER(wintypes.DWORD)]
            k.QueryFullProcessImageNameW.restype = wintypes.BOOL
            s.SHQueryUserNotificationState.argtypes = [ctypes.POINTER(ctypes.c_int)]
            s.SHQueryUserNotificationState.restype = ctypes.c_long
            self._ct, self._wt = ctypes, wintypes
            self._u, self._k, self._s = u, k, s
            self._ready = True
        except Exception as exc:  # pragma: no cover - Windows'a özgü
            log.error("winapi yüklenemedi (%s)", type(exc).__name__)
            return False
        return True

    def idle_seconds(self) -> float | None:
        if not self._load():
            return None
        info = self._LASTINPUTINFO()
        info.cbSize = self._ct.sizeof(info)
        if not self._u.GetLastInputInfo(self._ct.byref(info)):
            return None
        return ((self._k.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000.0

    def uptime_seconds(self) -> float | None:
        if not self._load():
            return None
        return self._k.GetTickCount64() / 1000.0

    def foreground_process(self) -> str | None:
        """Ön plandaki uygulamanın exe adı (küçük harf). Başlık okunmaz."""
        if not self._load():
            return None
        hwnd = self._u.GetForegroundWindow()
        if not hwnd:
            return None
        pid = self._wt.DWORD(0)
        self._u.GetWindowThreadProcessId(hwnd, self._ct.byref(pid))
        if not pid.value:
            return None
        handle = self._k.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return None
        try:
            size = self._wt.DWORD(1024)
            buf = self._ct.create_unicode_buffer(size.value)
            if not self._k.QueryFullProcessImageNameW(handle, 0, buf, self._ct.byref(size)):
                return None
            return os.path.basename(buf.value).casefold() or None
        finally:
            self._k.CloseHandle(handle)

    def session_locked(self) -> bool:
        """Oturum kilitliyse (güvenli masaüstü) giriş masaüstü açılamaz."""
        if not self._load():
            return False
        handle = self._u.OpenInputDesktop(0, False, 0x0100)  # DESKTOP_SWITCHDESKTOP
        if not handle:
            return True
        self._u.CloseDesktop(handle)
        return False

    def notification_state(self) -> str | None:
        """'busy' | 'fullscreen' | 'presentation' | 'quiet' | 'ok' | None"""
        if not self._load():
            return None
        state = self._ct.c_int(0)
        if self._s.SHQueryUserNotificationState(self._ct.byref(state)) != 0:
            return None
        return {1: "away", 2: "busy", 3: "fullscreen", 4: "presentation", 5: "ok", 6: "quiet", 7: "ok"}.get(state.value)

    def fast_startup_enabled(self) -> bool:
        if not IS_WINDOWS:
            return False
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r"SYSTEM\CurrentControlSet\Control\Session Manager\Power") as key:
                return bool(winreg.QueryValueEx(key, "HiberbootEnabled")[0])
        except OSError:
            return False


def compute_pc_on_since(now_ts: int, uptime_s: float | None, fast_startup: bool,
                        session_start_ts: int | None) -> int | None:
    """'PC açık' süresinin başlangıcı.

    Windows Hızlı Başlatma açıkken kapatıp açmak çalışma süresini sıfırlamaz;
    bu durumda Pera'nın kendi nabız kayıtlarından bulduğu oturum başı da kullanılır.
    """
    if uptime_s is None:
        return session_start_ts
    boot = int(now_ts - uptime_s)
    if fast_startup and session_start_ts and session_start_ts > boot:
        return session_start_ts
    return boot


# ---- Tema / başlangıç kaydı -----------------------------------------------------

def _read_dword(path: str, name: str) -> int | None:
    if not IS_WINDOWS:
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            return int(winreg.QueryValueEx(key, name)[0])
    except OSError:
        return None


def apps_prefer_dark() -> bool | None:
    value = _read_dword(_PERSONALIZE, "AppsUseLightTheme")
    return None if value is None else value == 0


def taskbar_prefers_light() -> bool:
    value = _read_dword(_PERSONALIZE, "SystemUsesLightTheme")
    return True if value is None else value == 1


def autostart_command(background: bool = True) -> str:
    """Başlangıç kaydı komutu; boşluklu yollarda tırnaklıdır (yol enjeksiyonu önlemi)."""
    if getattr(sys, "frozen", False):
        base = f'"{sys.executable}"'
    else:
        interpreter = sys.executable
        if interpreter.casefold().endswith("python.exe"):
            candidate = interpreter[:-10] + "pythonw.exe"
            interpreter = candidate if os.path.exists(candidate) else interpreter
        main = os.path.abspath(sys.argv[0])
        base = f'"{interpreter}" "{main}"'
    return base + (" --background" if background else "")


def set_autostart(name: str, enabled: bool, command: str | None = None) -> bool:
    if not IS_WINDOWS:
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, command or autostart_command())
            else:
                try:
                    winreg.DeleteValue(key, name)
                except FileNotFoundError:
                    pass
        return True
    except OSError as exc:
        log.error("başlangıç kaydı yazılamadı (%s)", type(exc).__name__)
        return False


def autostart_enabled(name: str) -> bool:
    if not IS_WINDOWS:
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
            winreg.QueryValueEx(key, name)
            return True
    except OSError:
        return False


# ---- Bilgisayarı kapatma ----------------------------------------------------------

def _shutdown_exe() -> str:
    root = os.environ.get("SystemRoot", r"C:\Windows")
    return os.path.join(root, "System32", "shutdown.exe")


def _os_shutdown_blocked() -> bool:
    """Testler, derleme ve duman testi sırasında gerçek kapatma komutu ASLA çalışmaz."""
    return os.environ.get("PERA_BLOCK_OS_SHUTDOWN", "") not in ("", "0")


def _run_shutdown(args: list[str]) -> bool:
    # Eşzamanlı çalışır: "/s" ile "/a" komutları birbirini yarıştırmaz (önce planla, sonra iptal et).
    try:
        done = subprocess.run([_shutdown_exe(), *args], creationflags=_NO_WINDOW, shell=False,
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=8, check=False)
        return done.returncode == 0
    except (OSError, subprocess.SubprocessError) as exc:
        log.error("kapatma komutu çalışmadı (%s)", type(exc).__name__)
        return False


def shutdown_start(seconds: int, comment: str, force: bool = False) -> bool:
    """Windows kapanışını başlatır.

    force=False (gönüllü kapanış): '/f' kullanılmaz, kaydedilmemiş işler için Windows sorar.
    force=True (en geç kapanış): '/f' ile açık uygulamalar kapatılır; bu yüzden çağıran taraf
    önce kullanıcıya geri sayımla kaydetme süresi vermelidir.
    """
    if not IS_WINDOWS or _os_shutdown_blocked():
        return False
    args = ["/s"] + (["/f"] if force else []) + ["/t", str(max(0, min(int(seconds), 600))), "/c", comment[:120]]
    return _run_shutdown(args)


def shutdown_abort() -> bool:
    """Bekleyen kapatmayı iptal eder (planlı kapatma yoksa sessizce False döner)."""
    if not IS_WINDOWS or _os_shutdown_blocked():
        return False
    return _run_shutdown(["/a"])


def open_notification_settings() -> bool:
    """Windows 'Bildirimler' ayar sayfasını açar (Rahatsız Etme/Odak orada elle açılır)."""
    if not IS_WINDOWS:
        return False
    try:
        os.startfile("ms-settings:notifications")      # type: ignore[attr-defined]
        return True
    except OSError as exc:
        log.error("ayarlar açılamadı (%s)", type(exc).__name__)
        return False


class RegistryKV:
    """Küçük anahtar/değer deposu (HKCU\\Software\\Pera\\State). Veritabanı silinse bile hak kayıtları ve
    korunan ayar özeti burada ikinci kopya olarak durur. Windows dışında hiçbir şey yapmaz."""
    _KEY = r"Software\Pera\State"

    @staticmethod
    def _name(key: str) -> str:
        return "".join(c if c.isalnum() or c in "-_." else "_" for c in key)[:120]

    def get(self, key: str) -> str | None:
        if not IS_WINDOWS:
            return None
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self._KEY) as handle:
                value, _kind = winreg.QueryValueEx(handle, self._name(key))
                return str(value)
        except OSError:
            return None

    def set(self, key: str, value: str) -> None:
        if not IS_WINDOWS:
            return
        try:
            import winreg
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, self._KEY) as handle:
                winreg.SetValueEx(handle, self._name(key), 0, winreg.REG_SZ, str(value)[:4000])
        except OSError as exc:
            log.error("kayıt defteri yazılamadı (%s)", type(exc).__name__)


# ---- Ses (Odak Köşesi bitiş sesi) ---------------------------------------------------------

def play_wav(data: bytes) -> bool:
    """Bellekteki WAV'ı arka planda çalar (`winsound`, Windows standart kütüphanesi). Windows dışında ya da hata olursa False."""
    if not IS_WINDOWS or not data:
        return False
    try:
        import winsound
        winsound.PlaySound(data, winsound.SND_MEMORY | winsound.SND_ASYNC)
        return True
    except Exception:
        log.exception("bitiş sesi çalınamadı")
        return False


def animations_enabled() -> bool:
    """Windows'ta \"Pencerelerde animasyon göster\" açık mı (SPI_GETCLIENTAREAANIMATION). Windows dışında ya da hata olursa True."""
    if not IS_WINDOWS:
        return True
    try:
        import ctypes
        flag = ctypes.c_int(1)
        if ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(flag), 0):
            return bool(flag.value)
    except Exception:
        log.exception("animasyon ayarı okunamadı")
    return True


# ---- Kaldırıcıyı başlatma ----------------------------------------------------------------

def launch_uninstaller(path: str) -> bool:
    """Inno Setup kaldırıcısını ayrı süreç olarak başlatır (Pera kapanınca da çalışır). Yalnızca `unins*.exe`,
    mevcut dosya ve tam yol kabul edilir; `shell=False`. Testte/derlemede (PERA_BLOCK_OS_SHUTDOWN) asla çalışmaz."""
    if not IS_WINDOWS or _os_shutdown_blocked():
        return False
    try:
        if not os.path.isabs(path) or not os.path.isfile(path):
            return False
        name = os.path.basename(path).lower()
        if not (name.startswith("unins") and name.endswith(".exe")):
            return False
        flags = 0x00000008 | 0x00000200          # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        subprocess.Popen([path], creationflags=flags, shell=False, close_fds=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except (OSError, subprocess.SubprocessError) as exc:
        log.error("kaldırıcı başlatılamadı (%s)", type(exc).__name__)
        return False


def foreground_handle() -> int | None:
    """Ön plandaki pencerenin tutamacı (yalnızca sayı; başlık/içerik okunmaz). Yakala kutusu kapanınca odağı geri vermek içindir."""
    if not IS_WINDOWS:
        return None
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        user32.GetForegroundWindow.restype = wintypes.HWND
        hwnd = user32.GetForegroundWindow()
        return int(hwnd) if hwnd else None
    except Exception:
        log.exception("ön plan penceresi alınamadı")
        return None


def restore_foreground(handle: int | None) -> bool:
    """Yakala kutusundan sonra odağı önceki pencereye iade eder (en iyi çaba; Windows kısıtlayabilir)."""
    if not IS_WINDOWS or not handle:
        return False
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        user32.IsWindow.argtypes = [wintypes.HWND]
        if not user32.IsWindow(wintypes.HWND(handle)):
            return False
        user32.SetForegroundWindow.argtypes = [wintypes.HWND]
        return bool(user32.SetForegroundWindow(wintypes.HWND(handle)))
    except Exception:
        log.exception("ön plan penceresi geri verilemedi")
        return False


# ---- Global kısayol kaydı (yalnızca RegisterHotKey; tuş kancası ya da tuş okuma yok) -----------

def hotkey_register(ident: int, modifiers: int, vk: int) -> bool:
    """Tek bir global kısayolu kaydeder. Başka program tutuyorsa ya da Windows değilse False döner."""
    if not IS_WINDOWS:
        return False
    try:
        import ctypes
        return bool(ctypes.windll.user32.RegisterHotKey(None, int(ident), int(modifiers), int(vk)))
    except Exception:
        log.exception("global kısayol kaydedilemedi")
        return False


def hotkey_unregister(ident: int) -> bool:
    if not IS_WINDOWS:
        return False
    try:
        import ctypes
        return bool(ctypes.windll.user32.UnregisterHotKey(None, int(ident)))
    except Exception:
        log.exception("global kısayol kaldırılamadı")
        return False


def tick_count_ms() -> int:
    """Açılıştan beri geçen milisaniye (aynı oturumda geriye gitmez, yeniden başlatınca sıfırlanır)."""
    if IS_WINDOWS:
        try:
            import ctypes
            k = ctypes.WinDLL("kernel32")
            k.GetTickCount64.restype = ctypes.c_ulonglong
            return int(k.GetTickCount64())
        except Exception:  # pragma: no cover
            pass
    import time
    return int(time.monotonic() * 1000)


def _schtasks(args: list[str]) -> bool:
    root = os.environ.get("SystemRoot", r"C:\Windows")
    try:
        done = subprocess.run([os.path.join(root, "System32", "schtasks.exe"), *args], creationflags=_NO_WINDOW,
                              shell=False, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=20, check=False)
        return done.returncode == 0
    except (OSError, subprocess.SubprocessError) as exc:
        log.error("görev zamanlayıcı komutu çalışmadı (%s)", type(exc).__name__)
        return False


def guard_task_install(xml_path: str, name: str) -> bool:
    """Görevi XML dosyasından kurar/yeniler (kullanıcı hesabıyla, yönetici izni gerekmez)."""
    return IS_WINDOWS and _schtasks(["/Create", "/TN", name, "/XML", xml_path, "/F"])


def guard_task_remove(name: str) -> bool:
    return IS_WINDOWS and _schtasks(["/Delete", "/TN", name, "/F"])


def guard_task_exists(name: str) -> bool:
    return IS_WINDOWS and _schtasks(["/Query", "/TN", name])


def acquire_single_instance(name: str):
    """Aynı anda tek örnek. Başarılıysa tutulacak tutamacı, değilse None döner."""
    if not IS_WINDOWS:
        return object()
    try:
        import ctypes
        from ctypes import wintypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
        k.CreateMutexW.restype = wintypes.HANDLE
        handle = k.CreateMutexW(None, False, f"Local\\{name}")
        if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
            return None
        return handle
    except Exception:  # pragma: no cover
        return object()

# ---- Windows DPAPI (şifreli yerel kayıt; +18 sayımı için, Tur 14) -----------------------------------
def dpapi_protect(data: bytes) -> bytes | None:
    """Veriyi geçerli Windows kullanıcısına bağlı şifreler. Windows dışında ya da hatada None (kalıcı yazılmaz)."""
    return _dpapi(data, protect=True)


def dpapi_unprotect(blob: bytes) -> bytes | None:
    return _dpapi(blob, protect=False)


def _dpapi(data: bytes, protect: bool) -> bytes | None:
    if not IS_WINDOWS or not isinstance(data, (bytes, bytearray)):
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class Blob(ctypes.Structure):
            _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

        crypt = ctypes.WinDLL("crypt32", use_last_error=True)
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        buf = ctypes.create_string_buffer(bytes(data), len(data))
        src = Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
        out = Blob()
        fn = crypt.CryptProtectData if protect else crypt.CryptUnprotectData
        ok = fn(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out))
        if not ok:
            return None
        try:
            return ctypes.string_at(out.pbData, out.cbData)
        finally:
            kernel.LocalFree(out.pbData)
    except Exception:  # pragma: no cover - Windows'a bağlı
        return None

