"""Süreç adından kaba kategori. Yalnızca kullanıcı 'kategori düzeyinde sakla'
seçtiğinde ya da uygulama listesinde gruplama için kullanılır."""
from __future__ import annotations

_MAP = {
    "Tarayıcı": ("chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe", "arc.exe"),
    "Kod ve araçlar": ("code.exe", "devenv.exe", "pycharm64.exe", "idea64.exe", "windowsterminal.exe",
                        "cmd.exe", "powershell.exe", "pwsh.exe", "notepad++.exe", "sublime_text.exe", "git.exe"),
    "İletişim": ("discord.exe", "slack.exe", "teams.exe", "ms-teams.exe", "telegram.exe", "whatsapp.exe",
                 "zoom.exe", "skype.exe", "outlook.exe"),
    "Ofis": ("winword.exe", "excel.exe", "powerpnt.exe", "onenote.exe", "acrobat.exe", "notepad.exe",
             "soffice.bin", "notion.exe", "obsidian.exe"),
    "Medya": ("spotify.exe", "vlc.exe", "wmplayer.exe", "mpv.exe", "netflix.exe", "photos.exe"),
    "Oyun": ("steam.exe", "epicgameslauncher.exe", "valorant.exe", "league of legends.exe", "minecraft.exe",
             "gta5.exe", "cs2.exe", "eldenring.exe"),
    "Sistem": ("explorer.exe", "taskmgr.exe", "systemsettings.exe", "applicationframehost.exe", "searchhost.exe"),
}
_LOOKUP = {name: cat for cat, names in _MAP.items() for name in names}
OTHER = "Diğer"
EXCLUDED_LABEL = "Hariç tutulan"
UNKNOWN_LABEL = "Bilinmeyen uygulama"


def category_of(process_name: str | None) -> str:
    if not process_name:
        return OTHER
    return _LOOKUP.get(process_name.casefold(), OTHER)


def display_name(process_name: str | None) -> str:
    """'chrome.exe' -> 'Chrome' gibi okunur ad."""
    if not process_name:
        return UNKNOWN_LABEL
    if process_name in (EXCLUDED_LABEL, UNKNOWN_LABEL) or process_name in _MAP:
        return process_name
    base = process_name.rsplit(".", 1)[0] if process_name.casefold().endswith(".exe") else process_name
    base = base.replace("_", " ").replace("-", " ").strip()
    return base[:1].upper() + base[1:] if base else UNKNOWN_LABEL
