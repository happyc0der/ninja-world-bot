"""Minimal SWF/ABC reader: find a class constant's value and where it's stored.

Used by fpsboost to change the loader's STAGE_FrameRate constant in memory.
Only reads the constant pool and traits (enough to locate a const's value);
bytecode is not decoded.
"""
import struct
import zlib


class Reader:
    def __init__(self, b, pos=0):
        self.b, self.p = b, pos

    def u8(self):
        v = self.b[self.p]; self.p += 1; return v

    def u16(self):
        v = struct.unpack_from("<H", self.b, self.p)[0]; self.p += 2; return v

    def u30(self):
        v = 0
        for i in range(5):
            byte = self.b[self.p]; self.p += 1
            v |= (byte & 0x7F) << (7 * i)
            if not byte & 0x80:
                break
        return v

    def s32(self):
        start = self.p
        v = self.u30()
        nbytes = self.p - start
        bits = 7 * nbytes
        if bits < 32 and v & (1 << (bits - 1)):
            v -= 1 << bits
        return v & 0xFFFFFFFF if v >= 0 else v

    def d64(self):
        v = struct.unpack_from("<d", self.b, self.p)[0]; self.p += 8; return v


def swf_body(data):
    if data[:3] == b"CWS":
        return zlib.decompress(data[8:])
    if data[:3] == b"FWS":
        return data[8:]
    raise ValueError("unsupported SWF")


def tags(body):
    nbits = body[0] >> 3
    p = (5 + nbits * 4 + 7) // 8 + 4
    while p < len(body):
        code_len = struct.unpack_from("<H", body, p)[0]; p += 2
        code, ln = code_len >> 6, code_len & 0x3F
        if ln == 0x3F:
            ln = struct.unpack_from("<I", body, p)[0]; p += 4
        yield code, p, ln
        p += ln
        if code == 0:
            break


def parse_abc(b, start):
    r = Reader(b, start)
    r.u16(); r.u16()  # minor, major
    ints = [0] + [None] * 0
    int_count_pos = r.p
    n = r.u30(); ints = [0]; int_pos = [None]
    for _ in range(max(0, n - 1)):
        int_pos.append(r.p); ints.append(r.s32())
    int_end = r.p
    n = r.u30(); uints = [0]; uint_pos = [None]
    for _ in range(max(0, n - 1)):
        uint_pos.append(r.p); uints.append(r.u30())
    dbl_count_pos = r.p
    n = r.u30(); doubles = [0.0]; dbl_pos = [None]
    for _ in range(max(0, n - 1)):
        dbl_pos.append(r.p); doubles.append(r.d64())
    dbl_end = r.p
    n = r.u30(); strings = [""]; str_pos = [None]
    for _ in range(max(0, n - 1)):
        str_pos.append(r.p)
        ln = r.u30(); strings.append(b[r.p:r.p + ln].decode("utf-8", "replace")); r.p += ln
    n = r.u30()
    for _ in range(max(0, n - 1)):
        r.u8(); r.u30()
    n = r.u30()
    for _ in range(max(0, n - 1)):
        for _ in range(r.u30()):
            r.u30()
    n = r.u30(); mn_name = [None]
    for _ in range(max(0, n - 1)):
        k = r.u8()
        name = None
        if k in (0x07, 0x0D):
            r.u30(); name = r.u30()
        elif k in (0x0F, 0x10):
            name = r.u30()
        elif k in (0x11, 0x12):
            pass
        elif k in (0x09, 0x0E):
            name = r.u30(); r.u30()
        elif k in (0x1B, 0x1C):
            r.u30()
        elif k == 0x1D:
            r.u30()
            for _ in range(r.u30()):
                r.u30()
        else:
            raise ValueError(f"multiname kind {k:#x}")
        mn_name.append(strings[name] if name else None)
    pools = dict(ints=ints, int_pos=int_pos, uints=uints, uint_pos=uint_pos, doubles=doubles,
                 dbl_pos=dbl_pos, strings=strings, str_pos=str_pos, mn_name=mn_name, int_count_pos=int_count_pos,
                 int_end=int_end, dbl_count_pos=dbl_count_pos, dbl_end=dbl_end)
    # methods
    n_methods = r.u30()
    for _ in range(n_methods):
        pc = r.u30(); r.u30()
        for _ in range(pc):
            r.u30()
        r.u30()
        flags = r.u8()
        if flags & 0x08:
            for _ in range(r.u30()):
                r.u30(); r.u8()
        if flags & 0x80:
            for _ in range(pc):
                r.u30()
    for _ in range(r.u30()):  # metadata
        r.u30()
        c = r.u30()
        for _ in range(2 * c):
            r.u30()
    consts = []

    def traits(owner):
        for _ in range(r.u30()):
            name = mn_name[r.u30()]
            kb = r.u8(); kind = kb & 0x0F
            if kind in (0, 6):  # slot / const
                r.u30(); r.u30()
                vpos = r.p
                vindex = r.u30()
                vkind = r.u8() if vindex else None
                consts.append(dict(owner=owner, name=name, vindex=vindex, vkind=vkind, vpos=vpos))
            elif kind in (1, 2, 3):
                r.u30(); r.u30()
            elif kind == 4:
                r.u30(); r.u30()
            elif kind == 5:
                r.u30(); r.u30()
            if kb & 0x40:
                for _ in range(r.u30()):
                    r.u30()

    n_classes = r.u30()
    inst_names = []
    for _ in range(n_classes):
        nm = mn_name[r.u30()]; inst_names.append(nm); r.u30()
        flags = r.u8()
        if flags & 0x08:
            r.u30()
        for _ in range(r.u30()):
            r.u30()
        r.u30()
        traits(nm + " (instance)")
    for i in range(n_classes):
        r.u30()
        traits(inst_names[i] + " (static)")
    return pools, consts


def find_const(body, name):
    for code, pos, ln in tags(body):
        if code == 82:  # DoABC
            p = pos + 4
            while body[p] != 0:
                p += 1
            abc = p + 1
            pools, consts = parse_abc(body, abc)
            for c in consts:
                if c["name"] == name:
                    return pools, c
    return None, None


def enc_u30(v):
    out = bytearray()
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def u30_len(b, p):
    n = 1
    while b[p + n - 1] & 0x80:
        n += 1
    return n


def set_int_consts(data, wanted):
    """Give class constants new int values without touching shared pool entries.

    wanted = {(owner_class, const_name): value}. Each value is appended to the
    ABC int pool and the const's trait is repointed at it (pool entries are shared
    by every constant with the same value, so they can't be edited in place).
    Returns (new SWF bytes as FWS, {key: old_value}).
    """
    body = bytearray(swf_body(data))
    done = {}
    for code, tpos, ln in list(tags(bytes(body))):
        if code != 82:
            continue
        p = tpos + 4
        while body[p] != 0:
            p += 1
        abc = p + 1
        pools, consts = parse_abc(bytes(body), abc)
        hits = [c for c in consts if (c["owner"].split(" ")[0], c["name"]) in wanted and c["vkind"] == 0x03]
        if not hits:
            continue
        edits = []  # (pos, old_len, new_bytes)
        n = len(pools["ints"])
        new_vals = []
        for c in hits:
            key = (c["owner"].split(" ")[0], c["name"])
            done[key] = pools["ints"][c["vindex"]]
            idx = n + len(new_vals)
            new_vals.append(wanted[key])
            edits.append((c["vpos"], u30_len(body, c["vpos"]), enc_u30(idx)))
        extra = b"".join(enc_u30(v & 0xFFFFFFFF if v < 0 else v) for v in new_vals)
        edits.append((pools["int_end"], 0, extra))
        edits.append((pools["int_count_pos"], u30_len(body, pools["int_count_pos"]), enc_u30(n + len(new_vals))))
        delta = 0
        for pos, old_len, new in sorted(edits, key=lambda e: -e[0]):
            body[pos:pos + old_len] = new
            delta += len(new) - old_len
        # fix this DoABC tag's length (long-form header: 2-byte code/len + 4-byte length)
        hdr = tpos - 6
        code_len = struct.unpack_from("<H", body, hdr)[0]
        if code_len & 0x3F != 0x3F:
            raise ValueError("short DoABC header")
        struct.pack_into("<I", body, hdr + 2, ln + delta)
        break
    out = b"FWS" + data[3:4] + struct.pack("<I", 8 + len(body)) + bytes(body)
    return out, done


def edit_abc(data, fn):
    """Apply fn(body, pools, consts) -> [(pos, old_len, new_bytes)] to the first DoABC
    tag and fix that tag's length. Returns new FWS bytes."""
    body = bytearray(swf_body(data))
    for code, tpos, ln in list(tags(bytes(body))):
        if code != 82:
            continue
        p = tpos + 4
        while body[p] != 0:
            p += 1
        pools, consts = parse_abc(bytes(body), p + 1)
        edits = fn(body, pools, consts)
        delta = 0
        for pos, old_len, new in sorted(edits, key=lambda e: -e[0]):
            body[pos:pos + old_len] = new
            delta += len(new) - old_len
        hdr = tpos - 6
        if struct.unpack_from("<H", body, hdr)[0] & 0x3F != 0x3F:
            raise ValueError("short DoABC header")
        struct.pack_into("<I", body, hdr + 2, ln + delta)
        break
    return b"FWS" + data[3:4] + struct.pack("<I", 8 + len(body)) + bytes(body)


def replace_strings(data, mapping):
    """Replace whole string-pool entries, e.g. {"BEST": "MEDIUM"} (every use of that name)."""
    def fn(body, pools, consts):
        out = []
        for i, st in enumerate(pools["strings"]):
            if i and st in mapping:
                pos = pools["str_pos"][i]
                old_len = u30_len(body, pos) + len(st.encode())
                new = mapping[st].encode()
                out.append((pos, old_len, enc_u30(len(new)) + new))
        return out
    return edit_abc(data, fn)
