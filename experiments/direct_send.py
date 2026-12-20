"""Direct-send experiment (Keshav 2026-10-22, Manual permission mode): Chakra Practice requests sent
through the client's own senders that statehook SEND_TEST exposes, instead of clicking.

  direct_send.py info   send CS_BigDipper_StartsInfoReq (what opening the window sends; read-only)
                        and wait for SC_BigDipper_StartsInfoRet
  direct_send.py one    open Chakra Practice by its sidebar row (as the chakra module does), then
                        send ONE practice (UpgradeOneTime: type 1, never the x50) instead of pressing
                        Go; free if one is left, else the 100K-silver one (Keshav OK'd it). Checks the
                        server's cost before and after, the silver delta and that gold didn't move.

Only those two client methods can be called; nothing else is sendable through them.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game  # noqa: E402

FIND = ("var es=document.querySelectorAll('object,embed'),f=null;"
        "for(var i=0;i<es.length;i++){if(typeof es[i].%s=='function'){f=es[i];break}}")


def call(tap, name):
    """Call the SWF callback `name` (one of the two SEND_TEST ones); True if it was found."""
    assert name in ("__nwDipInfo", "__nwDipOne")
    return tap.eval("(function(){" + FIND % name + "if(!f)return false;f.%s();return true})()" % name)


def info(tap, statehook):
    t = time.time()
    if not call(tap, "__nwDipInfo"):
        sys.exit("__nwDipInfo isn't in this game load (the client needs a reload with SEND_TEST on)")
    r = statehook.wait_for("SC_BigDipper_StartsInfoRet", t, timeout=5)
    print(f"info: reply in {time.time() - t:.2f} s: free_left={r and r.get('free_left')} "
          f"free_used={r and r.get('free_used')}" if r else "info: no reply in 5 s")
    return r


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else "info"
    game._take_lock(wait=2400)
    import statehook
    tap = statehook._get_tap()
    if tap is None:
        sys.exit("state tap not available")
    if what == "info":
        info(tap, statehook)
        return
    if what != "one":
        sys.exit("usage: direct_send.py info|one")
    import bot as B
    import ui
    from modules import chakra
    b = B.Bot()
    t0 = time.time()
    if not ui.to_town(b):
        sys.exit("town not found")
    y = chakra._row(b.shot())
    if y is None:
        sys.exit("Chakra Practice sidebar row not found")
    b.g.click(60, y)
    if not ui.wait_tpl(b, "title_chakra_practice", 8) and not chakra._title(b):
        ui.to_town(b)
        sys.exit("Chakra Practice window not found")
    print(f"window open by clicks in {time.time() - t0:.1f} s")
    r = info(tap, statehook)
    if not r:
        ui.to_town(b)
        sys.exit("no fresh StartsInfoRet: nothing sent")
    expect = 0 if r.get("free_left", 0) > 0 else 100000
    w0 = statehook.wallet() or {}
    print(f"before: silver {w0.get('silver'):,} gold {w0.get('gold')}; expected cost {expect}")
    t = time.time()
    if not call(tap, "__nwDipOne"):
        ui.to_town(b)
        sys.exit("__nwDipOne not found: nothing sent")
    u = statehook.wait_for("SC_BigDipper_UpgradeStartsInfoRet", t, timeout=5)
    dt = time.time() - t
    time.sleep(1.5)
    w1 = statehook.wallet() or {}
    print(f"practice: reply in {dt:.2f} s: {u}")
    ds, dg = (w1.get("silver") or 0) - (w0.get("silver") or 0), (w1.get("gold") or 0) - (w0.get("gold") or 0)
    print(f"after: silver {w1.get('silver'):,} ({ds:+,}) gold {w1.get('gold')} ({dg:+})")
    ok = u is not None and u.get("silver") == expect and ds == -expect and dg == 0
    print("RESULT:", "as expected" if ok else "UNEXPECTED: check the numbers above")
    time.sleep(1)
    b.shot().save(os.path.join(os.environ.get("TEMP", "."), "direct_send_after.png"))
    ui.to_town(b)


if __name__ == "__main__":
    main()
