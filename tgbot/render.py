"""Web bo'limlari javobini (payload) Telegram matniga aylantiradi.

Hisob-kitob bu yerda YO'Q: har funksiya `web/*view.py` qaytargan lug'atni oladi
va matn qaytaradi. Shunday qilib bot va sahifa **bir xil raqamni** ko'rsatadi —
ikkita joyda ikki xil hisob yuritilmaydi.

Telegram HTML ning kichik to'plami ishlatiladi: <b>, <i>, <code>. Foydalanuvchi
yoki FPL dan kelgan har qanday matn `esc()` dan o'tadi.

Kutilayotgan ochko yaxlit ko'rsatiladi (sahifadagi kabi); foyda va farqlar —
bitta kasr bilan, chunki ular kichik sonlar va ishorasi muhim.
"""

from __future__ import annotations

import html

LIMIT = 3900                      # Telegram xabari 4096 belgi; zaxira bilan
POS = {1: "DRV", 2: "HIM", 3: "YAR", 4: "HUJ"}
CHIP_SHORT = {"bboost": "BB", "3xc": "TC", "freehit": "FH", "wildcard": "WC"}


def esc(value) -> str:
    return html.escape(str(value if value is not None else ""), quote=False)


def ev0(value) -> str:
    """Kutilayotgan ochko — bir kasr bilan (4.6); yaxlit raqam o'yinchilarni ajratmasdi."""
    return f"{value or 0:.1f}"


def signed(value, digits: int = 1) -> str:
    value = value or 0
    return f"{value:+.{digits}f}"


def big(value) -> str:
    return f"{value:,}".replace(",", " ") if value else "—"


def clip(text: str, limit: int = LIMIT) -> str:
    """Juda uzun matnni satr chegarasida kesadi (HTML tegini yarmida qoldirmasdan)."""
    if len(text) <= limit:
        return text
    return text[:limit].rsplit("\n", 1)[0] + "\n\n<i>…davomi sahifada</i>"


def error(payload: dict, title: str) -> str | None:
    """Bo'lim xato qaytargan bo'lsa — foydalanuvchiga tushunarli matn."""
    if not payload or not payload.get("error"):
        return None
    hint = f"\n{esc(payload['hint'])}" if payload.get("hint") else ""
    return f"<b>{esc(title)}</b>\n\n{esc(payload['error'])}{hint}"


# ------------------------------------------------------------------ jamoam
def squad(p: dict) -> str:
    if (bad := error(p, "Jamoam")):
        return bad
    xi = [r for r in p["players"] if r["in_xi"]]
    bench = [r for r in p["players"] if not r["in_xi"]]
    ft = "∞" if p.get("unlimited_transfers") else str(p.get("free_transfers", "?"))
    lines = [
        f"<b>Jamoam · GW{p['event']}</b>",
        f"Kutilayotgan ochko: <b>{ev0(p.get('xi_ev_captain') or p['xi_ev'])}</b>"
        f" (kapitan {esc(p.get('captain'))})",
        f"Sxema {esc(p['formation'])} · butun tarkib {ev0(p.get('squad_ev'))}"
        f" · bank {p['bank']:.1f}m · transfer {ft}",
        "",
        "<b>Tavsiya etilgan 11 lik</b>",
    ]
    for r in xi:
        mark = " ©" if r["name"] == p.get("captain") else ""
        flag = " ⚠️" if r.get("status") not in (None, "a") else ""
        fixture = (r.get("fixture") or {}).get("opponent", "—")
        six = (r.get("outlook") or {}).get("p6")
        odds = f" · 6+ {six}%" if six is not None else ""
        lines.append(f"{POS.get(r['pos'], '?')} <b>{esc(r['name'])}</b>{mark}{flag} — "
                     f"{ev0(r['ev'])} · {esc(fixture)}{odds}")
    lines += ["", "<b>Zaxira</b>"]
    for r in bench:
        reason = f" — <i>{esc(r['reason'])}</i>" if r.get("reason") else ""
        lines.append(f"{POS.get(r['pos'], '?')} {esc(r['name'])} — {ev0(r['ev'])}{reason}")
    if not p.get("authenticated"):
        lines += ["", "<i>Tarkib oxirgi deadline holatida; transferlar soni taxminiy.</i>"]
    return clip("\n".join(lines))


# ------------------------------------------------------------------ o'rnim
def rank(p: dict) -> str:
    if (bad := error(p, "O'rnim")):
        return bad
    pr, risk = p["projection"], p["risk"]
    change = pr["rank_change"]
    if not pr.get("density"):
        move = "hisoblab bo'lmadi"
    elif abs(change) < 500:
        move = "o'zgarishsiz"
    else:
        move = f"{'↑' if change > 0 else '↓'} {big(abs(change))} (taxminan {big(pr['rank_after'])})"
    lines = [
        f"<b>O'rnim · GW{p['event']}</b>",
        f"Umumiy o'rin: <b>{big(p['rank'])}</b> (yuqori {p['percentile']}%)"
        f" · {p.get('points') or '—'} ochko",
        f"Oraliq: {esc(p['band']['label'])} · {p['band']['size']} ta jamoa namunasi",
        f"Raqiblarga nisbatan: <b>{signed(pr['edge'])}</b> ochko"
        f" (siz {ev0(pr['mine'])}, ular {ev0(pr['field'])})",
        f"Turdan keyin o'rin: {move}",
    ]
    if p.get("climb"):
        lines.append(f"Top {big(p['climb']['rank'])} gacha: {p['climb']['points']} ochko"
                     f" (turiga +{p['climb']['per_event']})")
    lines += ["", f"<b>Rejim: {esc(risk['name'])}.</b> {esc(risk['text'])}",
              f"<i>{esc(risk['stage'])}</i>", "", "<b>Xavf</b> — raqiblarda bor, sizda yo'q"]
    for t in p["threats"][:6]:
        lines.append(f"• <b>{esc(t['name'])}</b> — raqiblarda {t['eo']}%, {signed(t['swing'])}")
        how = t.get("how")
        if how and how.get("short"):
            lines.append(f"   ↳ pul yetmaydi: yana {how['short']:.1f}m")
        elif how:
            verdict = "" if how["worth_it"] else " — olmagan ma'qul"
            lines.append(f"   ↳ {esc(how['out'])} o'rniga: {signed(how['gain'])}"
                         f" ({p.get('horizon', 5)} tur){verdict}")
    if not p["threats"]:
        lines.append("• yo'q — raqiblardagi asosiy o'yinchilar sizda bor")
    lines += ["", "<b>Imkoniyat</b> — sizda bor, raqiblarda kam"]
    for c in p["chances"][:6]:
        lines.append(f"• <b>{esc(c['name'])}</b> — raqiblarda {c['eo']}%, {signed(c['swing'])}")
    cap = p["captain"]
    if cap.get("pick"):
        lines += ["", f"<b>Kapitan: {esc(cap['pick']['name'])}</b> — {esc(cap['why'])}"]
    used = [c for c in p["chips"] if not c["mine_used"]]
    lines += ["", "<b>Chiplar</b> (raqiblarning nechtasi ishlatgan)"]
    for c in p["chips"]:
        mine = "ishlatgansiz" if c["mine_used"] else "sizda bor"
        lines.append(f"• {esc(c['name'])}: {mine} · raqiblar {c['field_used']}%")
    if not used:
        lines.append("<i>Bu yarim yillik chiplaringiz tugagan.</i>")
    lines += ["", "<i>Raqiblar tarkibi o'tgan deadline holatida. O'rin prognozi — o'rtacha "
              "kutilma: bitta turda tasodif ±15–20 ochko.</i>"]
    return clip("\n".join(lines))


# ----------------------------------------------------------------- kapitan
def captain(p: dict) -> str:
    if (bad := error(p, "Kapitan")):
        return bad
    lines = [f"<b>Kapitan · GW{p['event']}</b>",
             f"Strategiya: <b>{esc(p['strategy_name'])}</b> — {esc(p['reason'])}", ""]
    safe, bold = p.get("safe"), p.get("bold")
    if safe and bold and safe["element"] == bold["element"]:
        lines.append(f"Ikkala yondashuvda ham: <b>{esc(safe['name'])}</b>")
    else:
        if safe:
            lines.append(f"Xavfsiz tanlov: <b>{esc(safe['name'])}</b>")
        if bold:
            lines.append(f"Tavakkal tanlov: <b>{esc(bold['name'])}</b>")
    lines += ["", "<b>Variantlar</b> (EV · 10+ ehtimoli · raqiblarda o'tgan turda)"]
    for o in p["options"]:
        lines.append(f"• <b>{esc(o['name'])}</b> {esc(o['opponent'])} — {ev0(o['ev'])} · "
                     f"{o['p10']:.0f}% · {o['eo']:.0f}%\n   <i>{esc(o['verdict'])}</i>")
    if p.get("field_sample"):
        lines += ["", f"<i>Raqiblar — o'rningiz oralig'idagi ({esc(p.get('field_label'))}) "
                  f"{p['field_sample']} ta jamoa, o'tgan tur"
                  f"{' (GW%s)' % p['field_event'] if p.get('field_event') else ''} tanlovi. "
                  f"Bu turniki deadline'gacha yopiq.</i>"]
    return clip("\n".join(lines))


# ------------------------------------------------------------- transferlar
def _names(players: list[dict], selling: bool) -> str:
    return " + ".join(
        f"{esc(x['name'])} ({(x['selling'] if selling else x['price']):.1f})" for x in players)


def transfers(p: dict) -> str:
    if (bad := error(p, "Transferlar")):
        return bad
    ft = "∞" if p.get("unlimited_transfers") else str(p.get("free_transfers", "?"))
    lines = [f"<b>Transferlar · GW{p['event']}</b>",
             f"Tekin transfer {ft} · bank {p['bank']:.1f}m · hit −{p['hit_cost']}", ""]
    if p.get("recommendation") == "hold":
        lines += ["<b>Hozircha ushlab turing.</b> Hech bir variant hit va xavfni oqlamayapti.", ""]
    lines.append(f"<b>Takliflar</b> (foyda — {p['horizon']} tur bo'yicha, hit ayirilgan)")
    for m in p["moves"][:6]:
        tag = (m.get("rank") or {}).get("label")
        extra = f" · <i>{esc(tag)}</i>" if tag else ""
        hit = f" (−{m['hit']} hit)" if m.get("hit") else ""
        lines.append(f"• <b>{signed(m['gain'])}</b>{hit} — {_names(m['out'], True)} → "
                     f"{_names(m['in'], False)}{extra}")
    if not p["moves"]:
        lines.append("• byudjetga sig'adigan yaxshiroq variant topilmadi")
    if p.get("weak"):
        lines += ["", "<b>Zaif bo'g'inlar</b>"]
        for w in p["weak"][:4]:
            lines.append(f"• {esc(w['name'])} — <i>{esc(w['reason'])}</i>")
    if not p.get("authenticated"):
        lines += ["", "<i>Sotish narxlari va transferlar soni taxminiy (loginsiz).</i>"]
    return clip("\n".join(lines))


# ----------------------------------------------------------------- chiplar
def chips(p: dict) -> str:
    if (bad := error(p, "Chiplar")):
        return bad
    lines = [f"<b>Chiplar · GW{p['event']}</b>"]
    special = [f"GW{d['event']} — ikki o'yin: {esc(', '.join(d['teams']))}" for d in p["doubles"]]
    special += [f"GW{b['event']} — o'yin yo'q: {esc(', '.join(b['teams']))}" for b in p["blanks"]]
    lines.append("; ".join(special) if special
                 else f"Yaqin {len(p['events'])} turda ikki o'yinli yoki bo'sh tur yo'q.")
    lines.append("")
    for c in p["chips"]:
        if not c["available"]:
            lines.append(f"• <b>{esc(c['name'])}</b> — ishlatilgan")
            continue
        values = " ".join(f"GW{e['event']}:{e['value']:+.0f}" for e in c["by_event"])
        lines.append(f"• <b>{esc(c['name'])}</b> — {esc(c['verdict'])}\n   <code>{values}</code>")
    if all(not c["available"] for c in p["chips"]):
        lines += ["", f"<i>Bu yarim yillik chiplaringiz tugagan. Yangilari "
                  f"GW{p['refresh_event']} da beriladi.</i>"]
    else:
        lines += ["", f"<i>Raqam — chipni o'sha turda ishlatsangiz qo'shiladigan taxminiy ochko. "
                  f"Chegara +{p['threshold']:.0f}.</i>"]
    return clip("\n".join(lines))


# ---------------------------------------------------------------- raqiblar
def rivals(p: dict) -> str:
    if (bad := error(p, "Raqiblar")):
        return bad
    me = p["me"]
    lines = [f"<b>Raqiblar · {esc(p['league']['name'])}</b>"]
    if me.get("in_league"):
        gap = p.get("leader_gap")
        lines.append(f"O'rningiz: <b>{big(me['rank'])}</b> · {me['total']} ochko"
                     + (f" · yetakchidan {gap} ochko ortda" if gap and gap > 0 else ""))
        lines.append(f"Kelgusi turda kutilmoqda: {ev0(me.get('projected'))}")
    else:
        lines.append("<i>Bu ligada jamoangiz topilmadi.</i>")
    lines += ["", "<b>Xavf</b> — raqiblarda ko'p, sizda yo'q"]
    for t in p["threats"][:5]:
        lines.append(f"• {esc(t['name'])} — {t['eo']:.0f}% · EV {ev0(t['ev'])}")
    lines += ["", "<b>Imkoniyat</b> — sizda bor, raqiblarda kam"]
    for d in p["differentials"][:5]:
        lines.append(f"• {esc(d['name'])} — {d['eo']:.0f}% · EV {ev0(d['ev'])}")
    lines += ["", "<b>Jadval</b> (ochko · sizdan farq · kelgusi turda)"]
    last = 0
    for m in duel_candidates(p, limit=12, include_me=True):
        if last and m["rank"] and m["rank"] - last > 1:
            lines.append("  …")
        last = m["rank"] or last
        gap = "" if m["is_me"] or m.get("gap") is None else f" · {m['gap']:+d}"
        chip = f" [{CHIP_SHORT.get(m['chip'], m['chip'])}]" if m.get("chip") else ""
        name = f"<b>{esc(m['name'])}</b> ← siz" if m["is_me"] else esc(m["name"])
        lines.append(f"{m['rank'] or '—'}. {name}{chip} — {m['total']}{gap}"
                     f" · {ev0(m['projected'])}")
    lines += ["", "<i>Raqibni tanlang — u bilan yakkama-yakka tahlil. Tarkiblar o'tgan "
              "deadline holatida.</i>"]
    return clip("\n".join(lines))


def squad_caption(p: dict) -> str:
    """«Jamoam» kartasi ostidagi izoh: zaxiradagilar nega zaxirada (rasmda bu yo'q)."""
    if not p or p.get("error"):
        return ""
    lines = [f"<b>Jamoam · GW{p['event']}</b>",
             f"Kutilayotgan ochko: <b>{ev0(p.get('xi_ev_captain') or p['xi_ev'])}</b>"
             f" · kapitan <b>{esc(p.get('captain'))}</b>"]
    reasons = [f"{esc(r['name'])} — {esc(r['reason'])}"
               for r in p["players"] if not r["in_xi"] and r.get("reason")]
    extra = "<i>Zaxira: " + "; ".join(reasons) + "</i>"
    if reasons and len(extra) < 800:               # izoh chegarasi 1024 — tegni yarmida kesmaymiz
        lines.append(extra)
    return "\n".join(lines)


def h2h_caption(p: dict) -> str:
    if not p or p.get("error"):
        return ""
    return ("<b>H2H — model ekspertlarga qarshi</b>\n"
            "<i>Tur tugmasini bosing — o'sha turning ikkala tarkibi.</i>")


def rank_caption(p: dict) -> str:
    """«O'rnim» kartasi ostida: rejim izohi va kapitan tavsiyasi (rasmda sig'maydigan matn)."""
    if not p or p.get("error"):
        return ""
    risk = p["risk"]
    lines = [f"<b>O'rnim · GW{p['event']}</b>",
             f"Rejim: <b>{esc(risk['name'])}</b>. <i>{esc((risk.get('stage') or '')[:500])}</i>"]
    cap = p.get("captain") or {}
    if cap.get("pick"):
        lines.append(f"Kapitan: <b>{esc(cap['pick']['name'])}</b> — {esc((cap.get('why') or '')[:200])}")
    return "\n".join(lines)


def transfers_caption(p: dict) -> str:
    if not p or p.get("error"):
        return ""
    lines = [f"<b>Transferlar · GW{p['event']}</b>"]
    if p.get("recommendation") == "hold":
        lines.append("<b>Hozircha ushlab turing</b> — hech bir variant hit va xavfni oqlamayapti.")
    elif p.get("moves"):
        best = p["moves"][0]
        lines.append(f"Eng yaxshi variant: <b>{signed(best['gain'])}</b> ochko"
                     f" ({p['horizon']} tur bo'yicha).")
    return "\n".join(lines)


def goal_line(goal: dict | None) -> str:
    """O'rin bo'yicha maqsad — bitta jumla (matn ko'rinishi va rasm izohi uchun)."""
    if not goal:
        return "O'rin bo'yicha maqsad hozircha hisoblanmadi."
    gap = goal.get("gap") or 0
    name = f"<b>{esc(goal['label'])}</b>"
    if goal.get("reached"):
        return f"Maqsad {name}: ichidasiz, zaxira {max(-gap, 0)} ochko."
    if gap <= 0:
        return f"Maqsad {name}: ochko bo'yicha yetib oldingiz — o'rin keyingi yangilanishda o'zgaradi."
    per = goal.get("per_event")
    tail = (f" Qolgan {goal['remaining']} turda turiga o'rtacha <b>+{per:.1f}</b> ochko ko'proq kerak."
            if per else "")
    return f"Maqsad {name}: <b>{gap}</b> ochko ortdasiz (u yerda {goal['points']} ochko).{tail}"


def pace_caption(p: dict) -> str:
    if not p or p.get("error"):
        return ""
    lines = ["<b>Maqsad</b>", goal_line(p.get("goal"))]
    if (p.get("goal") or {}).get("options"):
        lines.append("<i>Boshqa maqsad tanlash — pastdagi tugmalar.</i>")
    return "\n".join(lines)


def simple_caption(p: dict, title: str) -> str:
    if not p or p.get("error"):
        return ""
    return f"<b>{esc(title)} · GW{p['event']}</b>"


def captain_caption(p: dict) -> str:
    if not p or p.get("error"):
        return ""
    # Matn tegdan tashqarida kesiladi (izoh chegarasi 1024) — teg yarmida qolmaydi
    return (f"<b>Kapitan · GW{p['event']}</b>\n"
            f"Strategiya: <b>{esc(p['strategy_name'])}</b> — {esc(p['reason'][:700])}"
            + ("\n<i>«Raqiblarda» — o'tgan tur"
               f"{' (GW%s)' % p['field_event'] if p.get('field_event') else ''} kapitanlari; "
               "bu turniki deadline'gacha yopiq.</i>" if p.get("field_sample") else ""))


def duel_caption(p: dict) -> str:
    if not p or p.get("error"):
        return ""
    return f"<b>Siz va {esc(p['rival']['name'])}</b>\n{esc(p['verdict'][:800])}"


def draft_caption(p: dict) -> str:
    if not p or p.get("error"):
        return ""
    return (f"<b>Noldan tuzilgan jamoa · GW{p['event']}</b>\n"
            f"Kutilayotgan ochko: <b>{ev0(p['expected_points'])}</b>"
            f" · kapitan <b>{esc(p['captain'])}</b>")


def rivals_caption(p: dict) -> str:
    """Rasm (karta) ostidagi qisqa izoh — tafsilot rasmning o'zida."""
    if not p or p.get("error"):
        return ""
    return (f"<b>Raqiblar · {esc(p['league']['name'])}</b>\n"
            "<i>Raqibni tanlang — u bilan yakkama-yakka tahlil.</i>")


def duel_candidates(p: dict, limit: int = 8, include_me: bool = False) -> list[dict]:
    """Yakkama-yakka uchun ko'rsatiladigan raqiblar: yetakchilar va o'rningiz atrofidagilar."""
    rows = p.get("managers", [])
    mine = next((i for i, m in enumerate(rows) if m["is_me"]), None)
    keep: list[int] = list(range(min(3, len(rows))))
    if mine is not None:
        half = max(2, (limit - 3) // 2)
        keep += list(range(max(0, mine - half), min(len(rows), mine + half + 1)))
    else:
        keep += list(range(3, min(len(rows), limit)))
    out = [rows[i] for i in sorted(set(keep))]
    return out if include_me else [m for m in out if not m["is_me"]][:limit]


def duel(p: dict) -> str:
    if (bad := error(p, "Yakkama-yakka")):
        return bad

    def pct(value) -> str:
        if value is None:
            return "—"
        return "&lt;1%" if value <= 0 else ("&gt;99%" if value >= 100 else f"{value}%")

    def share(value) -> str:
        return "kapitan" if value >= 2 else ("11 likda" if value >= 1 else "zaxirada")

    gap = p.get("gap")
    gap_text = "—" if gap is None else (f"{gap} ochko ortdasiz" if gap > 0
                                        else (f"{-gap} ochko oldindasiz" if gap < 0 else "teng"))
    lines = [
        f"<b>Siz va {esc(p['rival']['name'])}</b>",
        f"{p['me'].get('total', '—')} : {p['rival'].get('total', '—')} — {gap_text}"
        f" · {p['shared']}/15 umumiy",
        "",
        esc(p["verdict"]),
        "",
        f"GW{p['event']} da kutilma: <b>{signed(p['edge_next'])}</b>"
        f" (yutish ehtimoli {pct(p.get('win_next'))})",
        f"Turiga o'rtacha: {signed(p['edge_avg'])}",
        f"{p['ahead']['horizon_events']} turdan keyin oldinda: {pct(p['ahead'].get('horizon'))}"
        f" · mavsum oxirida: {pct(p['ahead'].get('season'))}",
        "",
        "<code>" + "  ".join(f"GW{e['event']}:{e['edge']:+.0f}" for e in p["per_event"]) + "</code>",
        "",
        "<b>Faqat sizda</b>",
    ]
    lines += [f"• {esc(r['name'])} — {share(r['share'])}, {ev0(r['ev_horizon'])}"
              for r in p["only_mine"][:7]] or ["• yo'q"]
    lines += ["", "<b>Faqat unda</b>"]
    lines += [f"• {esc(r['name'])} — {share(r['share'])}, {ev0(r['ev_horizon'])}"
              for r in p["only_his"][:7]] or ["• yo'q"]
    chase = p["plan"]["mode"] == "chase"
    first, second = (("differ", "Farq yaratish (unda yo'q)"), ("cover", "Farqni yopish (undagilar)"))
    if not chase:
        first, second = second, first
    for key, title in (first, second):
        lines += ["", f"<b>{title}</b>" + (" — sizga mos" if (key, title) == first else "")]
        moves = p["plan"][key]
        lines += [f"• {esc(m['out'])} → {esc(m['in'])}: {signed(m['gain'])}" for m in moves] \
            or ["• foydali variant topilmadi"]
    lines += ["", "<i>Ehtimollar taxminiy: raqib tarkibini o'zgartirmaydi deb olingan.</i>"]
    return clip("\n".join(lines))


# ------------------------------------------------------------ jamoa tuzish
def draft(p: dict) -> str:
    if (bad := error(p, "Jamoa tuzish")):
        return bad
    xi = [r for r in p["players"] if r["in_xi"]]
    bench = [r for r in p["players"] if not r["in_xi"]]
    lines = [
        f"<b>Noldan tuzilgan jamoa · GW{p['event']}</b>",
        f"Kutilayotgan ochko: <b>{ev0(p['expected_points'])}</b> (kapitan {esc(p['captain'])})",
        f"Sxema {esc(p['formation'])} · sarflandi {p['cost']:.1f}m · qoldi {p['bank']:.1f}m",
        "",
    ]
    for pos in (1, 2, 3, 4):
        row = [f"{esc(r['name'])}{' ©' if r.get('is_captain') else ''} ({ev0(r['ev'])})"
               for r in xi if r["pos"] == pos]
        lines.append(f"<b>{POS[pos]}</b> " + ", ".join(row))
    lines.append("<b>Zaxira</b> " + ", ".join(esc(r["name"]) for r in bench))
    lines += ["", "<i>Mavjud tarkibingizdan mustaqil — wildcard yoki Free Hit uchun. "
              "100m, 2/5/5/3, bitta klubdan ko'pi 3 ta.</i>"]
    return clip("\n".join(lines))


# --------------------------------------------------------------------- H2H
def h2h(p: dict) -> str:
    if (bad := error(p, "H2H")):
        return bad
    t = p["totals"]
    lines = ["<b>H2H — model ekspertlarga qarshi</b>"]
    if t["live_n"]:
        lines.append(f"Jonli hisob: <b>{t['live_model']} : {t['live_experts']}</b>"
                     f" ({t['live_n']} tur)")
    else:
        lines.append("Jonli hisob hali boshlanmagan.")
    if t["n"]:
        lines.append(f"Orqaga qarab bilan birga: {t['model']} : {t['experts']}"
                     f" · model yutgan turlar {t['wins']}/{t['n']}")
    up = p.get("upcoming")
    if up:
        for side, title in (("model", "Model"), ("experts", "Ekspertlar")):
            data = up.get(side)
            lines += ["", f"<b>{title} · GW{up['gw']}</b>"]
            if not data:
                lines.append("tarkib hali kiritilmagan")
                continue
            for pos in (1, 2, 3, 4):
                row = [f"{esc(x['name'])}{' ©' if x['captain'] else ''}"
                       for x in data["players"] if x["pos"] == pos]
                if row:
                    lines.append(f"{POS[pos]}: " + ", ".join(row))
            if data.get("expected"):
                lines.append(f"kutilmoqda {ev0(data['expected'])}")
    done = [r for r in p["rows"] if r["finished"] and r.get("diff") is not None]
    if done:
        lines += ["", "<b>Turlar</b> (model : ekspertlar)"]
        for r in reversed(done[-10:]):
            tag = "" if r["live"] else " <i>orqaga qarab</i>"
            lines.append(f"GW{r['gw']}: {r['model']['points']} : {r['experts']['points']}"
                         f" ({r['diff']:+d}){tag}")
    lines += ["", f"<i>Qoida: {esc(p['rule'])}. Xulosa uchun kamida 8 jonli tur kerak.</i>"]
    return clip("\n".join(lines))


def h2h_rounds(p: dict, limit: int = 12) -> list[int]:
    """Tarkibi saqlangan turlar — eng yangisi birinchi (tugmalar uchun)."""
    rounds = [r["gw"] for r in p.get("rows", []) if r.get("model") or r.get("experts")]
    return sorted(rounds, reverse=True)[:limit]


def h2h_round(p: dict, gw: int) -> str:
    """Bitta turning ikkala tarkibi — har o'yinchining ochkosi (yoki kutilmasi) bilan."""
    if (bad := error(p, "H2H")):
        return bad
    row = next((r for r in p.get("rows", []) if r["gw"] == gw), None)
    if not row:
        return f"<b>H2H · GW{gw}</b>\n\nBu tur uchun saqlangan tarkib yo'q."
    kind = "jonli" if row["live"] else "orqaga qarab"
    lines = [f"<b>H2H · GW{gw}</b> <i>({kind})</i>"]
    if row.get("diff") is not None:
        diff = row["diff"]
        verdict = "model yutdi" if diff > 0 else ("ekspertlar yutdi" if diff < 0 else "durang")
        lines.append(f"Model <b>{row['model']['points']}</b> : "
                     f"<b>{row['experts']['points']}</b> ekspertlar — {verdict}")
    elif not row["finished"]:
        lines.append("Tur hali o'ynalmagan — raqamlar kutilayotgan ochko.")
    for side, title in (("model", "Model"), ("experts", "Ekspertlar")):
        data = row.get(side)
        lines += ["", f"<b>{title}</b>"]
        if not data:
            lines.append("tarkib kiritilmagan")
            continue
        for pos in (1, 2, 3, 4):
            names = []
            for x in data["players"]:
                if x["pos"] != pos:
                    continue
                value = x.get("points")
                if value is None and x.get("ev") is not None:
                    value = ev0(x["ev"])
                mark = " ©" if x["captain"] else ""
                names.append(f"{esc(x['name'])}{mark}" + (f" {value}" if value is not None else ""))
            if names:
                lines.append(f"{POS[pos]}: " + ", ".join(names))
        total = (f"jami <b>{data['points']}</b>" if data.get("points") is not None else "")
        expected = (f"kutilgan {ev0(data['expected'])}" if data.get("expected") else "")
        if total or expected:
            lines.append(" · ".join(x for x in (total, expected) if x))
    if row.get("model_rank"):
        lines += ["", f"<i>O'nta ekspertning yakka tarkiblari orasida model "
                  f"{row['model_rank']}/{row['field']}-o'rinda.</i>"]
    return clip("\n".join(lines))


# ------------------------------------------------------------------ sur'at
def pace(p: dict) -> str:
    """O'rin bo'yicha maqsad + jamoa ko'rsatkichlari. Ochko maqsadi (2810) — faqat
    loyiha egasining jamoasida (`personal`): boshqalarga u ma'nosiz."""
    if (bad := error(p, "Maqsad")):
        return bad
    lines = [
        f"<b>Maqsad</b> · GW{p['played']}/{p['total_events']}",
        goal_line(p.get("goal")),
        "",
        f"Yig'indi: <b>{p['points']}</b> ochko"
        + (f" · umumiy o'rin {big(p['rank'])}" if p.get("rank") else ""),
        f"Turiga o'rtacha: {p['average']:.1f}",
    ]
    if p.get("personal"):
        lines += [
            "",
            f"<b>Shaxsiy maqsad · {p['target']} ochko</b>",
            f"Holat: <b>{esc(p['grade'])}</b> — rejadan {signed(round(p['delta']), 0)} ochko"
            f" (norma {p['per_event_needed']:.1f}/tur)",
        ]
        if p.get("needed_per_event") is not None:
            lines.append(f"Qolgan {p['remaining_events']} turda kerak: {p['needed_per_event']:.1f}")
        lines.append(f"Shu sur'atda yakun: {round(p['projected'])}")
    lines += [
        "",
        f"O'rtacha menejerdan: {signed(p.get('vs_average_total', 0), 0)}"
        f" ({p.get('beat_average', 0)}/{p['played']} turda ustun)",
        f"Minusga ketdi: −{p.get('hits_paid', 0)} · zaxirada qoldi: {p.get('bench_lost', 0)}",
    ]
    if p.get("best") and p.get("worst"):
        lines.append(f"Eng yaxshi tur: {p['best']['net']} (GW{p['best']['event']})"
                     f" · eng yomon: {p['worst']['net']} (GW{p['worst']['event']})")
    return clip("\n".join(lines))


# ------------------------------------------------------------- admin hisoboti
SECTION_NAMES = {"squad": "Jamoam", "rank": "O'rnim", "captain": "Kapitan",
                 "transfers": "Transferlar", "chips": "Chiplar", "rivals": "Raqiblar",
                 "duel": "Yakkama-yakka", "draft": "Jamoa tuzish", "h2h": "H2H",
                 "h2hgw": "H2H tur tarkibi", "pace": "Maqsad"}


def _table(rows: list[tuple], bar: bool = False) -> str:
    """Tekis ustunli jadval (<pre>): nom chapda, raqamlar o'ngda — ko'z bilan o'qish oson.

    Satr tor tutiladi (telefonda ~30 belgi sig'adi), shuning uchun uzun ismlar
    bu yerga qo'yilmaydi. `bar` — birinchi raqam bo'yicha ustuncha chiziladi.
    """
    rows = [tuple(str(c) for c in r) for r in rows]
    if not rows:
        return ""
    wide = max(len(r[0]) for r in rows)
    cols = [max(len(r[i]) for r in rows if len(r) > i) for i in range(1, max(len(r) for r in rows))]
    top = max((float(r[1]) for r in rows), default=0) if bar else 0
    out = []
    for r in rows:
        line = r[0].ljust(wide) + "".join("  " + c.rjust(cols[i]) for i, c in enumerate(r[1:]))
        if bar and top > 0:
            line += "  " + "█" * max(1, round(float(r[1]) / top * 8))
        out.append(line)
    return "<pre>" + esc("\n".join(out)) + "</pre>"


def stats(s: dict, tz: str = "Asia/Tashkent") -> str:
    """`/stats` — adminlar uchun: nechta foydalanuvchi, kim faol, qaysi bo'lim ishlatiladi.

    Bo'limlar sarlavha bilan ajratilgan, raqamlar tekis ustunda: bitta qatorga
    tiqilgan matn telefonda o'qilmasdi.
    """
    lines = ["📊 <b>BOT STATISTIKASI</b>"]
    if s.get("last_use"):
        u = s["last_use"]
        lines += ["", "🕐 <b>Oxirgi foydalanish</b>",
                  f"<b>{when(u['t'], tz)}</b> · {esc(SECTION_NAMES.get(u['key'], u['key']))}",
                  esc(u["who"])]

    people = [("Jami", s["users"]), ("Jamoa ulagan", s["with_entry"]),
              ("Yangi: bugun", s["new_today"]), ("Yangi: 7 kunda", s["new_week"]),
              ("Faol: bugun", s["active_today"]), ("Faol: 7 kunda", s["active_week"]),
              ("Qaytgan (2+ kun)", s["returning"]), ("Ko'rilgan jamoalar", s["entries_seen"])]
    if s.get("denied"):
        people.append(("Rad etilgan", s["denied"]))
    lines += ["", "👥 <b>Foydalanuvchilar</b>", _table(people)]

    if s.get("blocked") or s.get("blocked_week"):
        lines += ["", f"🚫 Botni to'xtatgan: <b>{s.get('blocked', 0)}</b> kishi"
                      f" (7 kunda {s.get('blocked_week', 0)})"]
        lines += [f"• {esc(who)}" for who in s.get("blocked_who") or []]

    lines += ["", f"📂 <b>Bo'limlar</b> — {s['views']} ochish (bugun {s['views_today']})"]
    if s["sections"]:
        lines.append(_table([(SECTION_NAMES.get(key, key), n) for key, n in s["sections"]], bar=True))

    if s["top"]:
        lines += ["", "🏆 <b>Eng faol</b>"]
        lines += [f"<b>{n}</b> · {esc(who)}" for who, n in s["top"]]
    if s["multi_entry"]:
        lines += ["", "🔎 <b>Bir nechta jamoani ko'rganlar</b>"]
        lines += [f"<b>{n}</b> jamoa · {esc(who)}" for who, n in s["multi_entry"]]

    f = s.get("funnel") or {}
    if f.get("started"):
        lines += ["", "🔻 <b>Voronka</b>",
                  _table([("Kirdi", f["started"]), ("Jamoa uladi", f["connected"]),
                          ("Bo'lim ochdi", f["viewed"]), ("Boshqa kuni qaytdi", f["returned"])])]

    days = [d for d in s.get("daily", []) if d["views"] or d["users"]]
    if days:
        names = {0: "bugun", 1: "kecha"}
        lines += ["", "📅 <b>So'nggi 7 kun</b>",
                  _table([("kun", "kishi", "ochish")]
                         + [(names.get(d["ago"], f"{d['ago']} kun oldin"), d["users"], d["views"])
                            for d in reversed(days)])]

    if s.get("speed"):
        lines += ["", "⏱ <b>Javob tezligi</b> (soniya)",
                  _table([("bo'lim", "o'rtacha", "eng sekin")]
                         + [(SECTION_NAMES.get(key, key), avg, worst) for key, avg, worst, _ in s["speed"]])]

    extra = []
    modes = s.get("modes") or {}
    if modes.get("matn"):
        extra.append(f"Matn ko'rinishi: {modes['matn']} marta (rasm {modes.get('rasm', 0)})")
    if s.get("feedback"):
        extra.append(f"Fikrlar: {s['feedback']} ta")
    if extra:
        lines += ["", "📝 <b>Boshqa</b>"] + [f"• {x}" for x in extra]

    if s.get("popular_entries"):
        lines += ["", "⭐ <b>Eng ko'p ko'rilgan jamoalar</b>",
                  _table([(f"ID {entry}", n) for entry, n in s["popular_entries"]])]
    if s["recent"]:
        lines += ["", "🆕 <b>So'nggi qo'shilganlar</b>"] + [f"• {esc(who)}" for who in s["recent"]]
    if s["errors"]:
        lines += ["", "⚠️ <b>Xatolar</b>",
                  _table([(SECTION_NAMES.get(key, key), n) for key, n in s["errors"]])]
    if not s.get("since"):
        lines += ["", "<i>Jurnal hozir boshlandi — raqamlar shu paytdan yig'iladi.</i>"]
    return clip("\n".join(lines))


def when(ts, tz: str = "Asia/Tashkent") -> str:
    """Vaqt belgisi → «03.12 21:40» (mahalliy vaqt)."""
    if not ts:
        return "—"
    from datetime import datetime
    try:
        from zoneinfo import ZoneInfo
        zone = ZoneInfo(tz)
    except Exception:
        zone = None
    return datetime.fromtimestamp(ts, zone).strftime("%d.%m %H:%M")


def users_list(rows: list[dict], tz: str = "Asia/Tashkent") -> str:
    """`/users` — hamma foydalanuvchi: kim, jamoasi, nechta ID, nechta ochish, oxirgi kirish."""
    lines = [f"<b>Foydalanuvchilar — {len(rows)}</b>",
             "<i>ism · jamoa (ID) · jamoalar soni · ochishlar · oxirgi bo'lim ochgan vaqti</i>", ""]
    for r in rows[:40]:
        who = f"@{r['username']}" if r["username"] else (r["name"] or r["chat"])
        team = f"{esc(r['team'])} ({r['entry_id']})" if r.get("entry_id") else "jamoa ulanmagan"
        lines.append(f"• {'🚫 ' if r.get('blocked') else ''}<b>{esc(who)}</b> — {team} · "
                     f"{r['entries']} ID · {r['views']} · {when(r.get('last_used'), tz)}")
    if len(rows) > 40:
        lines.append(f"… yana {len(rows) - 40} ta")
    if any(r.get("blocked") for r in rows):
        lines += ["", "🚫 — botni to'xtatgan (bloklagan)"]
    lines += ["", "<i>Batafsil: tugmani bosing yoki /user CHAT_ID</i>"]
    return clip("\n".join(lines))


EVENT_NAMES = {"blocked": "botni to'xtatdi", "unblocked": "botni qayta yoqdi",
               "start": "birinchi marta kirdi", "id": "jamoa uladi", "view": "ochdi",
               "error": "xato", "denied": "rad etildi", "feedback": "fikr yozdi"}


def user_card(d: dict | None, tz: str = "Asia/Tashkent") -> str:
    """`/user` — bitta foydalanuvchi: kim, qaysi jamoalarni ko'rgan, nima ochgan, so'nggi harakatlar."""
    if not d:
        return "Bunday foydalanuvchi topilmadi."
    who = " ".join(x for x in (d["name"], f"@{d['username']}" if d["username"] else "") if x)
    lines = [
        f"<b>{esc(who or d['chat'])}</b>",
        f"Chat ID: <code>{d['chat']}</code>"
        + (f"\n🚫 <b>Botni to'xtatgan</b> — {when(d.get('blocked_at'), tz)}" if d.get("blocked") else ""),
        f"Kirdi: {when(d['first_seen'], tz)} · faol kunlar: {d['days']}",
        "Oxirgi foydalanish: " + (
            f"<b>{when(d['last_used'], tz)}</b> — {esc(SECTION_NAMES.get(d.get('last_key'), d.get('last_key')))}"
            if d.get("last_used") else "hali bo'lim ochmagan"),
        f"Hozirgi jamoa: <b>{esc(d['team'] or '—')}</b>"
        + (f" (ID {d['entry_id']})" if d.get("entry_id") else "")
        + (f" · {esc(d['manager'])}" if d.get("manager") else ""),
    ]
    extra = []
    if d.get("league"):
        extra.append(f"liga {d['league']}")
    if d.get("goal"):
        extra.append(f"maqsad top {big(d['goal'])}")
    if extra:
        lines.append("Tanlovlar: " + ", ".join(extra))
    lines += ["", f"<b>Ko'rgan jamoalari — {len(d['entries'])}</b>"]
    for e in d["entries"][-10:][::-1]:
        lines.append(f"• {esc(e.get('team') or '—')} (ID {e.get('id')}) — {when(e.get('t'), tz)}")
    lines += ["", f"<b>Bo'limlar — {d['views']} marta</b>"
              + (f" · o'rtacha javob {d['avg_seconds']} s" if d.get("avg_seconds") is not None else "")]
    lines += [f"• {esc(SECTION_NAMES.get(key, key))} — {n}" for key, n in d["sections"]] or ["• hali ochmagan"]
    if d["feedback"]:
        lines += ["", "<b>Fikrlari</b>"]
        lines += [f"• {when(e.get('t'), tz)} — {esc((e.get('text') or '')[:200])}" for e in d["feedback"]]
    if d["errors"]:
        lines += ["", "<b>Xatolar</b>"]
        lines += [f"• {when(e.get('t'), tz)} — {esc(SECTION_NAMES.get(e.get('key'), e.get('key')))}"
                  f" ({esc(e.get('err'))})" for e in d["errors"]]
    if d["recent"]:
        lines += ["", "<b>So'nggi harakatlar</b>"]
        for e in d["recent"]:
            what = EVENT_NAMES.get(e.get("kind"), e.get("kind"))
            if e.get("kind") in ("view", "error"):
                what += f" {SECTION_NAMES.get(e.get('key'), e.get('key'))}"
            if e.get("kind") in ("id", "view") and e.get("entry"):
                what += f" · {e['entry']}"
            lines.append(f"• {when(e.get('t'), tz)} — {esc(what)}")
    return clip("\n".join(lines))
