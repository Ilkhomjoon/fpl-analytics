"""Ko'p foydalanuvchili bot: har kim o'z jamoa ID sini yuboradi, bo'limlar tugma bilan ochiladi.

    python userbot.py            # TELEGRAM_TOKEN .env dan
    python userbot.py --demo     # tarmoqsiz, soxta ma'lumot bilan

TAMOYILLAR

* **Parol yo'q.** Bot faqat jamoa ID si bilan, FPL ning ochiq ma'lumotida ishlaydi.
  Telegram chatida parol so'rash xavfli, serverda saqlash esa javobgarlik. Narxi:
  tarkib oxirgi deadline holatida, transferlar soni va sotish narxlari taxminiy.
* **Hisob web bilan bir xil.** Har bo'lim `web/*view.py` dagi o'sha funksiyani
  chaqiradi; bu yerda faqat matn ko'rinishi (`render.py`) va suhbat mantig'i.
* **Hech kim kutib qolmaydi.** Hisoblash 5–30 soniya oladi, shuning uchun u
  alohida oqimda ketadi: tugma darhol javob oladi, xabar esa tayyor bo'lgach
  yangilanadi. Bir foydalanuvchi — bir vaqtda bitta so'rov.
* **FPL ni bezovta qilmaslik.** Bir vaqtda eng ko'pi `WORKERS` ta hisob; natijalar
  `CACHE_TTL` soniya keshlanadi; raqiblar namunasi diskda (bir oraliq — bir marta).

Foydalanuvchilar ro'yxati `data/bot/users.json` da (git da yo'q): chat ID,
jamoa ID, jamoa nomi. Boshqa hech narsa saqlanmaydi.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fplbrain.telegram import Telegram
from web import (captainview, chipsview, draftview, h2hview, paceview, rankview,
                 rivalsview, squadview, transferview)

from . import render
from .stats import Journal, summary, user_detail, user_rows

log = logging.getLogger("userbot")

WORKERS = 2               # bir vaqtda nechta hisob (FPL ga bosim shu bilan cheklanadi)
CACHE_TTL = 600           # bo'lim natijasi shuncha soniya qayta hisoblanmaydi
WORLD_TTL = 600           # bir jamoa uchun umumiy asos (reyting, EV lar)
MAX_LEAGUE_BUTTONS = 6
MAX_RIVAL_BUTTONS = 8

# (kalit, tugma matni, jamoa ID kerakmi)
SECTIONS = [
    ("squad", "👕 Jamoam", True),
    ("rank", "🎯 O'rnim", True),
    ("captain", "⭐ Kapitan", True),
    ("transfers", "🔁 Transferlar", True),
    ("chips", "⚡ Chiplar", True),
    ("rivals", "🏆 Raqiblar", True),
    ("draft", "➕ Jamoa tuzish", False),
    ("h2h", "⚔️ H2H", False),
    ("pace", "🏁 Maqsad", True),
]
TITLES = {key: title for key, title, _ in SECTIONS}
ENTRY_URL = re.compile(r"entry/(\d+)")

BRAND = "FPLUzbekistan"
BANNER = Path(__file__).resolve().parent / "assets" / "banner.png"

WELCOME = (
    f"<b>{BRAND}</b> — FPL jamoangiz uchun shaxsiy tahlil: kim o'ynaydi, kimni "
    "kapitan qilish, kimni sotib kimni olish va raqiblaringizga nisbatan qayerdasiz.\n\n"
    "Boshlash uchun <b>jamoa ID</b> ingizni yuboring. Uni FPL saytida "
    "«Points» sahifasining manzilidan olasiz:\n"
    "<code>fantasy.premierleague.com/entry/<b>1234567</b>/event/11</code>\n\n"
    "Raqamning o'zini yoki butun havolani yuborsangiz bo'ladi. Parol kerak emas — "
    "bot faqat ochiq ma'lumot bilan ishlaydi."
)
HELP = (
    "/menu — bo'limlar\n"
    "/id — jamoa ID ni almashtirish\n"
    "/fikr — taklif yoki xato haqida yozish\n"
    "/help — shu yordam\n\n"
    "Bot ochiq ma'lumot bilan ishlaydi: tarkibingiz oxirgi deadline holatida "
    "ko'rinadi, shu turda qilgan transferlaringiz esa deadline'dan keyin."
)


class Users:
    """Chat → jamoa. Bitta JSON fayl; yozish qulf ostida va atom (vaqtinchalik fayl orqali)."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.lock = threading.Lock()
        try:
            self.data: dict[str, dict] = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.data = {}

    def get(self, chat_id) -> dict:
        return self.data.get(str(chat_id), {})

    def update(self, chat_id, **fields) -> None:
        with self.lock:
            row = self.data.setdefault(str(chat_id), {})
            row.update(fields)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(self.path)


class BotApp:
    def __init__(self, cfg, client, tg: Telegram | None = None,
                 users: Users | None = None, sync: bool = False) -> None:
        self.cfg, self.client = cfg, client
        self.tg = tg or Telegram(cfg.telegram_token, "multi")
        self.users = users or Users(Path(cfg.store_dir).parent / "bot" / "users.json")
        self.allowed = {str(c) for c in (getattr(cfg, "bot_allowed_chats", None) or [])}
        self.admins = {str(c) for c in (getattr(cfg, "bot_admin_chats", None) or [])}
        # Avtomatik xabarlar oluvchilari: alohida ro'yxat berilmagan bo'lsa — hamma admin
        self.notify_only = {str(c) for c in (getattr(cfg, "bot_notify_chats", None) or [])}
        self.journal = Journal(self.users.path.with_name("events.jsonl"))
        self.sync = sync                       # testlar uchun: hisob shu oqimning o'zida
        self.pool = ThreadPoolExecutor(max_workers=WORKERS, thread_name_prefix="fpl")
        self.busy: set[str] = set()
        self.busy_lock = threading.Lock()
        self.cache: dict[tuple, tuple[float, str, dict]] = {}
        # Rasm ko'rinishi bor bo'limlar: kesh kaliti → {"photo": PNG baytlari yoki
        # Telegram file_id, "caption": qisqa izoh}. Matn bilan birga yangilanadi.
        self.photos: dict[tuple, dict] = {}
        self.team_names: dict[int, str] = {}      # jamoa ID → nomi (kartaning sarlavhasi uchun)
        self.worlds: dict[int, tuple[float, object]] = {}
        self.entry_locks: dict[int, threading.Lock] = {}
        self.locks_lock = threading.Lock()

    # ----------------------------------------------------------- yordamchi
    def permitted(self, chat_id) -> bool:
        """Ro'yxat bo'sh bo'lsa — hamma uchun ochiq; aks holda faqat ro'yxatdagilar."""
        return not self.allowed or str(chat_id) in self.allowed

    def send(self, chat_id, text: str, keyboard: dict | None = None) -> int | None:
        payload = {"chat_id": chat_id, "text": text[:4096], "parse_mode": "HTML",
                   "disable_web_page_preview": True}
        if keyboard:
            payload["reply_markup"] = keyboard
        return (self.tg.call("sendMessage", payload) or {}).get("message_id")

    def edit(self, chat_id, message_id, text: str, keyboard: dict | None = None) -> int | None:
        """Xabarni joyida almashtiradi; xabar yo'q bo'lsa yangisini yuboradi.

        Ishlatilgan xabar ID sini qaytaradi — keyingi yangilash o'shanga boradi.
        """
        if not message_id:
            return self.send(chat_id, text, keyboard)
        self.tg.edit(message_id, text, keyboard or {"inline_keyboard": []}, chat_id=chat_id)
        return message_id

    def delete(self, chat_id, message_id) -> None:
        if message_id:
            self.tg.call("deleteMessage", {"chat_id": chat_id, "message_id": message_id}, timeout=10)

    @staticmethod
    def _with_row(keyboard: dict, button: dict) -> dict:
        """Tugmani oxirgi («Menyu») qatoridan oldin alohida qator qilib qo'shadi."""
        rows = list(keyboard.get("inline_keyboard", []))
        return {"inline_keyboard": rows[:-1] + [[button]] + rows[-1:]}

    def show(self, chat_id, message_id, key: str, cache_key: tuple, text: str,
             keyboard: dict, as_text: bool = False) -> None:
        arg = cache_key[2]
        """Bo'lim natijasini ko'rsatadi: rasmi bo'lsa — rasm, bo'lmasa (yoki ketmasa) — matn.

        Telegram matnli xabarni rasmga aylantira olmaydi, shuning uchun rasm yangi
        xabar bo'lib ketadi, «hisoblanmoqda» xabari esa o'chiriladi. Birinchi
        yuborishdan keyin Telegram bergan `file_id` saqlanadi — qayta yuklanmaydi.
        """
        card = self.photos.get(cache_key)
        sender = getattr(self.tg, "send_photo", None)
        if card and sender and not as_text:
            result = sender(chat_id, card["photo"], card["caption"], self._with_row(
                keyboard, {"text": "📝 Matn ko'rinishi", "callback_data": f"tx:{key}:{arg}"}))
            if result:
                sizes = result.get("photo") or []
                if sizes and sizes[-1].get("file_id"):
                    card["photo"] = sizes[-1]["file_id"]
                self.delete(chat_id, message_id)
                return
        if card and sender:
            keyboard = self._with_row(keyboard, {"text": "🖼 Rasm ko'rinishi",
                                                 "callback_data": f"im:{key}:{arg}"})
        self.edit(chat_id, message_id, text, keyboard)

    def welcome(self, chat_id) -> None:
        """Xush kelibsiz: logo banneri bilan. Rasm ketmasa — oddiy matn.

        Banner bir marta yuklanadi; Telegram qaytargan `file_id` saqlanadi va
        keyingi foydalanuvchilarga o'sha yuboriladi.
        """
        sender = getattr(self.tg, "send_photo", None)
        if sender and BANNER.is_file():
            cached = self.users.path.with_name("banner_id.txt")
            try:
                photo = cached.read_text(encoding="utf-8").strip() or BANNER
            except OSError:
                photo = BANNER
            result = sender(chat_id, photo, WELCOME)
            if not result and photo != BANNER:        # saqlangan file_id eskirgan
                result = sender(chat_id, BANNER, WELCOME)
            if result:
                try:
                    sizes = result.get("photo") or []
                    if sizes:
                        cached.parent.mkdir(parents=True, exist_ok=True)
                        cached.write_text(sizes[-1]["file_id"], encoding="utf-8")
                except (OSError, KeyError, AttributeError):
                    pass
                return
        self.send(chat_id, WELCOME)

    def menu(self, chat_id) -> tuple[str, dict]:
        user = self.users.get(chat_id)
        buttons = [{"text": title, "callback_data": f"v:{key}"} for key, title, _ in SECTIONS]
        rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
        rows.append([{"text": "⚙️ Jamoa ID", "callback_data": "id"}])
        if user.get("entry_id"):
            head = (f"<b>{BRAND}</b>\n"
                    f"Jamoa: <b>{render.esc(user.get('team') or '—')}</b> · "
                    f"ID {user['entry_id']}\n\nBo'limni tanlang:")
        else:
            head = (f"<b>{BRAND}</b>\n"
                    "Jamoa ID kiritilmagan — «Jamoa tuzish» va «H2H» ishlaydi, "
                    "qolganlari uchun ID yuboring.")
        return head, {"inline_keyboard": rows}

    @staticmethod
    def back(key: str = "", extra: list[list[dict]] | None = None) -> dict:
        rows = list(extra or [])
        last = [{"text": "◀ Menyu", "callback_data": "m"}]
        if key:
            last.append({"text": "🔄 Yangilash", "callback_data": f"r:{key}"})
        rows.append(last)
        return {"inline_keyboard": rows}

    # ------------------------------------------------------------ jamoa ID
    def set_entry(self, chat_id, text: str) -> None:
        match = ENTRY_URL.search(text) or re.fullmatch(r"\s*(\d{1,9})\s*", text)
        if not match:
            self.send(chat_id, "Jamoa ID raqam bo'lishi kerak. Masalan: <code>1234567</code>")
            return
        entry_id = int(match.group(1))
        try:
            entry = self.client.entry(entry_id) or {}
        except Exception as exc:
            log.info("jamoa %s topilmadi: %s", entry_id, exc)
            entry = {}
        if not entry.get("id") and not entry.get("name"):
            self.send(chat_id, f"<b>{entry_id}</b> ID li jamoa topilmadi. Raqamni tekshirib, "
                               "qayta yuboring.")
            return
        manager = " ".join(x for x in (entry.get("player_first_name"),
                                       entry.get("player_last_name")) if x)
        # Har ulangan jamoa tarixda qoladi (bir kishi nechta ID ga qiziqdi — `/user`)
        history = [e for e in (self.users.get(chat_id).get("entries") or []) if e.get("id") != entry_id]
        history.append({"id": entry_id, "team": entry.get("name", ""), "t": int(time.time())})
        first = not self.users.get(chat_id).get("entry_id")
        self.users.update(chat_id, entry_id=entry_id, team=entry.get("name", ""),
                          manager=manager, league=0, goal=0, awaiting=False,
                          entries=history[-30:])
        self.journal.add(chat_id, "id", entry=entry_id)
        if first:
            self.notify_admins(f"🆕 Yangi foydalanuvchi: {render.esc(self.label(chat_id))} — "
                               f"<b>{render.esc(entry.get('name', ''))}</b> (ID {entry_id})",
                               skip=chat_id)
        text, keyboard = self.menu(chat_id)
        self.send(chat_id, f"Ulandi: <b>{render.esc(entry.get('name', ''))}</b>"
                           f"{' — ' + render.esc(manager) if manager else ''}.\n\n{text}", keyboard)

    # ------------------------------------------------------------- hisoblash
    def _entry_lock(self, entry_id: int) -> threading.Lock:
        with self.locks_lock:
            return self.entry_locks.setdefault(entry_id, threading.Lock())

    def world(self, entry_id: int, fresh: bool = False):
        """Bir jamoa uchun umumiy asos — bo'limlar orasida qayta qurilmaydi."""
        hit = self.worlds.get(entry_id)
        if hit and not fresh and time.time() - hit[0] < WORLD_TTL:
            return hit[1]
        world = squadview.World(self.client, self.cfg, entry_id)
        self.worlds[entry_id] = (time.time(), world)
        return world

    def build(self, key: str, user: dict, arg: int = 0, fresh: bool = False) -> tuple[str, dict]:
        """Bo'lim matni va tugmalari. Kesh kaliti: bo'lim + jamoa + qo'shimcha (liga/raqib)."""
        entry_id = int(user.get("entry_id") or 0)
        self.team_names[entry_id] = user.get("team") or ""
        cache_key = (key, entry_id, arg)
        hit = self.cache.get(cache_key)
        if hit and not fresh and time.time() - hit[0] < CACHE_TTL:
            return hit[1], hit[2]

        c, cfg = self.client, self.cfg
        keyboard = self.back(key)
        if key == "h2h":
            payload = h2hview.build(c, cfg)
            text = render.h2h(payload)
            self._card(cache_key, "h2h", payload, render.h2h_caption(payload))
            # Har tur tarkibi saqlanadi — tugma bilan ochiladi
            buttons = [{"text": f"GW{gw}", "callback_data": f"hg:{gw}"}
                       for gw in render.h2h_rounds(payload)]
            keyboard = self.back(key, [buttons[i:i + 4] for i in range(0, len(buttons), 4)])
        elif key == "h2hgw":
            payload = h2hview.build(c, cfg)
            text = render.h2h_round(payload, arg)
            self._card(cache_key, "h2h_round", payload, f"<b>H2H · GW{arg}</b>", arg)
            keyboard = {"inline_keyboard": [[
                {"text": "◀ H2H", "callback_data": "v:h2h"},
                {"text": "◀ Menyu", "callback_data": "m"}]]}
        elif key == "draft":
            payload = draftview.build(c, cfg, entry_id or 1)
            text = render.draft(payload)
            self._card(cache_key, "draft", payload, render.draft_caption(payload))
        else:
            with self._entry_lock(entry_id):
                world = self.world(entry_id, fresh)
                if key == "squad":
                    payload = squadview.build(c, cfg, entry_id, world=world)
                    text = render.squad(payload)
                    self._card(cache_key, "squad", payload, render.squad_caption(payload))
                elif key == "rank":
                    payload = rankview.build(c, cfg, entry_id, world=world)
                    text = render.rank(payload)
                    self._card(cache_key, "rank", payload, render.rank_caption(payload))
                elif key == "captain":
                    payload = captainview.build(c, cfg, entry_id, world=world)
                    text = render.captain(payload)
                    self._card(cache_key, "captain", payload, render.captain_caption(payload))
                elif key == "transfers":
                    payload = transferview.build(c, cfg, entry_id, world=world)
                    text = render.transfers(payload)
                    self._card(cache_key, "transfers", payload, render.transfers_caption(payload))
                elif key == "chips":
                    payload = chipsview.build(c, cfg, entry_id, world=world)
                    text = render.chips(payload)
                    self._card(cache_key, "chips", payload, render.simple_caption(payload, "Chiplar"))
                elif key == "pace":
                    payload = paceview.build(c, cfg, entry_id, arg or user.get("goal") or None)
                    text = render.pace(payload)
                    self._card(cache_key, "pace", payload, render.pace_caption(payload))
                    # Maqsadni almashtirish: boshqa pog'onalar tugma bilan
                    goal = payload.get("goal") or {}
                    buttons = [{"text": f"🎯 {o['label']}", "callback_data": f"gl:{o['rank']}"}
                               for o in goal.get("options", []) if o["rank"] != goal.get("rank")]
                    keyboard = self.back(key, [buttons[i:i + 2] for i in range(0, len(buttons), 2)])
                elif key == "rivals":
                    payload = rivalsview.build(c, cfg, entry_id, arg or user.get("league") or None,
                                               world=world)
                    text = render.rivals(payload)
                    keyboard = self.back(key, self._rival_buttons(payload))
                    self._card(cache_key, "rivals", payload, render.rivals_caption(payload))
                elif key == "duel":
                    payload = rivalsview.duel(c, cfg, entry_id, arg, world=world)
                    text = render.duel(payload)
                    self._card(cache_key, "duel", payload, render.duel_caption(payload))
                    keyboard = {"inline_keyboard": [[
                        {"text": "◀ Raqiblar", "callback_data": "v:rivals"},
                        {"text": "◀ Menyu", "callback_data": "m"}]]}
                else:
                    text = "Bu bo'lim topilmadi."
        self.cache[cache_key] = (time.time(), text, keyboard)
        return text, keyboard

    def team_codes(self) -> dict:
        """Klubning qisqa nomi → FPL kodi (futbolka rasmi shu kod bilan nomlangan)."""
        try:
            return {t["short_name"]: t["code"] for t in self.client.bootstrap().get("teams", [])
                    if t.get("short_name") and t.get("code")}
        except Exception as exc:
            log.warning("klub kodlari olinmadi: %s", exc)
            return {}

    def _card(self, cache_key: tuple, name: str, payload: dict, caption: str, *args) -> None:
        """Bo'limning rasm ko'rinishini chizib saqlaydi. Chizilmasa — bo'lim matnda qoladi."""
        self.photos.pop(cache_key, None)
        # Shaxsiy bo'limlarda kartaga jamoa nomi yoziladi; umumiylarida (H2H, jamoa tuzish) — yo'q
        team = self.team_names.get(cache_key[1]) if name not in ("h2h", "h2h_round", "draft") else ""
        if team and isinstance(payload, dict) and not payload.get("error"):
            payload = dict(payload, _team=team)
        # Maydonli kartalarda klub futbolkasi chiziladi — buning uchun klub kodi kerak
        if name in ("squad", "draft") and isinstance(payload, dict) and not payload.get("error"):
            payload = dict(payload, _codes=self.team_codes())
        try:
            from . import cards
            png = getattr(cards, name)(payload, *args)
        except Exception:
            log.exception("%s kartasi chizilmadi — matn yuboriladi", name)
            return
        if png:
            self.photos[cache_key] = {"photo": png, "caption": caption}

    @staticmethod
    def _rival_buttons(payload: dict) -> list[list[dict]]:
        if payload.get("error"):
            return []
        rows: list[list[dict]] = []
        rivals = render.duel_candidates(payload, limit=MAX_RIVAL_BUTTONS)
        buttons = [{"text": f"⚔ {m['name'][:18]}", "callback_data": f"du:{m['entry']}"}
                   for m in rivals]
        rows += [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
        current = payload["league"]["id"]
        leagues = [lg for lg in payload.get("leagues", []) if lg["private"] and lg["id"] != current]
        buttons = [{"text": f"🏆 {lg['name'][:20]}", "callback_data": f"lg:{lg['id']}"}
                   for lg in leagues[:MAX_LEAGUE_BUTTONS]]
        rows += [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
        return rows

    def start_job(self, chat_id, message_id, key: str, arg: int = 0, fresh: bool = False,
                  as_text: bool = False) -> None:
        """Bo'limni fonda hisoblab, xabarni yangilaydi."""
        user = self.users.get(chat_id)
        if key == "rivals" and not arg:            # tanlangan liga — kesh kaliti bir xil bo'lsin
            arg = int(user.get("league") or 0)
        if key == "pace" and not arg:              # tanlangan maqsad (0 — avtomatik pog'ona)
            arg = int(user.get("goal") or 0)
        needs = key not in ("h2h", "draft", "h2hgw")
        if needs and not user.get("entry_id"):
            self.edit(chat_id, message_id, WELCOME, self.back())
            return
        with self.busy_lock:
            if str(chat_id) in self.busy:
                self.send(chat_id, "Oldingi so'rov hali hisoblanmoqda — bir oz kuting.")
                return
            self.busy.add(str(chat_id))

        title = TITLES.get(key, {"h2hgw": f"H2H · GW{arg}"}.get(key, "Yakkama-yakka"))
        cache_key = (key, int(user.get("entry_id") or 0), arg)
        cached = cache_key in self.cache and not fresh
        if not cached:
            message_id = self.edit(chat_id, message_id, f"⏳ <b>{title}</b> hisoblanmoqda…\n"
                                   "<i>Birinchi marta 10–30 soniya, keyin tez.</i>")

        def job() -> None:
            started = time.time()
            try:
                text, keyboard = self.build(key, user, arg, fresh)
                self.journal.add(chat_id, "view", key=key, entry=user.get("entry_id"),
                                 arg=arg or None, ms=int((time.time() - started) * 1000),
                                 mode="matn" if as_text else None)
            except Exception as exc:
                log.exception("%s bo'limi (chat %s)", key, chat_id)
                self.journal.add(chat_id, "error", key=key, entry=user.get("entry_id"),
                                 err=type(exc).__name__)
                self.notify_admins(f"⚠️ Xato: {render.esc(TITLES.get(key, key))} — "
                                   f"<code>{render.esc(type(exc).__name__)}</code> · "
                                   f"{render.esc(self.label(chat_id))}", skip=chat_id)
                text = (f"<b>{title}</b>\n\nHisoblashda xato: "
                        f"<code>{render.esc(type(exc).__name__)}</code>. Birozdan keyin qayta urining.")
                keyboard = self.back(key if key not in ("duel", "h2hgw") else "")
                self.photos.pop(cache_key, None)
            finally:
                with self.busy_lock:
                    self.busy.discard(str(chat_id))
            self.show(chat_id, message_id, key, cache_key, text, keyboard, as_text)

        if self.sync:
            job()
        else:
            self.pool.submit(job)

    # ------------------------------------------------------------- hodisalar
    def on_message(self, message: dict) -> None:
        chat_id = (message.get("chat") or {}).get("id")
        text = (message.get("text") or "").strip()
        if chat_id is None or not text:
            return
        if not self.permitted(chat_id):
            self.journal.add(chat_id, "denied")
            self.send(chat_id, "Bot hozircha yopiq sinovda. Ruxsat uchun kanal adminiga yozing.\n"
                               f"Sizning chat ID: <code>{chat_id}</code>")
            return
        command = text.split()[0].split("@")[0].lower() if text.startswith("/") else ""
        self.touch(chat_id, message.get("from") or {})
        user = self.users.get(chat_id)
        if command and command != "/fikr" and user.get("feedback"):
            self.users.update(chat_id, feedback=False)     # boshqa buyruq — fikr kutish bekor
            user = self.users.get(chat_id)

        if command == "/start":
            if user.get("entry_id"):
                self.send(chat_id, *self.menu(chat_id))
            else:
                self.users.update(chat_id, awaiting=True)
                self.welcome(chat_id)
        elif command == "/menu":
            self.send(chat_id, *self.menu(chat_id))
        elif command == "/id":
            rest = text[len(command):].strip()
            if rest:
                self.set_entry(chat_id, rest)
            else:
                self.users.update(chat_id, awaiting=True)
                self.send(chat_id, "Yangi jamoa ID ni yuboring (raqam yoki havola).")
        elif command == "/help":
            self.send(chat_id, HELP)
        elif command == "/fikr":
            self.feedback(chat_id, text[len(command):].strip())
        elif command in ("/users", "/user") and str(chat_id) in self.admins:
            rest = text[len(command):].strip()
            if command == "/user" and rest:
                self.send(chat_id, *self.user_view(rest))
            else:
                self.send(chat_id, *self.users_view())
        elif command == "/stats":
            if str(chat_id) in self.admins:
                self.send(chat_id, render.stats(summary(self.journal.read(), self.users.data), self.cfg.timezone),
                          {"inline_keyboard": [[{"text": "👥 Foydalanuvchilar",
                                                 "callback_data": "ul"},
                                                {"text": "🔄 Yangilash", "callback_data": "st"}]]})
            else:
                self.send(chat_id, "Bu buyruq faqat adminlar uchun. Admin bo'lish uchun "
                                   "<code>config.yaml</code> ga qo'shing va botni qayta ishga "
                                   f"tushiring:\n<code>bot_admin_chats: [{chat_id}]</code>")
        elif command:
            self.send(chat_id, "Bunday buyruq yo'q.\n\n" + HELP)
        elif user.get("feedback"):                 # /fikr dan keyingi xabar — fikr matni
            self.feedback(chat_id, text)
        elif ENTRY_URL.search(text) or re.fullmatch(r"\d{1,9}", text):
            self.set_entry(chat_id, text)
        else:
            self.send(chat_id, "Tushunmadim. /menu — bo'limlar, /id — jamoa ID.")

    # ---------------------------------------------------------------- admin
    def label(self, chat_id) -> str:
        """Foydalanuvchining qisqa nomi: @username, bo'lmasa ismi, bo'lmasa chat ID."""
        u = self.users.get(chat_id)
        return (f"@{u['username']}" if u.get("username") else u.get("name")) or str(chat_id)

    @property
    def notify(self) -> set[str]:
        return self.notify_only or self.admins

    def notify_admins(self, text: str, skip=None) -> None:
        """Adminlarga qisqa xabar (yangi foydalanuvchi, xato, fikr). Xato bo'lsa — jim."""
        for admin in self.notify:
            if str(admin) == str(skip):
                continue
            try:
                self.send(admin, text)
            except Exception:
                log.exception("adminga xabar ketmadi")

    def feedback(self, chat_id, text: str) -> None:
        """`/fikr matn` yoki `/fikr` dan keyingi xabar: jurnalga yoziladi va adminlarga boradi."""
        if not text:
            self.users.update(chat_id, feedback=True)
            self.send(chat_id, "Fikringizni bitta xabar qilib yozing — nima yoqdi, nima "
                               "tushunarsiz yoki xato. Adminlarga yetkaziladi.")
            return
        self.users.update(chat_id, feedback=False)
        self.journal.add(chat_id, "feedback", text=text[:1000])
        self.notify_admins(f"💬 Fikr — {render.esc(self.label(chat_id))} "
                           f"(<code>{chat_id}</code>):\n{render.esc(text[:1000])}", skip=None)
        self.send(chat_id, "Rahmat, fikringiz yetkazildi.")

    def users_view(self) -> tuple[str, dict]:
        rows = user_rows(self.journal.read(), self.users.data)
        buttons = [{"text": (r["username"] and "@" + r["username"] or r["name"] or r["chat"])[:22],
                    "callback_data": f"us:{r['chat']}"} for r in rows[:30]]
        keyboard = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
        keyboard.append([{"text": "📊 Statistika", "callback_data": "st"},
                         {"text": "🔄 Yangilash", "callback_data": "ul"}])
        return render.users_list(rows, self.cfg.timezone), {"inline_keyboard": keyboard}

    def user_view(self, chat) -> tuple[str, dict]:
        chat = str(chat).strip()
        detail = user_detail(self.journal.read(), self.users.data, chat)
        row = [{"text": "◀ Foydalanuvchilar", "callback_data": "ul"}]
        if detail:
            row.append({"text": "🔄 Yangilash", "callback_data": f"us:{chat}"})
        keyboard = {"inline_keyboard": [row]}
        return render.user_card(detail, self.cfg.timezone), keyboard

    def touch(self, chat_id, sender: dict) -> None:
        """Kim ekanini (Telegram ismi) va qachon kelganini eslab qoladi — `/stats` uchun."""
        user = self.users.get(chat_id)
        now = int(time.time())
        fields = {"last_seen": now}
        if user.get("blocked"):                    # yozyapti — demak qayta yoqqan
            fields["blocked"] = False
            self.journal.add(chat_id, "unblocked")
        if not user.get("first_seen"):
            fields["first_seen"] = now
            self.journal.add(chat_id, "start")
        name = " ".join(x for x in (sender.get("first_name"), sender.get("last_name")) if x)
        if name and name != user.get("name"):
            fields["name"] = name
        if sender.get("username") and sender["username"] != user.get("username"):
            fields["username"] = sender["username"]
        # Har xabarda diskka yozmaslik uchun: faqat yangi narsa bo'lsa yoki 10 daqiqada bir
        if len(fields) > 1 or now - (user.get("last_seen") or 0) > 600:
            self.users.update(chat_id, **fields)

    def on_callback(self, query: dict) -> None:
        data = query.get("data", "")
        message = query.get("message") or {}
        chat_id = (message.get("chat") or {}).get("id")
        message_id = message.get("message_id")
        # Telegram javob uchun ~15 soniya beradi — boshqa ishdan OLDIN javob qaytariladi
        if not self.permitted(chat_id):
            self.tg.answer_callback(query.get("id", ""), "Ruxsat yo'q")
            return
        self.tg.answer_callback(query.get("id", ""), "")
        self.touch(chat_id, query.get("from") or {})

        # Rasmli xabarni matnga almashtirib bo'lmaydi: u o'chiriladi, javob yangi
        # xabar bo'lib ketadi (chatda doim bitta "jonli" xabar qoladi).
        if message.get("photo"):
            self.delete(chat_id, message_id)
            message_id = None

        if data in ("ul", "st") or data.startswith("us:"):      # admin ko'rinishlari
            if str(chat_id) not in self.admins:
                return
            if data == "ul":
                self.edit(chat_id, message_id, *self.users_view())
            elif data == "st":
                self.edit(chat_id, message_id,
                          render.stats(summary(self.journal.read(), self.users.data), self.cfg.timezone),
                          {"inline_keyboard": [[{"text": "👥 Foydalanuvchilar",
                                                 "callback_data": "ul"},
                                                {"text": "🔄 Yangilash", "callback_data": "st"}]]})
            else:
                self.edit(chat_id, message_id, *self.user_view(data[3:]))
        elif data == "m":
            self.edit(chat_id, message_id, *self.menu(chat_id))
        elif data == "id":
            self.users.update(chat_id, awaiting=True)
            self.edit(chat_id, message_id, WELCOME, self.back())
        elif data.startswith("v:"):
            self.start_job(chat_id, message_id, data[2:])
        elif data.startswith("r:"):
            self.start_job(chat_id, message_id, data[2:], fresh=True)
        elif data.startswith(("tx:", "im:")):
            # Rasm ↔ matn ko'rinishi: "tx:bo'lim:qo'shimcha" (liga yoki tur raqami)
            mode, key, _, arg = data.partition(":")[0], *data[3:].partition(":")
            if key in TITLES or key in ("h2hgw", "duel"):
                self.start_job(chat_id, message_id, key, arg=int(arg) if arg.isdigit() else 0,
                               as_text=(mode == "tx"))
        elif data.startswith("lg:") and data[3:].isdigit():
            self.users.update(chat_id, league=int(data[3:]))
            self.start_job(chat_id, message_id, "rivals", arg=int(data[3:]))
        elif data.startswith("gl:") and data[3:].isdigit():
            self.users.update(chat_id, goal=int(data[3:]))
            self.start_job(chat_id, message_id, "pace", arg=int(data[3:]))
        elif data.startswith("du:") and data[3:].isdigit():
            self.start_job(chat_id, message_id, "duel", arg=int(data[3:]))
        elif data.startswith("hg:") and data[3:].isdigit():
            self.start_job(chat_id, message_id, "h2hgw", arg=int(data[3:]))

    def on_member(self, change: dict) -> None:
        """Foydalanuvchi botni to'xtatdi (blokladi) yoki qayta yoqdi.

        Telegram buni faqat shaxsiy chatda va faqat BLOKLASH uchun aytadi:
        «Stop bot» / «Delete and block». Chatni bloklamasdan o'chirish haqida
        hech qanday xabar kelmaydi — uni bilib bo'lmaydi.
        """
        chat = change.get("chat") or {}
        status = (change.get("new_chat_member") or {}).get("status")
        chat_id = chat.get("id")
        if chat_id is None or chat.get("type") not in (None, "private"):
            return
        known = bool(self.users.get(chat_id))
        if status == "kicked":
            self.users.update(chat_id, blocked=True, blocked_at=int(time.time()))
            self.journal.add(chat_id, "blocked")
            if known:
                self.notify_admins(f"🚫 Botni to'xtatdi: {render.esc(self.label(chat_id))}"
                                   + (f" — {render.esc(self.users.get(chat_id).get('team'))}"
                                      if self.users.get(chat_id).get("team") else ""))
        elif status == "member" and self.users.get(chat_id).get("blocked"):
            self.users.update(chat_id, blocked=False)
            self.journal.add(chat_id, "unblocked")

    def handle(self, update: dict) -> None:
        if "my_chat_member" in update:
            self.on_member(update["my_chat_member"])
        elif "callback_query" in update:
            self.on_callback(update["callback_query"])
        elif "message" in update:
            self.on_message(update["message"])

    # ------------------------------------------------------------ asosiy sikl
    def run(self) -> int:
        if not self.cfg.telegram_token:
            log.error("TELEGRAM_TOKEN berilmagan (.env).")
            return 2
        offset_path = self.users.path.with_name("offset.json")
        try:
            offset = int(json.loads(offset_path.read_text()))
        except (OSError, ValueError):
            offset = 0
        # O'chiq turgan paytdagi tugma bosishlari eskirgan — javob berib bo'lmaydi
        stale = self.tg.get_updates(offset, timeout=0)
        if stale:
            offset = stale[-1]["update_id"] + 1
        log.info("Bot ishga tushdi. Foydalanuvchilar: %d, ruxsat: %s",
                 len(self.users.data), "ro'yxat" if self.allowed else "ochiq")

        errors = 0
        while True:
            try:
                updates = self.tg.get_updates(offset, timeout=25)
            except KeyboardInterrupt:
                raise
            except Exception as exc:
                errors += 1
                log.warning("getUpdates xatosi (%d): %s", errors, exc)
                time.sleep(min(60, 3 * errors))
                continue
            errors = 0
            for update in updates or []:
                offset = update["update_id"] + 1
                try:
                    self.handle(update)
                except Exception:
                    log.exception("hodisani qayta ishlashda xato")
            if updates:
                try:
                    offset_path.parent.mkdir(parents=True, exist_ok=True)
                    offset_path.write_text(json.dumps(offset))
                except OSError:
                    pass
