"""Decode SC_VIPFreeBuy_LoadInfoRet fully (experiments/vfb_decode.py, layout verified against
the live 10-23 capture: err, identify, begin/end/pay_end, 3 UTF strings, RewardStatus u16+u32*,
GetBoxDay u16+u32*, then boxes (u32 ident, price, vip; u16 n; per item u32 type,id,qty).

The item ids here come as (type, type<<16|id?) pairs - the handler resolves them with
CONST_COMMON.GetItemIDByType(type, id, articleTable). Print raw (type,id) and try to resolve
common ids via the item table when the type maps directly."""
import sys, os, struct, io, time, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import statehook as S

raw = S.latest("SC_VIPFreeBuy_LoadInfoRet")["_raw"]
b = io.BytesIO(raw)
def u32(): return struct.unpack(">I", b.read(4))[0]
def u16(): return struct.unpack(">H", b.read(2))[0]
def utf():
    n = u32()
    return b.read(n).decode("utf-8", "replace")

err = u32()
ident = u32()
begin, end, pay_end = u32(), u32(), u32()
fmt = lambda v: time.strftime("%m-%d %H:%M", time.localtime(v))
print(f"identify {ident}: {fmt(begin)} -> {fmt(end)} (buy until {fmt(pay_end)})")
print("name", repr(utf()), "tab", repr(utf()), "desc", repr(utf()))
n = u16()
rs = [u32() for _ in range(n)]
n = u16()
gbd = [u32() for _ in range(n)]
print("reward_status (raw):", rs)
print("get_box_day (days claimed):", gbd)
nb = u16()
ITEMS = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                    "data", "items.json"), encoding="utf-8"))["items"]
print("boxes:", nb)
for bi in range(nb):
    bid, price, vip = u32(), u32(), u32()
    ni = u16()
    names = []
    for _ in range(ni):
        t, iid, q = u32(), u32(), u32()
        nm = (ITEMS.get(str(iid)) or ["?"])[0]
        names.append(f"{nm} x{q}")
    print(f"  box {bi}: ident {bid} price {price} vip {vip}: " + "; ".join(names))
print("left:", b.read().hex()[:40])
