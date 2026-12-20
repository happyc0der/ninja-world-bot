"""Sakura's Q&A (Functions -> Help -> Sakura's Q&A): the level-up trivia questions.

Each correct answer pays silver. New questions unlock as the character levels up.
Known questions (data/quiz.json + images) are answered by matching the question and
answer images on screen. Otherwise the question and its three options are read with OCR and
looked up in data/quiz_text.json; a question not there is put to the local Ollama model
(gemma4:12b, Naruto trivia, ~2 of 3 right in a test), and its pick is logged with
source "llm" in quiz_text.json for review (Keshav 2026-10-21: "every time i level up it should
go and do the question"). If Ollama isn't reachable, the question is saved to
data/quiz/pending/ as before. The level is remembered only once no question is left, so an
unanswered one is retried.
"""
import json
import os
import time

import cv2
import numpy as np
from PIL import Image

import ui
import vision


def _known_level():
    """The server's level, or the last one it gave (progression keeps it; levels never go down):
    the town OCR of the level corner reads nothing at times (10-25 09:59 sellstale was "stuck")."""
    import progression
    try:
        return progression.level()
    except Exception:
        return None

NAME = "quiz"
EVERY = 600
LEVEL_FILE = __import__("os").path.join(__import__("os").path.dirname(__import__("os").path.dirname(
    __import__("os").path.abspath(__file__))), "data", "quiz_level.json")


def _last_level():
    import json
    try:
        return json.load(open(LEVEL_FILE, encoding="utf-8")).get("level")
    except FileNotFoundError:
        return None


TRIES = os.path.join(os.path.dirname(LEVEL_FILE), "quiz_tries.json")
MAX_TRIES = 3          # an unreadable question is opened at most this often a day per level


def _tries(level):
    from bot import server_day
    try:
        d = json.load(open(TRIES, encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    return d.get(str(level), 0) if d.get("day") == server_day() else 0


def _note_try(level):
    from bot import server_day
    try:
        d = json.load(open(TRIES, encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    if d.get("day") != server_day():
        d = {"day": server_day()}
    d[str(level)] = d.get(str(level), 0) + 1
    json.dump(d, open(TRIES, "w", encoding="utf-8"))


def ready(bot):
    """The server first (docs/state-db-plan.md): SC_NarutoHelper_Progress_Ret (every login, kept
    across reloads by state.py) says whether a question is waiting and its level; a question the
    bot couldn't read is tried MAX_TRIES times a day per level (10-25 after Lv100 one such question
    opened Help 81 times a day). Without that message: open Help only when the level shown in town
    changed since the last answered round (Keshav: new questions come only with a level-up)."""
    import state
    p = state.latest("SC_NarutoHelper_Progress_Ret")
    if p and "waiting" in p and not p.get("error"):
        if not p["waiting"]:
            return False
        try:
            saved = json.load(open(LEVEL_FILE, encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
        if saved.get("t", 0) > p["_t"] and (saved.get("level") or 0) >= p["level"]:
            return False                      # answered since this snapshot was sent
        return _tries(p["level"]) < MAX_TRIES
    import statehook
    level = statehook.level()
    return level is not None and level != _last_level()
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BANK = os.path.join(HERE, "data", "quiz.json")
PENDING = os.path.join(HERE, "data", "quiz", "pending")

QA_TAB = (904, 164)
QUESTION_BOX = (425, 212, 1000, 244)
OPTION_Y = [302, 336, 368]
CHECKBOX_X = 455
OPTION_BOX_X = (470, 760)
CONFIRM = (862, 471)


def _gray(img):
    return cv2.cvtColor(np.asarray(img.convert("RGB")), cv2.COLOR_RGB2GRAY)


def _same(a, b, thr=0.9):
    """Text crops compared in grayscale (they are the same size)."""
    ga, gb = _gray(a), _gray(b)
    if ga.shape != gb.shape:
        gb = cv2.resize(gb, (ga.shape[1], ga.shape[0]))
    return float(cv2.matchTemplate(ga, gb, cv2.TM_CCOEFF_NORMED)[0][0]) >= thr


TEXT_BANK = os.path.join(HERE, "data", "quiz_text.json")
LLM_BANK = os.path.join(HERE, "data", "quiz_llm.json")


def _norm(t):
    return "".join(ch for ch in t.lower() if ch.isalnum())


def _ratio(a, b):
    import difflib
    return difflib.SequenceMatcher(None, _norm(a), _norm(b)).ratio()


def _text_bank():
    out = []
    for p in (TEXT_BANK, LLM_BANK):
        try:
            with open(p, encoding="utf-8") as f:
                out.extend(json.load(f))
        except (OSError, ValueError):
            pass
    return out


def _ask_llm(question, options):
    """Index of the option the configured Ollama model picks, or None (disabled / down / unclear)."""
    import urllib.request
    import config
    url = config.get("integrations.quiz_ollama_url")
    if not url:
        return None
    model = config.get("integrations.quiz_ollama_model") or "gemma4:12b"
    prompt = ("Naruto anime trivia. Answer with only the number (1, 2 or 3) of the correct option.\n"
              f"Question: {question}\n" + "\n".join(f"{i + 1}. {o}" for i, o in enumerate(options)))
    body = json.dumps({"model": model, "prompt": prompt, "stream": False, "think": False,
                       "options": {"temperature": 0}}).encode()
    try:
        req = urllib.request.Request(url, body, {"Content-Type": "application/json"})
        r = json.load(urllib.request.urlopen(req, timeout=240))
    except Exception:
        return None
    digits = [ch for ch in r.get("response", "") if ch in "123"]
    return int(digits[0]) - 1 if digits else None


def _read(img, box, thresholds):
    """OCR of a quiz line. The ~9-px dark text on the parchment reads as nothing at any plain
    scale (10-25: five questions saved as '' in a day), so a short read is retried on the box
    upscaled 3x and thresholded (dark text -> black), keeping the longest reading."""
    import ocr
    text = ocr.read(img, box).strip()
    if len(text) >= 8:
        return text
    crop = img.convert("RGB").crop(box)
    big = np.asarray(crop.resize((crop.width * 3, crop.height * 3), Image.LANCZOS)).astype(int).mean(axis=2)
    for thr in thresholds:
        t = ocr.read(Image.fromarray(np.where(big < thr, 0, 255).astype("uint8")).convert("RGB"), None, scale=1).strip()
        if len(t) > len(text):
            text = t
    return text


def _bright_reads(img, box):
    """Readings of white outlined text (bright pixels -> black, strokes thickened), at 3x / 4x."""
    import ocr
    from PIL import ImageFilter
    crop = img.convert("RGB").crop(box)
    out = []
    for k, thr in ((3, 175), (4, 175), (3, 165)):
        big = np.asarray(crop.resize((crop.width * k, crop.height * k), Image.LANCZOS)).astype(int).mean(axis=2)
        im = Image.fromarray(np.where(big > thr, 0, 255).astype("uint8")).filter(ImageFilter.MinFilter(3))
        out.append(ocr.read(im.convert("RGB"), None, scale=1).strip())
    return out


def _text_pick(img):
    """(option index, question, answer, source) by OCR + the text bank, else the local model."""
    question = _read(img, QUESTION_BOX, (120, 110, 130))
    # The game's own data (source "gamedata", the option its server grades right) wins a tie:
    # the bank had "When he was 11" for Itachi's ANBU age where the data marks 13.
    known = max(_text_bank(), key=lambda e: (_ratio(e["q"], question), e.get("source") == "gamedata"), default=None)
    if known and "options" in known and _ratio(known["q"], question) >= 0.8:
        # the options in the game's order, which is the order on screen (Lv95 checked 10-22):
        # no OCR of the outlined option text, which reads nothing at any scale
        return known["correct"], question, known["a"], "gamedata"
    # the game data has one question per level (1-100): the server's question level picks it, and the
    # OCR only has to agree loosely (10-25 13:33: white outlined text read as "(019" or "WI:o '.he
    # user ot tl:t• the rest en!", 0.53 against the Lv99 question; unrelated text scores far lower)
    import statehook
    prog = statehook.latest("SC_NarutoHelper_Progress_Ret") or {}
    lvl = prog.get("level") if prog.get("waiting") else statehook.level()
    by_level = [e for e in _text_bank() if e.get("source") == "gamedata" and e.get("level") == lvl and "options" in e]
    if len(by_level) == 1 and max(_ratio(by_level[0]["q"], t) for t in [question] + _bright_reads(img, QUESTION_BOX)) >= 0.35:
        e = by_level[0]
        return e["correct"], e["q"], e["a"], "gamedata (by level)"
    options = [_read(img, (OPTION_BOX_X[0], y - 11, OPTION_BOX_X[1], y + 11), (100, 110)) for y in OPTION_Y]
    if len(question) < 8 or not all(options):
        return None, question, None, None
    if known and _ratio(known["q"], question) >= 0.8:
        scores = [_ratio(known["a"], o) for o in options]
        if max(scores) >= 0.7:
            return scores.index(max(scores)), question, known["a"], "bank"
    i = _ask_llm(question, options)
    if i is None:
        return None, question, None, None
    try:
        with open(LLM_BANK, encoding="utf-8") as f:
            llm = json.load(f)
    except (OSError, ValueError):
        llm = []
    llm.append({"q": question, "a": options[i], "source": "llm", "options": options,
                "at": time.strftime("%Y-%m-%d %H:%M")})
    with open(LLM_BANK, "w", encoding="utf-8") as f:
        json.dump(llm, f, indent=1)
    return i, question, options[i], "llm"


def _remember_level(bot):
    import json
    from modules import sellstale
    import ui
    if ui.to_town(bot):
        level = _known_level() or sellstale.char_level(bot.shot())
        if level:
            json.dump({"level": level, "t": time.time()}, open(LEVEL_FILE, "w", encoding="utf-8"))


self_left = [False]          # a question was left unanswered in the last run


def run(bot, max_questions=10):
    self_left[0] = False
    try:
        return _run(bot, max_questions)
    finally:
        if not self_left[0]:
            _remember_level(bot)  # otherwise ready() stays true and the question is retried
        else:
            import state
            p = state.latest("SC_NarutoHelper_Progress_Ret") or {}
            _note_try(p.get("level") or _known_level())


def _run(bot, max_questions=10):
    from PIL import Image
    if not ui.open_panel_item(bot, "functions", "functions_panel", "fn_help"):
        return "help window not found"
    bot.g.click(*QA_TAB)
    time.sleep(2)
    bank = json.load(open(BANK, encoding="utf-8")) if os.path.exists(BANK) else []
    answered, log = 0, []
    for _ in range(max_questions):
        img = bot.shot()
        if vision.find(img, "quiz_wait_levelup", 0.85):
            log.append("no question until next level")
            break
        q = img.crop(QUESTION_BOX)
        entry = next((e for e in bank if _same(q, Image.open(os.path.join(HERE, "data", e["question_img"])))), None)
        pick = None
        if entry:
            ans = Image.open(os.path.join(HERE, "data", entry["answer_img"]))
            for i, y in enumerate(OPTION_Y):
                if _same(img.crop((OPTION_BOX_X[0], y - 11, OPTION_BOX_X[1], y + 11)), ans):
                    pick = y
                    break
            what, source = f"{entry['question']} -> {entry['answer']}", "bank"
        if pick is None:
            i, question, answer, source = _text_pick(img)
            if i is None:
                os.makedirs(PENDING, exist_ok=True)
                stamp = time.strftime("%Y%m%d-%H%M%S")
                img.crop((420, 200, 1000, 390)).save(os.path.join(PENDING, f"{stamp}.png"))
                log.append(f"new question saved to data/quiz/pending/{stamp}.png ({question[:60]!r})")
                self_left[0] = True
                break
            pick, what = OPTION_Y[i], f"{question} -> {answer}"
        bot.g.click(CHECKBOX_X, pick)
        time.sleep(0.8)
        bot.g.click(*CONFIRM)
        time.sleep(2.5)
        answered += 1
        log.append(f"answered ({source}): {what}")
    ui.to_town(bot)
    return f"{answered} answered; " + "; ".join(log)
