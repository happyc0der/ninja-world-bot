"""Full ABC (ActionScript 3 bytecode) reader/writer for the game's SWFs.

swfabc.py only reads enough to change constants; this one parses everything
(constant pools, methods, classes, method bodies), writes it back byte-identical,
disassembles, assembles new code and inserts it into an existing method with the
branch offsets fixed up. statehook.py uses it to add the packet tap.

Offline exploration (the game's code has its original class/method names):

  uv run python abcfile.py SWF classes [substring]           list classes
  uv run python abcfile.py SWF dis CLASS [method-substring]   traits, + disassembly with a method filter
  uv run python abcfile.py SWF xref NAME [NAME...]            methods that use a name/string
  uv run python abcfile.py SWF check                          round-trip + stack/scope check of every body

e.g. abcfile.py TApplication.swf dis TProcessorBackpack PerformPacket_SC_LoadBagResult
"""
import struct
import sys
import zlib


class Reader:
    def __init__(self, b, p=0):
        self.b, self.p = b, p

    def u8(self):
        v = self.b[self.p]; self.p += 1; return v

    def u16(self):
        v = struct.unpack_from("<H", self.b, self.p)[0]; self.p += 2; return v

    def s24(self):
        v = self.b[self.p] | self.b[self.p + 1] << 8 | self.b[self.p + 2] << 16
        self.p += 3
        return v - (1 << 24) if v & 0x800000 else v

    def u30(self):
        v = 0
        for i in range(5):
            byte = self.b[self.p]; self.p += 1
            v |= (byte & 0x7F) << (7 * i)
            if not byte & 0x80:
                break
        return v

    def s32(self):
        v = self.u30() & 0xFFFFFFFF
        return v - (1 << 32) if v & 0x80000000 else v

    def d64(self):
        v = struct.unpack_from("<d", self.b, self.p)[0]; self.p += 8; return v


def enc_u30(v):
    v &= 0xFFFFFFFF
    out = bytearray()
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def enc_s24(v):
    v &= 0xFFFFFF
    return bytes((v & 0xFF, v >> 8 & 0xFF, v >> 16))


# ---- opcodes: code -> (name, operand kinds, pops, pushes)
# kinds: u8 u30 s24 sw(lookupswitch) mn str int uint dbl ns meth cls
# pops/pushes: ints, or "argc"/"2argc"/"1+argc" forms resolved by stack_effect()
OPS = {}
TERMINATORS = {"throw", "returnvoid", "returnvalue", "jump", "lookupswitch"}
_TABLE = """
01 bkpt - 0 0 | 02 nop - 0 0 | 03 throw - 1 0 | 04 getsuper mn 1 1 | 05 setsuper mn 2 0 | 06 dxns str 0 0
07 dxnslate - 1 0 | 08 kill u30 0 0 | 09 label - 0 0 | 0C ifnlt s24 2 0 | 0D ifnle s24 2 0 | 0E ifngt s24 2 0
0F ifnge s24 2 0 | 10 jump s24 0 0 | 11 iftrue s24 1 0 | 12 iffalse s24 1 0 | 13 ifeq s24 2 0 | 14 ifne s24 2 0
15 iflt s24 2 0 | 16 ifle s24 2 0 | 17 ifgt s24 2 0 | 18 ifge s24 2 0 | 19 ifstricteq s24 2 0
1A ifstrictne s24 2 0 | 1B lookupswitch sw 1 0 | 1C pushwith - 1 0 | 1D popscope - 0 0 | 1E nextname - 2 1
1F hasnext - 2 1 | 20 pushnull - 0 1 | 21 pushundefined - 0 1 | 23 nextvalue - 2 1 | 24 pushbyte u8 0 1
25 pushshort u30 0 1 | 26 pushtrue - 0 1 | 27 pushfalse - 0 1 | 28 pushnan - 0 1 | 29 pop - 1 0 | 2A dup - 1 2
2B swap - 2 2 | 2C pushstring str 0 1 | 2D pushint int 0 1 | 2E pushuint uint 0 1 | 2F pushdouble dbl 0 1
30 pushscope - 1 0 | 31 pushnamespace ns 0 1 | 32 hasnext2 u30,u30 0 1 | 35 li8 - 1 1 | 36 li16 - 1 1
37 li32 - 1 1 | 38 lf32 - 1 1 | 39 lf64 - 1 1 | 3A si8 - 2 0 | 3B si16 - 2 0 | 3C si32 - 2 0 | 3D sf32 - 2 0
3E sf64 - 2 0 | 40 newfunction meth 0 1 | 41 call u30 2+a 1 | 42 construct u30 1+a 1
43 callmethod u30,u30 1+a 1 | 44 callstatic meth,u30 1+a 1 | 45 callsuper mn,u30 1+a 1
46 callproperty mn,u30 1+a 1 | 47 returnvoid - 0 0 | 48 returnvalue - 1 0 | 49 constructsuper u30 1+a 0
4A constructprop mn,u30 1+a 1 | 4C callproplex mn,u30 1+a 1 | 4E callsupervoid mn,u30 1+a 0
4F callpropvoid mn,u30 1+a 0 | 50 sxi1 - 1 1 | 51 sxi8 - 1 1 | 52 sxi16 - 1 1 | 53 applytype u30 1+a 1
55 newobject u30 2a 1 | 56 newarray u30 a 1 | 57 newactivation - 0 1 | 58 newclass cls 1 1
59 getdescendants mn 1 1 | 5A newcatch u30 0 1 | 5D findpropstrict mn 0 1 | 5E findproperty mn 0 1
5F finddef mn 0 1 | 60 getlex mn 0 1 | 61 setproperty mn 2 0 | 62 getlocal u30 0 1 | 63 setlocal u30 1 0
64 getglobalscope - 0 1 | 65 getscopeobject u8 0 1 | 66 getproperty mn 1 1 | 67 getouterscope u30 0 1
68 initproperty mn 2 0 | 6A deleteproperty mn 1 1 | 6C getslot u30 1 1 | 6D setslot u30 2 0
6E getglobalslot u30 0 1 | 6F setglobalslot u30 1 0 | 70 convert_s - 1 1 | 71 esc_xelem - 1 1
72 esc_xattr - 1 1 | 73 convert_i - 1 1 | 74 convert_u - 1 1 | 75 convert_d - 1 1 | 76 convert_b - 1 1
77 convert_o - 1 1 | 78 checkfilter - 1 1 | 80 coerce mn 1 1 | 81 coerce_b - 1 1 | 82 coerce_a - 1 1
83 coerce_i - 1 1 | 84 coerce_d - 1 1 | 85 coerce_s - 1 1 | 86 astype mn 1 1 | 87 astypelate - 2 1
88 coerce_u - 1 1 | 89 coerce_o - 1 1 | 90 negate - 1 1 | 91 increment - 1 1 | 92 inclocal u30 0 0
93 decrement - 1 1 | 94 declocal u30 0 0 | 95 typeof - 1 1 | 96 not - 1 1 | 97 bitnot - 1 1 | A0 add - 2 1
A1 subtract - 2 1 | A2 multiply - 2 1 | A3 divide - 2 1 | A4 modulo - 2 1 | A5 lshift - 2 1 | A6 rshift - 2 1
A7 urshift - 2 1 | A8 bitand - 2 1 | A9 bitor - 2 1 | AA bitxor - 2 1 | AB equals - 2 1 | AC strictequals - 2 1
AD lessthan - 2 1 | AE lessequals - 2 1 | AF greaterthan - 2 1 | B0 greaterequals - 2 1 | B1 instanceof - 2 1
B2 istype mn 1 1 | B3 istypelate - 2 1 | B4 in - 2 1 | C0 increment_i - 1 1 | C1 decrement_i - 1 1
C2 inclocal_i u30 0 0 | C3 declocal_i u30 0 0 | C4 negate_i - 1 1 | C5 add_i - 2 1 | C6 subtract_i - 2 1
C7 multiply_i - 2 1 | D0 getlocal_0 - 0 1 | D1 getlocal_1 - 0 1 | D2 getlocal_2 - 0 1 | D3 getlocal_3 - 0 1
D4 setlocal_0 - 1 0 | D5 setlocal_1 - 1 0 | D6 setlocal_2 - 1 0 | D7 setlocal_3 - 1 0
EF debug u8,u30,u8,u30 0 0 | F0 debugline u30 0 0 | F1 debugfile str 0 0 | F2 bkptline u30 0 0 | F3 timestamp - 0 0
"""
for _item in _TABLE.replace("\n", "|").split("|"):
    if _item.strip():
        _c, _n, _k, _po, _pu = _item.split()
        OPS[int(_c, 16)] = (_n, () if _k == "-" else tuple(_k.split(",")), _po, int(_pu))
OPCODE = {v[0]: k for k, v in OPS.items()}


class ABC:
    def __init__(self, b):
        r = Reader(b)
        self.minor, self.major = r.u16(), r.u16()
        n = r.u30(); self.ints = [0] + [r.s32() for _ in range(max(0, n - 1))]
        n = r.u30(); self.uints = [0] + [r.u30() for _ in range(max(0, n - 1))]
        n = r.u30(); self.doubles = [float("nan")] + [r.d64() for _ in range(max(0, n - 1))]
        n = r.u30(); self.strings = [None]
        for _ in range(max(0, n - 1)):
            ln = r.u30(); self.strings.append(b[r.p:r.p + ln].decode("utf-8", "surrogateescape")); r.p += ln
        n = r.u30(); self.namespaces = [None] + [(r.u8(), r.u30()) for _ in range(max(0, n - 1))]
        n = r.u30(); self.nssets = [None]
        for _ in range(max(0, n - 1)):
            self.nssets.append([r.u30() for _ in range(r.u30())])
        n = r.u30(); self.multinames = [None]
        for _ in range(max(0, n - 1)):
            k = r.u8()
            if k in (0x07, 0x0D, 0x09, 0x0E):  # QName(ns, name) / Multiname(name, nsset)
                d = (r.u30(), r.u30())
            elif k in (0x0F, 0x10, 0x1B, 0x1C):  # RTQName(name) / MultinameL(nsset)
                d = (r.u30(),)
            elif k in (0x11, 0x12):  # RTQNameL
                d = ()
            elif k == 0x1D:  # TypeName(qname, params)
                q = r.u30(); d = (q, [r.u30() for _ in range(r.u30())])
            else:
                raise ValueError(f"multiname kind {k:#x} at {r.p}")
            self.multinames.append((k, d))
        self.methods = []
        for _ in range(r.u30()):
            pc = r.u30(); ret = r.u30(); params = [r.u30() for _ in range(pc)]
            name = r.u30(); flags = r.u8()
            opts = [(r.u30(), r.u8()) for _ in range(r.u30())] if flags & 0x08 else None
            pnames = [r.u30() for _ in range(pc)] if flags & 0x80 else None
            self.methods.append(dict(ret=ret, params=params, name=name, flags=flags, opts=opts, pnames=pnames))
        self.metadata = []
        for _ in range(r.u30()):
            name = r.u30(); c = r.u30()
            self.metadata.append((name, [r.u30() for _ in range(c)], [r.u30() for _ in range(c)]))
        nc = r.u30()
        self.instances = []
        for _ in range(nc):
            name = r.u30(); sup = r.u30(); flags = r.u8()
            pns = r.u30() if flags & 0x08 else None
            intf = [r.u30() for _ in range(r.u30())]
            iinit = r.u30()
            self.instances.append(dict(name=name, sup=sup, flags=flags, pns=pns, intf=intf, iinit=iinit,
                                       traits=self._traits(r)))
        self.classes = [dict(cinit=r.u30(), traits=self._traits(r)) for _ in range(nc)]
        self.scripts = [dict(init=r.u30(), traits=self._traits(r)) for _ in range(r.u30())]
        self.bodies = []
        for _ in range(r.u30()):
            m = r.u30(); ms = r.u30(); lc = r.u30(); isd = r.u30(); msd = r.u30()
            cl = r.u30(); code = bytes(b[r.p:r.p + cl]); r.p += cl
            exc = [[r.u30() for _ in range(5)] for _ in range(r.u30())]  # from, to, target, type, var
            self.bodies.append(dict(method=m, max_stack=ms, locals=lc, init_scope=isd, max_scope=msd,
                                    code=code, exc=exc, traits=self._traits(r)))
        if r.p != len(b):
            raise ValueError(f"ABC parse ended at {r.p} of {len(b)}")
        self.body_of = {bd["method"]: bd for bd in self.bodies}

    @staticmethod
    def _traits(r):
        out = []
        for _ in range(r.u30()):
            name = r.u30(); kb = r.u8(); kind = kb & 0x0F
            if kind in (0, 6):  # slot/const: slot_id, type, vindex[, vkind]
                a = r.u30(); t = r.u30(); vi = r.u30()
                d = (a, t, vi, r.u8() if vi else None)
            elif kind in (1, 2, 3, 4, 5):  # method/getter/setter/class/function: id, index
                d = (r.u30(), r.u30())
            else:
                raise ValueError(f"trait kind {kind}")
            md = [r.u30() for _ in range(r.u30())] if kb & 0x40 else None
            out.append(dict(name=name, kb=kb, data=d, md=md))
        return out

    # ---- writing
    @staticmethod
    def _wtraits(o, traits):
        o += enc_u30(len(traits))
        for t in traits:
            o += enc_u30(t["name"]); o.append(t["kb"])
            if t["kb"] & 0x0F in (0, 6):
                a, ty, vi, vk = t["data"]
                o += enc_u30(a) + enc_u30(ty) + enc_u30(vi)
                if vi:
                    o.append(vk)
            else:
                o += enc_u30(t["data"][0]) + enc_u30(t["data"][1])
            if t["kb"] & 0x40:
                o += enc_u30(len(t["md"])) + b"".join(enc_u30(x) for x in t["md"])

    def serialize(self):
        o = bytearray(struct.pack("<HH", self.minor, self.major))

        def pool(lst, write):
            o.extend(enc_u30(len(lst) if len(lst) > 1 else 0))
            for x in lst[1:]:
                write(x)
        pool(self.ints, lambda v: o.extend(enc_u30(v)))
        pool(self.uints, lambda v: o.extend(enc_u30(v)))
        pool(self.doubles, lambda v: o.extend(struct.pack("<d", v)))

        def wstr(s):
            e = s.encode("utf-8", "surrogateescape"); o.extend(enc_u30(len(e)) + e)
        pool(self.strings, wstr)
        pool(self.namespaces, lambda ns: o.extend(bytes([ns[0]]) + enc_u30(ns[1])))
        pool(self.nssets, lambda s: o.extend(enc_u30(len(s)) + b"".join(enc_u30(x) for x in s)))

        def wmn(m):
            k, d = m
            o.append(k)
            if k == 0x1D:
                o.extend(enc_u30(d[0]) + enc_u30(len(d[1])) + b"".join(enc_u30(x) for x in d[1]))
            else:
                o.extend(b"".join(enc_u30(x) for x in d))
        pool(self.multinames, wmn)
        o += enc_u30(len(self.methods))
        for m in self.methods:
            o += enc_u30(len(m["params"])) + enc_u30(m["ret"]) + b"".join(enc_u30(x) for x in m["params"])
            o += enc_u30(m["name"]); o.append(m["flags"])
            if m["flags"] & 0x08:
                o += enc_u30(len(m["opts"]))
                for v, k in m["opts"]:
                    o += enc_u30(v); o.append(k)
            if m["flags"] & 0x80:
                o += b"".join(enc_u30(x) for x in m["pnames"])
        o += enc_u30(len(self.metadata))
        for name, ks, vs in self.metadata:
            o += enc_u30(name) + enc_u30(len(ks)) + b"".join(enc_u30(x) for x in ks + vs)
        o += enc_u30(len(self.instances))
        for it in self.instances:
            o += enc_u30(it["name"]) + enc_u30(it["sup"]); o.append(it["flags"])
            if it["flags"] & 0x08:
                o += enc_u30(it["pns"])
            o += enc_u30(len(it["intf"])) + b"".join(enc_u30(x) for x in it["intf"]) + enc_u30(it["iinit"])
            self._wtraits(o, it["traits"])
        for c in self.classes:
            o += enc_u30(c["cinit"]); self._wtraits(o, c["traits"])
        o += enc_u30(len(self.scripts))
        for s in self.scripts:
            o += enc_u30(s["init"]); self._wtraits(o, s["traits"])
        o += enc_u30(len(self.bodies))
        for bd in self.bodies:
            o += b"".join(enc_u30(bd[k]) for k in ("method", "max_stack", "locals", "init_scope", "max_scope"))
            o += enc_u30(len(bd["code"])) + bd["code"] + enc_u30(len(bd["exc"]))
            o += b"".join(enc_u30(x) for e in bd["exc"] for x in e)
            self._wtraits(o, bd["traits"])
        return bytes(o)

    # ---- pools: find an entry, or append it
    def string(self, s):
        try:
            return self.strings.index(s, 1)
        except ValueError:
            self.strings.append(s)
            return len(self.strings) - 1

    def int_const(self, v):
        try:
            return self.ints.index(v, 1)
        except ValueError:
            self.ints.append(v)
            return len(self.ints) - 1

    def namespace(self, uri, kind=0x16):
        """Namespace index; 0x16 = package namespace ("" = public)."""
        for i, ns in enumerate(self.namespaces):
            if ns and ns[0] == kind and (self.strings[ns[1]] if ns[1] else "") == uri:
                return i
        self.namespaces.append((kind, self.string(uri)))
        return len(self.namespaces) - 1

    def qname(self, uri, name):
        """QName multiname index for package `uri` ("" = public) and `name`."""
        ns = self.namespace(uri)
        for i, m in enumerate(self.multinames):
            if m and m[0] == 0x07 and m[1][0] == ns and m[1][1] and self.strings[m[1][1]] == name:
                return i
        self.multinames.append((0x07, (ns, self.string(name))))
        return len(self.multinames) - 1

    # ---- names
    def ns_name(self, i):
        if not i:
            return "*"
        return self.strings[self.namespaces[i][1]] if self.namespaces[i][1] else ""

    def mn(self, i):
        if not i:
            return "*"
        k, d = self.multinames[i]
        if k in (0x07, 0x0D):
            ns = self.ns_name(d[0]); nm = self.strings[d[1]] if d[1] else "*"
            return f"{ns}::{nm}" if ns else nm
        if k in (0x09, 0x0E):
            return self.strings[d[0]] if d[0] else "*"
        if k in (0x0F, 0x10):
            return "rt::" + (self.strings[d[0]] or "")
        if k == 0x1D:
            return f"{self.mn(d[0])}.<{','.join(self.mn(x) for x in d[1])}>"
        return "[]"  # runtime name (MultinameL / RTQNameL): obj[expr]

    def short(self, i):
        """The bare name of a multiname (no namespace)."""
        if not i:
            return "*"
        k, d = self.multinames[i]
        if k in (0x07, 0x0D):
            return self.strings[d[1]] if d[1] else "*"
        if k in (0x09, 0x0E):
            return self.strings[d[0]] if d[0] else "*"
        return self.mn(i)

    def runtime_parts(self, i):
        """Extra stack operands a multiname takes at run time (namespace and/or name)."""
        k = self.multinames[i][0] if i else 0
        return {0x0F: 1, 0x10: 1, 0x11: 2, 0x12: 2, 0x1B: 1, 0x1C: 1}.get(k, 0)

    def owners(self):
        """method index -> 'Class.method' for every class method, getter, setter, ctor."""
        out = {}
        for i, it in enumerate(self.instances):
            cn = self.mn(it["name"])
            out[it["iinit"]] = cn + ".<init>"
            out[self.classes[i]["cinit"]] = cn + ".<cinit>"
            for lab, ts in (("", it["traits"]), ("static ", self.classes[i]["traits"])):
                for t in ts:
                    if t["kb"] & 0x0F in (1, 2, 3):
                        kind = {2: " (get)", 3: " (set)"}.get(t["kb"] & 0x0F, "")
                        out[t["data"][1]] = f"{cn}.{lab}{self.short(t['name'])}{kind}"
        return out

    def add_method(self, cls, name, params, code, max_stack, ret=0, like=None, exceptions=()):
        """Add a public instance method `name` to class `cls` (short or full name): a method_info,
        a body and a method trait (kind 1, disp_id 0). `params` are type multiname indexes,
        `code` the assembled bytes; locals = params + 1 (this). The scope depths are copied from
        method `like` of the same class (a sibling). Returns the new method index."""
        ci = next(i for i, it in enumerate(self.instances)
                  if self.mn(it["name"]) == cls or self.mn(it["name"]).endswith("::" + cls))
        if any(self.short(t["name"]) == name for t in self.instances[ci]["traits"]):
            raise ValueError(f"{cls}.{name} exists already")
        sib = self.body_of[self.find_method(cls, like)] if like else None
        mi = len(self.methods)
        self.methods.append(dict(ret=ret, params=list(params), name=self.string(name), flags=0,
                                 opts=None, pnames=None))
        body = dict(method=mi, max_stack=max_stack, locals=len(params) + 1,
                    init_scope=sib["init_scope"] if sib else 0, max_scope=sib["max_scope"] if sib else 1,
                    code=code, exc=[list(e) for e in exceptions], traits=[])
        self.bodies.append(body)
        self.body_of[mi] = body
        self.instances[ci]["traits"].append(dict(name=self.qname("", name), kb=0x01, data=(0, mi), md=None))
        return mi

    def add_slot(self, cls, name, type_mn=0):
        """Add a public instance var `name` (type multiname `type_mn`, 0 = *) to class `cls`, slot id
        0 (the VM assigns one), no default value. Returns its trait name (a QName index)."""
        ci = next(i for i, it in enumerate(self.instances)
                  if self.mn(it["name"]) == cls or self.mn(it["name"]).endswith("::" + cls))
        if any(self.short(t["name"]) == name for t in self.instances[ci]["traits"]):
            raise ValueError(f"{cls}.{name} exists already")
        qn = self.qname("", name)
        self.instances[ci]["traits"].append(dict(name=qn, kb=0x00, data=(0, type_mn, 0, None), md=None))
        return qn

    def find_method(self, cls, name):
        """Method index of instance/static method `name` of class `cls` (short or full name)."""
        for i, it in enumerate(self.instances):
            full = self.mn(it["name"])
            if full != cls and not full.endswith("::" + cls):
                continue
            for t in it["traits"] + self.classes[i]["traits"]:
                if t["kb"] & 0x0F == 1 and self.short(t["name"]) == name:
                    return t["data"][1]
        raise KeyError(f"{cls}.{name}")


# ---- code
def decode(code):
    """Yield (offset, opcode, name, operands, next_offset) for each instruction."""
    r = Reader(code)
    while r.p < len(code):
        off = r.p
        op = r.u8()
        if op not in OPS:
            raise ValueError(f"bad opcode {op:#x} at {off}")
        name, kinds = OPS[op][:2]
        args = []
        for k in kinds:
            if k == "u8":
                args.append(r.u8())
            elif k == "s24":
                args.append(r.s24())
            elif k == "sw":
                default = r.s24(); n = r.u30()
                args.append((default, [r.s24() for _ in range(n + 1)]))
            else:
                args.append(r.u30())
        yield off, op, name, args, r.p


def branch_targets(off, op, args, nxt):
    """Absolute targets of a branch (relative to the next instruction; lookupswitch: to itself)."""
    kinds = OPS[op][1]
    if kinds == ("s24",):
        return [nxt + args[0]]
    if kinds == ("sw",):
        return [off + args[0][0]] + [off + x for x in args[0][1]]
    return []


def encode(op, args):
    out = bytearray([op])
    for k, a in zip(OPS[op][1], args):
        if k == "u8":
            out.append(a & 0xFF)
        elif k == "s24":
            out += enc_s24(a)
        elif k == "sw":
            out += enc_s24(a[0]) + enc_u30(len(a[1]) - 1) + b"".join(enc_s24(x) for x in a[1])
        else:
            out += enc_u30(a)
    return bytes(out)


def assemble(items):
    """items: ("name", operand...) instructions and ("@label",) markers; branch operands are
    label names. Returns (code bytes, {label: offset})."""
    sizes, labels, pos = [], {}, 0
    for it in items:  # pass 1: offsets (branch operands are fixed-width s24)
        if it[0].startswith("@"):
            labels[it[0]] = pos
            sizes.append(0)
            continue
        op = OPCODE[it[0]]
        args = [0 if k == "s24" else a for k, a in zip(OPS[op][1], it[1:])]
        sizes.append(len(encode(op, args)))
        pos += sizes[-1]
    out, pos = bytearray(), 0
    for it, size in zip(items, sizes):
        if it[0].startswith("@"):
            continue
        op = OPCODE[it[0]]
        args = [labels[a] - (pos + size) if k == "s24" else a for k, a in zip(OPS[op][1], it[1:])]
        out += encode(op, args)
        pos += size
    return bytes(out), labels


def insert_code(body, at, new, exceptions=()):
    """Insert `new` bytes before the instruction at offset `at` of a method body, fixing every
    branch, lookupswitch and exception range that crosses it. A branch to `at` lands on the new
    code. `exceptions`: extra [from, to, target, type, var] entries with offsets relative to `new`.
    Mutates body; returns nothing."""
    code, delta = body["code"], len(new)
    starts = {off for off, *_ in decode(code)}
    if at not in starts:
        raise ValueError(f"offset {at} is not an instruction boundary")

    def moved(o):  # new offset of an old offset; `at` itself stays (it is where `new` starts)
        return o if o <= at else o + delta

    out = bytearray()
    for off, op, name, args, nxt in decode(code):
        if off == at:
            out += new
        noff = off if off < at else off + delta
        kinds = OPS[op][1]
        if kinds == ("s24",):
            tgt = moved(nxt + args[0])
            nnxt = noff + (nxt - off)
            out += encode(op, [tgt - nnxt])
        elif kinds == ("sw",):
            default, cases = args[0]
            out += encode(op, [(moved(off + default) - noff, [moved(off + c) - noff for c in cases])])
        else:
            out += code[off:nxt]
    if at == len(code):
        out += new
    exc = []
    for frm, to, tgt, ty, var in body["exc"]:
        # a try range that contains `at` grows to cover the inserted code
        exc.append([frm if frm <= at else frm + delta, to if to < at else to + delta, moved(tgt), ty, var])
    body["exc"] = [[e[0] + at, e[1] + at, e[2] + at, e[3], e[4]] for e in exceptions] + exc
    body["code"] = bytes(out)


def stack_effect(abc, op, args):
    name, kinds, pops, pushes = OPS[op]
    rt = sum(abc.runtime_parts(a) for k, a in zip(kinds, args) if k == "mn")
    argc = args[-1] if kinds and kinds[-1] == "u30" and pops not in ("0", "1", "2") else 0
    p = {"2+a": 2 + argc, "1+a": 1 + argc, "2a": 2 * argc, "a": argc}.get(pops)
    return (int(pops) if p is None else p) + rt, pushes


def check_body(abc, bd):
    """Static check of one method body, like the player's verifier does for stack and scope:
    every path agrees on stack/scope depth, nothing underflows, and the declared max_stack /
    max_scope / local_count are big enough. Returns a list of problems (empty = fine)."""
    code = bd["code"]
    ins = {off: (op, name, args, nxt) for off, op, name, args, nxt in decode(code)}
    scope_room = bd["max_scope"] - bd["init_scope"]
    state, todo, errs = {}, [(0, 0, 0)], []
    for frm, to, tgt, *_ in bd["exc"]:
        if tgt not in ins:
            errs.append(f"exception target {tgt} not an instruction")
    while todo:
        off, sd, sc = todo.pop()
        if off not in ins:
            errs.append(f"flow to {off}: not an instruction"); continue
        if off in state:
            if state[off] != (sd, sc):
                errs.append(f"@{off}: stack/scope {state[off]} vs {(sd, sc)}")
            continue
        state[off] = (sd, sc)
        op, name, args, nxt = ins[off]
        for frm, to, tgt, *_ in bd["exc"]:
            if frm <= off < to and tgt not in state:
                todo.append((tgt, 1, 0))  # handler: the exception on the stack, scope reset
        pops, pushes = stack_effect(abc, op, args)
        if pops > sd:
            errs.append(f"@{off} {name}: pops {pops} with {sd} on the stack")
        sd = sd - pops + pushes
        if sd > bd["max_stack"]:
            errs.append(f"@{off} {name}: stack {sd} > max_stack {bd['max_stack']}")
        if name in ("pushscope", "pushwith"):
            sc += 1
            if sc > scope_room:
                errs.append(f"@{off}: scope {sc} > room {scope_room}")
        elif name == "popscope":
            sc -= 1
        for k, a in zip(OPS[op][1], args):
            if name.startswith(("getlocal", "setlocal", "kill", "inclocal", "declocal")) and k == "u30" \
                    and a >= bd["locals"]:
                errs.append(f"@{off} {name} {a}: locals {bd['locals']}")
            elif k == "int" and not (1 <= a < len(abc.ints)):
                errs.append(f"@{off} {name}: int index {a} out of range (len {len(abc.ints)})")
            elif k == "uint" and not (1 <= a < len(abc.uints)):
                errs.append(f"@{off} {name}: uint index {a} out of range (len {len(abc.uints)})")
            elif k == "dbl" and not (1 <= a < len(abc.doubles)):
                errs.append(f"@{off} {name}: double index {a} out of range (len {len(abc.doubles)})")
            elif k == "str" and not (0 <= a < len(abc.strings)):
                errs.append(f"@{off} {name}: string index {a} out of range (len {len(abc.strings)})")
            elif k == "ns" and not (1 <= a < len(abc.namespaces)):
                errs.append(f"@{off} {name}: namespace index {a} out of range (len {len(abc.namespaces)})")
            elif k == "mn" and not (0 <= a < len(abc.multinames)):
                errs.append(f"@{off} {name}: multiname index {a} out of range (len {len(abc.multinames)})")
        for n in ("getlocal_", "setlocal_"):
            if name.startswith(n) and int(name[-1]) >= bd["locals"]:
                errs.append(f"@{off} {name}: locals {bd['locals']}")
        for t in branch_targets(off, op, args, nxt):
            todo.append((t, sd, sc))
        if name not in TERMINATORS and nxt < len(code):
            todo.append((nxt, sd, sc))
        elif name not in TERMINATORS:
            errs.append(f"@{off}: falls off the end")
    return errs


def fmt_args(abc, op, args, off, nxt):
    out = []
    for k, a in zip(OPS[op][1], args):
        if k == "mn":
            out.append(abc.mn(a))
        elif k == "str":
            out.append(repr(abc.strings[a]))
        elif k == "int":
            out.append(str(abc.ints[a]))
        elif k == "uint":
            out.append(str(abc.uints[a]))
        elif k == "dbl":
            out.append(f"{abc.doubles[a]:g}")
        elif k == "s24":
            out.append(f"->{nxt + a}")
        elif k == "sw":
            out.append(f"default->{off + a[0]} cases={[off + x for x in a[1]]}")
        else:
            out.append(str(a))
    return " ".join(out)


def disassemble(abc, mi, indent="    "):
    bd = abc.body_of.get(mi)
    if not bd:
        return indent + "(no body)"
    lines = [f"{indent}; max_stack={bd['max_stack']} locals={bd['locals']} "
             f"scope={bd['init_scope']}..{bd['max_scope']} exceptions={bd['exc']}"]
    for off, op, name, args, nxt in decode(bd["code"]):
        lines.append(f"{indent}{off:5d} {name} {fmt_args(abc, op, args, off, nxt)}".rstrip())
    return "\n".join(lines)


# ---- SWF container
def swf_body(data):
    if data[:3] == b"CWS":
        return zlib.decompress(data[8:])
    if data[:3] == b"FWS":
        return data[8:]
    raise ValueError("unsupported SWF (LZMA 'ZWS' not handled)")


def _doabc(body):
    """(tag header start, data start, data length, abc start) of the first DoABC tag."""
    nbits = body[0] >> 3
    p = (5 + nbits * 4 + 7) // 8 + 4
    while p < len(body):
        hdr = p
        cl = struct.unpack_from("<H", body, p)[0]; p += 2
        code, ln = cl >> 6, cl & 0x3F
        if ln == 0x3F:
            ln = struct.unpack_from("<I", body, p)[0]; p += 4
        if code == 82:
            return hdr, p, ln, body.index(b"\0", p + 4) + 1
        p += ln
        if code == 0:
            break
    raise ValueError("no DoABC tag")


def read_swf(data):
    """The ABC of a SWF's (first) DoABC tag."""
    body = swf_body(data)
    hdr, p, ln, abc = _doabc(body)
    return ABC(body[abc:p + ln])


def write_swf(data, abc):
    """`data` with its DoABC tag's code replaced by `abc` (an ABC); returns uncompressed FWS bytes."""
    body = swf_body(data)
    hdr, p, ln, start = _doabc(body)
    tag = body[p:start] + abc.serialize()  # flags + name, then the code
    new = body[:hdr] + struct.pack("<HI", (82 << 6) | 0x3F, len(tag)) + tag + body[p + ln:]
    return b"FWS" + data[3:4] + struct.pack("<I", 8 + len(new)) + new


def _main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    abc = read_swf(open(argv[0], "rb").read())
    cmd, rest = argv[1], argv[2:]
    if cmd == "classes":
        for i, it in enumerate(abc.instances):
            n = abc.mn(it["name"])
            if not rest or rest[0].lower() in n.lower():
                print(f"{i}\t{n}\textends {abc.mn(it['sup'])}")
    elif cmd == "dis":
        kinds = {0: "var", 1: "function", 2: "get", 3: "set", 4: "class", 5: "function", 6: "const"}
        for i, it in enumerate(abc.instances):
            full = abc.mn(it["name"])
            if full != rest[0] and not full.endswith("::" + rest[0]):
                continue
            print(f"class {full} extends {abc.mn(it['sup'])}")
            for label, traits in (("static ", abc.classes[i]["traits"]), ("", it["traits"])):
                for t in traits:
                    k = t["kb"] & 0x0F
                    head = f"  {label}{kinds[k]} {abc.short(t['name'])}"
                    if k in (0, 6):
                        print(f"{head}: {abc.short(t['data'][1])}")
                    elif k in (1, 2, 3):
                        m = abc.methods[t["data"][1]]
                        print(f"{head}({', '.join(abc.short(x) for x in m['params'])}): "
                              f"{abc.short(m['ret'])}  [m{t['data'][1]}]")
                        if len(rest) > 1 and rest[1] in abc.short(t["name"]):
                            print(disassemble(abc, t["data"][1]))
            if len(rest) > 1 and rest[1] in ("<init>", "<cinit>"):
                print(disassemble(abc, it["iinit"] if rest[1] == "<init>" else abc.classes[i]["cinit"]))
    elif cmd == "xref":
        owners, want, hits = abc.owners(), set(rest), {}
        for bd in abc.bodies:
            for off, op, name, args, nxt in decode(bd["code"]):
                for k, a in zip(OPS[op][1], args):
                    word = abc.short(a) if k == "mn" else abc.strings[a] if k == "str" else None
                    if word in want:
                        hits.setdefault(word, set()).add(f"{name} in {owners.get(bd['method'], bd['method'])}")
        for w, hs in hits.items():
            print(f"== {w} ({len(hs)})")
            print("\n".join("   " + h for h in sorted(hs)))
    elif cmd == "check":
        bad = sum(1 for bd in abc.bodies if check_body(abc, bd))
        same = abc.serialize() == ABC(abc.serialize()).serialize()
        print(f"{len(abc.bodies)} bodies, {bad} fail the stack/scope check; re-serialises stably: {same}")


if __name__ == "__main__":
    _main(sys.argv[1:])
