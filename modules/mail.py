"""Mail: receive attachments as soon as they arrive, not only at the daily login pass.

Rewards keep arriving by mail during the day (event damage ranks, Ninja Clash / arena ranks,
compensation): on 10-22 the 13:30 "Suppress Senju Beast Damage Rewards" mail (296,230 silver,
1,290 S.Ability, 5 Item Chests) still waited at 19:20 because `daily` reads the mail once, at
the day's start. Attachments expire with the mail ("Time Remaining 15 Day").

The state hook says when there is something to receive, so the window is opened only then:
- SC_Mail_InitDataRep (login): [u32 error][u16 n] inbox mails, [u16 n] outbox mails; a mail
  (TUnstreamizerMail) = [u32 high][u32 low][UTF sender][UTF subject][UTF text][u32 created]
  [i8 read][u16 n] attachments of [u32 type/item][u32 amount].
- SC_Mail_MailRecNtf: [u32 error] + one new mail.
- SC_Mail_GetAttachmentRep: [u32 error]; 0 = every requested mail's attachments were taken.
Receiving: each inbox mail that still holds attachments (by id, from the login's inbox and the new
mails since) through the Receive button's own call for one mail (statehook nwMailReceive), with the
window open. The button itself only takes the ticked mails of the window's current page: 10-30
three 10-29 mails sat on a later page and every Select All + Receive since 05:40 sent nothing. A
game load without the sender falls back to "Select All" then "Receive" (both free; never
"Delete"); Select All toggles, so with no reply it's pressed once more and Receive again.
Without the tap, it looks every 3 hours.
"""
import json
import os
import time

import statehook
import ui
import vision
from bot import server_day

NAME = "mail"
EVERY = 20 * 60

STATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "mail_state.json")
TRAIL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs", "mail")
NO_TAP_EVERY = 3 * 3600
ERROR_BACKOFF = 2 * 3600            # e.g. the bag is full: try again later


def _state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(st):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)


def _mail(r):
    m = dict(id=(r.u32(), r.u32()), sender=statehook._str(r), subject=statehook._str(r))
    statehook._str(r)                                   # the text
    m.update(created=r.u32(), read=bool(r.i8()))
    m["attachments"] = [(r.u32(), r.u32()) for _ in range(r.u16())]
    return m


def inbox(payload):
    """SC_Mail_InitDataRep -> the inbox mails (None on an error)."""
    r = statehook.Buf(payload)
    if r.u32():
        return None
    return [_mail(r) for _ in range(r.u16())]


def new_mail(payload):
    """SC_Mail_MailRecNtf -> the new mail (None on an error)."""
    r = statehook.Buf(payload)
    return None if r.u32() else _mail(r)


def _err(d):
    return statehook.Buf(d["_raw"]).u32() if d and d.get("_raw") else None


def pending(st):
    """Mails with attachments that arrived after the last successful receive, as
    [(subject, attachments)], or None without the tap."""
    if not statehook.live():
        return None
    claimed = st.get("claimed_at", 0)
    got = statehook.latest("SC_Mail_GetAttachmentRep")
    if got and _err(got) == 0:
        claimed = max(claimed, got["_t"])
    out = []
    init = statehook.latest("SC_Mail_InitDataRep")
    if init and init["_t"] > claimed and "_raw" in init:
        try:
            out += [(m["subject"], m["attachments"]) for m in inbox(init["_raw"]) or [] if m["attachments"]]
        except Exception:
            pass
    news = statehook.messages(claimed, {"SC_Mail_MailRecNtf"}) or []
    last = statehook.latest("SC_Mail_MailRecNtf", since=claimed)
    if last and not any(abs(t - last["_t"]) < 0.01 for t, *_ in news):   # the queue dropped it
        news.append((last["_t"], "SC_Mail_MailRecNtf", None, last.get("_raw", b"")))
    for _t, _n, _d, payload in news:
        try:
            m = new_mail(payload)
        except Exception:
            continue
        if m and m["attachments"]:
            out.append((m["subject"], m["attachments"]))
    return out


def pending_ids(st):
    """{(high, low): subject} of the inbox mails that still hold attachments: the newest login's
    inbox (SC_Mail_InitDataRep; a mail already received comes back without them) plus every mail
    since (SC_Mail_MailRecNtf), less those received by id since that login (st["got"]). None
    without the tap."""
    if not statehook.live():
        return None
    init = statehook.latest("SC_Mail_InitDataRep")
    since = init["_t"] if init else 0
    out = {}
    if init and "_raw" in init:
        try:
            out.update({m["id"]: m["subject"] for m in inbox(init["_raw"]) or [] if m["attachments"]})
        except Exception:
            pass
    news = list(statehook.messages(since, {"SC_Mail_MailRecNtf"}) or [])
    last = statehook.latest("SC_Mail_MailRecNtf", since=since)
    if last and not any(abs(t - last["_t"]) < 0.01 for t, *_ in news):   # the queue dropped it
        news.append((last["_t"], "SC_Mail_MailRecNtf", None, last.get("_raw", b"")))
    for _t, _n, _d, payload in news:
        try:
            m = new_mail(payload)
        except Exception:
            continue
        if m and m["attachments"]:
            out[m["id"]] = m["subject"]
    got = {tuple(i) for i, t in st.get("got", []) if t > since}
    return {k: v for k, v in out.items() if k not in got}


def receive_ids(bot, ids, st, log):
    """Each mail in `ids` ({id: subject}) through statehook nwMailReceive zero-UI (falls back to
    opening the Mail window only if rc == 4 on an older unpatched load). Returns (done, opened_ui)."""
    import direct
    opened = False
    done = []
    for mid, subject in ids.items():
        t = time.time()
        rc = direct.call("__nwMailReceive", mid[0], mid[1])
        if rc == 4 and not opened:
            if not ui.open_icon(bot, "mail"):
                log.append("mail icon not found")
                break
            opened = True
            if not ui.wait_tpl(bot, "mail_select_all", 6):
                log.append("mail window not found")
                break
            for _ in range(4):
                t = time.time()
                rc = direct.call("__nwMailReceive", mid[0], mid[1])
                if rc != 4:
                    break
                time.sleep(1.5)
        if rc != 0:
            log.append(f"{subject}: not sent ({rc})")
            break
        d = statehook.wait_for("SC_Mail_GetAttachmentRep", t, timeout=5)
        if not d:
            log.append(f"{subject}: no reply")
            break
        st.setdefault("got", []).append([list(mid), time.time()])
        err = _err(d)
        if err:
            log.append(f"{subject}: refused ({err} {statehook.error_text(err)})".strip())
            continue
        done.append(subject)
        time.sleep(0.3)
    st["got"] = [g for g in st.get("got", []) if time.time() - g[1] < 3 * 86400]
    return done, opened


def receive(bot, log):
    """Mail window -> Select All -> Receive. Returns the server's error code (0 = received),
    or None when the window/buttons weren't found or no reply came."""
    if not ui.open_icon(bot, "mail"):
        log.append("mail icon not found")
        return None
    if not ui.wait_tpl(bot, "mail_select_all", 6):
        log.append("mail window not found")
        return None
    bot.click_tpl("mail_select_all", wait=1)
    bot.g.move(1150, 620)            # an item tooltip under the mouse covered Receive (10-27 22:33-23:47)
    time.sleep(0.5)
    img = bot.shot()
    hit = vision.find(img, "mail_receive", 0.85)
    if not hit:
        # the template is a crop of this button at the current scale; when a fresh client renders
        # it a little differently the blurred fallback can't win: Select All, Delete and Receive
        # are three identical-looking red buttons, so the best match never beats the second by the
        # margin vision.find demands (10-23 20:50 -> 10-24 02:19: six runs logged "Receive not
        # found" while 11 mails with attachments waited). The word itself is enough.
        hit = ui.find_text(img, (700, 480, 900, 545), "Receive")
    if not hit:
        os.makedirs(TRAIL, exist_ok=True)
        img.save(os.path.join(TRAIL, f"{time.strftime('%m%d-%H%M%S')}-no-receive.jpg"), quality=80)
        log.append("Receive not found")
        return None
    t = time.time()
    bot.g.click(hit[0], hit[1])
    d = statehook.wait_for("SC_Mail_GetAttachmentRep", t, timeout=5)
    if not d and statehook.live():
        # "Select All" is a toggle (TProcessorWindowMail.ButtonAllSelectOnClick: CheckBtnOptionSelect
        # picks select or unselect, and the ticks stay after a receive): the press above can have
        # cleared every tick, so Receive sent nothing ("Mail_Null_Accessory"). 10-29 06:37-12:58 and
        # 16:05-19:45 every run logged "no reply to Receive" until a reload reset the ticks.
        bot.click_tpl("mail_select_all", wait=1)
        bot.g.move(1150, 620)
        time.sleep(0.5)
        t = time.time()
        bot.g.click(hit[0], hit[1])
        d = statehook.wait_for("SC_Mail_GetAttachmentRep", t, timeout=5)
        if d:
            log.append("Select All had cleared the ticks: pressed again")
    time.sleep(1.5)
    return _err(d) if d else (0 if not statehook.live() else None)


def unread_ids(st):
    """{(high, low): subject} of unread inbox mails with NO attachments (never marks attachment
    mails read before receiving them)."""
    if not statehook.live():
        return {}
    init = statehook.latest("SC_Mail_InitDataRep")
    since = init["_t"] if init else 0
    out = {}
    if init and "_raw" in init:
        try:
            out.update({m["id"]: m["subject"] for m in inbox(init["_raw"]) or []
                        if not m["read"] and not m["attachments"]})
        except Exception:
            pass
    news = list(statehook.messages(since, {"SC_Mail_MailRecNtf"}) or [])
    last = statehook.latest("SC_Mail_MailRecNtf", since=since)
    if last and not any(abs(t - last["_t"]) < 0.01 for t, *_ in news):
        news.append((last["_t"], "SC_Mail_MailRecNtf", None, last.get("_raw", b"")))
    for _t, _n, _d, payload in news:
        try:
            m = new_mail(payload)
        except Exception:
            continue
        if m and not m["read"] and not m["attachments"]:
            out[m["id"]] = m["subject"]
    already = {tuple(i) for i, t in st.get("read", []) if t > since}
    return {k: v for k, v in out.items() if k not in already}


def ready(bot):
    import direct
    st = _state()
    now = time.time()
    if now - st.get("error_at", 0) < ERROR_BACKOFF:
        return False
    ids = pending_ids(st)
    if ids is None:
        if statehook.ring_fn(7) is False:
            return False
        return now - st.get("looked_at", 0) >= NO_TAP_EVERY
    return bool(ids) or (direct.available("__nwMailRead") and bool(unread_ids(st)))


def run(bot):
    import direct
    st = _state()
    now = time.time()
    if now - st.get("error_at", 0) < ERROR_BACKOFF:
        return "waiting after a receive error"
    ids = pending_ids(st)
    if ids is not None and direct.available("__nwMailReceive"):
        log = []
        if ids:
            opened = False
            try:
                done, opened = receive_ids(bot, ids, st, log)
                st["looked_at"] = now
                if done:
                    st["claimed_at"] = time.time()
                    if st.get("day") != server_day():
                        st["day"], st["received_today"] = server_day(), 0
                    st["received_today"] = st.get("received_today", 0) + len(done)
                    log.insert(0, "received: " + ", ".join(done))
                elif log and all("refused" in x for x in log):
                    st["error_at"] = time.time()          # e.g. the bag is full: try again later
            finally:
                _save(st)
                if opened:
                    ui.to_town(bot)
        if direct.available("__nwMailRead"):
            unread = unread_ids(st)
            marked = 0
            for mid in list(unread)[:50]:
                rc = direct.call("__nwMailRead", mid[0], mid[1])
                if rc in (0, 1, 2):
                    st.setdefault("read", []).append([list(mid), time.time()])
                    if rc == 0:
                        marked += 1
                    time.sleep(0.15)
            st["read"] = [g for g in st.get("read", []) if time.time() - g[1] < 7 * 86400]
            if unread:
                _save(st)
            if marked:
                log.append(f"marked {marked} unread mail(s) read")
        return "; ".join(log) or "no mail with attachments"
    todo = pending(st)
    if todo is None:
        if now - st.get("looked_at", 0) < NO_TAP_EVERY:
            return "no tap; next look later"
    elif not todo:
        return "no mail with attachments"
    log = []
    try:
        err = receive(bot, log)
        st["looked_at"] = now
        if err == 0:
            st["claimed_at"] = time.time()
            if st.get("day") != server_day():
                st["day"], st["received_today"] = server_day(), 0
            st["received_today"] = st.get("received_today", 0) + len(todo or [])
            names = ", ".join(s for s, _ in todo or []) or "all mail"
            log.append(f"received: {names}")
        elif err is not None:
            st["error_at"] = time.time()
            log.append(f"receive error {err} {statehook.error_text(err)}".strip())
        elif not log:
            log.append("no reply to Receive")
    finally:
        _save(st)
        ui.to_town(bot)
    return "; ".join(log)
