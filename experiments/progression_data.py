"""Build data/progression.json (the difficulty ladders' requirements) from the game database
01000000.bin, the way experiments/quiz_options.py reads it: each table is [u32 count] then
records of u32 id + the fields its VO's ReadDataByStream reads (U u32, S u32-length UTF-8).

    uv run python experiments/progression_data.py [FILE_OR_URL] [--write]

Tables (VO class -> read signature after the id, from TApplication.swf):
- TSingle (Trials)            SUSSUUUUUUS  Name, Campaign, Hard, Desc, Level, Prev, StartId, EndId, RecommendForce, BigImage, Award
- TLeagueMapPve (Crusade)     SSUUUUUUUSUU Name, Desc, Index, Level, Recommendlevel, Prev, NextHard, Map, BigImage, Award, ExpAward, MoneyAward
- TSevenHeroArmy (Top Kages)  SUIUUUUSSSUU Name, ServenHero, PrePoint, IsServenHero, OpenLevel, LimitLevel, SortNumber, OneWinBuff, OneFailBuff, ManyWinReward, Image, Model
- Lost Tower stages           SUUUUUSS     Name (tower), tower index, stage, ?, Level, army, rewards x2
Only Trials carry a recommended power; Crusade plans a recommended level; the rest only levels.
"""
import json
import os
import struct
import sys
import urllib.request
import zlib

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import statehook  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "progression.json")


def load(src):
    raw = urllib.request.urlopen(src, timeout=60).read() if src.startswith("http") else open(src, "rb").read()
    return zlib.decompress(raw) if raw[:1] == b"\x78" else raw


def tables(d, sig, minn=2):
    """[(offset, rows)] of every table whose records are u32 id + sig. Candidates are offsets
    holding a count 1..20000 followed by an 8-9 digit id; each is parsed in full and kept when
    every record reads and the ids are unique."""
    L = len(d)
    cand = []
    for a in range(4):
        v = np.frombuffer(d, dtype="<u4", count=(L - a) // 4, offset=a)
        ok = (v[:-1] >= minn) & (v[:-1] <= 20000) & (v[1:] >= 1_000_000) & (v[1:] < 1_000_000_000)
        cand.extend((np.nonzero(ok)[0] * 4 + a).tolist())

    def rec(p):
        r = [struct.unpack_from("<I", d, p)[0]]
        p += 4
        for c in sig:
            if p + 4 > L:
                return None, p
            n = struct.unpack_from("<I", d, p)[0]
            p += 4
            if c == "U":
                r.append(n)
            elif c == "I":
                r.append(struct.unpack_from("<i", d, p - 4)[0])
            else:
                if n > 60000 or p + n > L:
                    return None, p
                try:
                    r.append(d[p:p + n].decode("utf-8"))
                except UnicodeDecodeError:
                    return None, p
                p += n
        return r, p

    out, end = [], -1
    for p in sorted(cand):
        if p < end:
            continue
        n, q, rows = struct.unpack_from("<I", d, p)[0], p + 4, []
        for _ in range(n):
            r, q = rec(q)
            if r is None:
                break
            rows.append(r)
        if len(rows) == n and len({r[0] for r in rows}) == n and any(isinstance(x, str) and x for x in rows[0][1:]):
            out.append((p, rows))
            end = q
    return out


def build(d):
    trials = {}
    for _, rows in tables(d, "SUSSUUUUUUS"):
        for r in rows:
            if r[3] in ("simple", "hard") and 15200000 < r[0] < 15300000:
                trials[r[0]] = dict(name=r[1], trial=r[2], mode="hard" if r[3] == "hard" else "normal",
                                    level=r[5], prev=r[6], power=r[9])
    crusade = {}
    for _, rows in tables(d, "SSUUUUUUUSUU", 5):
        for r in rows:
            if 16100000 < r[0] < 16200000:
                crusade[r[0]] = dict(name=r[1], mode="hard" if r[6] else "normal", level=r[4],
                                     recommended_level=r[5], exp=r[11], silver=r[12])
    kages = {}
    for _, rows in tables(d, "SUIUUUUSSSUU", 10):
        for r in rows:
            if 82000000 < r[0] < 82100000:
                kages[r[0]] = dict(name=r[1], kage=r[2], prev=r[3], boss=bool(r[4]), level=r[5])
    towers = {}
    for _, rows in tables(d, "SUUUUUSS", 100):
        for r in rows:
            if r[0] // 1000000 == 10:            # 10001001...: tower stages
                towers.setdefault(r[2], dict(name=r[1], level=r[5], stages=0))["stages"] += 1
    return {
        "_about": "Difficulty ladders from the game database 01000000.bin (experiments/progression_data.py). "
                  "trials: TSingle id -> name, mode (normal = 'simple'), level, prev (Hard needs Normal cleared), "
                  "power (RecommendForce, compared with our PVE Battle Points). crusade: TLeagueMapPve plan id -> "
                  "name, mode, level (unlock), recommended_level, exp and silver per battle won. kages: "
                  "TSevenHeroArmy stage -> name, kage group, prev stage, boss, level. losttower: tower index -> "
                  "name, level, stages. See docs/progression.md.",
        "trials": {str(k): v for k, v in sorted(trials.items())},
        "crusade": {str(k): v for k, v in sorted(crusade.items())},
        "kages": {str(k): v for k, v in sorted(kages.items())},
        "losttower": {str(k): v for k, v in sorted(towers.items())},
    }


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    src = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else statehook.ITEMS_URL
    data = build(load(src))
    for k in ("trials", "crusade", "kages", "losttower"):
        print(f"{k}: {len(data[k])}")
    for k, v in data["trials"].items():
        print(f"  {k} {v['name']} {v['mode']} Lv{v['level']} recommended {v['power']:,}")
    if "--write" in sys.argv:
        with open(OUT, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1, ensure_ascii=False)
        print("written", OUT)
