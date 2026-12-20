"""The F2P ninja plan (docs/ninjas.md, Keshav 2026-10-22: "devise strategies as to how we will
obtain all the good ninjas you can get with f2p"): each Shinobi Name Hall ("Ninja Club") recruit
or advance with its VIP0 cost, and how far Pajeet is from it, all from server data (bag proofs,
login/base-info souls and level).

General Recruit Proofs stand in for any proof except RI, and the Name Hall takes them on its own
for a missing proof: they are Pain's budget, so only goals marked general=True may count them.
A goal is "ready" when the bag alone (plus General where allowed) covers it and Pajeet's level
reaches its NeedLevel. Nothing here presses anything; bot.py logs the progress once a day and
notifies when a goal turns ready, and janken farms the soul colour next needed (soul_need).
"""
import json
import os
import time

import statehook

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "logs", "ninja_goals.csv")

PROOFS = {"general": 14107058, "primary": 14107059, "mid": 14107060, "advanced": 14107061,
          "epic": 14107062, "ri": 14111300}
SOULS = ("blue_soul", "purple_soul", "gold_soul", "orange_soul")

# In plan order (docs/ninjas.md "The short answer"); costs are VIP0 (AskOriginalNeed). hero = the
# base ninja the Name Hall card holds (the id both its Recruit and its Upgrade send), form = the
# ninja the step leaves; level = the form's NeedLevel: Pajeet's level it needs (a recruit starts at
# it; an advance keeps the ninja's own level: 10-29 Nine-Tail Naruto stayed Lv.97).
GOALS = [
    dict(name="Gossip Neji", act="advance", hero=11200001, form=11210001, level=40,
         cost={"primary": 300, "blue_soul": 100}, general=True),   # 11-23: General proofs fill the missing Primary (the Name Hall does it itself): Battle Points now, a few days off Pain's far goal
    dict(name="Nine-Tail Naruto", act="advance", hero=11200004, form=11210004, level=60,
         cost={"mid": 310, "purple_soul": 300}),
    dict(name="Pain", act="recruit", hero=11200012, form=11200012, level=100, general=True, cost={"epic": 300}),
    dict(name="Six Paths Pain", act="advance", hero=11200012, form=11210012, level=110, general=True,
         cost={"epic": 648, "gold_soul": 2160}),
    dict(name="Itachi", act="recruit", hero=11200009, form=11200009, level=80, cost={"advanced": 320}),
    dict(name="Illusion God Itachi", act="advance", hero=11200009, form=11210009, level=80,
         cost={"advanced": 672, "gold_soul": 1440}),
]


def holdings():
    """{proof kind / soul colour / "level": count} from the tap; None without it."""
    bag, w = statehook.bag(), statehook.wallet()
    if bag is None or w is None:
        return None
    have = {k: 0 for k in PROOFS}
    by_tpl = {v: k for k, v in PROOFS.items()}
    for it in bag.values():
        k = by_tpl.get(it["template"])
        if k:
            have[k] += it["quantity"]
    for s in SOULS:
        have[s] = w.get(s) or 0
    have["level"] = w.get("level") or 0
    return have


def done(g, owned):
    """The step is behind us: its form is owned, or (a recruit) a later form of that ninja is."""
    return g["form"] in owned or (g["act"] == "recruit" and any(
        x["hero"] == g["hero"] and x["form"] in owned for x in GOALS))


def status(have=None):
    """[(goal, {item: (have, need)}, ready)] for every goal not done yet, in plan order. A done step
    drops out (10-30: janken kept farming Purple for Nine-Tail Naruto, advanced the day before).
    Earlier goals don't reserve anything here: goals share no proof kind, except Pain's two steps
    (Epic)."""
    have = have or holdings()
    if have is None:
        return None
    owned = {h["hero"] for h in statehook.roster() or []}
    out = []
    for g in GOALS:
        if done(g, owned):
            continue
        parts = {}
        for item, need in g["cost"].items():
            n = have.get(item, 0) + (have["general"] if g.get("general") and item in PROOFS else 0)
            parts[item] = (n, need)
        ready = all(n >= need for n, need in parts.values()) and have["level"] >= g["level"]
        out.append((g, parts, ready))
    return out


def soul_need(have=None):
    """The soul colour ("blue_soul" ...) still lacking for the goal whose proofs are nearest
    complete (10-22: Naruto's Mid 285/310 before Neji's Primary 51/300), or None."""
    best = None
    for g, parts, _ in status(have) or []:
        short = [k for k, (n, need) in parts.items() if k in SOULS and n < need]
        if not short:
            continue
        done = min([n / need for k, (n, need) in parts.items() if k in PROOFS] or [1.0])
        if best is None or done > best[0]:
            best = (done, short[0])
    return best and best[1]


def summary(st):
    bits = []
    for g, parts, ready in st:
        need = ", ".join(f"{k.replace('_soul', '')} {n}/{m}" for k, (n, m) in parts.items())
        bits.append(f"{g['name']}{' READY' if ready else ''} ({need}; Lv{g['level']})")
    return "; ".join(bits)


def log_day(have):
    """One row a day of the counts, for the income rates (logs/ninja_goals.csv)."""
    day = time.strftime("%Y-%m-%d")
    cols = list(PROOFS) + list(SOULS) + ["level"]
    new = not os.path.exists(LOG)
    if not new:
        with open(LOG, encoding="utf-8") as f:
            if any(ln.startswith(day) for ln in f):
                return False
    with open(LOG, "a", encoding="utf-8") as f:
        if new:
            f.write("day," + ",".join(cols) + "\n")
        f.write(day + "," + ",".join(str(have.get(c, 0)) for c in cols) + "\n")
    return True


if __name__ == "__main__":
    h = holdings()
    print(json.dumps(h))
    for g, parts, ready in status(h) or []:
        print(("READY " if ready else "      ") + g["name"], parts)
    print("janken should farm:", soul_need(h))
