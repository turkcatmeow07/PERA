"""İzin verici sahte PySide6.

Amaç: Qt olmayan ortamda arayüz kodunun *kendi* Python hatalarını (tanımsız ad,
yanlış bağımsız değişken sayısı, eksik içe aktarma, mantık hataları) yakalamak.
Qt API adlarının doğruluğunu DOĞRULAMAZ; bunun için tools/smoke_ui.py gerçek
PySide6 ile derleme sırasında çalışır.
"""
from __future__ import annotations

import sys
import types

_cache: dict[tuple[str, str], type] = {}
_RETURNS = {"checkedId": 0, "devicePixelRatioF": 1.0, "devicePixelRatio": 1.0, "width": 800, "height": 600,
            "value": 30, "toPlainText": "", "toString": "23:00", "winId": 1, "currentIndex": 0, "isChecked": False,
            "minimumWidth": 100, "minimumHeight": 100, "left": 0, "right": 1920, "top": 0, "bottom": 1080}


class _Meta(type):
    def __getattr__(cls, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _make(cls.__name__, name)

    def __or__(cls, other):
        return cls

    __ror__ = __and__ = __rand__ = __or__


class Any(metaclass=_Meta):
    def __init__(self, *a, **k):
        pass

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        if name in _RETURNS:
            value = _RETURNS[name]
            return lambda *a, **k: value
        return Any()

    def __round__(self, n=None):
        return 0

    def __abs__(self):
        return self

    def __call__(self, *a, **k):
        return Any()

    def __iter__(self):
        return iter(())

    def __bool__(self):
        return True

    def __int__(self):
        return 0

    __index__ = __int__

    def __float__(self):
        return 0.0

    def __len__(self):
        return 0

    def count(self, *a):
        return 0

    def __getitem__(self, i):
        return Any()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def __format__(self, spec):
        return ""

    def __str__(self):
        return ""

    def __hash__(self):
        return id(self)

    def _same(self, *a):
        return self

    __or__ = __ror__ = __and__ = __rand__ = __add__ = __radd__ = __sub__ = __rsub__ = _same
    __mul__ = __rmul__ = __truediv__ = __rtruediv__ = __floordiv__ = __neg__ = _same

    def __lt__(self, o): return False
    __le__ = __gt__ = __ge__ = __lt__


def _make(scope: str, name: str) -> type:
    key = (scope, name)
    if key not in _cache:
        _cache[key] = _Meta(name, (Any,), {})
    return _cache[key]


class _Module(types.ModuleType):
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _make(self.__name__, name)


def install() -> list[str]:
    names = ["PySide6", "PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets", "PySide6.QtNetwork"]
    for n in names:
        sys.modules[n] = _Module(n)
    return names


def uninstall(names: list[str]) -> None:
    for n in names:
        sys.modules.pop(n, None)
    for mod in [m for m in sys.modules if m.startswith("pera.ui") or m == "pera.app"]:
        sys.modules.pop(mod, None)
