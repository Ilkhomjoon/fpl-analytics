"""Ekspertlarning Free Hit tarkibi — kanal posti uchun ma'lumot.

Jadvalda («GW Team») faqat 11 lik va kapitan bor. Kanalga esa to'liq 15 lik
chiqadi, shuning uchun bu yerda:

* `pick_bench` — zaxirani o'zi tanlaydi: 2/5/5/3 qoidasini to'ldiradigan,
  100m ga sig'adigan, klubdan ko'pi bilan 3 ta, o'ynab turgan arzon o'yinchilar;
* `payload` — karta (`tgbot/cards.freehit`) uchun tayyor lug'at: tur oldidan
  narx va egalik, tur tugagach — har o'yinchining ochkosi va jami.

Zaxira ochkoga ta'sir QILMAYDI: jadval qoidasi — 11 lik + kapitan, zaxira va
avtoalmashtirishsiz (`h2h.score_lineup(autosubs=False)`). U faqat rasm uchun.
"""

from __future__ import annotations

from itertools import combinations, product

QUOTA = {1: 2, 2: 5, 3: 5, 4: 3}          # 15 lik: 2 DRV, 5 HIM, 5 YAR, 3 HUJ
BUDGET = 1000                              # 100.0m, FPL birligida (0.1m)
PER_CLUB = 3
POS_SHORT = {1: "DRV", 2: "HIM", 3: "YAR", 4: "HUJ"}
POOL = 8                                   # har pozitsiyadan ko'riladigan nomzodlar
LEAGUE_CODE = "hv7h9c"                     # FPLUzbekistan ligasiga qo'shilish kodi (kartada turadi)


def needed(xi: list[int], by_id: dict[int, dict]) -> dict[int, int]:
    """Zaxiraga har pozitsiyadan nechta kerak (11 likdan qolgani)."""
    have = {pos: 0 for pos in QUOTA}
    for el in xi:
        have[by_id[el]["element_type"]] += 1
    return {pos: QUOTA[pos] - have[pos] for pos in QUOTA}


def _worth(e: dict) -> float:
    """Zaxira uchun "mosligi": o'ynab turgan o'yinchi ustun (daqiqa va ochko)."""
    return float(e.get("total_points") or 0) + float(e.get("minutes") or 0) / 90.0


def pick_bench(xi: list[int], elements: list[dict], budget: int = BUDGET) -> list[int]:
    """Zaxiradagi 4 o'yinchi: byudjetga sig'adigan eng foydali to'plam.

    Har pozitsiyadan eng arzon o'ynab turganlar orasidan (narxi eng arzonidan
    1.0m gacha qimmat) `POOL` ta nomzod olinadi va hamma birikma tekshiriladi —
    to'plam kichik, shuning uchun aniq yechim. Sig'adigani topilmasa — eng arzoni.
    Tartib: darvozabon birinchi (FPL dagidek), keyin foydaliligi bo'yicha.
    """
    by_id = {e["id"]: e for e in elements}
    need = needed(xi, by_id)
    if any(n < 0 for n in need.values()) or sum(need.values()) != 4:
        raise ValueError("11 lik 2/5/5/3 qoidasiga sig'maydi — zaxira tanlab bo'lmaydi")
    left = budget - sum(by_id[el]["now_cost"] for el in xi)
    clubs: dict[int, int] = {}
    for el in xi:
        clubs[by_id[el]["team"]] = clubs.get(by_id[el]["team"], 0) + 1

    pools = []
    for pos, count in need.items():
        if not count:
            continue
        free = [e for e in elements if e["element_type"] == pos and e["id"] not in xi
                and e.get("status", "a") == "a"]
        # Zaxira darvozaboni odatda o'ynamaydi — unga daqiqa sharti qo'yilmaydi (eng arzoni yetadi)
        playing = free if pos == 1 else ([e for e in free if (e.get("minutes") or 0) > 0] or free)
        floor = min(e["now_cost"] for e in playing)
        near = sorted((e for e in playing if e["now_cost"] <= floor + 10),
                      key=lambda e: -_worth(e))[:POOL]
        cheapest = sorted(playing, key=lambda e: (e["now_cost"], -_worth(e)))[:count]
        pool = {e["id"]: e for e in near + cheapest}
        pools.append(list(combinations(pool.values(), count)))

    best, best_worth, fallback, fallback_cost = None, -1.0, None, None
    for combo in product(*pools):
        picked = [e for group in combo for e in group]
        count = dict(clubs)
        for e in picked:
            count[e["team"]] = count.get(e["team"], 0) + 1
        if max(count.values()) > PER_CLUB:
            continue
        cost = sum(e["now_cost"] for e in picked)
        if fallback_cost is None or cost < fallback_cost:
            fallback, fallback_cost = picked, cost
        worth = sum(_worth(e) for e in picked)
        if cost <= left and worth > best_worth:
            best, best_worth = picked, worth
    chosen = best or fallback or []
    chosen.sort(key=lambda e: (e["element_type"] != 1, -_worth(e)))
    return [e["id"] for e in chosen]


def pick_vice(xi: list[int], captain: int, elements: list[dict]) -> int:
    """Vitse-kapitan jadvalda yo'q: kapitandan keyingi eng qimmat hujumkor o'yinchi."""
    by_id = {e["id"]: e for e in elements}
    rest = [el for el in xi if el != captain and by_id[el]["element_type"] in (3, 4)] \
        or [el for el in xi if el != captain]
    return max(rest, key=lambda el: by_id[el]["now_cost"], default=0)


def payload(gw: int, lineup, bootstrap: dict, stats: dict[int, tuple[int, int]] | None = None,
            total: int | None = None, fixtures: dict[int, dict] | None = None) -> dict:
    """Karta uchun ma'lumot. `stats` berilsa (o'yinchi → (daqiqa, ochko)) — tur yakuni.

    `fixtures` — o'yinchi → `{"opponent": "IPS(u)", "eff_fdr": 2.4}` (tur oldidan):
    raqib va pozitsiyaga mos qiyinlik, «Jamoam»dagi kabi rang beriladi.
    """
    by_id = {e["id"]: e for e in bootstrap["elements"]}
    teams = {t["id"]: t for t in bootstrap.get("teams", [])}
    event = next((e for e in bootstrap.get("events", []) if e.get("id") == gw), {})
    done = stats is not None

    def row(el: int, in_xi: bool) -> dict:
        e = by_id.get(el, {})
        team = teams.get(e.get("team"), {})
        points = stats.get(el, (0, 0))[1] if done else None
        return {
            "element": el, "name": lineup.names.get(el) or e.get("web_name", "?"),
            "pos": e.get("element_type", 0), "pos_short": POS_SHORT.get(e.get("element_type"), "?"),
            "team": team.get("short_name", ""), "team_code": team.get("code"),
            "in_xi": in_xi, "price": (e.get("now_cost") or 0) / 10.0,
            "owned": float(e.get("selected_by_percent") or 0),
            "is_captain": el == lineup.captain, "is_vice": el == lineup.vice,
            "fixture": (fixtures or {}).get(el) if not done else None,
            # Kapitan ochkosi ikkilangan holda ko'rsatiladi — raqamlar yig'indisi jamiga teng bo'lsin
            "points": (points * 2 if in_xi and el == lineup.captain else points) if done else None,
        }

    players = [row(el, True) for el in lineup.xi] + [row(el, False) for el in lineup.bench]
    cost = sum(by_id.get(el, {}).get("now_cost", 0) for el in lineup.xi + lineup.bench)
    if done and total is None:
        total = sum(r["points"] or 0 for r in players if r["in_xi"])
    return {
        "gw": gw, "mode": "post" if done else "pre", "players": players,
        "value": cost / 10.0, "bank": (BUDGET - cost) / 10.0,
        "points": total, "average": event.get("average_entry_score") if done else None,
        "league_code": LEAGUE_CODE,
        "_codes": {t["short_name"]: t["code"] for t in teams.values()
                   if t.get("short_name") and t.get("code")},
    }


def caption(p: dict) -> str:
    """Kanal posti matni (Telegram HTML) — rasm ostiga tayyor."""
    if p["mode"] == "post":
        text = (f"<b>{p['gw']}-tur</b> uchun kanal ekspertlari tomonidan tuzilgan "
                f"<b>FREE HIT</b> tarkib <b>{p['points']}</b> ochko to'pladi.")
        if p.get("average"):
            text += f"\n\n<b>Turning o'rtacha balli:</b> {p['average']}"
        return text + f"\n\n#ScoutTeam #GW{p['gw']}\n\n@FPLUzbekistan"
    return (f"Kanal ekspertlarining <b>{p['gw']}-tur</b> uchun <b>FREE HIT</b> tarkibi!\n\n"
            "<b>PS</b>: Free hit tarkib har tur oldidan faqat joriy tur uchun tuziladi. "
            "Bu tarkibni ligada qatnashayotgan FPLUzbekistan jamoasiga aloqasi yo'q.\n\n"
            "#ScoutTeam\n\n@FPLUzbekistan")
