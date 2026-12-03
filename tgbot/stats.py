"""Botdan kim va qanday foydalanayotgani — jurnal va undan yig'ma hisobot.

Nega kerak: nimani sotishni bilish uchun avval nima ishlatilayotganini ko'rish
kerak (qaysi bo'lim bosiladi, odamlar qaytadimi, bir kishi nechta jamoani ko'radi).

Jurnal — `data/bot/events.jsonl`, har hodisa bitta satr (faqat qo'shiladi):

    {"t": 1764750000, "chat": "123", "kind": "view", "key": "squad", "entry": 34191}

`kind`: `start` (birinchi /start), `id` (jamoa ID ulandi), `view` (bo'lim
ochildi), `error` (bo'lim hisoblanmadi), `denied` (yopiq sinovda rad etildi).
Xabar matni, parol yoki token yozilmaydi. Fayl git da yo'q (`data/bot/`).

Hisobot faqat adminlarga: `config.yaml` da `bot_admin_chats: [chat_id]`, botda `/stats`.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections import Counter, defaultdict
from pathlib import Path

log = logging.getLogger("userbot.stats")
DAY = 86400


class Journal:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.lock = threading.Lock()

    def add(self, chat_id, kind: str, **fields) -> None:
        """Hodisani yozadi. Yozib bo'lmasa — bot ishlayveradi (jurnal ikkinchi darajali)."""
        row = {"t": int(time.time()), "chat": str(chat_id), "kind": kind}
        row.update({k: v for k, v in fields.items() if v not in (None, "")})
        try:
            with self.lock:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with self.path.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        except OSError as exc:
            log.warning("jurnalga yozilmadi: %s", exc)

    def read(self) -> list[dict]:
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        rows = []
        for line in lines:
            try:
                rows.append(json.loads(line))
            except ValueError:                     # yarim yozilgan satr — o'tkazib yuboriladi
                continue
        return rows


def summary(events: list[dict], users: dict[str, dict], now: float | None = None) -> dict:
    """Jurnal va foydalanuvchilar ro'yxatidan yig'ma ko'rsatkichlar."""
    now = now or time.time()
    views = [e for e in events if e.get("kind") == "view"]

    def active(since: float) -> int:
        return len({e["chat"] for e in events if e.get("t", 0) >= since and e.get("kind") != "denied"})

    def fresh(since: float) -> int:
        return sum(1 for u in users.values() if (u.get("first_seen") or 0) >= since)

    entries: dict[str, set] = defaultdict(set)     # bir kishi nechta jamoani ko'rgan
    for e in events:
        if e.get("kind") in ("id", "view") and e.get("entry"):
            entries[e["chat"]].add(e["entry"])
    per_chat = Counter(e["chat"] for e in views)
    days = defaultdict(set)                        # qaytib kelish: necha xil kunda kirgan
    for e in events:
        if e.get("kind") != "denied":
            days[e["chat"]].add(int(e.get("t", 0)) // DAY)

    def who(chat: str) -> str:
        u = users.get(chat, {})
        name = u.get("username") and f"@{u['username']}" or u.get("name") or chat
        return f"{name} ({u['team']})" if u.get("team") else str(name)

    return {
        "users": len(users),
        "with_entry": sum(1 for u in users.values() if u.get("entry_id")),
        "new_today": fresh(now - DAY), "new_week": fresh(now - 7 * DAY),
        "active_today": active(now - DAY), "active_week": active(now - 7 * DAY),
        "views": len(views), "views_today": sum(1 for e in views if e.get("t", 0) >= now - DAY),
        "sections": Counter(e.get("key", "?") for e in views).most_common(),
        "errors": Counter(e.get("key", "?") for e in events if e.get("kind") == "error").most_common(5),
        "denied": len({e["chat"] for e in events if e.get("kind") == "denied"}),
        "returning": sum(1 for d in days.values() if len(d) >= 2),
        "multi_entry": sorted(((who(c), len(s)) for c, s in entries.items() if len(s) >= 2),
                              key=lambda x: -x[1])[:8],
        "entries_seen": len({x for s in entries.values() for x in s}),
        "top": [(who(c), n) for c, n in per_chat.most_common(8)],
        "recent": [who(c) for c, _ in sorted(
            users.items(), key=lambda kv: -(kv[1].get("first_seen") or 0))[:8]],
        "since": min((e.get("t", now) for e in events), default=None),
    }
