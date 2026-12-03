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

from . import render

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


def _header(img: Image.Image, draw: ImageDraw.ImageDraw, section: str, tag: str) -> int:
    """Logo + brend chapda, bo'lim nomi va tur o'ngda. Pastki chegarani qaytaradi."""
    y = 38
    x = PAD
    if LOGO.is_file():
        logo = Image.open(LOGO).convert("RGBA")
        logo.thumbnail((84, 84), Image.LANCZOS)
        img.paste(logo, (x, y + (84 - logo.height) // 2), logo)
        x += logo.width + 16
    brand = _font("display", 50, 800)
    draw.text((x, y + 42), "FPL", font=brand, fill=INK, anchor="lm")
    draw.text((x + draw.textlength("FPL", font=brand), y + 42), "UZBEKISTAN",
              font=brand, fill=NEON, anchor="lm")

    right = W - PAD
    if tag:
        f = _font("display", 30)
        tw = draw.textlength(tag, font=f) + 30
        draw.rounded_rectangle((right - tw, y + 21, right, y + 63), 21, fill=NEON)
        draw.text((right - tw / 2, y + 41), tag, font=f, fill=ON_NEON, anchor="mm")
        right -= tw + 16
    draw.text((right, y + 42), section, font=_font("display", 34), fill=MUTED, anchor="rm")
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
    draw.text((x0 + 22, y0 + 36), label, font=_font("display", 25), fill=label_fill, anchor="lm")
    if value == "—":                               # ma'lumot yo'q — ko'zga tashlanmasin
        draw.text((x0 + 22, y1 - 54), "yo'q", font=_font("display", 44), anchor="lm",
                  fill=label_fill)
        return
    draw.text((x0 + 22, y1 - 54), value, font=_font("display", 76, 800), fill=colour, anchor="lm")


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

    y = _header(img, draw, "RAQIBLAR", f"GW{p['event']}" if p.get("event") else "")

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


def _player(img: Image.Image, draw: ImageDraw.ImageDraw, cx: int, y: int, r: dict,
            cell: int, captain: str = "") -> None:
    """Maydondagi o'yinchi: futbolka (raqami — kutilayotgan ochko), ism, raqib.

    `captain` — TAVSIYA etilgan kapitan nomi (jami ochko shunga hisoblangan).
    FPL dagi amaldagi kapitan (`is_captain`) ataylab ko'rsatilmaydi: u o'tgan
    deadline tanlovi va yuqoridagi raqamga to'g'ri kelmaydi.
    """
    shirt = _shirt(POS_COLOUR.get(r.get("pos_short"), MUTED))
    img.paste(shirt, (cx - shirt.width // 2, y), shirt)
    draw.text((cx, y + 54), render.ev0(r.get("ev")), font=_font("display", 46, 800),
              fill=(255, 255, 255), anchor="mm", stroke_width=2, stroke_fill=(0, 0, 0, 90))
    if captain and r.get("name") == captain:
        _badge(draw, cx + 44, y + 10, "C", NEON, ON_NEON)
    if r.get("status") not in (None, "a"):
        _badge(draw, cx - 44, y + 10, "!", AMBER, (32, 22, 0))

    half = cell // 2
    top = y + shirt.height + 4
    name = clean(r.get("name"))
    nf = name_font(name, 28, 700)
    draw.rounded_rectangle((cx - half, top, cx + half, top + 38), 8, fill=NAVY)
    draw.rectangle((cx - half, top + 20, cx + half, top + 38), fill=NAVY)
    draw.text((cx, top + 19), fit(draw, name.upper() if nf.path.endswith("Bold.ttf") else name,
                                  nf, cell - 12), font=nf, fill=INK, anchor="mm")
    fx = r.get("fixture") or {}
    fdr = fx.get("eff_fdr")
    plate, ink = (235, 240, 246), (28, 36, 51)
    if fdr is not None and fdr <= 2.6:
        plate, ink = (214, 245, 227), (10, 106, 67)
    elif fdr is not None and fdr >= 3.6:
        plate, ink = (255, 222, 222), (163, 38, 38)
    draw.rounded_rectangle((cx - half, top + 38, cx + half, top + 68), 8, fill=plate)
    draw.rectangle((cx - half, top + 38, cx + half, top + 48), fill=plate)
    ff = _font("text", 21, 700)
    draw.text((cx, top + 53), fit(draw, clean(fx.get("opponent") or "o'yin yo'q"), ff, cell - 10),
              font=ff, fill=ink, anchor="mm")


def _row(img, draw, players: list[dict], y: int, x0: int, x1: int, captain: str = "") -> None:
    """Qatordagi o'yinchilarni teng oraliqda joylaydi."""
    n = len(players)
    if not n:
        return
    cell = min(170, (x1 - x0 - (n - 1) * 14) // n)
    step = (x1 - x0) / n
    for i, r in enumerate(players):
        _player(img, draw, int(x0 + step * (i + .5)), y, r, cell, captain)


def squad(p: dict) -> bytes | None:
    """«Jamoam» kartasi: maydonda tavsiya etilgan 11 lik, pastda zaxira."""
    if not p or p.get("error"):
        return None
    xi = [r for r in p["players"] if r["in_xi"]]
    bench = [r for r in p["players"] if not r["in_xi"]]
    lines = [[r for r in xi if r["pos"] == pos] for pos in (1, 2, 3, 4)]
    lines = [row for row in lines if row]

    LINE_H = 196
    pitch_h = 34 + len(lines) * LINE_H + 10
    bench_h = 62 + 176
    height = 142 + 24 + 168 + 24 + pitch_h + 20 + bench_h + 70
    img = _canvas(height)
    draw = ImageDraw.Draw(img, "RGBA")

    y = _header(img, draw, "JAMOAM", f"GW{p['event']}" if p.get("event") else "") + 24

    ft = "∞" if p.get("unlimited_transfers") else str(p.get("free_transfers", "?"))
    if not p.get("authenticated") and not p.get("unlimited_transfers"):
        ft += "?"                                   # loginsiz — taxminiy
    tiles = [
        ("KUTILAYOTGAN OCHKO", render.ev0(p.get("xi_ev_captain") or p.get("xi_ev"))),
        ("SXEMA", str(p.get("formation") or "—")),
        ("BANK", f"{p.get('bank', 0):.1f}m"),
        ("TEKIN TRANSFER", ft),
    ]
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
        _row(img, draw, row, y + 34 + i * LINE_H, x0 + 26, x1 - 26, p.get("captain") or "")
    y += pitch_h + 20

    # --- zaxira skameykasi
    draw.rounded_rectangle((x0, y, x1, y + bench_h), 24, fill=PANEL, outline=LINE, width=2)
    draw.text((x0 + 28, y + 34), "ZAXIRA", font=_font("display", 28), fill=MUTED, anchor="lm")
    total = f"butun tarkib {render.ev0(p.get('squad_ev'))}"
    draw.text((x1 - 28, y + 34), total, font=_font("text", 23, 500), fill=MUTED, anchor="rm")
    _row(img, draw, bench, y + 62, x0 + 110, x1 - 110)
    y += bench_h

    note = "Raqam — kutilayotgan ochko"
    if not p.get("authenticated"):
        note += " · tarkib oxirgi deadline holatida"
    _footer(draw, y + 38, note)
    return _png(img)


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
    draw.text((x0 + 36, cy), left, font=lab, fill=NEON if lead_a else INK_2, anchor="lm")
    draw.text((x1 - 36, cy), right, font=lab, fill=NEON if lead_b else INK_2, anchor="rm")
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
    y = _header(img, draw, "H2H", f"GW{up['gw']}" if up.get("gw") else "")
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
    y = _header(img, draw, "H2H", f"GW{gw}") + 24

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
