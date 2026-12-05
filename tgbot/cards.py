"""Bo'limlarni rasm (karta) qilib chizadi — bot matn o'rniga shuni yuboradi.

Nega rasm: jadvalni matnda tekislab bo'lmaydi, karta esa ulashilganda logo bilan
ketadi. Nega hammasi emas: maslahat matni rasmda mayda va nusxalab bo'lmaydi —
shuning uchun faqat jadval/tarkib ko'rinishidagi bo'limlar (hozircha «Raqiblar»).

Chizish Pillow bilan, brauzersiz (~0.1 s). Uslub — saytdagi «arena» dizayni:
to'q ko'k fon, neon yashil urg'u. Shriftlar `assets/fonts/` da (ikkalasi ham SIL
OFL): Barlow Condensed — sarlavha va raqamlar; Roboto Condensed — ismlar, chunki
jamoa nomlari kirillcha ham bo'ladi, Barlow da esa kirill yo'q.

Har funksiya PNG baytlarini qaytaradi; payload xato bo'lsa — `None` (chaqiruvchi
matnga qaytadi). Hisob-kitob bu yerda yo'q: faqat `web/*view.py` payload → rasm.
"""

from __future__ import annotations

import io
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import kits, render

ASSETS = Path(__file__).resolve().parent / "assets"
FONTS = ASSETS / "fonts"
LOGO = Path(__file__).resolve().parents[1] / "web" / "static" / "logo-mark.png"

W = 1080                  # Telegram rasmni 1280 gacha kichraytiradi — shu eni telefonda aniq
PAD = 44

NAVY = (4, 17, 30)
NAVY_2 = (9, 28, 48)
PANEL = (11, 27, 45)
ROW_ALT = (14, 33, 54)
LINE = (27, 51, 79)
INK = (242, 246, 251)
INK_2 = (198, 209, 225)
MUTED = (132, 152, 181)
NEON = (1, 228, 92)
ON_NEON = (3, 32, 15)
RED = (255, 107, 107)
AMBER = (245, 179, 1)
POS_COLOUR = {"DRV": AMBER, "HIM": (79, 140, 255), "YAR": (31, 209, 138), "HUJ": (255, 92, 122)}


# ------------------------------------------------------------------ shriftlar
@lru_cache(maxsize=64)
def _font(family: str, size: int, weight: int = 700) -> ImageFont.FreeTypeFont:
    if family == "display":
        name = "BarlowCondensed-ExtraBold.ttf" if weight >= 800 else "BarlowCondensed-Bold.ttf"
        return ImageFont.truetype(str(FONTS / name), size)
    font = ImageFont.truetype(str(FONTS / "RobotoCondensed.ttf"), size)
    try:
        font.set_variation_by_axes([weight])
    except (OSError, AttributeError):          # eski FreeType — oddiy qalinlikda qoladi
        pass
    return font


def clean(text) -> str:
    """Shriftda yo'q belgilarni (emoji va h.k.) olib tashlaydi — kvadrat chiqmasin."""
    out = "".join(ch for ch in str(text or "") if ord(ch) < 0x2190 and ch.isprintable())
    return " ".join(out.split()) or "—"


def name_font(text: str, size: int, weight: int = 700) -> ImageFont.FreeTypeFont:
    """Lotin yozuvidagi nom — Barlow (saytdagidek); boshqasi — Roboto (kirill bor)."""
    latin = all(ord(ch) < 0x250 for ch in text)
    return _font("display" if latin else "text", size, weight)


def fit(draw: ImageDraw.ImageDraw, text: str, font, width: float) -> str:
    """Sig'masa oxirini «…» bilan kesadi."""
    if draw.textlength(text, font=font) <= width:
        return text
    while len(text) > 1 and draw.textlength(text + "…", font=font) > width:
        text = text[:-1]
    return text.rstrip() + "…"


# -------------------------------------------------------------------- bo'laklar
def _gradient(size: tuple[int, int], top, bottom, horizontal: bool = False) -> Image.Image:
    w, h = size
    ramp = Image.linear_gradient("L").resize((w, h) if not horizontal else (h, w))
    if horizontal:
        ramp = ramp.rotate(90, expand=True)
    return Image.composite(Image.new("RGB", size, bottom), Image.new("RGB", size, top), ramp)


def _canvas(height: int) -> Image.Image:
    """Fon: to'q ko'k gradient va chap yuqorida yashil shu'la (saytdagidek)."""
    img = _gradient((W, height), NAVY_2, NAVY).convert("RGB")
    glow = Image.new("RGB", (W, height), (0, 0, 0))
    ImageDraw.Draw(glow).ellipse((-260, -330, 520, 300), fill=(0, 70, 34))
    glow = glow.filter(ImageFilter.GaussianBlur(150))
    return Image.blend(img, Image.composite(glow, img, glow.convert("L").point(lambda v: min(255, v * 3))),
                       0.55)


def _paste_rounded(img: Image.Image, tile: Image.Image, xy: tuple[int, int], radius: int) -> None:
    mask = Image.new("L", tile.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, tile.width - 1, tile.height - 1), radius, fill=255)
    img.paste(tile, xy, mask)


def _header(img: Image.Image, draw: ImageDraw.ImageDraw, p: dict, section: str, tag: str) -> int:
    """Logo + brend chapda, bo'lim nomi va tur o'ngda. Pastki chegarani qaytaradi.

    Payloadda `_team` bo'lsa (bot qo'shadi), brend ostida jamoa nomi turadi —
    rasm ulashilganda yoki bir necha jamoa ko'rilganda kimniki ekani bilinsin.
    """
    y = 38
    x = PAD
    if LOGO.is_file():
        logo = Image.open(LOGO).convert("RGBA")
        logo.thumbnail((84, 84), Image.LANCZOS)
        img.paste(logo, (x, y + (84 - logo.height) // 2), logo)
        x += logo.width + 16
    team = clean(p.get("_team")) if p.get("_team") else ""
    brand = _font("display", 42 if team else 50, 800)
    by = y + 24 if team else y + 42
    draw.text((x, by), "FPL", font=brand, fill=INK, anchor="lm")
    draw.text((x + draw.textlength("FPL", font=brand), by), "UZBEKISTAN",
              font=brand, fill=NEON, anchor="lm")

    right = W - PAD
    if tag:
        f = _font("display", 30)
        tw = draw.textlength(tag, font=f) + 30
        draw.rounded_rectangle((right - tw, y + 21, right, y + 63), 21, fill=NEON)
        draw.text((right - tw / 2, y + 41), tag, font=f, fill=ON_NEON, anchor="mm")
        right -= tw + 16
    sf = _font("display", 34)
    draw.text((right, y + 42), section, font=sf, fill=MUTED, anchor="rm")
    if team:
        tf = name_font(team, 30, 700)
        room = right - draw.textlength(section, font=sf) - 28 - x
        draw.text((x, y + 66), fit(draw, team, tf, room), font=tf, fill=INK_2, anchor="lm")
    draw.line((PAD, y + 104, W - PAD, y + 104), fill=LINE, width=2)
    return y + 104


def _card(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int], title: str,
          accent=NEON, note: str = "") -> int:
    """Panel va sarlavhasi (chapda rangli chiziqcha). Ichki mazmun boshlanadigan y."""
    x0, y0, x1, _ = box
    draw.rounded_rectangle(box, 24, fill=PANEL, outline=LINE, width=2)
    draw.rounded_rectangle((x0 + 26, y0 + 27, x0 + 32, y0 + 55), 3, fill=accent)
    f = _font("display", 34)
    draw.text((x0 + 46, y0 + 41), title, font=f, fill=INK, anchor="lm")
    if note:
        nx = x0 + 46 + draw.textlength(title, font=f) + 16
        nf = _font("text", 23, 500)
        draw.text((nx, y0 + 43), fit(draw, note, nf, x1 - 24 - nx), font=nf, fill=MUTED, anchor="lm")
    return y0 + 78


def _kpi(img: Image.Image, draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int],
         label: str, value: str, hero: bool = False, colour=INK) -> None:
    x0, y0, x1, y1 = box
    if hero:
        tile = _gradient((x1 - x0, y1 - y0), (1, 228, 92), (0, 153, 122), horizontal=True)
        ring = ImageDraw.Draw(tile)
        ring.ellipse((tile.width - 120, -70, tile.width + 50, 100), outline=(60, 240, 150), width=20)
        _paste_rounded(img, tile, (x0, y0), 22)
        label_fill, colour = (3, 60, 30), ON_NEON
    else:
        draw.rounded_rectangle(box, 22, fill=PANEL, outline=LINE, width=2)
        draw.line((x0 + 22, y0 + 1, x0 + (x1 - x0) * 0.55, y0 + 1), fill=(0, 118, 56), width=3)
        label_fill = MUTED
    lf = _font("display", 25)
    if draw.textlength(label, font=lf) > x1 - x0 - 40:      # uzun yorliq — kichikroq shrift
        lf = _font("display", 21)
    draw.text((x0 + 22, y0 + 36), fit(draw, label, lf, x1 - x0 - 40), font=lf, fill=label_fill,
              anchor="lm")
    if value == "—":                               # ma'lumot yo'q — ko'zga tashlanmasin
        draw.text((x0 + 22, y1 - 54), "yo'q", font=_font("display", 44), anchor="lm",
                  fill=label_fill)
        return
    size = 76
    while size > 36 and draw.textlength(value, font=_font("display", size, 800)) > x1 - x0 - 40:
        size -= 4
    draw.text((x0 + 22, y1 - 54), value, font=_font("display", size, 800), fill=colour, anchor="lm")


def _pill(draw: ImageDraw.ImageDraw, x: int, cy: int, text: str, colour) -> int:
    """Pozitsiya belgisi. O'ng chegarasini qaytaradi."""
    f = _font("display", 24)
    w = 62
    tint = tuple(int(c * 0.26 + p * 0.74) for c, p in zip(colour, PANEL))
    draw.rounded_rectangle((x, cy - 17, x + w, cy + 17), 17, fill=tint)
    draw.text((x + w / 2, cy), text, font=f, fill=colour, anchor="mm")
    return x + w


def _footer(draw: ImageDraw.ImageDraw, y: int, note: str) -> None:
    draw.text((PAD, y), note, font=_font("text", 22, 500), fill=MUTED, anchor="lm")
    f = _font("display", 26)
    draw.text((W - PAD, y), "FPLUZBEKISTAN", font=f, fill=(70, 96, 128), anchor="rm")


def _png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


# -------------------------------------------------------------------- Raqiblar
def _table_rows(p: dict) -> list[dict | None]:
    """Jadval qatorlari; o'rinlar orasida uzilish bo'lsa `None` («…» qatori)."""
    rows: list[dict | None] = []
    last = 0
    for m in render.duel_candidates(p, limit=12, include_me=True):
        if last and m["rank"] and m["rank"] - last > 1:
            rows.append(None)
        last = m["rank"] or last
        rows.append(m)
    return rows


def rivals(p: dict) -> bytes | None:
    """Mini-liga kartasi: o'rin, jadval, xavf va imkoniyat."""
    if not p or p.get("error"):
        return None
    me = p["me"]
    rows = _table_rows(p)
    threats, diffs = p.get("threats", [])[:5], p.get("differentials", [])[:5]
    side_rows = max(len(threats), len(diffs), 1)

    ROW, GAP_ROW, SIDE = 62, 34, 54
    table_h = 78 + 40 + sum(ROW if r else GAP_ROW for r in rows) + 18
    side_h = 78 + side_rows * SIDE + 16
    height = 142 + 96 + 24 + 168 + 24 + table_h + 24 + side_h + 70
    img = _canvas(height)
    draw = ImageDraw.Draw(img)

    y = _header(img, draw, p, "RAQIBLAR", f"GW{p['event']}" if p.get("event") else "")

    # --- liga nomi
    league = clean(p["league"]["name"])
    lf = name_font(league, 62, 800)
    draw.text((PAD, y + 56), fit(draw, league.upper(), lf, W - 2 * PAD), font=lf, fill=INK, anchor="lm")
    y += 96 + 24

    # --- to'rtta ko'rsatkich
    gap = p.get("leader_gap")
    tiles = [
        ("O'RNINGIZ", render.big(me.get("rank")) if me.get("in_league") else "—", INK),
        ("OCHKO", str(me.get("total") if me.get("total") is not None else "—"), INK),
        ("YETAKCHIGACHA", (f"-{gap}" if gap and gap > 0 else "0") if me.get("in_league") else "—",
         RED if gap and gap > 0 else NEON),
        ("KELGUSI TUR", render.ev0(me.get("projected")) if me.get("projected") is not None else "—",
         INK),
    ]
    tw = (W - 2 * PAD - 3 * 16) // 4
    for i, (label, value, colour) in enumerate(tiles):
        x0 = PAD + i * (tw + 16)
        _kpi(img, draw, (x0, y, x0 + tw, y + 168), label, value, hero=(i == 0), colour=colour)
    y += 168 + 24

    # --- jadval
    x0, x1 = PAD, W - PAD
    cy = _card(draw, (x0, y, x1, y + table_h), "JADVAL")
    c_total, c_gap, c_next = x1 - 330, x1 - 178, x1 - 30
    hf = _font("display", 23)
    for x, label in ((c_total, "OCHKO"), (c_gap, "FARQ"), (c_next, "KELGUSI TUR")):
        draw.text((x, cy + 14), label, font=hf, fill=MUTED, anchor="rm")
    draw.text((x0 + 104, cy + 14), "JAMOA", font=hf, fill=MUTED, anchor="lm")
    cy += 40
    num = _font("display", 36, 800)
    for i, m in enumerate(rows):
        if m is None:
            draw.text((x0 + 60, cy + GAP_ROW / 2 - 4), "···", font=num, fill=MUTED, anchor="mm")
            cy += GAP_ROW
            continue
        mid = cy + ROW / 2
        if m["is_me"]:
            draw.rectangle((x0 + 2, cy, x1 - 2, cy + ROW), fill=(8, 58, 44))
            draw.rectangle((x0 + 2, cy, x0 + 8, cy + ROW), fill=NEON)
        elif i % 2 == 0:
            draw.rectangle((x0 + 2, cy, x1 - 2, cy + ROW), fill=ROW_ALT)
        draw.text((x0 + 60, mid), str(m["rank"] or "—"), font=num,
                  fill=NEON if m["is_me"] else INK_2, anchor="mm")
        name = clean(m["name"])
        nf = name_font(name, 34, 700)
        room = c_total - 130 - (x0 + 104)
        chip = render.CHIP_SHORT.get(m.get("chip"), m.get("chip") or "")
        if chip:
            room -= 70
        shown = fit(draw, name, nf, room)
        draw.text((x0 + 104, mid), shown, font=nf, fill=NEON if m["is_me"] else INK, anchor="lm")
        if chip:
            bx = x0 + 104 + draw.textlength(shown, font=nf) + 14
            draw.rounded_rectangle((bx, mid - 16, bx + 52, mid + 16), 8, outline=AMBER, width=2)
            draw.text((bx + 26, mid), chip, font=_font("display", 23), fill=AMBER, anchor="mm")
        draw.text((c_total, mid), str(m["total"] if m["total"] is not None else "—"),
                  font=num, fill=INK, anchor="rm")
        if m["is_me"]:
            draw.text((c_gap, mid), "SIZ", font=_font("display", 28), fill=NEON, anchor="rm")
        elif m.get("gap") is not None:
            # Raqib oldinda — qizil (sizga qarshi), ortda — yashil
            draw.text((c_gap, mid), f"{m['gap']:+d}" if m["gap"] else "0", font=num,
                      fill=RED if m["gap"] > 0 else NEON if m["gap"] < 0 else MUTED, anchor="rm")
        draw.text((c_next, mid), render.ev0(m.get("projected")), font=num, fill=INK_2, anchor="rm")
        cy += ROW
    y += table_h + 24

    # --- xavf va imkoniyat yonma-yon
    half = (W - 2 * PAD - 20) // 2
    blocks = (("XAVF", "raqiblarda ko'p, sizda yo'q", RED, threats),
              ("IMKONIYAT", "sizda bor, ularda kam", NEON, diffs))
    for k, (title, note, accent, items) in enumerate(blocks):
        bx0 = PAD + k * (half + 20)
        bx1 = bx0 + half
        cy = _card(draw, (bx0, y, bx1, y + side_h), title, accent=accent, note=note)
        if not items:
            draw.text((bx0 + 26, cy + SIDE / 2), "hozircha yo'q", font=_font("text", 26, 500),
                      fill=MUTED, anchor="lm")
        for t in items:
            mid = cy + SIDE / 2
            px = _pill(draw, bx0 + 22, int(mid), t.get("pos_short", "?"),
                       POS_COLOUR.get(t.get("pos_short"), MUTED))
            ev = f"EV {render.ev0(t.get('ev'))}"
            ef = _font("display", 28)
            draw.text((bx1 - 22, mid), ev, font=ef, fill=INK_2, anchor="rm")
            eo_x = bx1 - 22 - draw.textlength("EV 10", font=ef) - 22
            draw.text((eo_x, mid), f"{t.get('eo', 0):.0f}%", font=_font("display", 32, 800),
                      fill=accent, anchor="rm")
            name = clean(t.get("name"))
            nf = name_font(name, 31, 700)
            draw.text((px + 14, mid), fit(draw, name, nf, eo_x - 84 - px - 14), font=nf,
                      fill=INK, anchor="lm")
            cy += SIDE
    y += side_h

    _footer(draw, y + 38, "Tarkiblar o'tgan deadline holatida · % — raqiblardagi ulush")
    return _png(img)


# ---------------------------------------------------------------------- Jamoam
# Futbolka shakli — saytdagi `clip-path` bilan bir xil nuqtalar (eni va bo'yi ulushida).
SHIRT = ((0, .24), (.24, 0), (.39, 0), (.50, .13), (.61, 0), (.76, 0), (1, .24),
         (.86, .43), (.78, .35), (.78, 1), (.22, 1), (.22, .35), (.14, .43))
PITCH_A, PITCH_B = (14, 107, 59), (11, 93, 51)
SHIRT_H = 100             # futbolka uchun joy balandligi (klub formasi yoki chizilgani)


@lru_cache(maxsize=16)
def _shirt(colour: tuple, w: int = 104, h: int = 94) -> Image.Image:
    """Bitta futbolka (shaffof fonda). 4 barobar katta chizilib kichraytiriladi — qirralar silliq."""
    s = 4
    dark = tuple(int(c * 0.6) for c in colour)
    body = _gradient((w * s, h * s), colour, dark).convert("RGBA")
    shine = Image.new("RGBA", (w * s, h * s), (255, 255, 255, 0))
    ImageDraw.Draw(shine).rectangle((0, 0, w * s, int(h * s * 0.36)), fill=(255, 255, 255, 46))
    body = Image.alpha_composite(body, shine)
    mask = Image.new("L", (w * s, h * s), 0)
    ImageDraw.Draw(mask).polygon([(x * w * s, y * h * s) for x, y in SHIRT], fill=255)
    body.putalpha(mask)
    return body.resize((w, h), Image.LANCZOS)


def _badge(draw: ImageDraw.ImageDraw, cx: float, cy: float, text: str, fill, ink) -> None:
    draw.ellipse((cx - 17, cy - 17, cx + 17, cy + 17), fill=fill, outline=NAVY, width=3)
    draw.text((cx, cy), text, font=_font("display", 24, 800), fill=ink, anchor="mm")


def ev1(value) -> str:
    """Kutilayotgan ochko — bitta kasr bilan (4.6): yaxlitlangan 5 ko'p o'yinchini bir xil qilardi."""
    return f"{value or 0:.1f}"


def _player(img: Image.Image, draw: ImageDraw.ImageDraw, cx: int, y: int, r: dict,
            cell: int, captain: str = "", codes: dict | None = None) -> None:
    """Maydondagi o'yinchi — FPL dagidek: klub futbolkasi, ism, ostida kutilma va raqib.

    Futbolka — klubning haqiqiy formasi (`kits.kit`); u bo'lmasa, pozitsiya
    rangidagi chizilgan futbolka. Kutilayotgan ochko futbolka USTIDA emas, pastki
    plastinkada: ustidagi raqamni odamlar futbolka raqami deb o'qirdi.

    `captain` — TAVSIYA etilgan kapitan nomi (jami ochko shunga hisoblangan).
    FPL dagi amaldagi kapitan (`is_captain`) ataylab ko'rsatilmaydi: u o'tgan
    deadline tanlovi va yuqoridagi raqamga to'g'ri kelmaydi.
    """
    code = (codes or {}).get(r.get("team_short") or r.get("team"))
    shirt = kits.kit(code, gk=r.get("pos") == 1) or _shirt(POS_COLOUR.get(r.get("pos_short"), MUTED))
    sy = y + (SHIRT_H - shirt.height)                 # pastki qirrasi bo'yicha tekislanadi
    img.paste(shirt, (cx - shirt.width // 2, sy), shirt)
    if captain and r.get("name") == captain:
        _badge(draw, cx + 50, y + 22, "C", NEON, ON_NEON)
    if r.get("status") not in (None, "a"):
        _badge(draw, cx - 50, y + 22, "!", AMBER, (32, 22, 0))

    half = cell // 2
    top = y + SHIRT_H
    name = clean(r.get("name"))
    nf = name_font(name, 27, 700)
    draw.rounded_rectangle((cx - half, top, cx + half, top + 36), 8, fill=NAVY)
    draw.rectangle((cx - half, top + 18, cx + half, top + 36), fill=NAVY)
    draw.text((cx, top + 18), fit(draw, name.upper() if nf.path.endswith("Bold.ttf") else name,
                                  nf, cell - 12), font=nf, fill=INK, anchor="mm")

    # Pastki plastinka: chapda kutilayotgan ochko (to'q fonda yashil), o'ngda raqib yoki narx
    fx = r.get("fixture") or {}
    fdr = fx.get("eff_fdr")
    plate, ink = (235, 240, 246), (28, 36, 51)
    if fdr is not None and fdr <= 2.6:
        plate, ink = (214, 245, 227), (10, 106, 67)
    elif fdr is not None and fdr >= 3.6:
        plate, ink = (255, 222, 222), (163, 38, 38)
    y0, y1 = top + 36, top + 72
    split = cx - half + 68
    draw.rounded_rectangle((cx - half, y0, cx + half, y1), 8, fill=plate)
    draw.rectangle((cx - half, y0, cx + half, y0 + 10), fill=plate)
    draw.rounded_rectangle((cx - half, y0, split, y1), 8, fill=(6, 40, 26))
    draw.rectangle((cx - half, y0, split, y0 + 10), fill=(6, 40, 26))
    draw.rectangle((split - 10, y0, split, y1), fill=(6, 40, 26))
    draw.text(((cx - half + split) / 2, (y0 + y1) / 2), ev1(r.get("ev")),
              font=_font("display", 30, 800), fill=NEON, anchor="mm")
    ff = _font("text", 21, 700)
    if "fixture" in r:
        under = clean(fx.get("opponent") or "o'yin yo'q")
    else:
        under = f"{r.get('price', 0):.1f}m"
    draw.text(((split + cx + half) / 2, (y0 + y1) / 2), fit(draw, under, ff, cx + half - split - 8),
              font=ff, fill=ink, anchor="mm")


def _row(img, draw, players: list[dict], y: int, x0: int, x1: int, captain: str = "",
         codes: dict | None = None) -> None:
    """Qatordagi o'yinchilarni teng oraliqda joylaydi."""
    n = len(players)
    if not n:
        return
    cell = min(204, (x1 - x0 - (n - 1) * 14) // n)
    step = (x1 - x0) / n
    for i, r in enumerate(players):
        _player(img, draw, int(x0 + step * (i + .5)), y, r, cell, captain, codes)


def _lineup_card(p: dict, section: str, tiles: list[tuple[str, str]], bench_note: str,
                 note: str) -> bytes:
    """Maydon + zaxira ko'rinishidagi karta — «Jamoam» va «Jamoa tuzish» uchun umumiy."""
    xi = [r for r in p["players"] if r["in_xi"]]
    bench = [r for r in p["players"] if not r["in_xi"]]
    # Zaxira darvozaboni — chapda birinchi (FPL dagidek); qolganlari o'z tartibida
    bench.sort(key=lambda r: r.get("pos") != 1)
    lines = [[r for r in xi if r["pos"] == pos] for pos in (1, 2, 3, 4)]
    lines = [row for row in lines if row]

    LINE_H = 204
    pitch_h = 34 + len(lines) * LINE_H + 10
    bench_h = 62 + 190
    height = 142 + 24 + 168 + 24 + pitch_h + 20 + bench_h + 70
    img = _canvas(height)
    draw = ImageDraw.Draw(img, "RGBA")

    y = _header(img, draw, p, section, f"GW{p['event']}" if p.get("event") else "") + 24
    tw = (W - 2 * PAD - 3 * 16) // 4
    for i, (label, value) in enumerate(tiles):
        x0 = PAD + i * (tw + 16)
        _kpi(img, draw, (x0, y, x0 + tw, y + 168), label, value, hero=(i == 0))
    y += 168 + 24

    # --- maydon: yo'l-yo'l o't, jarima maydoni, markaz doirasi
    x0, x1 = PAD, W - PAD
    pitch = Image.new("RGB", (x1 - x0, pitch_h), PITCH_A)
    pd = ImageDraw.Draw(pitch, "RGBA")
    band = pitch_h / 8
    for i in range(1, 8, 2):
        pd.rectangle((0, i * band, x1 - x0, (i + 1) * band), fill=PITCH_B)
    white = (255, 255, 255, 70)
    pw = x1 - x0
    pd.rounded_rectangle((10, 10, pw - 11, pitch_h - 11), 20, outline=white, width=3)
    pd.rectangle((pw / 2 - 210, 10, pw / 2 + 210, 120), outline=white, width=3)
    pd.rectangle((pw / 2 - 90, 10, pw / 2 + 90, 52), outline=white, width=3)
    pd.arc((pw / 2 - 110, pitch_h - 121, pw / 2 + 110, pitch_h + 99), 180, 360, fill=white, width=3)
    _paste_rounded(img, pitch, (x0, y), 28)
    for i, row in enumerate(lines):
        _row(img, draw, row, y + 30 + i * LINE_H, x0 + 26, x1 - 26, p.get("captain") or "",
             p.get("_codes"))
    y += pitch_h + 20

    # --- zaxira skameykasi
    draw.rounded_rectangle((x0, y, x1, y + bench_h), 24, fill=PANEL, outline=LINE, width=2)
    draw.text((x0 + 28, y + 34), "ZAXIRA", font=_font("display", 28), fill=MUTED, anchor="lm")
    draw.text((x1 - 28, y + 34), bench_note, font=_font("text", 23, 500), fill=MUTED, anchor="rm")
    _row(img, draw, bench, y + 62, x0 + 110, x1 - 110, codes=p.get("_codes"))
    y += bench_h

    _footer(draw, y + 38, note)
    return _png(img)


def squad(p: dict) -> bytes | None:
    """«Jamoam» kartasi: maydonda tavsiya etilgan 11 lik, pastda zaxira."""
    if not p or p.get("error"):
        return None
    ft = "∞" if p.get("unlimited_transfers") else str(p.get("free_transfers", "?"))
    if not p.get("authenticated") and not p.get("unlimited_transfers"):
        ft += "?"                                   # loginsiz — taxminiy
    tiles = [
        ("KUTILAYOTGAN OCHKO", ev1(p.get("xi_ev_captain") or p.get("xi_ev"))),
        ("SXEMA", str(p.get("formation") or "—")),
        ("BANK", f"{p.get('bank', 0):.1f}m"),
        ("TEKIN TRANSFER", ft),
    ]
    note = "Yashil raqam — kutilayotgan ochko, yonida raqib"
    if not p.get("authenticated"):
        note += " · tarkib oxirgi deadline holatida"
    return _lineup_card(p, "JAMOAM", tiles, f"butun tarkib {ev1(p.get('squad_ev'))}", note)


def draft(p: dict) -> bytes | None:
    """«Jamoa tuzish» kartasi: noldan tuzilgan 15 lik (o'yinchi ostida narxi va klubi)."""
    if not p or p.get("error"):
        return None
    tiles = [
        ("KUTILAYOTGAN OCHKO", ev1(p.get("expected_points"))),
        ("SXEMA", str(p.get("formation") or "—")),
        ("SARFLANDI", f"{p.get('cost', 0):.1f}m"),
        ("QOLDI", f"{p.get('bank', 0):.1f}m"),
    ]
    return _lineup_card(p, "JAMOA TUZISH", tiles, f"byudjet {p.get('budget', 100):.0f}m",
                        "Yashil raqam — kutilayotgan ochko, yonida narx")


# ------------------------------------------------------------------------- H2H
def _score(img, draw, y: int, left: str, right: str, a, b, note: str, height: int = 210) -> int:
    """Tablo: ikki tomon va hisob. Yutayotgan tomonning raqami yashil."""
    x0, x1 = PAD, W - PAD
    tile = _gradient((x1 - x0, height), (13, 40, 64), (8, 24, 42))
    _paste_rounded(img, tile, (x0, y), 26)
    draw.rounded_rectangle((x0, y, x1, y + height), 26, outline=LINE, width=2)
    mid, cy = W // 2, y + height // 2 - 14
    big_f, lab = _font("display", 124, 800), _font("display", 36)
    lead_a = a is not None and b is not None and a > b
    lead_b = a is not None and b is not None and b > a
    draw.text((mid, cy - 6), ":", font=big_f, fill=MUTED, anchor="mm")
    draw.text((mid - 44, cy), "—" if a is None else str(a), font=big_f,
              fill=NEON if lead_a else INK, anchor="rm")
    draw.text((mid + 44, cy), "—" if b is None else str(b), font=big_f,
              fill=NEON if lead_b else INK, anchor="lm")
    wa = draw.textlength("—" if a is None else str(a), font=big_f)
    wb = draw.textlength("—" if b is None else str(b), font=big_f)
    for text, x, anchor, lead, room in (
            (left, x0 + 36, "lm", lead_a, mid - 44 - wa - 24 - (x0 + 36)),
            (right, x1 - 36, "rm", lead_b, (x1 - 36) - (mid + 44 + wb + 24))):
        text = clean(text)
        f = name_font(text, 36, 700)
        draw.text((x, cy), fit(draw, text.upper() if f.path.endswith("Bold.ttf") else text, f, room),
                  font=f, fill=NEON if lead else INK_2, anchor=anchor)
    draw.text((mid, y + height - 34), note, font=_font("text", 24, 500), fill=MUTED, anchor="mm")
    return y + height


def h2h(p: dict) -> bytes | None:
    """H2H umumiy hisobi: jonli tablo va turlar jadvali."""
    if not p or p.get("error"):
        return None
    t = p["totals"]
    done = [r for r in p["rows"] if r["finished"] and r.get("diff") is not None]
    rows = list(reversed(done[-10:]))
    up = p.get("upcoming") or {}

    ROW = 60
    table_h = (78 + 40 + len(rows) * ROW + 18) if rows else 0
    height = 142 + 96 + 24 + 210 + 24 + 168 + (24 + table_h if rows else 0) + 70
    img = _canvas(height)
    draw = ImageDraw.Draw(img, "RGBA")
    y = _header(img, draw, p, "H2H", f"GW{up['gw']}" if up.get("gw") else "")
    draw.text((PAD, y + 56), "MODEL VS EKSPERTLAR", font=_font("display", 62, 800), fill=INK,
              anchor="lm")
    y += 96 + 24

    if t["live_n"]:
        y = _score(img, draw, y, "MODEL", "EKSPERTLAR", t["live_model"], t["live_experts"],
                   f"jonli hisob · {t['live_n']} tur")
    else:
        y = _score(img, draw, y, "MODEL", "EKSPERTLAR", None, None, "jonli hisob hali boshlanmagan")
    y += 24

    exp_m = (up.get("model") or {}).get("expected")
    exp_e = (up.get("experts") or {}).get("expected")
    nxt = (f"{render.ev0(exp_m) if exp_m else '—'} : {render.ev0(exp_e) if exp_e else '—'}"
           if (exp_m or exp_e) else "—")
    tiles = [
        ("BARCHA TURLAR", f"{t['model']} : {t['experts']}" if t["n"] else "—"),
        ("MODEL YUTGAN", f"{t['wins']}/{t['n']}" if t["n"] else "—"),
        (f"GW{up['gw']} KUTILMOQDA" if up.get("gw") else "KELGUSI TUR", nxt),
    ]
    tw = (W - 2 * PAD - 2 * 16) // 3
    for i, (label, value) in enumerate(tiles):
        x0 = PAD + i * (tw + 16)
        _kpi(img, draw, (x0, y, x0 + tw, y + 168), label, value)
    y += 168

    if rows:
        y += 24
        x0, x1 = PAD, W - PAD
        cy = _card(draw, (x0, y, x1, y + table_h), "TURLAR")
        c_model, c_exp, c_diff = x0 + 420, x0 + 640, x0 + 810
        hf = _font("display", 23)
        draw.text((x0 + 34, cy + 14), "TUR", font=hf, fill=MUTED, anchor="lm")
        for x, label in ((c_model, "MODEL"), (c_exp, "EKSPERTLAR"), (c_diff, "FARQ")):
            draw.text((x, cy + 14), label, font=hf, fill=MUTED, anchor="rm")
        cy += 40
        num = _font("display", 36, 800)
        for i, r in enumerate(rows):
            mid = cy + ROW / 2
            if i % 2 == 0:
                draw.rectangle((x0 + 2, cy, x1 - 2, cy + ROW), fill=ROW_ALT)
            m, e, diff = r["model"]["points"], r["experts"]["points"], r["diff"]
            draw.text((x0 + 34, mid), f"GW{r['gw']}", font=num, fill=INK_2, anchor="lm")
            draw.text((c_model, mid), str(m), font=num, fill=NEON if diff > 0 else INK, anchor="rm")
            draw.text((c_exp, mid), str(e), font=num, fill=NEON if diff < 0 else INK, anchor="rm")
            draw.text((c_diff, mid), f"{diff:+d}" if diff else "0", font=num,
                      fill=NEON if diff > 0 else RED if diff < 0 else MUTED, anchor="rm")
            tag, colour = ("JONLI", NEON) if r["live"] else ("ORQAGA QARAB", MUTED)
            draw.text((x1 - 30, mid), tag, font=_font("display", 24), fill=colour, anchor="rm")
            cy += ROW
        y += table_h

    _footer(draw, y + 38, "11 lik + kapitan, zaxirasiz · xulosa uchun kamida 8 jonli tur kerak")
    return _png(img)


def h2h_round(p: dict, gw: int) -> bytes | None:
    """Bitta tur: ikkala tarkib yonma-yon, har o'yinchining ochkosi (yoki kutilmasi) bilan."""
    if not p or p.get("error"):
        return None
    row = next((r for r in p.get("rows", []) if r["gw"] == gw), None)
    if not row or not (row.get("model") or row.get("experts")):
        return None
    sides = (("MODEL", row.get("model")), ("EKSPERTLAR", row.get("experts")))
    played = row.get("diff") is not None
    most = max((len((d or {}).get("players", [])) for _, d in sides), default=0) or 1

    LINE_H = 52
    side_h = 78 + most * LINE_H + 70
    height = 142 + 24 + 210 + 24 + side_h + 70
    img = _canvas(height)
    draw = ImageDraw.Draw(img, "RGBA")
    y = _header(img, draw, p, "H2H", f"GW{gw}") + 24

    def total(d, key):
        return None if not d or d.get(key) is None else round(d[key])

    if played:
        diff = row["diff"]
        verdict = "model yutdi" if diff > 0 else "ekspertlar yutdi" if diff < 0 else "durang"
        kind = "jonli" if row["live"] else "orqaga qarab"
        y = _score(img, draw, y, "MODEL", "EKSPERTLAR", total(sides[0][1], "points"),
                   total(sides[1][1], "points"), f"{verdict} · {kind}")
    else:
        y = _score(img, draw, y, "MODEL", "EKSPERTLAR", total(sides[0][1], "expected"),
                   total(sides[1][1], "expected"), "tur hali tugamagan — kutilayotgan ochko")
    y += 24

    half = (W - 2 * PAD - 20) // 2
    for k, (title, data) in enumerate(sides):
        bx0 = PAD + k * (half + 20)
        bx1 = bx0 + half
        cy = _card(draw, (bx0, y, bx1, y + side_h), title)
        if not data:
            draw.text((bx0 + 26, cy + 26), "tarkib kiritilmagan", font=_font("text", 26, 500),
                      fill=MUTED, anchor="lm")
            continue
        players = sorted(data["players"], key=lambda x: x["pos"])
        for x in players:
            mid = cy + LINE_H / 2
            short = render.POS.get(x["pos"], "?")
            px = _pill(draw, bx0 + 22, int(mid), short, POS_COLOUR.get(short, MUTED))
            value = x.get("points")
            if value is None and x.get("ev") is not None:
                value = render.ev0(x["ev"])
            shown_pts = "" if value is None else str(value)
            pf = _font("display", 34, 800)
            pts_colour = INK
            if x.get("points") is not None:
                pts_colour = NEON if x["points"] >= 6 else INK if x["points"] > 2 else MUTED
            draw.text((bx1 - 24, mid), shown_pts, font=pf, fill=pts_colour, anchor="rm")
            name = clean(x.get("name"))
            nf = name_font(name, 31, 700)
            room = bx1 - 24 - 70 - (px + 14) - (44 if x.get("captain") else 0)
            shown = fit(draw, name, nf, room)
            draw.text((px + 14, mid), shown, font=nf, fill=INK, anchor="lm")
            if x.get("captain"):
                _badge(draw, px + 14 + draw.textlength(shown, font=nf) + 26, mid, "C", NEON, ON_NEON)
            cy += LINE_H
        draw.line((bx0 + 22, cy + 10, bx1 - 22, cy + 10), fill=LINE, width=2)
        parts = []
        if data.get("points") is not None:
            parts.append(f"JAMI {data['points']}")
        if data.get("expected"):
            parts.append(f"KUTILGAN {render.ev0(data['expected'])}")
        draw.text((bx0 + 24, cy + 40), "  ·  ".join(parts), font=_font("display", 30),
                  fill=INK_2, anchor="lm")
    y += side_h

    note = "Kapitan ochkosi ikkilanadi (jamida hisobga olingan)"
    if row.get("model_rank"):
        note = f"O'nta ekspert tarkibi orasida model {row['model_rank']}/{row['field']}-o'rinda"
    _footer(draw, y + 38, note)
    return _png(img)


# --------------------------------------------------------------------- Kapitan
def _pick(img, draw, box, label: str, o: dict, hero: bool, past: str = "") -> None:
    """Tavsiya etilgan kapitan paneli: ism, raqib va uchta raqam."""
    x0, y0, x1, y1 = box
    if hero:
        tile = _gradient((x1 - x0, y1 - y0), (9, 70, 52), (10, 30, 48), horizontal=True)
        _paste_rounded(img, tile, (x0, y0), 24)
        draw.rounded_rectangle(box, 24, outline=(0, 150, 70), width=2)
    else:
        draw.rounded_rectangle(box, 24, fill=PANEL, outline=LINE, width=2)
    draw.text((x0 + 28, y0 + 38), label, font=_font("display", 26), fill=NEON if hero else MUTED,
              anchor="lm")
    name = clean(o.get("name"))
    nf = name_font(name, 70, 800)
    draw.text((x0 + 28, y0 + 104), fit(draw, name.upper() if nf.path.endswith("Bold.ttf") else name,
                                        nf, x1 - x0 - 56), font=nf, fill=INK, anchor="lm")
    px = _pill(draw, x0 + 28, y0 + 164, o.get("pos_short", "?"),
               POS_COLOUR.get(o.get("pos_short"), MUTED))
    draw.text((px + 14, y0 + 164), clean(f"{o.get('team', '')} · {o.get('opponent', '')}"),
              font=_font("text", 26, 600), fill=INK_2, anchor="lm")
    stats = ((render.ev0(o.get("ev")), "kutilayotgan"), (f"{o.get('p10', 0):.0f}%", "10+ ochko"),
             (f"{o.get('eo', 0):.0f}%", f"raqiblarda · {past}" if past else "raqiblarda"))
    step = (x1 - x0 - 56) / len(stats)
    for i, (value, caption) in enumerate(stats):
        sx = x0 + 28 + i * step
        draw.text((sx, y0 + 236), value, font=_font("display", 58, 800), fill=INK, anchor="lm")
        draw.text((sx, y0 + 282), caption, font=_font("text", 22, 500), fill=MUTED, anchor="lm")


def captain(p: dict) -> bytes | None:
    """Kapitan kartasi: tavsiya (xavfsiz / tavakkal) va barcha variantlar jadvali."""
    if not p or p.get("error") or not p.get("options"):
        return None
    safe, bold = p.get("safe"), p.get("bold")
    options = p["options"][:8]
    # «Raqiblarda» — O'TGAN tur kapitanlari (bu turniki deadline'gacha yopiq): tur raqami
    # yozuvning o'zida turadi, aks holda bu turning ma'lumoti deb o'qiladi.
    past = f"GW{p['field_event']}" if p.get("field_event") else ""
    picks = [x for x in (safe, bold) if x]
    same = len(picks) == 2 and safe["element"] == bold["element"]
    if same or len(picks) == 1:
        panels = [("IKKALA YONDASHUVDA HAM" if same else "TAVSIYA", picks[0], True)]
    else:
        panels = [("XAVFSIZ TANLOV", safe, True), ("TAVAKKAL TANLOV", bold, False)]

    ROW, PICK_H = 78, 316
    table_h = 78 + 40 + len(options) * ROW + 14
    height = 142 + 24 + (PICK_H + 24 if panels else 0) + table_h + 70
    img = _canvas(height)
    draw = ImageDraw.Draw(img, "RGBA")
    y = _header(img, draw, p, "KAPITAN", f"GW{p['event']}" if p.get("event") else "") + 24

    if panels:
        pw = (W - 2 * PAD - (len(panels) - 1) * 20) // len(panels)
        for i, (label, o, hero) in enumerate(panels):
            x0 = PAD + i * (pw + 20)
            _pick(img, draw, (x0, y, x0 + pw, y + PICK_H), label, o, hero, past)
        y += PICK_H + 24

    x0, x1 = PAD, W - PAD
    cy = _card(draw, (x0, y, x1, y + table_h), "VARIANTLAR",
               note=f"strategiya: {clean(p.get('strategy_name'))}")
    c_ev, c_p10, c_eo = x1 - 390, x1 - 250, x1 - 30
    hf = _font("display", 23)
    draw.text((x0 + 104, cy + 14), "O'YINCHI", font=hf, fill=MUTED, anchor="lm")
    for x, label in ((c_ev, "EV"), (c_p10, "10+"), (c_eo, f"RAQIBLARDA · {past}" if past else "RAQIBLARDA")):
        draw.text((x, cy + 14), label, font=hf, fill=MUTED, anchor="rm")
    cy += 40
    num = _font("display", 38, 800)
    chosen = {x["element"] for x in picks}
    for i, o in enumerate(options):
        top = cy + i * ROW
        if o["element"] in chosen:
            draw.rectangle((x0 + 2, top, x1 - 2, top + ROW), fill=(8, 58, 44))
            draw.rectangle((x0 + 2, top, x0 + 8, top + ROW), fill=NEON)
        elif i % 2 == 0:
            draw.rectangle((x0 + 2, top, x1 - 2, top + ROW), fill=ROW_ALT)
        _pill(draw, x0 + 24, top + 26, o.get("pos_short", "?"),
              POS_COLOUR.get(o.get("pos_short"), MUTED))
        name = clean(o.get("name"))
        nf = name_font(name, 34, 700)
        room = c_ev - 110 - (x0 + 104)
        shown = fit(draw, name, nf, room - 130)
        draw.text((x0 + 104, top + 26), shown, font=nf, fill=INK, anchor="lm")
        draw.text((x0 + 104 + draw.textlength(shown, font=nf) + 14, top + 28),
                  clean(o.get("opponent")), font=_font("text", 24, 600), fill=MUTED, anchor="lm")
        vf = _font("text", 21, 500)
        draw.text((x0 + 104, top + 58), fit(draw, clean(o.get("verdict")), vf, room), font=vf,
                  fill=MUTED, anchor="lm")
        mid = top + ROW / 2
        draw.text((c_ev, mid), render.ev0(o.get("ev")), font=num, fill=INK, anchor="rm")
        p10 = o.get("p10", 0)
        draw.text((c_p10, mid), f"{p10:.0f}%", font=num,
                  fill=NEON if p10 >= 15 else INK_2, anchor="rm")
        draw.text((c_eo, mid), f"{o.get('eo', 0):.0f}%", font=num, fill=INK_2, anchor="rm")
    y += table_h

    note = "10+ — ikki xonali ochko ehtimoli"
    if p.get("field_sample"):
        when = f"{past} da" if past else "o'tgan turda"
        note = (f"Raqiblarda — {when} kapitan qilganlar: "
                f"{clean(p.get('field_label'))}, {p['field_sample']} ta jamoa")
    _footer(draw, y + 38, note)
    return _png(img)


# --------------------------------------------------------------- Yakkama-yakka
def _pct(value) -> str:
    if value is None:
        return "—"
    return "<1%" if value <= 0 else (">99%" if value >= 100 else f"{value}%")


def duel(p: dict) -> bytes | None:
    """Yakkama-yakka kartasi: hisob, ehtimollar, farq qiladigan o'yinchilar va ikki reja."""
    if not p or p.get("error"):
        return None
    mine, his = p.get("only_mine", [])[:7], p.get("only_his", [])[:7]
    per_event = p.get("per_event", [])[:6]
    plan = p.get("plan") or {}
    chase = plan.get("mode") == "chase"
    plans = [("differ", "FARQ YARATISH", "unda yo'q o'yinchilar"),
             ("cover", "FARQNI YOPISH", "undagi o'yinchilarni olish")]
    if not chase:
        plans.reverse()

    SIDE, MOVE = 52, 50
    side_rows = max(len(mine), len(his), 1)
    side_h = 78 + side_rows * SIDE + 16
    plan_rows = max((len(plan.get(k) or []) for k, _, _ in plans), default=0) or 1
    plan_h = 78 + plan_rows * MOVE + 16
    strip_h = 96 if per_event else 0
    height = (142 + 24 + 210 + 24 + 168 + 24 + (strip_h + 24 if strip_h else 0)
              + side_h + 24 + plan_h + 70)
    img = _canvas(height)
    draw = ImageDraw.Draw(img, "RGBA")
    y = _header(img, draw, p, "YAKKAMA-YAKKA", f"GW{p['event']}" if p.get("event") else "") + 24

    gap = p.get("gap")
    gap_text = ("—" if gap is None else f"{gap} ochko ortdasiz" if gap > 0
                else f"{-gap} ochko oldindasiz" if gap < 0 else "ochkolar teng")
    y = _score(img, draw, y, "SIZ", p["rival"].get("name") or "RAQIB", p["me"].get("total"),
               p["rival"].get("total"), f"{gap_text} · {p.get('shared', 0)}/15 o'yinchi umumiy")
    y += 24

    edge = p.get("edge_next") or 0
    ahead = p.get("ahead") or {}
    tiles = [
        (f"GW{p['event']} KUTILMA", f"{edge:+.1f}", NEON if edge > 0 else RED if edge < 0 else INK),
        ("YUTISH EHTIMOLI", _pct(p.get("win_next")), INK),
        (f"OLDINDA · {ahead.get('horizon_events', 5)} TURDAN SO'NG", _pct(ahead.get("horizon")), INK),
        ("OLDINDA · MAVSUM OXIRIDA", _pct(ahead.get("season")), INK),
    ]
    tw = (W - 2 * PAD - 3 * 16) // 4
    for i, (label, value, colour) in enumerate(tiles):
        x0 = PAD + i * (tw + 16)
        _kpi(img, draw, (x0, y, x0 + tw, y + 168), label, value, colour=colour)
    y += 168 + 24

    # --- tur-ma-tur kutilma farqi
    if per_event:
        x0, x1 = PAD, W - PAD
        draw.rounded_rectangle((x0, y, x1, y + strip_h), 22, fill=PANEL, outline=LINE, width=2)
        step = (x1 - x0) / len(per_event)
        for i, e in enumerate(per_event):
            cx = x0 + step * (i + .5)
            value = e.get("edge") or 0
            draw.text((cx, y + 30), f"GW{e['event']}", font=_font("display", 24), fill=MUTED,
                      anchor="mm")
            draw.text((cx, y + 66), f"{value:+.0f}", font=_font("display", 38, 800),
                      fill=NEON if value >= 0.5 else RED if value <= -0.5 else INK_2, anchor="mm")
        y += strip_h + 24

    def share(value) -> str:
        return "kapitan" if value >= 2 else ("11 likda" if value >= 1 else "zaxirada")

    half = (W - 2 * PAD - 20) // 2
    blocks = (("FAQAT SIZDA", NEON, mine), ("FAQAT UNDA", RED, his))
    for k, (title, accent, items) in enumerate(blocks):
        bx0 = PAD + k * (half + 20)
        bx1 = bx0 + half
        cy = _card(draw, (bx0, y, bx1, y + side_h), title, accent=accent, note="5 turlik EV")
        if not items:
            draw.text((bx0 + 26, cy + SIDE / 2), "yo'q", font=_font("text", 26, 500), fill=MUTED,
                      anchor="lm")
        for r in items:
            mid = cy + SIDE / 2
            px = _pill(draw, bx0 + 22, int(mid), r.get("pos_short", "?"),
                       POS_COLOUR.get(r.get("pos_short"), MUTED))
            draw.text((bx1 - 22, mid), render.ev0(r.get("ev_horizon")), font=_font("display", 34, 800),
                      fill=accent, anchor="rm")
            sf = _font("text", 22, 500)
            tag = share(r.get("share", 0))
            tag_x = bx1 - 22 - 62
            draw.text((tag_x, mid), tag, font=sf, fill=MUTED, anchor="rm")
            name = clean(r.get("name"))
            nf = name_font(name, 31, 700)
            room = tag_x - draw.textlength(tag, font=sf) - 14 - (px + 14)
            draw.text((px + 14, mid), fit(draw, name, nf, room), font=nf, fill=INK, anchor="lm")
            cy += SIDE
    y += side_h + 24

    for k, (key, title, hint) in enumerate(plans):
        bx0 = PAD + k * (half + 20)
        bx1 = bx0 + half
        cy = _card(draw, (bx0, y, bx1, y + plan_h), title, accent=NEON if k == 0 else MUTED,
                   note="sizga mos" if k == 0 else "")
        moves = plan.get(key) or []
        if not moves:
            draw.text((bx0 + 26, cy + MOVE / 2), "foydali variant topilmadi",
                      font=_font("text", 25, 500), fill=MUTED, anchor="lm")
        for m in moves[:plan_rows]:
            mid = cy + MOVE / 2
            gain = m.get("gain") or 0
            gf = _font("display", 32, 800)
            draw.text((bx1 - 22, mid), f"{gain:+.1f}", font=gf, fill=NEON if gain > 0 else RED,
                      anchor="rm")
            room = bx1 - 22 - draw.textlength("+00.0", font=gf) - 18 - (bx0 + 24)
            # «→» shriftda yo'q — o'rniga «»» (sotiladi » olinadi)
            text = f"{clean(m.get('out'))} » {clean(m.get('in'))}"
            mf = _font("text", 28, 700)
            draw.text((bx0 + 24, mid), fit(draw, text, mf, room), font=mf, fill=INK, anchor="lm")
            cy += MOVE
    y += plan_h

    _footer(draw, y + 38, "Ehtimollar taxminiy: raqib tarkibini o'zgartirmaydi deb olingan")
    return _png(img)


# ------------------------------------------------------------ umumiy yordamchi
def wrap(draw: ImageDraw.ImageDraw, text: str, font, width: float, max_lines: int = 2) -> list[str]:
    """Matnni so'z chegarasida satrlarga bo'ladi; ortig'i oxirgi satrda «…» bilan kesiladi."""
    words, lines, line = clean(text).split(), [], ""
    for i, word in enumerate(words):
        trial = f"{line} {word}".strip()
        if draw.textlength(trial, font=font) <= width or not line:
            line = trial
            continue
        lines.append(line)
        line = word
        if len(lines) == max_lines - 1:
            line = " ".join(words[i:])
            break
    lines.append(fit(draw, line, font, width))
    return lines[:max_lines]


def _tiles(img, draw, y: int, tiles: list[tuple], hero: bool = False, height: int = 168) -> int:
    """Bir qator ko'rsatkich: (yorliq, qiymat[, rang]). Pastki chegarani qaytaradi."""
    n = len(tiles)
    tw = (W - 2 * PAD - (n - 1) * 16) // n
    for i, tile in enumerate(tiles):
        x0 = PAD + i * (tw + 16)
        _kpi(img, draw, (x0, y, x0 + tw, y + height), tile[0], tile[1], hero=(hero and i == 0),
             colour=tile[2] if len(tile) > 2 else INK)
    return y + height


def _signed_colour(value) -> tuple:
    return NEON if (value or 0) > 0 else RED if (value or 0) < 0 else INK


# ----------------------------------------------------------------- Transferlar
def _names(players: list[dict], selling: bool) -> str:
    return " + ".join(f"{clean(x['name'])} {(x['selling'] if selling else x['price']):.1f}"
                      for x in players)


def transfers(p: dict) -> bytes | None:
    """Transferlar kartasi: takliflar (foyda, kim sotiladi, kim olinadi) va zaif bo'g'inlar."""
    if not p or p.get("error"):
        return None
    moves, weak = p.get("moves", [])[:5], p.get("weak", [])[:4]
    hold = p.get("recommendation") == "hold"

    MOVE, WEAK = 116, 52
    moves_h = 78 + max(len(moves), 1) * MOVE + 10
    weak_h = (78 + len(weak) * WEAK + 16) if weak else 0
    height = (142 + 24 + 168 + 24 + (96 + 24 if hold else 0) + moves_h
              + (24 + weak_h if weak else 0) + 70)
    img = _canvas(height)
    draw = ImageDraw.Draw(img, "RGBA")
    y = _header(img, draw, p, "TRANSFERLAR", f"GW{p['event']}" if p.get("event") else "") + 24

    ft = "∞" if p.get("unlimited_transfers") else str(p.get("free_transfers", "?"))
    if not p.get("authenticated") and not p.get("unlimited_transfers"):
        ft += "?"
    y = _tiles(img, draw, y, [("TEKIN TRANSFER", ft), ("BANK", f"{p.get('bank', 0):.1f}m"),
                              ("HIT NARXI", f"-{p.get('hit_cost', 4)}"),
                              ("GORIZONT", f"{p.get('horizon', 5)} tur")]) + 24

    x0, x1 = PAD, W - PAD
    if hold:
        draw.rounded_rectangle((x0, y, x1, y + 96), 22, fill=(52, 40, 6), outline=(120, 90, 0), width=2)
        draw.text((x0 + 28, y + 34), "HOZIRCHA USHLAB TURING", font=_font("display", 36, 800),
                  fill=AMBER, anchor="lm")
        draw.text((x0 + 28, y + 70), "hech bir variant hit va xavfni oqlamayapti",
                  font=_font("text", 24, 500), fill=INK_2, anchor="lm")
        y += 96 + 24

    cy = _card(draw, (x0, y, x1, y + moves_h), "TAKLIFLAR",
               note=f"foyda — {p.get('horizon', 5)} tur bo'yicha, hit ayirilgan")
    if not moves:
        draw.text((x0 + 28, cy + 40), "byudjetga sig'adigan yaxshiroq variant topilmadi",
                  font=_font("text", 27, 500), fill=MUTED, anchor="lm")
    lab, body = _font("display", 22), _font("text", 29, 700)
    for i, m in enumerate(moves):
        top = cy + i * MOVE
        if i % 2 == 0:
            draw.rectangle((x0 + 2, top, x1 - 2, top + MOVE), fill=ROW_ALT)
        gain = m.get("gain") or 0
        draw.text((x0 + 28, top + 50), f"{gain:+.1f}", font=_font("display", 58, 800),
                  fill=_signed_colour(gain), anchor="lm")
        if m.get("hit"):
            draw.text((x0 + 28, top + 94), f"-{m['hit']} hit", font=_font("text", 21, 600),
                      fill=RED, anchor="lm")
        tx = x0 + 214
        tag = clean((m.get("rank") or {}).get("label") or "") if (m.get("rank") or {}).get("label") else ""
        room = x1 - 28 - tx - 92
        if tag:
            tf = _font("text", 21, 600)
            tw = draw.textlength(tag, font=tf) + 24
            draw.rounded_rectangle((x1 - 28 - tw, top + 14, x1 - 28, top + 46), 16,
                                   outline=(0, 130, 62), width=2)
            draw.text((x1 - 28 - tw / 2, top + 30), tag, font=tf, fill=NEON, anchor="mm")
        draw.text((tx, top + 38), "SOTISH", font=lab, fill=RED, anchor="lm")
        draw.text((tx + 92, top + 38), fit(draw, _names(m["out"], True), body,
                                           room - (tw + 16 if tag else 0)),
                  font=body, fill=INK_2, anchor="lm")
        draw.text((tx, top + 80), "OLISH", font=lab, fill=NEON, anchor="lm")
        draw.text((tx + 92, top + 80), fit(draw, _names(m["in"], False), body, room), font=body,
                  fill=INK, anchor="lm")
    y += moves_h

    if weak:
        y += 24
        cy = _card(draw, (x0, y, x1, y + weak_h), "ZAIF BO'G'INLAR", accent=RED)
        for r in weak:
            mid = cy + WEAK / 2
            px = _pill(draw, x0 + 22, int(mid), r.get("pos_short", "?"),
                       POS_COLOUR.get(r.get("pos_short"), MUTED))
            name = clean(r.get("name"))
            nf = name_font(name, 31, 700)
            shown = fit(draw, name, nf, 260)
            draw.text((px + 14, mid), shown, font=nf, fill=INK, anchor="lm")
            rx = px + 14 + draw.textlength(shown, font=nf) + 18
            rf = _font("text", 23, 500)
            draw.text((rx, mid + 1), fit(draw, clean(r.get("reason")), rf, x1 - 24 - rx), font=rf,
                      fill=MUTED, anchor="lm")
            cy += WEAK
        y += weak_h

    note = "Narxlar: sotish va olish narxi (mln)"
    if not p.get("authenticated"):
        note += " · sotish narxi va transferlar soni taxminiy"
    _footer(draw, y + 38, note)
    return _png(img)


# ---------------------------------------------------------------------- O'rnim
def rank(p: dict) -> bytes | None:
    """«O'rnim» kartasi: o'rin, raqiblarga nisbatan kutilma, xavf/imkoniyat va chiplar."""
    if not p or p.get("error"):
        return None
    pr, risk = p["projection"], p["risk"]
    threats, chances = p.get("threats", [])[:5], p.get("chances", [])[:5]
    chips = p.get("chips", [])[:4]

    T_ROW, C_ROW = 80, 80
    side_h = 78 + max(len(threats) * T_ROW, len(chances) * C_ROW, T_ROW) + 12
    chips_h = 78 + 112 + 18 if chips else 0
    height = (142 + 24 + 168 + 16 + 44 + 16 + 92 + 24 + side_h + (24 + chips_h if chips else 0) + 70)
    img = _canvas(height)
    draw = ImageDraw.Draw(img, "RGBA")
    y = _header(img, draw, p, "O'RNIM", f"GW{p['event']}" if p.get("event") else "") + 24

    change = pr.get("rank_change") or 0
    if not pr.get("density"):
        after, after_colour = "noma'lum", MUTED
    elif abs(change) < 500:
        after, after_colour = "bir xil", INK
    else:
        after, after_colour = render.big(pr.get("rank_after")), NEON if change > 0 else RED
    climb = p.get("climb") or {}
    y = _tiles(img, draw, y, [
        ("UMUMIY O'RIN", render.big(p.get("rank"))),
        ("RAQIBLARGA NISBATAN", f"{pr.get('edge') or 0:+.1f}", _signed_colour(pr.get("edge"))),
        ("TURDAN KEYIN O'RIN", after, after_colour),
        (f"TOP {render.big(climb.get('rank'))} GACHA" if climb else "KEYINGI POG'ONA",
         f"{climb['points']}" if climb else "—"),
    ], hero=True) + 16
    info = (f"yuqori {p.get('percentile')}% · oraliq {clean(p['band']['label'])} "
            f"({p['band']['size']} ta jamoa) · kutilma: siz {render.ev0(pr.get('mine'))}, "
            f"ular {render.ev0(pr.get('field'))}")
    inf = _font("text", 24, 500)
    draw.text((PAD + 4, y + 22), fit(draw, info, inf, W - 2 * PAD - 8), font=inf, fill=MUTED,
              anchor="lm")
    y += 44 + 16

    # --- xavf rejimi
    x0, x1 = PAD, W - PAD
    draw.rounded_rectangle((x0, y, x1, y + 92), 22, fill=PANEL, outline=LINE, width=2)
    draw.text((x0 + 28, y + 30), "REJIM", font=_font("display", 23), fill=MUTED, anchor="lm")
    mode = clean(risk.get("name")).upper()
    mf = _font("display", 38, 800)
    draw.text((x0 + 28, y + 64), mode, font=mf, fill=NEON, anchor="lm")
    tx = x0 + 28 + max(draw.textlength(mode, font=mf), 120) + 28
    rf = _font("text", 24, 500)
    for i, line in enumerate(wrap(draw, risk.get("text") or "", rf, x1 - 24 - tx, 2)):
        draw.text((tx, y + 32 + i * 30), line, font=rf, fill=INK_2, anchor="lm")
    y += 92 + 24

    half = (W - 2 * PAD - 20) // 2
    num = _font("display", 34, 800)
    blocks = (("XAVF", "raqiblarda bor, sizda yo'q", RED, threats, T_ROW),
              ("IMKONIYAT", "sizda bor, ularda kam", NEON, chances, C_ROW))
    for k, (title, note, accent, items, row_h) in enumerate(blocks):
        bx0 = PAD + k * (half + 20)
        bx1 = bx0 + half
        cy = _card(draw, (bx0, y, bx1, y + side_h), title, accent=accent, note=note)
        if not items:
            draw.text((bx0 + 26, cy + 30), "yo'q", font=_font("text", 26, 500), fill=MUTED, anchor="lm")
        for t in items:
            mid = cy + 26
            px = _pill(draw, bx0 + 22, int(mid), t.get("pos_short", "?"),
                       POS_COLOUR.get(t.get("pos_short"), MUTED))
            draw.text((bx1 - 22, mid), f"{t.get('swing') or 0:+.1f}", font=num, fill=accent,
                      anchor="rm")
            name = clean(t.get("name"))
            nf = name_font(name, 31, 700)
            draw.text((px + 14, mid), fit(draw, name, nf, bx1 - 22 - 96 - px - 14), font=nf,
                      fill=INK, anchor="lm")
            sub = f"raqiblarda {t.get('eo', 0)}%"
            how = t.get("how")
            if how and how.get("short"):
                sub += f" · pul yetmaydi: yana {how['short']:.1f}m"
            elif how:
                sub += f" · {clean(how.get('out'))} o'rniga {how.get('gain') or 0:+.1f}"
                if not how.get("worth_it"):
                    sub += " — olmagan ma'qul"
            sf = _font("text", 21, 500)
            draw.text((bx0 + 24, cy + 60), fit(draw, sub, sf, bx1 - bx0 - 48), font=sf, fill=MUTED,
                      anchor="lm")
            cy += row_h
    y += side_h

    if chips:
        y += 24
        cy = _card(draw, (x0, y, x1, y + chips_h), "CHIPLAR", note="raqiblarning nechtasi ishlatgan")
        cw = (x1 - x0 - 44 - (len(chips) - 1) * 14) // len(chips)
        for i, c in enumerate(chips):
            cx0 = x0 + 22 + i * (cw + 14)
            used = c.get("mine_used")
            draw.rounded_rectangle((cx0, cy, cx0 + cw, cy + 112), 16, fill=ROW_ALT,
                                   outline=LINE if used else (0, 130, 62), width=2)
            cf = _font("display", 28)
            draw.text((cx0 + 16, cy + 26), fit(draw, clean(c.get("name")).upper(), cf, cw - 28),
                      font=cf, fill=MUTED if used else INK, anchor="lm")
            draw.text((cx0 + 16, cy + 60), "ishlatgansiz" if used else "sizda bor",
                      font=_font("text", 23, 600), fill=MUTED if used else NEON, anchor="lm")
            draw.text((cx0 + 16, cy + 90), f"raqiblar {c.get('field_used', 0)}%",
                      font=_font("text", 21, 500), fill=MUTED, anchor="lm")
        y += chips_h

    _footer(draw, y + 38, "O'ng raqam — kutilayotgan ochko farqi · prognoz taxminiy")
    return _png(img)


# --------------------------------------------------------------------- Chiplar
def chips(p: dict) -> bytes | None:
    """Chiplar kartasi: har chip uchun gorizontdagi turlar bo'yicha qo'shiladigan ochko."""
    if not p or p.get("error") or not p.get("chips"):
        return None
    items = p["chips"]
    BOX, USED = 206, 86
    boxes = [BOX if c.get("available") and c.get("by_event") else USED for c in items]
    height = 142 + 24 + 56 + 16 + sum(b + 16 for b in boxes) + 8 + 70
    img = _canvas(height)
    draw = ImageDraw.Draw(img, "RGBA")
    y = _header(img, draw, p, "CHIPLAR", f"GW{p['event']}" if p.get("event") else "") + 24

    special = [f"GW{d['event']} — ikki o'yin: {', '.join(d['teams'])}" for d in p.get("doubles", [])]
    special += [f"GW{b['event']} — o'yin yo'q: {', '.join(b['teams'])}" for b in p.get("blanks", [])]
    info = "; ".join(special) if special else (
        f"Yaqin {len(p.get('events', []))} turda ikki o'yinli yoki bo'sh tur yo'q")
    inf = _font("text", 26, 500)
    draw.text((PAD + 4, y + 28), fit(draw, clean(info), inf, W - 2 * PAD - 8), font=inf,
              fill=INK_2, anchor="lm")
    y += 56 + 16

    x0, x1 = PAD, W - PAD
    threshold = p.get("threshold") or 8
    for c, BOX in zip(items, boxes):
        avail = c.get("available")
        draw.rounded_rectangle((x0, y, x1, y + BOX), 24, fill=PANEL, outline=LINE, width=2)
        draw.rounded_rectangle((x0 + 26, y + 26, x0 + 32, y + 58), 3, fill=NEON if avail else MUTED)
        nf = _font("display", 40, 800)
        name = clean(c.get("name")).upper()
        draw.text((x0 + 46, y + 42), name, font=nf, fill=INK if avail else MUTED, anchor="lm")
        vx = x0 + 46 + draw.textlength(name, font=nf) + 20
        vf = _font("text", 24, 500)
        verdict = (clean(c.get("verdict")) if avail
                   else f"ishlatilgan · yangisi GW{p.get('refresh_event', '?')} da beriladi")
        draw.text((vx, y + 44), fit(draw, verdict, vf, x1 - 24 - vx), font=vf,
                  fill=NEON if avail and c.get("worth_it") else MUTED, anchor="lm")
        cells = c.get("by_event") or []
        if avail and cells:
            best = (c.get("best") or {}).get("event")
            cw = (x1 - x0 - 44 - (len(cells) - 1) * 12) // len(cells)
            for i, e in enumerate(cells):
                cx0 = x0 + 22 + i * (cw + 12)
                value = e.get("value") or 0
                top_pick = e["event"] == best and value >= threshold
                draw.rounded_rectangle((cx0, y + 84, cx0 + cw, y + BOX - 20), 14,
                                       fill=(8, 58, 44) if top_pick else ROW_ALT,
                                       outline=NEON if top_pick else LINE, width=2)
                draw.text((cx0 + cw / 2, y + 108), f"GW{e['event']}", font=_font("display", 24),
                          fill=MUTED, anchor="mm")
                draw.text((cx0 + cw / 2, y + 150), f"{value:+.0f}", font=_font("display", 46, 800),
                          fill=NEON if top_pick else INK if value >= threshold else INK_2,
                          anchor="mm")
        y += BOX + 16

    if any(c.get("available") for c in items):
        note = f"Raqam — chip o'sha turda qo'shadigan taxminiy ochko · chegara +{threshold:.0f}"
    else:
        note = "Bu yarim yillik chiplaringiz tugagan"
    _footer(draw, y + 30, note)
    return _png(img)


# ---------------------------------------------------------------------- Maqsad
def _goal_note(goal: dict) -> str:
    gap = goal.get("gap") or 0
    if goal.get("reached"):
        return f"{goal['label']} ichidasiz · zaxira {max(-gap, 0)} ochko"
    if gap <= 0:
        return "ochko bo'yicha yetib oldingiz — o'rin keyingi yangilanishda o'zgaradi"
    per = goal.get("per_event")
    tail = f" · qolgan {goal['remaining']} turda turiga +{per:.1f} ko'proq kerak" if per else ""
    return f"{gap} ochko ortdasiz{tail}"


def pace(p: dict) -> bytes | None:
    """«Maqsad» kartasi: o'rin bo'yicha maqsad, turlar bo'yicha ochko va jamoa ko'rsatkichlari.

    Loyiha egasining jamoasida (`personal`) pastda qo'shimcha panel — shaxsiy
    ochko maqsadi (2810). Boshqa foydalanuvchilarga u ko'rsatilmaydi.
    """
    if not p or p.get("error"):
        return None
    events = [e for e in p.get("events", []) if e.get("net") is not None]
    goal = p.get("goal")
    personal = bool(p.get("personal"))
    CHART = 392 if events else 0
    OWN = 236 if personal else 0
    height = (142 + 24 + (210 + 24 if goal else 0) + 168 + 24 + (CHART + 24 if CHART else 0)
              + 168 + (24 + OWN if OWN else 0) + 70)
    img = _canvas(height)
    draw = ImageDraw.Draw(img, "RGBA")
    y = _header(img, draw, p, "MAQSAD", f"GW{p['played']}/{p['total_events']}"
                if p.get("played") else "") + 24
    x0, x1 = PAD, W - PAD

    # --- o'rin bo'yicha maqsad: mening ochkom va maqsad o'rnidagi menejerniki
    if goal:
        y = _score(img, draw, y, "SIZ", goal["label"], p.get("points"), goal.get("points"),
                   _goal_note(goal)) + 24

    best, worst = p.get("best") or {}, p.get("worst") or {}
    vs = p.get("vs_average_total") or 0
    y = _tiles(img, draw, y, [
        ("UMUMIY O'RIN", render.big(p.get("rank"))),
        ("TURIGA O'RTACHA", f"{p.get('average', 0):.1f}"),
        ("O'RTACHA MENEJERDAN", f"{vs:+d}", _signed_colour(vs)),
        ("USTUN TURLAR", f"{p.get('beat_average', 0)}/{p.get('played', 0)}"),
    ]) + 24

    # --- turlar bo'yicha ochko: bitta qator ustunlar; oq chiziqcha — o'sha turdagi FPL o'rtachasi
    if events:
        cy = _card(draw, (x0, y, x1, y + CHART), "TURLAR BO'YICHA OCHKO",
                   note="oq chiziqcha — FPL o'rtachasi")
        norm = (p.get("per_event_needed") or 0) if personal else 0
        top_v = max([e["net"] for e in events] + [e.get("average") or 0 for e in events]
                    + [norm, 1]) * 1.12
        px0, px1 = x0 + 34, x1 - 34
        base, plot_top = y + CHART - 58, cy + 26
        scale = (base - plot_top) / top_v
        step = (px1 - px0) / len(events)
        bar_w = max(8, min(46, step - 6))
        hi = max(events, key=lambda e: e["net"])["event"]
        lo = min(events, key=lambda e: e["net"])["event"]
        if norm:
            ny = base - norm * scale
            for dx in range(int(px0), int(px1), 16):        # punktir — ma'lumotdan orqada turadi
                draw.line((dx, ny, min(dx + 8, px1), ny), fill=(96, 118, 148), width=2)
            draw.text((px1, ny - 14), f"norma {norm:.0f}", font=_font("text", 20, 600), fill=MUTED,
                      anchor="rm")
        every = 1 if len(events) <= 14 else 2 if len(events) <= 26 else 3
        for i, e in enumerate(events):
            cx = px0 + step * (i + .5)
            h = max(4, e["net"] * scale)
            draw.rounded_rectangle((cx - bar_w / 2, base - h, cx + bar_w / 2, base), 4, fill=NEON)
            draw.rectangle((cx - bar_w / 2, base - min(h, 5), cx + bar_w / 2, base), fill=NEON)
            if e.get("average"):
                ay = base - e["average"] * scale
                draw.rectangle((cx - bar_w / 2 - 5, ay - 2, cx + bar_w / 2 + 5, ay + 2), fill=INK,
                               outline=NAVY)
            if e["event"] in (hi, lo) or i == len(events) - 1:
                # Raqam ustun va o'rtacha chiziqchasidan yuqorida turadi — ustma-ust tushmaydi
                top = max(h, (e.get("average") or 0) * scale + 4)
                draw.text((cx, base - top - 16), str(e["net"]), font=_font("display", 26, 800),
                          fill=INK, anchor="mm")
            if i % every == 0 or i == len(events) - 1:
                draw.text((cx, base + 22), str(e["event"]), font=_font("text", 20, 600),
                          fill=MUTED, anchor="mm")
        draw.line((px0, base, px1, base), fill=LINE, width=2)
        y += CHART + 24

    y = _tiles(img, draw, y, [
        ("HITGA KETDI", f"-{p.get('hits_paid', 0)}" if p.get("hits_paid") else "0"),
        ("ZAXIRADA QOLDI", str(p.get("bench_lost", 0))),
        ("ENG YAXSHI TUR", f"{best.get('net', '—')}"),
        ("ENG YOMON TUR", f"{worst.get('net', '—')}"),
    ])

    # --- shaxsiy ochko maqsadi (faqat loyiha egasining jamoasida)
    if personal:
        y += 24
        cy = _card(draw, (x0, y, x1, y + OWN), f"SHAXSIY MAQSAD · {p.get('target')} OCHKO",
                   note=clean(p.get("grade")))
        delta = round(p.get("delta") or 0)
        needed = p.get("needed_per_event")
        line = (f"{p.get('points')} / {p.get('target')} · rejadan {delta:+d} · shu sur'atda yakun "
                f"{round(p.get('projected') or 0)}"
                + (f" · turiga {needed:.1f} kerak" if needed is not None else ""))
        lf = _font("text", 25, 600)
        draw.text((x0 + 28, cy + 16), fit(draw, line, lf, x1 - x0 - 56), font=lf, fill=INK_2,
                  anchor="lm")
        target = max(p.get("target") or 1, 1)
        bx0, bx1, by = x0 + 28, x1 - 28, cy + 82
        draw.rounded_rectangle((bx0, by, bx1, by + 18), 9, fill=(22, 44, 70))
        fill_x = bx0 + (bx1 - bx0) * min(1, (p.get("points") or 0) / target)
        draw.rounded_rectangle((bx0, by, max(fill_x, bx0 + 18), by + 18), 9, fill=NEON)
        marks = [("reja", p.get("on_pace_points"), INK_2, by + 44)]
        leader = p.get("leader") or {}
        if leader.get("points"):
            marks.append(("1-o'rin", leader["points"], (79, 140, 255), by - 26))
        for text_label, value, colour, ty in marks:      # reja — pastda, yetakchi — tepada
            if value is None:
                continue
            mx = bx0 + (bx1 - bx0) * min(1, value / target)
            draw.rectangle((mx - 2, by - 8, mx + 2, by + 26), fill=colour)
            text = f"{text_label} {round(value)}"
            half = draw.textlength(text, font=_font("text", 21, 600)) / 2
            draw.text((min(max(mx, bx0 + half), bx1 - half), ty), text,
                      font=_font("text", 21, 600), fill=colour, anchor="mm")
        y += OWN

    _footer(draw, y + 38, "Maqsad o'rnidagi ochko har tur yangilanadi" if goal
            else "Ochkolar hit ayirilgan holda")
    return _png(img)


# ------------------------------------------------------- Ekspertlar Free Hit
FH_KIT, FH_SHIRT_H, FH_LINE = 150, 122, 250       # kanal kartasida o'yinchilar yirikroq


# Kanal kartasining ikki mavzusi: to'q (bot kartalari bilan bir xil) va yorug'
FH_THEMES = {
    "dark": {"ink": INK, "ink2": INK_2, "muted": MUTED, "panel": PANEL, "line": LINE,
             "accent": NEON, "bg": None},
    "light": {"ink": (10, 22, 40), "ink2": (40, 56, 80), "muted": (96, 112, 136),
              "panel": (255, 255, 255), "line": (214, 222, 232), "accent": (0, 150, 70),
              "bg": ((250, 252, 254), (232, 238, 245))},
}


def _share_hint(draw: ImageDraw.ImageDraw, right: int, cy: int, ink=INK_2) -> None:
    """O'ng pastdagi «ulashing» ishorasi: matn va Telegramdagi kabi egik strelka."""
    f = _font("display", 27)
    text = "DO'STLARINGIZGA ULASHING"
    r = 23
    cx = right - r
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=NEON)
    # egik strelka: o'ngga qaragan uch + chapdan ko'tarilgan dum
    draw.polygon([(cx + 13, cy - 2), (cx + 1, cy - 13), (cx + 1, cy - 6),
                  (cx - 12, cy - 4), (cx - 13, cy + 11), (cx - 6, cy + 3),
                  (cx + 1, cy + 2), (cx + 1, cy + 9)], fill=ON_NEON)
    draw.text((cx - r - 14, cy), text, font=f, fill=ink, anchor="rm")


def _warp_coeffs(dst: list[tuple], src: list[tuple]) -> list[float]:
    """Perspektiva koeffitsiyentlari (Pillow `PERSPECTIVE`): chiqishdagi `dst` to'rtburchak
    manbadagi `src` ga mos keladi. 8×8 chiziqli tizim — Gauss usuli, numpy kerak emas."""
    rows = []
    for (x, y), (u, v) in zip(dst, src):
        rows.append([x, y, 1, 0, 0, 0, -u * x, -u * y, u])
        rows.append([0, 0, 0, x, y, 1, -v * x, -v * y, v])
    n = 8
    for i in range(n):
        pivot = max(range(i, n), key=lambda r: abs(rows[r][i]))
        rows[i], rows[pivot] = rows[pivot], rows[i]
        for r in range(n):
            if r != i:
                factor = rows[r][i] / rows[i][i]
                rows[r] = [a - factor * b for a, b in zip(rows[r], rows[i])]
    return [rows[i][8] / rows[i][i] for i in range(n)]


@lru_cache(maxsize=4)
def _board_image(w: int, h: int, mirror: bool) -> Image.Image:
    """Maydon chetidagi reklama shiti: to'q fonda sher va FPLUZBEKISTAN, perspektivada.

    Haqiqiy stadiondagi kabi qiyalatilgan: tashqi (burchak tomondagi) qirrasi
    uzoqroq — kichikroq, darvozaga yaqin qirrasi kattaroq. `mirror` — o'ng taxta.
    """
    s = 3                                        # 3 barobar chizib kichraytiriladi — qirralar silliq
    flat = Image.new("RGBA", (w * s, h * s), NAVY + (255,))
    d = ImageDraw.Draw(flat)
    d.rectangle((0, 0, w * s - 1, h * s - 1), outline=(255, 255, 255), width=2 * s)
    d.rectangle((0, h * s - 7 * s, w * s, h * s), fill=NEON)
    f = _font("display", 36 * s, 800)
    width = d.textlength("FPLUZBEKISTAN", font=f)
    logo = None
    if LOGO.is_file():
        logo = Image.open(LOGO).convert("RGBA")
        logo.thumbnail(((h - 22) * s, (h - 22) * s), Image.LANCZOS)
        width += logo.width + 10 * s
    x = (w * s - width) / 2
    cy = (h * s - 7 * s) // 2
    if logo:
        flat.paste(logo, (int(x), cy - logo.height // 2), logo)
        x += logo.width + 10 * s
    d.text((x, cy), "FPL", font=f, fill=INK, anchor="lm")
    d.text((x + d.textlength("FPL", font=f), cy), "UZBEKISTAN", font=f, fill=NEON, anchor="lm")

    W_, H_ = w * s, h * s
    far_top, far_bottom = H_ * 0.20, H_ * 0.92   # uzoq qirra: tepasi pastroq, tagi balandroq
    dst = [(0, far_top), (W_, 0), (W_, H_), (0, far_bottom)]
    if mirror:
        dst = [(0, 0), (W_, far_top), (W_, far_bottom), (0, H_)]
    src = [(0, 0), (W_, 0), (W_, H_), (0, H_)]
    out = flat.transform((W_, H_), Image.PERSPECTIVE, _warp_coeffs(dst, src), Image.BICUBIC)
    return out.resize((w, h), Image.LANCZOS)


def _brand_board(img: Image.Image, draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int],
                 mirror: bool = False) -> None:
    x0, y0, x1, y1 = box
    board = _board_image(x1 - x0, y1 - y0, mirror)
    # yerdagi soya — shit maydonda "turgani" bilinsin
    h = y1 - y0
    near, far = y1 - 3, y0 + int(h * 0.92) - 3      # shitning tagi: yaqin va uzoq uchi
    left, right = (near, far) if mirror else (far, near)
    draw.polygon([(x0 + 4, left), (x1 - 4, right), (x1 + 6, right + 10), (x0 - 6, left + 10)],
                 fill=(0, 0, 0, 55))
    img.paste(board, (x0, y0), board)


def _fh_player(img: Image.Image, draw: ImageDraw.ImageDraw, cx: int, y: int, r: dict,
               cell: int, codes: dict, done: bool, k: float = 1.0) -> None:
    """Free Hit kartasidagi o'yinchi: klub formasi, ism, ostida narx | egalik yoki ochko.

    Tur oldidan pastki plastinka «Jamoam» kartasidagi kabi qiyinlik rangida:
    yashil — oson raqib, qizil — qiyin (pozitsiyaga mos baho). `k` — o'lcham:
    zaxiradagilar kichikroq chiziladi, e'tibor asosiy tarkibda qolsin.
    """
    s = lambda v: int(round(v * k))                                        # noqa: E731
    code = r.get("team_code") or (codes or {}).get(r.get("team"))
    shirt = kits.kit(code, gk=r.get("pos") == 1, width=s(FH_KIT)) \
        or _shirt(POS_COLOUR.get(r.get("pos_short"), MUTED), s(126), s(114))
    img.paste(shirt, (cx - shirt.width // 2, y + (s(FH_SHIRT_H) - shirt.height)), shirt)
    if r.get("is_captain"):
        _badge(draw, cx + 60, y + 26, "C", NEON, ON_NEON)
    elif r.get("is_vice"):
        _badge(draw, cx + 60, y + 26, "V", (255, 255, 255), NAVY)

    half = cell // 2
    top = y + s(FH_SHIRT_H)
    name = clean(r.get("name"))
    nf = name_font(name, s(30), 700)
    draw.rounded_rectangle((cx - half, top, cx + half, top + s(42)), 9, fill=NAVY)
    draw.rectangle((cx - half, top + s(21), cx + half, top + s(42)), fill=NAVY)
    draw.text((cx, top + s(21)), fit(draw, name.upper() if nf.path.endswith("Bold.ttf") else name,
                                     nf, cell - 12), font=nf, fill=INK, anchor="mm")
    y0, y1 = top + s(42), top + s(84)
    mid = (y0 + y1) / 2
    if done:                                   # tur yakuni: ochko — yuqori natija yashil fonda
        hot = (r.get("points") or 0) >= 6
        fill = NEON if hot else (235, 240, 246)
        draw.rounded_rectangle((cx - half, y0, cx + half, y1), 9, fill=fill)
        draw.rectangle((cx - half, y0, cx + half, y0 + 10), fill=fill)
        draw.text((cx, mid), str(r.get("points") or 0), font=_font("display", s(38), 800),
                  fill=ON_NEON if hot else (28, 36, 51), anchor="mm")
        return
    fx = r.get("fixture") or {}
    fdr = fx.get("eff_fdr")
    plate, ink = (235, 240, 246), (28, 36, 51)
    if fdr is not None and fdr <= 2.6:
        plate, ink = (214, 245, 227), (10, 106, 67)
    elif fdr is not None and fdr >= 3.6:
        plate, ink = (255, 222, 222), (163, 38, 38)
    draw.rounded_rectangle((cx - half, y0, cx + half, y1), 9, fill=plate)
    draw.rectangle((cx - half, y0, cx + half, y0 + 10), fill=plate)
    ff = _font("text", s(24), 700)
    under = f"{r.get('price', 0):.1f}m | {r.get('owned', 0):.1f}%"
    draw.text((cx, mid), fit(draw, under, ff, cell - 10), font=ff, fill=ink, anchor="mm")


def freehit(p: dict, theme: str = "dark") -> bytes | None:
    """Kanal posti: ekspertlarning Free Hit tarkibi.

    `mode: "pre"` — tur oldidan (jamoa qiymati, tur, bankda; o'yinchi ostida narx
    va egalik, qiyinlik rangida); `"post"` — tur tugagach (to'plangan ochko, tur,
    o'rtacha; o'yinchi ostida ochkosi, kapitanniki ikkilangan). Brend — maydon
    burchaklaridagi ikki oq taxtada; pastda liga kodi va ulashishga ishora.
    """
    if not p or not p.get("players"):
        return None
    done = p.get("mode") == "post"
    xi = [r for r in p["players"] if r["in_xi"]]
    bench = sorted((r for r in p["players"] if not r["in_xi"]), key=lambda r: r.get("pos") != 1)
    lines = [row for row in ([r for r in xi if r["pos"] == pos] for pos in (1, 2, 3, 4)) if row]

    STATS_H = 92
    pitch_h = 30 + len(lines) * FH_LINE
    BENCH_K = 0.78                                 # zaxira kichikroq — e'tibor asosiy tarkibda
    bench_h = (48 + int((FH_SHIRT_H + 84) * BENCH_K) + 22) if bench else 0
    height = 34 + 64 + 18 + STATS_H + 20 + pitch_h + (18 + bench_h if bench else 0) + 84
    t = FH_THEMES.get(theme) or FH_THEMES["dark"]
    img = _canvas(height) if not t["bg"] else _gradient((W, height), *t["bg"]).convert("RGB")
    draw = ImageDraw.Draw(img, "RGBA")

    # --- sarlavha: bir qator (logo maydonning o'zida — tepadagisi kerak emas)
    y = 34
    tag = f"GW{p['gw']}"
    tf = _font("display", 32)
    tw = draw.textlength(tag, font=tf) + 34
    draw.rounded_rectangle((W - PAD - tw, y + 9, W - PAD, y + 55), 23, fill=NEON)
    draw.text((W - PAD - tw / 2, y + 32), tag, font=tf, fill=ON_NEON, anchor="mm")
    hf = _font("display", 50, 800)
    hx = PAD
    for part, colour in (("FPL", t["ink"]), ("UZBEKISTAN", t["accent"]),
                         (" EKSPERTLARI TARKIBI", t["ink"])):
        draw.text((hx, y + 32), part, font=hf, fill=colour, anchor="lm")
        hx += draw.textlength(part, font=hf)
    y += 64 + 18

    # --- ko'rsatkichlar: bitta ixcham qator
    if done:
        stats = [("TO'PLANGAN OCHKO", str(p.get("points", 0))), ("TUR", str(p["gw"])),
                 ("TUR O'RTACHASI", str(p["average"]) if p.get("average") else "—")]
    else:
        stats = [("JAMOA QIYMATI", f"{p.get('value', 0):.1f}m"), ("TUR", str(p["gw"])),
                 ("BANKDA", f"{p.get('bank', 0):.1f}m")]
    draw.rounded_rectangle((PAD, y, W - PAD, y + STATS_H), 22, fill=t["panel"],
                           outline=t["line"], width=2)
    seg = (W - 2 * PAD) / 3
    for i, (label, value) in enumerate(stats):
        sx = PAD + i * seg
        if done and i == 0:
            draw.rounded_rectangle((sx + 6, y + 6, sx + seg - 6, y + STATS_H - 6), 17, fill=NEON)
        elif i:
            draw.line((sx, y + 20, sx, y + STATS_H - 20), fill=t["line"], width=2)
        hero = done and i == 0
        lf, vf = _font("display", 24), _font("display", 50, 800)
        lw, vw = draw.textlength(label, font=lf), draw.textlength(value, font=vf)
        start = sx + (seg - lw - 16 - vw) / 2
        draw.text((start, y + STATS_H / 2 + 2), label, font=lf,
                  fill=ON_NEON if hero else t["muted"], anchor="lm")
        draw.text((start + lw + 16, y + STATS_H / 2), value, font=vf,
                  fill=ON_NEON if hero else t["ink"], anchor="lm")
    y += STATS_H + 20

    # --- maydon
    x0, x1 = PAD, W - PAD
    pitch = Image.new("RGB", (x1 - x0, pitch_h), PITCH_A)
    pd = ImageDraw.Draw(pitch, "RGBA")
    band = pitch_h / 8
    for i in range(1, 8, 2):
        pd.rectangle((0, i * band, x1 - x0, (i + 1) * band), fill=PITCH_B)
    white = (255, 255, 255, 70)
    pw = x1 - x0
    pd.rounded_rectangle((10, 10, pw - 11, pitch_h - 11), 20, outline=white, width=3)
    pd.rectangle((pw / 2 - 150, 10, pw / 2 + 150, 150), outline=white, width=3)
    pd.arc((pw / 2 - 120, pitch_h - 131, pw / 2 + 120, pitch_h + 109), 180, 360, fill=white, width=3)
    _paste_rounded(img, pitch, (x0, y), 28)
    # brend taxtalari — darvozabonning ikki yonida
    board_w, board_h, by = 300, 88, y + 32
    _brand_board(img, draw, (x0 + 30, by, x0 + 30 + board_w, by + board_h))
    _brand_board(img, draw, (x1 - 30 - board_w, by, x1 - 30, by + board_h), mirror=True)

    def place(players: list[dict], yy: int, left: int, right: int, k: float = 1.0) -> None:
        n = len(players)
        cell = min(int(214 * k), (right - left - (n - 1) * 12) // n)
        step = (right - left) / n
        for i, r in enumerate(players):
            _fh_player(img, draw, int(left + step * (i + .5)), yy, r, cell, p.get("_codes"), done, k)

    for i, row in enumerate(lines):
        place(row, y + 24 + i * FH_LINE, x0 + 20, x1 - 20)
    y += pitch_h

    if bench:
        y += 18
        draw.rounded_rectangle((x0, y, x1, y + bench_h), 24, fill=t["panel"], outline=t["line"], width=2)
        draw.text((x0 + 28, y + 30), "ZAXIRA", font=_font("display", 28), fill=t["muted"], anchor="lm")
        place(bench, y + 36, x0 + 150, x1 - 150, BENCH_K)
        y += bench_h

    # --- pastki qator: kanal, liga kodi (kichik, lekin ko'rinadigan) va ulashishga ishora
    cy = y + 40
    ff = _font("display", 30)
    draw.text((PAD, cy), "t.me/FPLUzbekistan", font=ff, fill=t["accent"], anchor="lm")
    code = str(p.get("league_code") or "")
    if code:
        fx = PAD + draw.textlength("t.me/FPLUzbekistan", font=ff) + 22
        draw.text((fx, cy), "·  Liga kodi:", font=ff, fill=t["muted"], anchor="lm")
        draw.text((fx + draw.textlength("·  Liga kodi: ", font=ff), cy), code, font=ff,
                  fill=t["ink"], anchor="lm")
    _share_hint(draw, W - PAD, cy, t["ink2"])
    return _png(img)
