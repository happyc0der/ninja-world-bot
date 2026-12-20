"""Bench ninjas being prepared to join the formation (Keshav 11-15: "pain has been recruited, add him
to the formation whenever its fine").

data/formation_plan.json lists {"next": [{"name", "replaces"}]}. Until a named ninja is worth more
than the one he replaces, the bot feeds him like a formation ninja: potency pills (modules/potency.py)
and ninja EXP scrolls (modules/useitems.py) count him as a target. The swap itself is the Team
window's Exchange (all gear, the client's own CS_Heros_OneKeySwap) plus the Formation window; it is
done when the swapped-in total is higher. 11-15 trial: Pain (Lv100, potency 0) on Neji's gear =
154,524 against Neji's 179,435, the team total 1,138,231 -> 1,107,259, so it was swapped back.
"""
import json
import os

import statehook

PLAN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "formation_plan.json")


def plan():
    import config
    try:
        with open(config.data_path("formation_plan.json"), encoding="utf-8") as f:
            return json.load(f).get("next", [])
    except (OSError, ValueError):
        return []


def prep():
    """Roster entries (statehook.roster() dicts) of the bench ninjas being prepared."""
    names = {p["name"] for p in plan()}
    return [h for h in statehook.roster() or [] if h["name"] in names and not h["in_team"]]
