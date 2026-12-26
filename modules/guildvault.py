"""Guild Vault: give every Vault stack to the character when alone in the guild. The bag module
opens the chests afterwards.

Only runs when the guild has exactly 1 member (SC_Organization_GetGulidInfoRet members = 1), so the
Vault's contents belong solely to the player. Everything goes through
the client's own code, confirmed by the server:
1. the Vault listing request the Vault tab sends (statehook __nwVaultLoad, read-only) ->
   SC_Organization_LoadGulidDepotRet (uid, template, quantity per stack);
2. per stack, nwVaultTake(uid, template, quantity): the OK button's own packet for one stack, with
   the member always this character -> SC_Organization_AssignGulidDepotRet (error 0) and a "Guild
   Rewards" mail from System carrying the stack (SC_Mail_MailRecNtf in the same second): the Vault
   hands it out by mail, not into the bag (10-29 20:40 and 23:42 a bag check read "+0" and stopped
   the run although the chests had been sent; the mail module received them and bag opened them).
Only while the bag keeps RESERVE free slots (the mail module needs them to receive). Gold or coupons changing stops it for good
(data/guildvault_stopped).
"""
import os
import time

import statehook

NAME = "guildvault"
EVERY = 3 * 3600
RESERVE = 6
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STOPPED = os.path.join(HERE, "data", "guildvault_stopped")


def _alone():
    g = statehook.latest("SC_Organization_GetGulidInfoRet") or {}
    return g.get("members") == 1


def ready(bot):
    import direct
    return not os.path.exists(STOPPED) and _alone() and direct.available("__nwVaultTake")


def _free():
    held = statehook.bag_held()
    cap = (statehook.latest("SC_Account_CharInfoNtf") or {}).get("bag_capacity")
    return (cap - held) if held is not None and cap else 0


def _mailed(since, template, quantity, wait=6):
    """True once mails received since `since` carry at least `quantity` of `template`."""
    from modules import mail
    end = time.time() + wait
    while True:
        got = 0
        for _t, _n, _d, payload in statehook.messages(since - 1, {"SC_Mail_MailRecNtf"}) or []:
            try:
                m = mail.new_mail(payload)
            except Exception:
                continue
            got += sum(q for tpl, q in (m or {}).get("attachments", []) if tpl == template)
        if got >= quantity or time.time() >= end:
            return got >= quantity
        time.sleep(0.5)


def run(bot):
    import direct
    import notify
    if not _alone():
        return "the guild has other members now: nothing given (user decision)"
    t = time.time()
    if direct.call("__nwVaultLoad") is None:
        return "the Vault sender isn't in this game load"
    r = statehook.wait_for("SC_Organization_LoadGulidDepotRet", t, timeout=6)
    if not r or r.get("error"):
        return f"no Vault listing ({(r or {}).get('error_text') or 'no reply'})"
    stacks = r.get("items") or []
    if not stacks:
        return "the Vault is empty"
    w = statehook.wallet() or {}
    money = (w.get("gold"), w.get("coupons"))
    items, log = statehook.items(), []
    for st in stacks:
        name = items.get(st["template"], {}).get("name", st["template"])
        if _free() <= RESERVE:
            log.append(f"bag nearly full ({_free()} free): {name} and the rest stay in the Vault")
            break
        t = time.time()
        direct.call("__nwVaultTake", st["uid"][0], st["uid"][1], st["template"], st["quantity"])
        a = statehook.wait_for("SC_Organization_AssignGulidDepotRet", t, timeout=6)
        if not a or a.get("error"):
            log.append(f"{name} x{st['quantity']} refused: {(a or {}).get('error_text') or (a or {}).get('error') or 'no reply'}")
            break
        if not _mailed(t, st["template"], st["quantity"]):
            log.append(f"{name} x{st['quantity']}: no Guild Rewards mail with it (reply {a}): stopped")
            break
        log.append(f"{name} x{st['quantity']}")
        w = statehook.wallet() or {}
        g1, c1 = w.get("gold"), w.get("coupons")
        if any(b is not None and a is not None and a < b for b, a in zip(money, (g1, c1))):
            open(STOPPED, "w").write(f"{time.ctime()}: gold/coupons {money} -> {(g1, c1)}\n")
            notify.send("Ninja World bot", "Gold or coupons changed during a Guild Vault take: guildvault is "
                        "stopped (data/guildvault_stopped).", key="guildvault-gold", every=0)
            log.append("gold/coupons changed: stopped")
            break
        time.sleep(1.0)
    return "Vault -> mail (the mail module receives it): " + "; ".join(log)
