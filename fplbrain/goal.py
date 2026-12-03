"""O'rin bo'yicha maqsad: «top N ga kirish uchun nima kerak?».

Qat'iy ochko maqsadi (2810) faqat bitta menejerga ma'noli. Har kimga tushunarli
maqsad — **o'rin**: top 10 ming, 100 ming, 1 mln… Kerakli ochko taxmin emas,
o'lchanadi: umumiy jadvalda aynan o'sha o'rinda turgan menejerning hozirgi
ochkosi olinadi (bitta so'rov). Farq va qolgan turlar ma'lum — demak "turiga
raqiblardan nechta ochko ko'proq kerak" degan aniq raqam chiqadi.

Cheklov: maqsad o'rindagi menejer ham ochko yig'adi, shuning uchun bu "bugungi
farq" — har tur yangilanadi. Tur o'ynalayotganda menejerning ochkosi jonli,
jadval esa kechikadi; farq bir-ikki kun noaniq bo'lishi mumkin.
"""

from __future__ import annotations

import logging

from . import bands

log = logging.getLogger(__name__)

TARGETS = [1_000, 10_000, 50_000, 100_000, 250_000, 500_000, 1_000_000, 2_000_000, 4_000_000]
MAX_OPTIONS = 4


def label(rank: int) -> str:
    """1000 → «Top 1k», 2 000 000 → «Top 2 mln»."""
    if rank >= 1_000_000:
        return f"Top {rank // 1_000_000} mln"
    return f"Top {rank // 1_000}k"


def default_target(rank: int | None) -> int:
    """Hozirgi o'rindan bir pog'ona yuqori. Top 1k ichida — o'sha pog'onani saqlash."""
    if not rank:
        return TARGETS[-1]
    better = [t for t in TARGETS if t < rank]
    return better[-1] if better else TARGETS[0]


def options(rank: int | None) -> list[int]:
    """Tanlash uchun pog'onalar: o'rindan yuqoridagilar, eng yaqini birinchi."""
    if not rank:
        return TARGETS[-MAX_OPTIONS:][::-1]
    better = [t for t in TARGETS if t < rank]
    return (better[-MAX_OPTIONS:][::-1]) or [TARGETS[0]]


def points_at(client, rank: int) -> int | None:
    """Umumiy jadvalda `rank`-o'rindagi (yoki unga eng yaqin) menejerning ochkosi."""
    try:
        data = client.league_page_for_rank(bands.OVERALL_LEAGUE, rank)
    except Exception as exc:
        log.info("maqsad o'rni (%s) olinmadi: %s", rank, exc)
        return None
    rows = [r for r in (data.get("standings") or {}).get("results", []) if r.get("total")]
    if not rows:
        return None
    return min(rows, key=lambda r: abs((r.get("rank") or rank) - rank))["total"]


def build(client, rank: int | None, points: int, remaining: int,
          target: int | None = None) -> dict | None:
    """Maqsad holati. `target` berilmasa yoki o'rindan pastda bo'lsa — avtomatik pog'ona."""
    if not rank:
        return None
    choices = options(rank)
    auto = target not in TARGETS or (target >= rank and target != TARGETS[0])
    if auto:
        target = default_target(rank)
    at = points_at(client, target)
    if at is None:
        return None
    gap = at - points                              # musbat — ortdaman
    reached = rank <= target
    return {
        "rank": target, "label": label(target), "auto": auto,
        "points": at, "gap": gap, "reached": reached,
        "remaining": remaining,
        # Turiga maqsad o'rindagi menejerdan nechta ochko ko'proq yig'ish kerak
        "per_event": round(gap / remaining, 1) if remaining > 0 else None,
        "options": [{"rank": t, "label": label(t)} for t in choices],
    }
