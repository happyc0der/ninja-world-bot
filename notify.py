"""Windows toast notifications (stays in the notification centre). Rate-limited per topic,
logged to logs/notify.log.

    import notify; notify.send("Ninja World bot", "Gold went 353 -> 343", key="gold")
"""
import json
import os
import subprocess
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "logs", "notify.log")
STATE = os.path.join(HERE, "logs", "notify_state.json")

_PS = r"""
$title = $env:NW_TITLE; $text = $env:NW_TEXT
[void][Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
[void][Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime]
$esc = { param($s) [System.Security.SecurityElement]::Escape($s) }
$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml("<toast><visual><binding template='ToastGeneric'><text>$(& $esc $title)</text><text>$(& $esc $text)</text></binding></visual></toast>")
$aumid = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($aumid).Show((New-Object Windows.UI.Notifications.ToastNotification $xml))
"""


def send(title, text, key=None, every=3600):
    """Show a toast unless the same `key` was sent less than `every` seconds ago. True if shown."""
    import config
    if not config.get("integrations.notifications_enabled", True):
        return False
    now = time.time()
    try:
        state = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    if key and now - state.get(key, 0) < every:
        return False
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {title}: {text}\n")
    try:
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", _PS],
                       env=dict(os.environ, NW_TITLE=title, NW_TEXT=text), timeout=30,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), capture_output=True)
    except Exception:
        return False
    if key:
        state[key] = now
        json.dump(state, open(STATE, "w", encoding="utf-8"))
    return True


if __name__ == "__main__":
    import sys
    print(send(sys.argv[1] if len(sys.argv) > 1 else "Ninja World bot",
               sys.argv[2] if len(sys.argv) > 2 else "test notification"))
