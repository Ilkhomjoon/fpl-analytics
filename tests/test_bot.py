"""Hisobot bo'limlari va Telegram yordamchilari — tarmoqsiz sinovlar.

Eski bitta-chatli `bot.py` olib tashlangan (o'rnida `userbot.py`, sinovi —
`test_userbot.py`). Bu yerda `run.py` hisoboti ishlatadigan qismlar qoldi.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fplbrain.sections import Report
from fplbrain.telegram import build_keyboard


def make_report() -> Report:
    rep = Report(event=3, mode="deadline", generated="2026-08-28T12:00:00+05:00",
                 deadline="2026-08-28T22:30:00+05:00", summary="<b>Xulosa</b>")
    rep.add("strategy", "🎯 Strategiya", "Strategiya matni")
    rep.add("captain", "🅲 Kapitan", "Kapitan matni")
    rep.add("bosh", "Bo'sh", "   ")          # bo'sh bo'lim qo'shilmasligi kerak
    return rep


# ------------------------------------------------------------------ bo'limlar
def test_bosh_bolim_qoshilmaydi():
    rep = make_report()
    assert [s.key for s in rep.sections] == ["strategy", "captain"]
    assert rep.get("bosh") is None


def test_saqlash_va_oqish(tmp_path):
    rep = make_report()
    rep.save(tmp_path)
    loaded = Report.load(tmp_path)
    assert loaded is not None
    assert loaded.event == 3
    assert loaded.summary == "<b>Xulosa</b>"
    assert [s.key for s in loaded.sections] == ["strategy", "captain"]
    assert loaded.get("captain").text == "Kapitan matni"


def test_yoq_fayl_none_qaytaradi(tmp_path):
    assert Report.load(tmp_path) is None


def test_buzilgan_fayl_none_qaytaradi(tmp_path):
    (tmp_path / "last_report.json").write_text("{buzilgan", encoding="utf-8")
    assert Report.load(tmp_path) is None


def test_toliq_matn_bolimlarni_birlashtiradi():
    rep = make_report()
    full = rep.full_text()
    assert "Strategiya matni" in full and "Kapitan matni" in full


# ------------------------------------------------------------------ klaviatura
def test_klaviatura_ikki_ustunli():
    rep = make_report()
    kb = build_keyboard(rep.sections, columns=2)
    rows = kb["inline_keyboard"]
    assert rows[0][0]["callback_data"] == "s:strategy"
    assert rows[0][1]["callback_data"] == "s:captain"
    # callback_data Telegram chegarasidan (64 bayt) oshmasin
    for row in rows:
        for button in row:
            assert len(button["callback_data"].encode()) <= 64


def test_qoshimcha_qatorlar_oxiriga_qoshiladi():
    rep = make_report()
    extra = [[{"text": "X", "callback_data": "x"}]]
    kb = build_keyboard(rep.sections, columns=2, extra_rows=extra)
    assert kb["inline_keyboard"][-1] == extra[0]


# --------------------------------------------------- eskirgan tugma bosishlari
def test_zararsiz_400_ogohlantirish_bermaydi(tmp_path, caplog):
    """"query is too old" — eskirgan tugma, foydalanuvchiga ko'rsatish shart emas."""
    import logging

    from fplbrain.telegram import Telegram

    tg = Telegram("token", "-1")

    class Resp:
        status_code = 400
        text = '{"ok":false,"description":"Bad Request: query is too old"}'

    tg._session = None
    import fplbrain.telegram as tmod
    orig = tmod.requests.post
    tmod.requests.post = lambda *a, **k: Resp()
    try:
        with caplog.at_level(logging.WARNING):
            assert tg.call("answerCallbackQuery", {}) is None
        assert not [r for r in caplog.records if r.levelno >= logging.WARNING]
    finally:
        tmod.requests.post = orig
