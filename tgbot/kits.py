"""Klub futbolkalari — FPL saytidagi rasmlar, diskda keshlanadi.

    kits.DIR = Path("data/cache/shirts")     # yoqish (userbot.py shuni qiladi)
    kits.kit(43, gk=False)                   # → PIL rasm yoki None

Rasm FPL dan bir marta yuklanadi (`shirt_{klub kodi}-220.png`, darvozabonniki
`_1`) va `DIR` da qoladi — 20 klub × 2 = 40 ta kichik fayl. `DIR` berilmagan
bo'lsa (testlar, sozlanmagan muhit) yoki rasm yuklanmasa — `None` qaytadi va
karta o'zi chizadigan, pozitsiya rangidagi futbolkaga qaytadi.

**Rasmlar repoga qo'yilmaydi** (`data/cache/` git da yo'q): ular Premier Liga va
klublarning mulki. Shaxsiy/sinov foydalanish uchun muammo emas, lekin pullik
xizmatda ishlatishdan oldin bu savolni alohida ko'rib chiqish kerak.
"""

from __future__ import annotations

import logging
import threading
from pathlib import Path

import requests
from PIL import Image

log = logging.getLogger("userbot.kits")

URL = "https://fantasy.premierleague.com/dist/img/shirts/standard/shirt_{name}-220.png"
DIR: Path | None = None            # None — futbolkalar o'chiq
CROP = 0.66                        # rasmning yuqori qismi (FPL dagidek: yoqa va ko'krak)

_memory: dict[tuple, Image.Image | None] = {}
_lock = threading.Lock()


def fetch(name: str) -> Path | None:
    """Futbolka faylining yo'li (`43` yoki `43_1`); kerak bo'lsa FPL dan yuklab oladi."""
    if DIR is None:
        return None
    path = DIR / f"{name}.png"
    if not path.is_file():
        try:
            resp = requests.get(URL.format(name=name), timeout=8,
                                headers={"User-Agent": "Mozilla/5.0"})
            if resp.status_code != 200 or not resp.content.startswith(b"\x89PNG"):
                log.warning("futbolka yuklanmadi (%s): %s", name, resp.status_code)
                return None
            DIR.mkdir(parents=True, exist_ok=True)
            path.write_bytes(resp.content)
        except (requests.exceptions.RequestException, OSError) as exc:
            log.warning("futbolka yuklanmadi (%s): %s", name, type(exc).__name__)
            return None
    return path


def _load(name: str) -> Image.Image | None:
    path = fetch(name)
    if path is None:
        return None
    try:
        return Image.open(path).convert("RGBA")
    except Exception as exc:                        # buzilgan fayl — keyingi safar qayta yuklansin
        log.warning("futbolka fayli buzilgan (%s): %s", name, exc)
        try:
            path.unlink()
        except OSError:
            pass
        return None


def kit(code, gk: bool = False, width: int = 124) -> Image.Image | None:
    """Klub futbolkasi (shaffof fonda, yuqori qismi). Bo'lmasa — None."""
    if DIR is None or not code:
        return None
    key = (int(code), bool(gk), width)
    with _lock:
        if key not in _memory:
            raw = _load(f"{int(code)}_1" if gk else str(int(code)))
            if raw is not None:
                raw = raw.crop((0, 0, raw.width, int(raw.height * CROP)))
                raw = raw.resize((width, round(raw.height * width / raw.width)), Image.LANCZOS)
            _memory[key] = raw
        return _memory[key]
