"""Ko'p foydalanuvchili bot: suhbat mantig'i va bo'limlar matni (soxta Telegram bilan)."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fplbrain.config import Config
from fplbrain.demo import FakeClient
from tgbot import render
from tgbot.app import SECTIONS, BotApp, Users

CHAT = 555
ALLOWED_TAGS = {"b", "i", "code", "pre"}


class FakeTelegram:
    """Yuborilgan hamma narsani yozib oladi."""

    def __init__(self) -> None:
        self.sent: list[dict] = []
        self.edits: list[dict] = []
        self.answers: list[str] = []
        self.next_id = 100

    def call(self, method: str, payload: dict, timeout: int = 25):
        if method == "sendMessage":
            self.sent.append(payload)
            self.next_id += 1
            return {"message_id": self.next_id}
        return {}

    def edit(self, message_id, text, keyboard=None, chat_id=None) -> bool:
        self.edits.append({"message_id": message_id, "text": text,
                           "keyboard": keyboard, "chat_id": chat_id})
        return True

    def answer_callback(self, callback_id: str, text: str = "") -> None:
        self.answers.append(text)

    @property
    def last_text(self) -> str:
        return (self.edits or self.sent)[-1]["text"]


@pytest.fixture()
def bot(tmp_path):
    cfg = Config()
    cfg.store_dir = tmp_path / "store"
    return BotApp(cfg, FakeClient(), tg=FakeTelegram(),
                  users=Users(tmp_path / "users.json"), sync=True)


def say(bot, text, chat=CHAT):
    bot.handle({"message": {"chat": {"id": chat}, "text": text}})


def press(bot, data, chat=CHAT, message_id=7):
    bot.handle({"callback_query": {"id": "q", "data": data,
                                   "message": {"chat": {"id": chat}, "message_id": message_id}}})


def html_ok(text: str) -> bool:
    """Telegram qabul qiladigan HTML: faqat ruxsat etilgan teglar va ular juft."""
    stack = []
    for closing, tag in re.findall(r"<(/?)([a-zA-Z]+)[^>]*>", text):
        if tag not in ALLOWED_TAGS:
            return False
        if not closing:
            stack.append(tag)
        elif not stack or stack.pop() != tag:
            return False
    return not stack


# ------------------------------------------------------------------ suhbat
def test_start_jamoa_id_soraydi(bot):
    say(bot, "/start")
    assert "jamoa ID" in bot.tg.sent[-1]["text"]
    assert "Parol kerak emas" in bot.tg.sent[-1]["text"]


def test_id_raqam_yoki_havola_bilan_qabul_qilinadi(bot):
    say(bot, "34191")
    assert bot.users.get(CHAT)["entry_id"] == 34191
    assert "Ulandi" in bot.tg.sent[-1]["text"]
    say(bot, "https://fantasy.premierleague.com/entry/715763/event/11")
    assert bot.users.get(CHAT)["entry_id"] == 715763


def test_notogri_id_rad_etiladi(bot):
    say(bot, "salom")
    assert "entry_id" not in bot.users.get(CHAT)
    say(bot, "/id abc")
    assert "raqam" in bot.tg.sent[-1]["text"]


def test_topilmagan_jamoa_saqlanmaydi(bot):
    bot.client.entry = lambda entry_id: (_ for _ in ()).throw(RuntimeError("404"))
    say(bot, "999")
    assert "entry_id" not in bot.users.get(CHAT)
    assert "topilmadi" in bot.tg.sent[-1]["text"]


def test_foydalanuvchilar_bir_biridan_ajratilgan(bot):
    say(bot, "111", chat=1)
    say(bot, "222", chat=2)
    assert bot.users.get(1)["entry_id"] == 111 and bot.users.get(2)["entry_id"] == 222


def test_foydalanuvchilar_diskda_saqlanadi(tmp_path):
    users = Users(tmp_path / "users.json")
    users.update(CHAT, entry_id=34191, team="Ilkhomjoon")
    assert Users(tmp_path / "users.json").get(CHAT)["entry_id"] == 34191


def test_menyuda_hamma_bolim_bor(bot):
    say(bot, "34191")
    keyboard = bot.tg.sent[-1]["reply_markup"]["inline_keyboard"]
    data = {b["callback_data"] for row in keyboard for b in row}
    assert {f"v:{key}" for key, _, _ in SECTIONS} <= data


def test_idsiz_shaxsiy_bolim_id_soraydi(bot):
    press(bot, "v:squad")
    assert "jamoa ID" in bot.tg.last_text


def test_idsiz_ham_h2h_va_jamoa_tuzish_ishlaydi(bot):
    press(bot, "v:draft")
    assert "Noldan tuzilgan jamoa" in bot.tg.last_text
    press(bot, "v:h2h")
    assert "H2H" in bot.tg.last_text


def test_yopiq_sinovda_begona_kira_olmaydi(bot):
    bot.allowed = {"1"}
    say(bot, "/start", chat=2)
    assert "yopiq sinovda" in bot.tg.sent[-1]["text"] and "2" in bot.tg.sent[-1]["text"]
    press(bot, "v:h2h", chat=2)
    assert bot.tg.answers[-1] == "Ruxsat yo'q" and not bot.tg.edits


def test_tugma_darhol_javob_oladi(bot):
    say(bot, "34191")
    press(bot, "v:squad")
    assert bot.tg.answers == [""]
    # Avval "hisoblanmoqda", keyin natija
    assert "hisoblanmoqda" in bot.tg.edits[0]["text"]
    assert "Jamoam" in bot.tg.edits[-1]["text"]


def test_natija_keshlanadi_va_yangilash_qayta_hisoblaydi(bot):
    say(bot, "34191")
    calls = []
    original = bot.world
    bot.world = lambda entry_id, fresh=False: (calls.append(fresh), original(entry_id, fresh))[1]
    press(bot, "v:squad")
    press(bot, "v:squad")
    assert calls == [False]                        # ikkinchi marta keshdan
    press(bot, "r:squad")
    assert calls == [False, True]


def test_band_foydalanuvchi_ikkinchi_sorovni_boshlamaydi(bot):
    say(bot, "34191")
    bot.busy.add(str(CHAT))
    press(bot, "v:squad")
    assert "kuting" in bot.tg.sent[-1]["text"] and not bot.tg.edits


def test_bolimdagi_xato_botni_yiqitmaydi(bot):
    say(bot, "34191")
    bot.world = lambda *a, **k: (_ for _ in ()).throw(ValueError("ichki xato"))
    press(bot, "v:rank")
    assert "Hisoblashda xato" in bot.tg.last_text
    assert str(CHAT) not in bot.busy               # keyingi so'rov uchun bo'shatilgan
    assert "ichki xato" not in bot.tg.last_text    # ichki tafsilot foydalanuvchiga chiqmaydi


# ----------------------------------------------------------------- bo'limlar
@pytest.mark.parametrize("key", [key for key, _, _ in SECTIONS])
def test_har_bolim_togri_html_va_sigadigan_matn(bot, key):
    say(bot, "34191")
    press(bot, f"v:{key}")
    text = bot.tg.last_text
    assert len(text) <= 4096 and "Hisoblashda xato" not in text
    assert html_ok(text), text[:400]


def test_raqiblar_tugmalari_va_yakkama_yakka(bot):
    say(bot, "34191")
    press(bot, "lg:77")                        # soxta klientda ligalar ro'yxati yo'q — ID bilan
    assert bot.users.get(CHAT)["league"] == 77
    keyboard = bot.tg.edits[-1]["keyboard"]["inline_keyboard"]
    duel = [b for row in keyboard for b in row if b["callback_data"].startswith("du:")]
    assert duel, "raqib tugmalari bo'lishi kerak"
    press(bot, duel[0]["callback_data"])
    text = bot.tg.last_text
    assert "Siz va" in text and html_ok(text)
    back = bot.tg.edits[-1]["keyboard"]["inline_keyboard"][0][0]
    assert back["callback_data"] == "v:rivals"


# ------------------------------------------------------------------ matn
def test_xavfli_belgilar_ekranlanadi():
    assert render.esc("<b>x</b> & y") == "&lt;b&gt;x&lt;/b&gt; &amp; y"
    text = render.error({"error": "<script>", "hint": "a & b"}, "Bo'lim")
    assert "<script>" not in text and html_ok(text)


def test_uzun_matn_satr_chegarasida_kesiladi():
    text = "\n".join(f"<b>qator {i}</b>" for i in range(1000))
    out = render.clip(text, 500)
    assert len(out) < 560 and html_ok(out)
    assert out.endswith("</i>")


# ------------------------------------------------------------------- brend
class PhotoTelegram(FakeTelegram):
    """Rasm yubora oladigan soxta Telegram."""

    def __init__(self, fail: bool = False) -> None:
        super().__init__()
        self.photos: list[dict] = []
        self.fail = fail

    def send_photo(self, chat_id, photo, caption="", keyboard=None):
        self.photos.append({"chat_id": chat_id, "photo": str(photo), "caption": caption})
        return None if self.fail else {"photo": [{"file_id": "kichik"}, {"file_id": "KATTA"}]}


def _bot_with(tg, tmp_path):
    cfg = Config()
    cfg.store_dir = tmp_path / "store"
    return BotApp(cfg, FakeClient(), tg=tg, users=Users(tmp_path / "users.json"), sync=True)


def test_xush_kelibsiz_logo_bilan_va_file_id_qayta_ishlatiladi(tmp_path):
    from tgbot import app as app_mod
    bot = _bot_with(PhotoTelegram(), tmp_path)
    say(bot, "/start")
    first = bot.tg.photos[-1]
    assert first["photo"].endswith("banner.png") and app_mod.BRAND in first["caption"]
    assert not bot.tg.sent                              # matn takror yuborilmaydi
    say(bot, "/start", chat=2)
    assert bot.tg.photos[-1]["photo"] == "KATTA"        # ikkinchi safar fayl yuklanmaydi


def test_rasm_ketmasa_matn_yuboriladi(tmp_path):
    bot = _bot_with(PhotoTelegram(fail=True), tmp_path)
    say(bot, "/start")
    assert "jamoa ID" in bot.tg.sent[-1]["text"]


def test_xush_kelibsiz_matni_rasm_izohiga_sigadi():
    """Telegram rasm izohi 1024 belgidan oshmaydi."""
    from tgbot import app as app_mod
    assert len(app_mod.WELCOME) <= 1024 and html_ok(app_mod.WELCOME)
    assert app_mod.BANNER.is_file()


def test_menyuda_brend_nomi(bot):
    say(bot, "34191")
    assert "FPLUzbekistan" in bot.tg.sent[-1]["text"]


# ------------------------------------------------------------ rasmli bo'lim
PNG = b"\x89PNG\r\n\x1a\n"


class CardTelegram(PhotoTelegram):
    """Rasm yuboradi va o'chirilgan xabarlarni eslab qoladi."""

    def __init__(self, fail: bool = False) -> None:
        super().__init__(fail)
        self.deleted: list[int] = []

    def call(self, method, payload, timeout=25):
        if method == "deleteMessage":
            self.deleted.append(payload["message_id"])
            return True
        return super().call(method, payload, timeout)

    def send_photo(self, chat_id, photo, caption="", keyboard=None):
        self.photos.append({"chat_id": chat_id, "photo": photo, "caption": caption,
                            "keyboard": keyboard})
        return None if self.fail else {"photo": [{"file_id": "KARTA"}]}


def _buttons(keyboard) -> set[str]:
    return {b["callback_data"] for row in keyboard["inline_keyboard"] for b in row}


def test_raqiblar_rasm_bolib_ketadi_va_file_id_qayta_ishlatiladi(tmp_path):
    bot = _bot_with(CardTelegram(), tmp_path)
    say(bot, "34191")
    press(bot, "lg:77")
    card = bot.tg.photos[-1]
    assert isinstance(card["photo"], bytes) and card["photo"].startswith(PNG)
    assert "Raqiblar" in card["caption"] and html_ok(card["caption"]) and len(card["caption"]) <= 1024
    assert {"tx:rivals:77", "m"} <= _buttons(card["keyboard"])
    assert any(d.startswith("du:") for d in _buttons(card["keyboard"]))
    assert 7 in bot.tg.deleted                     # «hisoblanmoqda» xabari qolib ketmaydi
    press(bot, "v:rivals", message_id=8)
    assert bot.tg.photos[-1]["photo"] == "KARTA"   # ikkinchi safar qayta yuklanmaydi


def test_rasmli_xabardagi_tugma_uni_ochirib_yangi_xabar_yuboradi(tmp_path):
    bot = _bot_with(CardTelegram(), tmp_path)
    say(bot, "34191")
    press(bot, "lg:77")
    sent, edits = len(bot.tg.sent), len(bot.tg.edits)
    bot.handle({"callback_query": {"id": "q", "data": "tx:rivals:77", "message": {
        "chat": {"id": CHAT}, "message_id": 40, "photo": [{"file_id": "KARTA"}]}}})
    assert 40 in bot.tg.deleted
    assert len(bot.tg.sent) == sent + 1 and len(bot.tg.edits) == edits   # tahrir emas, yangi xabar
    text = bot.tg.sent[-1]["text"]
    assert "Jadval" in text and html_ok(text)
    assert "im:rivals:77" in _buttons(bot.tg.sent[-1]["reply_markup"])   # rasmga qaytish tugmasi


def test_rasm_ketmasa_raqiblar_matnda_qoladi(tmp_path):
    bot = _bot_with(CardTelegram(fail=True), tmp_path)
    say(bot, "34191")
    press(bot, "lg:77")
    assert "Jadval" in bot.tg.last_text and not bot.tg.deleted


def test_karta_chizilmasa_bolim_yiqilmaydi(tmp_path, monkeypatch):
    from tgbot import cards
    monkeypatch.setattr(cards, "rivals", lambda p: (_ for _ in ()).throw(OSError("shrift yo'q")))
    bot = _bot_with(CardTelegram(), tmp_path)
    say(bot, "34191")
    press(bot, "lg:77")
    assert not bot.tg.photos and "Jadval" in bot.tg.last_text


@pytest.mark.parametrize("data, word", [
    ("v:squad", "Jamoam"), ("v:h2h", "H2H"), ("v:captain", "Kapitan"), ("v:draft", "jamoa"),
    ("v:rank", "rnim"), ("v:transfers", "Transferlar"), ("v:chips", "Chiplar"), ("v:pace", "Maqsad"),
])
def test_jamoam_va_h2h_ham_rasm_bolib_ketadi(tmp_path, data, word):
    bot = _bot_with(CardTelegram(), tmp_path)
    say(bot, "34191")
    press(bot, data)
    card = bot.tg.photos[-1]
    assert card["photo"].startswith(PNG) and word in card["caption"]
    assert html_ok(card["caption"]) and len(card["caption"]) <= 1024
    key = data[2:]
    assert f"tx:{key}:0" in _buttons(card["keyboard"])
    # «Matn ko'rinishi» → matn, undagi «Rasm ko'rinishi» → yana rasm
    bot.handle({"callback_query": {"id": "q", "data": f"tx:{key}:0", "message": {
        "chat": {"id": CHAT}, "message_id": 41, "photo": [{"file_id": "KARTA"}]}}})
    assert word in bot.tg.sent[-1]["text"]
    assert f"im:{key}:0" in _buttons(bot.tg.sent[-1]["reply_markup"])
    press(bot, f"im:{key}:0", message_id=42)
    assert bot.tg.photos[-1]["photo"] == "KARTA" and 42 in bot.tg.deleted


def test_yakkama_yakka_rasm_va_matn_orasida_almashadi(tmp_path):
    bot = _bot_with(CardTelegram(), tmp_path)
    say(bot, "34191")
    press(bot, "lg:77")
    duel = next(d for d in _buttons(bot.tg.photos[-1]["keyboard"]) if d.startswith("du:"))
    press(bot, duel, message_id=50)
    card = bot.tg.photos[-1]
    rival = duel[3:]
    assert card["photo"].startswith(PNG) and "Siz va" in card["caption"]
    assert html_ok(card["caption"]) and len(card["caption"]) <= 1024
    assert {f"tx:duel:{rival}", "v:rivals"} <= _buttons(card["keyboard"])
    press(bot, f"tx:duel:{rival}", message_id=51)
    assert "Faqat sizda" in bot.tg.last_text


def test_karta_yordamchilari():
    """Uzun matn satrlarga bo'linadi va chegaradan chiqmaydi; chiplar tugagan bo'lsa ham chiziladi."""
    from PIL import Image, ImageDraw
    from tgbot import cards
    draw = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    font = cards._font("text", 24, 500)
    lines = cards.wrap(draw, "bir ikki uch to'rt besh olti yetti sakkiz to'qqiz o'n " * 4, font, 300, 2)
    assert len(lines) == 2 and lines[-1].endswith("…")
    assert all(draw.textlength(line, font=font) <= 300 for line in lines)
    used = {"event": 14, "events": [14], "refresh_event": 20, "threshold": 8.0, "doubles": [],
            "blanks": [], "chips": [{"chip": "wildcard", "name": "Wildcard", "available": False,
                                     "by_event": [], "verdict": ""}]}
    assert cards.chips(used).startswith(PNG)


def test_shaxsiy_kartaga_jamoa_nomi_yoziladi(tmp_path, monkeypatch):
    """Shaxsiy bo'lim kartasi jamoa nomini oladi, umumiy bo'limlar (H2H) — yo'q."""
    from tgbot import cards
    seen = {}
    for name in ("squad", "h2h"):
        original = getattr(cards, name)
        monkeypatch.setattr(cards, name, lambda p, _n=name, _o=original: (
            seen.__setitem__(_n, p.get("_team")), _o(p))[1])
    bot = _bot_with(CardTelegram(), tmp_path)
    say(bot, "34191")
    team = bot.users.get(CHAT)["team"]
    press(bot, "v:squad")
    press(bot, "v:h2h")
    assert team and seen == {"squad": team, "h2h": None}


def test_maqsad_tugmasi_saqlanadi_va_shaxsiy_maqsad_faqat_egasida(bot):
    """O'rin maqsadi hammaga; 2810 (ochko maqsadi) — faqat loyiha egasining jamoasida."""
    say(bot, "34191")
    press(bot, "v:pace")
    text = bot.tg.last_text
    assert "Maqsad" in text and "Top" in text and "Shaxsiy maqsad" not in text
    goals = [d for d in _buttons(bot.tg.edits[-1]["keyboard"]) if d.startswith("gl:")]
    assert goals, "boshqa pog'onalar tugmasi bo'lishi kerak"
    press(bot, goals[0])
    assert bot.users.get(CHAT)["goal"] == int(goals[0][3:])
    assert html_ok(bot.tg.last_text)
    # Egasi: o'sha bo'lim + shaxsiy maqsad
    bot.cfg.entry_id = 34191
    press(bot, "r:pace")
    assert "Shaxsiy maqsad" in bot.tg.last_text and str(bot.cfg.season_target) in bot.tg.last_text
    # Jamoa almashsa, eski maqsad qolmaydi
    say(bot, "/id 715763")
    assert bot.users.get(CHAT)["goal"] == 0


def test_notanish_bolimga_korinish_tugmasi_etiborsiz(tmp_path):
    bot = _bot_with(CardTelegram(), tmp_path)
    press(bot, "tx:yoq_bunaqa:1")
    assert not bot.tg.sent and not bot.tg.edits and not bot.tg.photos


def test_h2h_tur_kartasi_tarkib_bolmasa_matnga_qaytadi():
    from tgbot import cards
    assert cards.h2h_round({"rows": []}, 5) is None
    assert cards.squad({"error": "x"}) is None and cards.h2h({}) is None


def test_karta_kirill_va_emoji_nomlarda_chiziladi():
    """Shriftda yo'q belgilar olib tashlanadi; xato payload — rasm yo'q."""
    from tgbot import cards
    assert cards.clean("Тошкент ⚽ Юнайтед 🏆") == "Тошкент Юнайтед"
    assert cards.clean("🏆") == "—"
    assert cards.rivals({"error": "Liga topilmadi."}) is None


def test_h2h_tur_tugmasi_tarkibni_ochadi(bot):
    """H2H dagi «GW…» tugmasi jamoa ID siz ham ishlaydi va H2H ga qaytaradi."""
    press(bot, "hg:11")
    text = bot.tg.last_text
    assert "H2H · GW11" in text and html_ok(text)
    back = bot.tg.edits[-1]["keyboard"]["inline_keyboard"][0][0]
    assert back["callback_data"] == "v:h2h"

# ------------------------------------------------------------ statistika
def test_jurnal_va_admin_hisoboti(bot):
    """Kim, nechta jamoa va qaysi bo'lim — jurnalda; `/stats` faqat adminga."""
    bot.handle({"message": {"chat": {"id": CHAT}, "text": "/start",
                            "from": {"first_name": "Ali", "username": "ali_fpl"}}})
    say(bot, "34191")
    press(bot, "v:squad")
    press(bot, "v:squad")
    press(bot, "v:h2h")
    say(bot, "715763")
    press(bot, "v:squad")
    user = bot.users.get(CHAT)
    assert user["username"] == "ali_fpl" and user["name"] == "Ali" and user["first_seen"]
    kinds = [e["kind"] for e in bot.journal.read()]
    assert kinds.count("start") == 1 and kinds.count("id") == 2 and kinds.count("view") == 4

    say(bot, "/stats")                              # admin emas
    assert "faqat adminlar" in bot.tg.sent[-1]["text"] and str(CHAT) in bot.tg.sent[-1]["text"]
    bot.admins = {str(CHAT)}
    say(bot, "/stats")
    text = bot.tg.sent[-1]["text"]
    assert html_ok(text) and re.search(r"Jami +1\b", text)
    assert re.search(r"Jamoam +3\b", text) and "@ali_fpl" in text and "<b>2</b> jamoa" in text


def test_statistika_yigmasi_davrlarni_ajratadi():
    from tgbot.stats import summary
    now = 1_000_000_000
    day = 86400
    users = {"1": {"entry_id": 5, "team": "A", "first_seen": now - 10 * day},
             "2": {"first_seen": now - 100}}
    events = [{"t": now - 9 * day, "chat": "1", "kind": "view", "key": "squad", "entry": 5},
              {"t": now - 50, "chat": "1", "kind": "view", "key": "rank", "entry": 5},
              {"t": now - 40, "chat": "2", "kind": "start"},
              {"t": now - 30, "chat": "3", "kind": "denied"},
              {"t": now - 20, "chat": "1", "kind": "error", "key": "rivals"}]
    s = summary(events, users, now=now)
    assert (s["users"], s["with_entry"], s["new_today"], s["new_week"]) == (2, 1, 1, 1)
    assert s["active_today"] == 2 and s["views"] == 2 and s["views_today"] == 1
    assert s["returning"] == 1 and s["denied"] == 1 and s["errors"] == [("rivals", 1)]
    assert summary([], {})["since"] is None


def test_jurnal_buzilgan_satrni_otkazib_yuboradi(tmp_path):
    from tgbot.stats import Journal
    journal = Journal(tmp_path / "bot" / "events.jsonl")
    journal.add(1, "view", key="squad", entry=None)
    with journal.path.open("a", encoding="utf-8") as handle:
        handle.write("{yarim\n")
    journal.add(1, "view", key="rank")
    rows = journal.read()
    assert [r["key"] for r in rows] == ["squad", "rank"] and "entry" not in rows[0]


def test_har_foydalanuvchi_va_ulagan_jamoalari_saqlanadi(bot):
    """Bir kishi nechta ID ga qiziqqani yo'qolmaydi; admin har birini alohida ko'radi."""
    bot.admins = {"900"}
    bot.handle({"message": {"chat": {"id": CHAT}, "text": "34191",
                            "from": {"first_name": "Ali", "username": "ali_fpl"}}})
    say(bot, "715763")
    say(bot, "34191")                               # qaytib ulash — takror yozilmaydi
    press(bot, "v:squad")
    ids = [e["id"] for e in bot.users.get(CHAT)["entries"]]
    assert ids == [715763, 34191]
    # Adminga faqat BIRINCHI ulanishda xabar boradi
    news = [m for m in bot.tg.sent if m["chat_id"] == "900"]
    assert len(news) == 1 and "Yangi foydalanuvchi" in news[0]["text"] and "@ali_fpl" in news[0]["text"]

    say(bot, "/users", chat=900)
    listing = bot.tg.sent[-1]
    assert "@ali_fpl" in listing["text"] and "2 ID" in listing["text"] and html_ok(listing["text"])
    buttons = {b["callback_data"] for row in listing["reply_markup"]["inline_keyboard"] for b in row}
    assert f"us:{CHAT}" in buttons
    press(bot, f"us:{CHAT}", chat=900)
    card = bot.tg.last_text
    assert html_ok(card) and "Ko'rgan jamoalari — 2" in card and "715763" in card
    assert "Jamoam — 1" in card and "jamoa uladi" in card
    say(bot, f"/user {CHAT}", chat=900)
    assert "Ko'rgan jamoalari" in bot.tg.sent[-1]["text"]
    say(bot, "/user 12345", chat=900)
    assert "topilmadi" in bot.tg.sent[-1]["text"]


def test_admin_korinishlari_begonaga_yopiq(bot):
    bot.admins = {"900"}
    say(bot, "34191")
    sent = len(bot.tg.sent)
    say(bot, "/users")
    assert "Bunday buyruq yo'q" in bot.tg.sent[-1]["text"]
    press(bot, f"us:{CHAT}")
    press(bot, "ul")
    assert len(bot.tg.sent) == sent + 1 and not bot.tg.edits


def test_fikr_adminga_yetadi_va_jurnalga_tushadi(bot):
    bot.admins = {"900"}
    say(bot, "34191")
    say(bot, "/fikr Kapitan bo'limi <zo'r>, lekin sekin")
    assert "Rahmat" in bot.tg.sent[-1]["text"]
    admin = [m for m in bot.tg.sent if m["chat_id"] == "900"][-1]["text"]
    assert "Fikr" in admin and "&lt;zo'r&gt;" in admin and html_ok(admin)
    # Ikki qadamda: /fikr, keyin matn (raqam bo'lsa ham jamoa ID deb olinmaydi)
    say(bot, "/fikr")
    say(bot, "12345")
    assert bot.users.get(CHAT)["entry_id"] == 34191
    texts = [e["text"] for e in bot.journal.read() if e["kind"] == "feedback"]
    assert texts == ["Kapitan bo'limi <zo'r>, lekin sekin", "12345"]


def test_xato_haqida_adminga_xabar_boradi(bot):
    bot.admins = {"900"}
    say(bot, "34191")
    bot.world = lambda *a, **k: (_ for _ in ()).throw(ValueError("ichki"))
    press(bot, "v:rank")
    admin = [m for m in bot.tg.sent if m["chat_id"] == "900"][-1]["text"]
    assert "Xato" in admin and "ValueError" in admin and "ichki" not in admin


def test_statistikada_voronka_va_tezlik(bot):
    bot.admins = {str(CHAT)}
    say(bot, "34191")
    press(bot, "v:squad")
    press(bot, "tx:squad:0")
    say(bot, "/stats")
    text = bot.tg.sent[-1]["text"]
    assert html_ok(text) and "Voronka" in text and "Javob tezligi" in text
    assert re.search(r"Kirdi +1\nJamoa uladi +1\nBo'lim ochdi +1\n", text)


def test_avtomatik_xabar_faqat_tanlangan_adminga_boradi(bot):
    """`bot_notify_chats` — xabar oluvchilar; qolgan adminlar statistikani ko'raveradi."""
    bot.admins, bot.notify_only = {"900", "901"}, {"901"}
    say(bot, "34191")
    assert [m["chat_id"] for m in bot.tg.sent if "Yangi foydalanuvchi" in m["text"]] == ["901"]
    say(bot, "/stats", chat=900)
    assert "BOT STATISTIKASI" in bot.tg.sent[-1]["text"]


def test_xabar_royxati_bosh_bolsa_hamma_adminga(tmp_path):
    cfg = Config()
    cfg.store_dir = tmp_path / "store"
    cfg.bot_admin_chats = [900, 901]
    app = BotApp(cfg, FakeClient(), tg=FakeTelegram(), users=Users(tmp_path / "u.json"), sync=True)
    assert app.notify == {"900", "901"}
    cfg.bot_notify_chats = [901]
    app = BotApp(cfg, FakeClient(), tg=FakeTelegram(), users=Users(tmp_path / "u.json"), sync=True)
    assert app.notify == {"901"} and app.admins == {"900", "901"}


def test_admin_korinishlarida_yangilash_tugmasi(bot):
    bot.admins = {"900"}
    say(bot, "34191")
    say(bot, f"/user {CHAT}", chat=900)
    assert f"us:{CHAT}" in _buttons(bot.tg.sent[-1]["reply_markup"])
    say(bot, "/users", chat=900)
    assert {"ul", "st"} <= _buttons(bot.tg.sent[-1]["reply_markup"])
    say(bot, "/stats", chat=900)
    assert {"ul", "st"} <= _buttons(bot.tg.sent[-1]["reply_markup"])


def test_oxirgi_kirish_jurnaldagi_songgi_harakatdan_olinadi():
    from tgbot.stats import user_detail, user_rows
    users = {"1": {"entry_id": 5, "team": "A", "first_seen": 100, "last_seen": 100}}
    events = [{"t": 100, "chat": "1", "kind": "start"},
              {"t": 460, "chat": "1", "kind": "view", "key": "chips", "entry": 5}]
    assert user_detail(events, users, 1)["last_seen"] == 460
    assert user_rows(events, users)[0]["last_seen"] == 460


def test_eksport_excel_varaqlari(tmp_path):
    """`tools/bot_export.py`: foydalanuvchilar, jamoalar, bo'limlar, harakatlar va fikrlar."""
    pytest.importorskip("openpyxl")
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import bot_export
    users = {"1": {"entry_id": 5, "team": "A", "username": "ali", "first_seen": 100, "last_seen": 100,
                   "entries": [{"id": 7, "team": "B", "t": 100}, {"id": 5, "team": "A", "t": 200}]},
             "2": {"name": "Vali", "first_seen": 300}}
    events = [{"t": 150, "chat": "1", "kind": "view", "key": "squad", "entry": 7, "ms": 2500},
              {"t": 250, "chat": "1", "kind": "view", "key": "squad", "entry": 5, "mode": "matn"},
              {"t": 260, "chat": "1", "kind": "feedback", "text": "yaxshi"},
              {"t": 300, "chat": "2", "kind": "start"}]
    book = bot_export.build(users, events)
    assert book.sheetnames == ["Foydalanuvchilar", "Jamoalar", "Bo'limlar", "Harakatlar", "Fikrlar"]
    assert book["Foydalanuvchilar"]["A1"].value == "Chat ID"        # sarlavha birinchi qatorda
    assert book["Foydalanuvchilar"].max_row == 3
    people = {row[2]: row for row in book["Foydalanuvchilar"].iter_rows(min_row=2, values_only=True)}
    assert people["@ali"][6] == 2 and people["@ali"][7] == 2 and people["@ali"][10] == 1
    assert book["Jamoalar"].max_row == 3 and book["Harakatlar"].max_row == 5
    assert [c.value for c in book["Bo'limlar"][2]] == ["@ali", 2, 2]
    assert book["Fikrlar"]["E2"].value == "yaxshi"
    book.save(tmp_path / "x.xlsx")


def member(bot, status, chat=CHAT):
    bot.handle({"my_chat_member": {"chat": {"id": chat, "type": "private"},
                                   "new_chat_member": {"status": status}}})


def test_botni_toxtatgan_foydalanuvchi_belgilanadi(bot):
    """«Stop bot» — Telegram xabar beradi: holat saqlanadi, statistikada va kartada ko'rinadi."""
    bot.admins = {"900"}
    bot.handle({"message": {"chat": {"id": CHAT}, "text": "34191",
                            "from": {"first_name": "Ali", "username": "ali_fpl"}}})
    member(bot, "kicked")
    user = bot.users.get(CHAT)
    assert user["blocked"] is True and user["blocked_at"]
    assert "to'xtatdi" in [m for m in bot.tg.sent if m["chat_id"] == "900"][-1]["text"]
    say(bot, "/stats", chat=900)
    assert "Botni to'xtatgan: <b>1</b>" in bot.tg.sent[-1]["text"] and "@ali_fpl" in bot.tg.sent[-1]["text"]
    say(bot, "/users", chat=900)
    assert "🚫 <b>@ali_fpl</b>" in bot.tg.sent[-1]["text"]
    say(bot, f"/user {CHAT}", chat=900)
    card = bot.tg.sent[-1]["text"]
    assert "Botni to'xtatgan" in card and "botni to'xtatdi" in card and html_ok(card)


def test_qaytgan_foydalanuvchi_toxtatgan_deb_qolmaydi(bot):
    say(bot, "34191")
    member(bot, "kicked")
    member(bot, "member")                          # Telegram: qayta yoqdi
    assert bot.users.get(CHAT)["blocked"] is False
    member(bot, "kicked")
    say(bot, "/menu")                              # xabar kelmagan bo'lsa ham — yozdi, demak qaytgan
    assert bot.users.get(CHAT)["blocked"] is False
    kinds = [e["kind"] for e in bot.journal.read()]
    assert kinds.count("blocked") == 2 and kinds.count("unblocked") == 2


def test_guruhdagi_ozgarish_va_notanish_chat_etiborsiz(bot):
    bot.admins = {"900"}
    bot.handle({"my_chat_member": {"chat": {"id": -100, "type": "supergroup"},
                                   "new_chat_member": {"status": "kicked"}}})
    assert bot.users.get(-100) == {}
    member(bot, "kicked", chat=777)                # botga hech yozmagan odam — adminga xabar yo'q
    assert not [m for m in bot.tg.sent if m["chat_id"] == "900"]


def test_oxirgi_foydalanish_faqat_bolim_ochishdan():
    """Admin buyruqlari (/stats, /users) va boshqa harakatlar «oxirgi foydalanish»ni siljitmaydi."""
    from tgbot.stats import summary, user_detail, user_rows
    users = {"1": {"entry_id": 5, "team": "A", "username": "ali", "first_seen": 100, "last_seen": 900},
             "2": {"name": "Vali", "first_seen": 300, "last_seen": 950}}
    events = [{"t": 100, "chat": "1", "kind": "start"},
              {"t": 460, "chat": "1", "kind": "view", "key": "chips", "entry": 5},
              {"t": 800, "chat": "1", "kind": "feedback", "text": "x"}]
    rows = user_rows(events, users)
    assert rows[0]["chat"] == "1" and rows[0]["last_used"] == 460
    assert rows[1]["last_used"] is None
    detail = user_detail(events, users, 1)
    assert detail["last_used"] == 460 and detail["last_key"] == "chips"
    s = summary(events, users, now=1000)
    assert s["last_use"]["t"] == 460 and s["last_use"]["key"] == "chips"
    assert "Oxirgi foydalanish" in render.stats(s) and "Chiplar" in render.stats(s)
    assert "hali bo'lim ochmagan" in render.user_card(user_detail(events, users, 2))
    assert summary([], users)["last_use"] is None


def test_klub_futbolkasi_keshdan_olinadi_bolmasa_chizilgani(tmp_path, monkeypatch):
    """Futbolka faqat `kits.DIR` berilganda; tarmoq ishlamasa karta baribir chiziladi."""
    from PIL import Image
    from tgbot import cards, kits
    monkeypatch.setattr(kits, "_memory", {})
    assert kits.DIR is None and kits.kit(43) is None             # testlarda o'chiq — tarmoqqa chiqilmaydi

    monkeypatch.setattr(kits, "DIR", tmp_path)
    Image.new("RGBA", (220, 290), (200, 0, 0, 255)).save(tmp_path / "43.png")
    shirt = kits.kit(43)
    assert shirt is not None and shirt.width == 124 and shirt.height < 124   # yuqori qismi kesilgan

    def offline(*a, **k):
        raise kits.requests.exceptions.ConnectionError()
    monkeypatch.setattr(kits.requests, "get", offline)
    assert kits.kit(99) is None and kits.kit(43, gk=True) is None

    row = {"name": "Saka", "pos": 3, "pos_short": "YAR", "team": "ARS", "ev": 4.64, "in_xi": True,
           "fixture": {"opponent": "TOT(m)", "eff_fdr": 3.0}}
    players = [dict(row, name=f"P{i}", pos=1 + i % 4) for i in range(11)]
    players += [dict(row, name=f"B{i}", in_xi=False, team="XXX") for i in range(4)]
    png = cards.squad({"players": players, "event": 14, "xi_ev": 50.3, "formation": "3-4-3",
                       "bank": 0.1, "free_transfers": 3, "squad_ev": 56.5, "_codes": {"ARS": 43}})
    assert png and png[:4] == b"\x89PNG"
    assert cards.ev1(4.64) == "4.6" and cards.ev1(None) == "0.0"


def test_zaxira_darvozaboni_chapda_birinchi(monkeypatch):
    """FPL dagidek: skameykada avval darvozabon, qolganlari o'z tartibida."""
    from tgbot import cards
    seen = []
    monkeypatch.setattr(cards, "_row", lambda img, draw, players, *a, **k: seen.append(
        [r["name"] for r in players]))
    row = {"pos": 3, "pos_short": "YAR", "team": "ARS", "ev": 4.0, "in_xi": True}
    players = [dict(row, name=f"P{i}", pos=1 + i % 4) for i in range(11)]
    players += [dict(row, name="B1", in_xi=False), dict(row, name="B2", in_xi=False, pos=2),
                dict(row, name="B3", in_xi=False, pos=4), dict(row, name="GK", in_xi=False, pos=1)]
    assert cards.squad({"players": players, "event": 14, "xi_ev": 50, "formation": "3-4-3"})
    assert seen[-1] == ["GK", "B1", "B2", "B3"]
