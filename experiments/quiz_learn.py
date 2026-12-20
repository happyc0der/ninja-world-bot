"""Answer the current Sakura's Q&A question and record it for the quiz module.

quiz_learn.py N "question text" "answer text"
  N = which option (1-3) is correct. Run with Help > Sakura's Q&A open.
Saves the question and answer images to data/quiz/ and appends to data/quiz.json,
then confirms and saves a screenshot of what comes next.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from game import Game  # noqa: E402

QUESTION_BOX = (425, 212, 1000, 244)
OPTION_Y = [302, 336, 368]
CHECKBOX_X = 455
OPTION_TEXT_X = (470, 760)
CONFIRM = (862, 471)

n, qtext, atext = int(sys.argv[1]), sys.argv[2], sys.argv[3]
os.makedirs("data/quiz", exist_ok=True)
db_path = "data/quiz.json"
db = json.load(open(db_path, encoding="utf-8")) if os.path.exists(db_path) else []
i = len(db) + 1

g = Game()
img = g.shot()
y = OPTION_Y[n - 1]
img.crop(QUESTION_BOX).save(f"data/quiz/{i:03d}-q.png")
img.crop((OPTION_TEXT_X[0], y - 11, OPTION_TEXT_X[1], y + 11)).save(f"data/quiz/{i:03d}-a.png")
g.click(CHECKBOX_X, y)
time.sleep(0.8)
g.click(*CONFIRM)
time.sleep(2.5)
nxt = g.shot()
nxt.save("shots/map/fn_help/qa-next.png")
db.append({"id": i, "question": qtext, "answer": atext,
           "question_img": f"quiz/{i:03d}-q.png", "answer_img": f"quiz/{i:03d}-a.png"})
json.dump(db, open(db_path, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
nxt.crop((420, 200, 1000, 400)).resize((870, 300)).save("shots/qa-next-zoom.png")
print(f"recorded #{i}: {qtext} -> {atext}")
