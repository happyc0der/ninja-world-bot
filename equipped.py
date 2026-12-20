"""What every ninja is wearing, remembered (Keshav 2026-10-24: "the bot should have memory as to
what we have equipped").

statehook.equipment() is the truth while the hook is live, but a health reload empties the tap
until the game sends SC_Account_CharInfoNtf again (the bot reloads the page often), and a module
then sees no worn gear at all. So every complete reading is saved to data/equipped.json - per
ninja, each piece's slot, template, name, level, gems and uid - and a module can fall back to the
last one instead of giving up.

The file keeps when each ninja's gear last changed, so "what is he wearing" and "is this bag
piece the one he wears" are answerable without the game.
"""
import json
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, "data", "equipped.json")


def _slim(eq):
    """The tap's equipment() as plain JSON: hero id -> name, level, position and its pieces."""
    out = {}
    for hid, h in (eq or {}).items():
        items = []
        for it in h.get("items") or []:
            items.append({k: (list(v) if isinstance(v, tuple) else v)
                          for k, v in it.items() if k in (
                              "kind", "slot", "slot_name", "uid", "template", "name", "level",
                              "gems", "gem_names", "holes", "extra_holes", "enchant")})
        out[str(hid)] = {"name": h.get("name"), "level": h.get("level"),
                         "position": h.get("position"), "items": items}
    return out


def load():
    """The last saved reading ({at, chars}), or None."""
    try:
        return json.load(open(PATH, encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return None


def save(eq=None, note=""):
    """Save a complete reading (the tap's equipment(), or a fresh one). Returns True when the
    file changed; a reading with no worn pieces at all is refused, so a half-loaded page can't
    wipe the memory."""
    if eq is None:
        import statehook
        eq = statehook.equipment()
    chars = _slim(eq)
    if not any(c["items"] for c in chars.values()):
        return False
    old = load() or {}
    same = {k: v for k, v in old.items() if k not in ("at", "changes")}
    new = {"chars": chars}
    if same == new and old.get("chars"):
        return False
    changes = dict(old.get("changes") or {})
    for hid, c in chars.items():
        was = (old.get("chars") or {}).get(hid)
        if was and was.get("items") != c["items"]:
            changes[hid] = {"name": c.get("name"), "at": time.strftime("%Y-%m-%d %H:%M:%S"),
                            "note": note}
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    json.dump({"at": time.strftime("%Y-%m-%d %H:%M:%S"), "chars": chars, "changes": changes},
              open(PATH, "w", encoding="utf-8"), indent=1)
    return True


def chars():
    """{hero id (str): {name, level, position, items}} from the last saved reading."""
    return (load() or {}).get("chars") or {}


def worn_uids():
    """Every uid the ninjas wear (as tuples, like statehook's), for "never sell this" checks."""
    return {tuple(it["uid"]) for c in chars().values() for it in c.get("items") or []
            if it.get("uid")}


def worn_templates():
    """Templates the ninjas wear now."""
    return {it["template"] for c in chars().values() for it in c.get("items") or []
            if it.get("template")}


def summary():
    """"Pajeet: Fire-Forged Kunai Lv98, ... | Neji: ..." for a log line."""
    parts = []
    for c in chars().values():
        gear = [f"{it['name']} Lv{it.get('level')}" for it in c.get("items") or []
                if it.get("kind") == "equipment"]
        if gear:
            parts.append(f"{c.get('name')}: " + ", ".join(gear))
    return " | ".join(parts)
