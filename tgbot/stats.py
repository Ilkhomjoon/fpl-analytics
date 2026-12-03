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

    last = max(views, key=lambda e: e.get("t", 0), default=None)

    return {
        "users": len(users),
        # Botdan oxirgi foydalanish — faqat bo'lim ochish (admin buyruqlari hisobga kirmaydi)
        "last_use": {"t": last.get("t"), "who": who(last["chat"]), "key": last.get("key", "?")}
                    if last else None,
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
        # Voronka: kirdi → jamoa uladi → bo'lim ochdi → boshqa kuni qaytdi
        "funnel": {"started": len(users),
                   "connected": sum(1 for u in users.values() if u.get("entries") or u.get("entry_id")),
                   "viewed": len(per_chat),
                   "returned": sum(1 for d in days.values() if len(d) >= 2)},
        # So'nggi 7 kun: har kuni nechta kishi va nechta bo'lim ochish (eng eskisi birinchi)
        "daily": [{"ago": k,
                   "users": len({e["chat"] for e in events if e.get("kind") != "denied"
                                 and now - (k + 1) * DAY < e.get("t", 0) <= now - k * DAY}),
                   "views": sum(1 for e in views
                                if now - (k + 1) * DAY < e.get("t", 0) <= now - k * DAY)}
                  for k in range(6, -1, -1)],
        # Tezlik: bo'lim bo'yicha o'rtacha va eng sekin javob (soniya; keshdan kelganlari ham kiradi)
        "speed": sorted(((key, round(sum(ms) / len(ms) / 1000, 1), round(max(ms) / 1000, 1), len(ms))
                         for key, ms in _timings(views).items()), key=lambda x: -x[1])[:6],
        "modes": Counter(e.get("mode", "rasm") for e in views),
        "popular_entries": Counter(e["entry"] for e in views if e.get("entry")).most_common(5),
        "feedback": sum(1 for e in events if e.get("kind") == "feedback"),
        # Botni to'xtatganlar (bloklaganlar): hozir shu holatda turganlar va ular kim
        "blocked": sum(1 for u in users.values() if u.get("blocked")),
        "blocked_who": [who(c) for c, u in sorted(
            users.items(), key=lambda kv: -(kv[1].get("blocked_at") or 0)) if u.get("blocked")][:8],
        "blocked_week": sum(1 for e in events if e.get("kind") == "blocked"
                            and e.get("t", 0) >= now - 7 * DAY),
        "recent": [who(c) for c, _ in sorted(
            users.items(), key=lambda kv: -(kv[1].get("first_seen") or 0))[:8]],
        "since": min((e.get("t", now) for e in events), default=None),
    }


def _timings(views: list[dict]) -> dict[str, list[int]]:
    out: dict[str, list[int]] = defaultdict(list)
    for e in views:
        if e.get("ms") is not None:
            out[e.get("key", "?")].append(e["ms"])
    return out


def user_rows(events: list[dict], users: dict[str, dict]) -> list[dict]:
    """Har foydalanuvchi bir qator — `/users` ro'yxati uchun; eng so'nggi faol birinchi."""
    views = Counter(e["chat"] for e in events if e.get("kind") == "view")
    latest: dict[str, int] = {}
    used: dict[str, int] = {}                      # oxirgi BO'LIM ochish — /stats, /users kirmaydi
    for e in events:
        latest[e["chat"]] = max(latest.get(e["chat"], 0), e.get("t", 0))
        if e.get("kind") == "view":
            used[e["chat"]] = max(used.get(e["chat"], 0), e.get("t", 0))
    rows = []
    for chat, u in users.items():
        rows.append({
            "chat": chat, "name": u.get("name") or "", "username": u.get("username") or "",
            "team": u.get("team") or "", "entry_id": u.get("entry_id"),
            "entries": len(u.get("entries") or ([u["entry_id"]] if u.get("entry_id") else [])),
            "views": views.get(chat, 0), "blocked": bool(u.get("blocked")),
            "first_seen": u.get("first_seen"),
            "last_seen": max(u.get("last_seen") or 0, latest.get(chat, 0)) or None,
            "last_used": used.get(chat) or None,
        })
    return sorted(rows, key=lambda r: (-(r["last_used"] or 0), -(r["last_seen"] or 0)))


def user_detail(events: list[dict], users: dict[str, dict], chat) -> dict | None:
    """Bitta foydalanuvchining to'liq surati: kim, qaysi jamoalar, nima ochgan, qachon."""
    chat = str(chat)
    u = users.get(chat)
    if u is None:
        return None
    mine = [e for e in events if e.get("chat") == chat]
    views = [e for e in mine if e.get("kind") == "view"]
    entries = list(u.get("entries") or [])
    if not entries and u.get("entry_id"):          # jurnaldan oldin ulangan jamoa
        entries = [{"id": u["entry_id"], "team": u.get("team", ""), "t": u.get("first_seen")}]
    timed = [e["ms"] for e in views if e.get("ms") is not None]
    return {
        "chat": chat, "name": u.get("name") or "", "username": u.get("username") or "",
        "team": u.get("team") or "", "manager": u.get("manager") or "",
        "entry_id": u.get("entry_id"), "league": u.get("league") or 0, "goal": u.get("goal") or 0,
        "blocked": bool(u.get("blocked")), "blocked_at": u.get("blocked_at"),
        "first_seen": u.get("first_seen"),
        # users.json da vaqt 10 daqiqada bir yoziladi — jurnaldagi so'nggi harakat aniqroq
        "last_seen": max([u.get("last_seen") or 0] + [e.get("t", 0) for e in mine]) or None,
        # Botdan oxirgi foydalanish: so'nggi ochilgan bo'lim (admin buyruqlari emas)
        "last_used": views[-1].get("t") if views else None,
        "last_key": views[-1].get("key") if views else None,
        "entries": entries,
        "days": len({int(e.get("t", 0)) // DAY for e in mine if e.get("kind") != "denied"}),
        "views": len(views),
        "sections": Counter(e.get("key", "?") for e in views).most_common(),
        "errors": [e for e in mine if e.get("kind") == "error"][-5:],
        "feedback": [e for e in mine if e.get("kind") == "feedback"][-5:],
        "avg_seconds": round(sum(timed) / len(timed) / 1000, 1) if timed else None,
        "recent": mine[-12:][::-1],
    }
