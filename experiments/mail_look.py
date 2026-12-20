"""Look at the Mail window: what Select All does to the Receive button.

Opens the mail window, screenshots it, clicks Select All (a template), screenshots again and
prints the Receive template's score in both, plus the OCR lines around the buttons. Clicks
Receive only when it is found (attachments are free). Usage: mail_look.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import game  # noqa: E402

game._take_lock(wait=2400)
import bot as B  # noqa: E402
import ocr  # noqa: E402
import statehook  # noqa: E402
import ui  # noqa: E402
import vision  # noqa: E402
from modules import mail  # noqa: E402

b = B.Bot()
print("town:", ui.to_town(b))
print("pending:", mail.pending(mail._state()))
print("mail icon:", ui.open_icon(b, "mail"))
time.sleep(2)
before = b.shot()
before.save("shots/mail-before.png")
print("select_all template:", vision.find(before, "mail_select_all", 0.85))
print("receive template 0.85:", vision.find(before, "mail_receive", 0.85))
print("receive template 0.70:", vision.find(before, "mail_receive", 0.70))
print("OCR:", [t for t, _ in ocr.groups(before, (200, 60, 1100, 560))][:24])
b.click_tpl("mail_select_all", wait=2)
after = b.shot()
after.save("shots/mail-after.png")
print("-- after Select All")
print("receive template 0.85:", vision.find(after, "mail_receive", 0.85))
print("receive template 0.70:", vision.find(after, "mail_receive", 0.70))
print("OCR:", [t for t, _ in ocr.groups(after, (200, 60, 1100, 560))][:24])
hit = vision.find(after, "mail_receive", 0.70)
if hit:
    t = time.time()
    b.g.click(hit[0], hit[1])
    d = statehook.wait_for("SC_Mail_GetAttachmentRep", t, timeout=6)
    print("receive reply:", mail._err(d) if d else None)
    time.sleep(1.5)
    b.shot().save("shots/mail-received.png")
ui.to_town(b)
