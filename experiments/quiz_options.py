"""Add each game-data quiz entry's three options (data order) and the right one's index to
data/quiz_text.json, from TNinjiaQuestions in the game database (01000000.bin): after the
question string come u32 RightAnswer, then 3 x (option, feedback) u32-length-prefixed strings;
the right option's feedback is "Well done!" / "Correct".
    uv run python experiments/quiz_options.py FILE_OR_URL [--write]"""
import json, os, struct, sys, urllib.request, zlib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import statehook  # noqa

src = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else statehook.ITEMS_URL
raw = urllib.request.urlopen(src, timeout=60).read() if src.startswith("http") else open(src, "rb").read()
d = zlib.decompress(raw) if raw[:1] == b"\x78" else raw
bank_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "quiz_text.json")
bank = json.load(open(bank_path, encoding="utf-8"))


def text_at(p):
    n = struct.unpack_from("<I", d, p)[0]
    if n > 400:
        raise ValueError("not a string")
    return d[p + 4:p + 4 + n].decode("utf-8"), p + 4 + n


ok = bad = 0
for e in bank:
    if e.get("source") != "gamedata":
        continue
    q = e["q"].encode("utf-8")
    at = d.find(struct.pack("<I", len(q)) + q)
    if at < 0:
        bad += 1
        print("not found:", e["level"], e["q"][:50])
        continue
    p = at + 4 + len(q) + 4                      # skip the question and u32 RightAnswer
    try:
        pairs = []
        for _ in range(3):
            opt, p = text_at(p)
            fb, p = text_at(p)
            pairs.append((opt, fb))
    except Exception as ex:
        bad += 1
        print("parse failed:", e["level"], ex)
        continue
    right = [i for i, (o, f) in enumerate(pairs) if f.strip().lower().startswith(("well done", "correct"))]
    opts = [o for o, _ in pairs]
    if len(right) != 1 or opts[right[0]].strip() != e["a"].strip():
        bad += 1
        print("mismatch:", e["level"], opts, [f for _, f in pairs], e["a"])
        continue
    e["options"], e["correct"] = opts, right[0]
    ok += 1
print(f"{ok} entries with options, {bad} problems")
print(json.dumps([x for x in bank if x.get("level") == 95], ensure_ascii=False))
if "--write" in sys.argv:
    json.dump(bank, open(bank_path, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("written", bank_path)
