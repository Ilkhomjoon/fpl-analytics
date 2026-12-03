"""Bot foydalanuvchilari va jurnalini Excel fayliga chiqaradi.

    python tools/bot_export.py                 # data/bot/export-YYYYMMDD-HHMM.xlsx
    python tools/bot_export.py --out fayl.xlsx

Manba: `data/bot/users.json` va `data/bot/events.jsonl` (bot ishlab turganda ham
o'qish xavfsiz — fayllarga tegilmaydi). Varaqlar:

    Foydalanuvchilar   har kishi bir qator: ism, jamoa, nechta ID, ochishlar, vaqtlar
    Jamoalar           kim qaysi jamoa ID sini qachon ulagan
    Bo'limlar          kishi × bo'lim jadvali (necha marta ochgan)
    Harakatlar         butun jurnal, satrma-satr
    Fikrlar            /fikr orqali yozilganlar

Chiqqan faylda odamlarning ma'lumoti bor — `*.xlsx` va `data/bot/` git da yo'q,
uni ochiq joyga qo'ymang.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fplbrain.config import Config                      # noqa: E402
from tgbot.render import EVENT_NAMES, SECTION_NAMES     # noqa: E402
from tgbot.stats import Journal, user_rows              # noqa: E402


def local(ts, zone) -> datetime | None:
    """Vaqt belgisi → mahalliy vaqt (Excel sana sifatida tushunadi)."""
    return datetime.fromtimestamp(ts, zone).replace(tzinfo=None) if ts else None


def build(users: dict[str, dict], events: list[dict], tz: str = "Asia/Tashkent"):
    """Workbook yasaydi (saqlamaydi) — test ham shuni chaqiradi."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter
    try:
        from zoneinfo import ZoneInfo
        zone = ZoneInfo(tz)
    except Exception:
        zone = None

    def who(chat: str) -> str:
        u = users.get(chat, {})
        return (f"@{u['username']}" if u.get("username") else u.get("name")) or chat

    book = Workbook()

    def sheet(title: str, header: list[str], rows: list[list]):
        # Birinchi varaq — kitob bilan birga keladigan bo'sh varaq, qolganlari yangi
        ws = book.active if book.active.title == "Sheet" else book.create_sheet()
        ws.title = title
        ws.append(header)
        for cell in ws[1]:
            cell.font = Font(bold=True)
        for row in rows:
            ws.append(row)
        ws.freeze_panes = "A2"
        for i, name in enumerate(header, 1):
            width = max([len(str(name))] + [len(str(r[i - 1])) for r in rows if r[i - 1] is not None])
            ws.column_dimensions[get_column_letter(i)].width = min(48, max(9, width + 2))
            if rows and isinstance(rows[0][i - 1], datetime):
                for cell in ws[get_column_letter(i)][1:]:
                    cell.number_format = "dd.mm.yyyy hh:mm"
        return ws

    days = defaultdict(set)
    errors, feedback = Counter(), Counter()
    for e in events:
        days[e["chat"]].add(int(e.get("t", 0)) // 86400)
        errors[e["chat"]] += e.get("kind") == "error"
        feedback[e["chat"]] += e.get("kind") == "feedback"

    sheet("Foydalanuvchilar",
          ["Chat ID", "Ism", "Username", "Jamoa", "Jamoa ID", "Menejer", "Ulagan ID lar",
           "Ochishlar", "Faol kunlar", "Xatolar", "Fikrlar", "Liga", "Maqsad",
           "Birinchi kirgan", "Oxirgi bo'lim ochgan", "To'xtatgan"],
          [[int(r["chat"]) if r["chat"].lstrip("-").isdigit() else r["chat"], r["name"],
            f"@{r['username']}" if r["username"] else "", r["team"], r["entry_id"],
            users[r["chat"]].get("manager", ""), r["entries"], r["views"], len(days[r["chat"]]),
            errors[r["chat"]], feedback[r["chat"]], users[r["chat"]].get("league") or None,
            users[r["chat"]].get("goal") or None, local(r["first_seen"], zone),
            local(r.get("last_used"), zone),
            local(users[r["chat"]].get("blocked_at"), zone) if r.get("blocked") else None]
           for r in user_rows(events, users)])

    teams = []
    for chat, u in users.items():
        entries = u.get("entries") or (
            [{"id": u["entry_id"], "team": u.get("team", ""), "t": u.get("first_seen")}]
            if u.get("entry_id") else [])
        teams += [[who(chat), chat, e.get("id"), e.get("team", ""), local(e.get("t"), zone),
                   "ha" if e.get("id") == u.get("entry_id") else ""] for e in entries]
    sheet("Jamoalar", ["Foydalanuvchi", "Chat ID", "Jamoa ID", "Jamoa", "Ulagan vaqt", "Hozirgi"],
          sorted(teams, key=lambda r: (r[0], r[4] or datetime.min)))

    views = [e for e in events if e.get("kind") == "view"]
    keys = [k for k, _ in Counter(e.get("key", "?") for e in views).most_common()]
    per = defaultdict(Counter)
    for e in views:
        per[e["chat"]][e.get("key", "?")] += 1
    sheet("Bo'limlar", ["Foydalanuvchi", "Jami"] + [SECTION_NAMES.get(k, k) for k in keys],
          sorted(([who(chat), sum(c.values())] + [c.get(k, 0) for k in keys]
                  for chat, c in per.items()), key=lambda r: -r[1]))

    sheet("Harakatlar",
          ["Vaqt", "Foydalanuvchi", "Chat ID", "Harakat", "Bo'lim", "Jamoa ID", "Qo'shimcha",
           "Javob (s)", "Ko'rinish", "Xato", "Matn"],
          [[local(e.get("t"), zone), who(e["chat"]), e["chat"],
            EVENT_NAMES.get(e.get("kind"), e.get("kind")),
            SECTION_NAMES.get(e.get("key"), e.get("key")), e.get("entry"), e.get("arg"),
            round(e["ms"] / 1000, 1) if e.get("ms") is not None else None,
            (e.get("mode") or "rasm") if e.get("kind") == "view" else None,
            e.get("err"), e.get("text")] for e in events])

    sheet("Fikrlar", ["Vaqt", "Foydalanuvchi", "Chat ID", "Jamoa", "Matn"],
          [[local(e.get("t"), zone), who(e["chat"]), e["chat"],
            users.get(e["chat"], {}).get("team", ""), e.get("text", "")]
           for e in events if e.get("kind") == "feedback"])
    return book


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=None, help="chiqish fayli (.xlsx)")
    parser.add_argument("--config", default=None)
    args = parser.parse_args()

    cfg = Config.load(args.config)
    folder = Path(cfg.store_dir).parent / "bot"
    try:
        users = json.loads((folder / "users.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        print(f"Foydalanuvchilar fayli topilmadi yoki buzilgan: {folder / 'users.json'}")
        return 1
    events = Journal(folder / "events.jsonl").read()

    out = Path(args.out) if args.out else folder / f"export-{datetime.now():%Y%m%d-%H%M}.xlsx"
    try:
        build(users, events, cfg.timezone).save(out)
    except PermissionError:
        print(f"Faylga yozib bo'lmadi (Excel'da ochiq turgan bo'lishi mumkin): {out}")
        return 1
    # Faqat ASCII: Windows konsoli (cp1252) boshqa belgilarda yiqiladi
    print(f"{len(users)} foydalanuvchi, {len(events)} harakat. Fayl: {out.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
