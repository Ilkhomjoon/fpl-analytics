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
